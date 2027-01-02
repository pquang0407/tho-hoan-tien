"""Local API checks. No credentials or live Firestore required."""
import os
import sys
import unittest
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

# Keep all app modules bound to the same fake database during lazy imports.
fake_db = MagicMock()
with patch.dict(sys.modules, {"config.database": fake_db}):
    from middleware.auth import firebase_auth
    from utils.url_cleaner import requests
    from main import app
    from routes import webhook
    from routes import admin
    from routes import user
    from utils.url_cleaner import clean_lazada_url, clean_shopee_url, normalize_shopee_product_url, validate_product_url
    from fastapi import HTTPException


class SecurityTests(unittest.TestCase):
    def setUp(self):
        modules = patch.dict(sys.modules, {"routes.user": user, "routes.admin": admin})
        modules.start()
        self.addCleanup(modules.stop)
        mock_tx = patch.object(webhook.firestore, "transactional", lambda fn: fn)
        mock_tx.start()
        self.addCleanup(mock_tx.stop)
        self.client = TestClient(app)
        app.state.limiter.reset()
        self.auth = patch.object(firebase_auth, "verify_id_token")
        self.verify = self.auth.start()
        self.addCleanup(self.auth.stop)
        self.verify.return_value = {"email": "test@example.org", "email_verified": True}
        self.headers = {"Authorization": "Bearer fake"}

    def test_identity_before_cache(self):
        for path in ("wallet", "history", "withdrawals/history"):
            url = f"/api/user/{path}?email=someone@example.org"
            self.assertEqual(self.client.get(url).status_code, 401)
            self.assertEqual(self.client.get(url, headers=self.headers).status_code, 403)
        self.verify.assert_called_with("fake", check_revoked=True)
        self.verify.return_value["email_verified"] = False
        self.assertEqual(self.client.get("/api/admin/users", headers=self.headers).status_code, 403)

    def test_wallet_uses_token_without_query(self):
        with patch.object(user, "calculate_wallet", return_value={"balance": 1}) as calc:
            user.USER_WALLETS_CACHE.clear()
            response = self.client.get("/api/user/wallet", headers=self.headers)
            self.assertEqual(response.status_code, 200)
            calc.assert_called_once_with("test@example.org")
            self.assertEqual(response.headers["cache-control"], "no-store")

    def test_conversion(self):
        body = dict(platform="shopee", original_url="https://example.org", user_email="test@example.org")
        self.assertEqual(self.client.post("/api/convert", json=body).status_code, 401)
        self.assertEqual(self.client.post("/api/convert", json=body, headers=self.headers).status_code, 400)
        self.assertEqual(self.client.post("/api/convert", content="x"*33000).status_code, 413)

    def test_withdraw_limit(self):
        body = dict(amount=30000, user_email="test@example.org", bank_info="test bank")
        with patch.object(user, "calculate_wallet", return_value={"balance": 0}), patch.object(
            user.firestore, "transactional", lambda fn: fn
        ):
            for status in (400, 400, 400, 429):
                response = self.client.post("/api/withdrawals", json=body, headers=self.headers)
                self.assertEqual(response.status_code, status, response.text)

    def test_withdraw_reservation(self):
        body = dict(amount=30000, user_email="test@example.org", bank_info="test bank")
        with patch.object(user, "calculate_wallet", return_value={"balance": 30000}) as calc, patch.object(
            user.firestore, "transactional", lambda fn: fn
        ):
            response = self.client.post("/api/withdrawals", json=body, headers=self.headers)
            self.assertEqual(response.status_code, 200)
            tx = user.db.transaction.return_value
            calc.assert_called_once_with(body["user_email"], tx)
            tx.create.assert_called_once()
            tx.set.assert_called_once()

    def test_terminal_admin_decision(self):
        with patch.object(admin, "verify_admin"), patch.object(admin.firestore, "transactional", lambda fn: fn):
            ref = admin.db.collection.return_value.document.return_value
            ref.get.return_value.to_dict.return_value = {"status": "approved"}
            response = self.client.post("/api/admin/withdrawals/update",
                                        json={"request_id": "abc", "status": "rejected"})
            self.assertEqual(response.status_code, 409)
            admin.db.transaction.return_value.update.assert_not_called()

    def test_webhook_credentials(self):
        with patch.dict(os.environ, POSTBACK_SECRET=""):
            self.assertEqual(self.client.get("/api/postback").status_code, 200)
            self.assertEqual(self.client.get("/api/postback", headers={"X-Postback-Secret": "bad"}).status_code, 503)
        with patch.dict(os.environ, POSTBACK_SECRET="a"*32):
            headers = {"X-Postback-Secret": "a"*32}
            self.assertEqual(self.client.post("/api/postback", json={}, headers=headers).status_code, 200)
            self.assertEqual(self.client.get("/api/postback?transaction_id=1&reward=NaN", headers=headers).status_code, 400)
            self.assertEqual(self.client.get("/api/postback?postback_secret=bad").status_code, 400)
            with patch.object(webhook.requests, "get") as get:
                response = self.client.post("/api/postback", json={
                    "order_id": "123", "transaction_id": "456", "postback_secret": "bad"})
                self.assertEqual(response.status_code, 403)
                get.assert_not_called()

    def test_unsigned_postback_uses_only_publisher_data(self):
        with patch.object(webhook, "AT_API_KEY", "test"), patch.object(webhook, "db") as db, \
                patch.object(webhook.requests, "get") as get:
            db.collection.return_value.document.return_value.get.return_value.exists = False
            get.return_value.status_code = 200
            get.return_value.json.return_value = {"data": [{
                "transaction_id": "order-1", "conversion_id": 123, "commission": 10,
                "status": 0, "is_confirmed": 0, "utm_source": "owner@example.org",
            }]}
            response = self.client.get("/api/postback", params={
                "transaction_id": "123", "order_id": "order-1", "reward": "999999",
                "utm_source": "other@example.org", "is_confirmed": 1, "status": 1,
            })
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(get.call_args.kwargs["params"]["transaction_id"], "order-1")
            self.assertFalse(get.call_args.kwargs["allow_redirects"])
            saved = db.transaction.return_value.create.call_args.args[1]
            self.assertEqual(saved["utm_source"], "owner@example.org")
            self.assertEqual(saved["reward"], 10)
            self.assertEqual(saved["confirmed"], 0)
            self.assertNotIn("other@example.org", str(saved))

    def test_unmatched_and_unavailable_publisher(self):
        with patch.object(webhook, "AT_API_KEY", "test"), patch.object(webhook, "db") as db, \
                patch.object(webhook.requests, "get") as get:
            payload = {"transaction_id": "123", "order_id": "order-1"}
            get.return_value.status_code = 200
            get.return_value.json.return_value = {"data": [{"transaction_id": "order-1", "conversion_id": 9}]}
            self.assertEqual(self.client.post("/api/postback", json=payload).status_code, 503)
            get.side_effect = requests.Timeout()
            self.assertEqual(self.client.post("/api/postback", json=payload).status_code, 503)
            self.assertEqual(db.collection.call_count, 2)
            for call in db.collection.call_args_list:
                self.assertEqual(call.args, ("postback_review",))
            refs = db.collection.return_value.document.call_args_list
            self.assertEqual(refs[0], refs[1])

    def test_confirmed_publisher_order_updates_existing_record(self):
        with patch.object(webhook, "AT_API_KEY", "test"), patch.object(webhook, "db") as db, \
                patch.object(webhook.requests, "get") as get:
            get.return_value.status_code = 200
            row = {"transaction_id": "abc", "conversion_id": 42, "utm_source": "test@example.org",
                   "commission": 15000, "is_confirmed": 1, "status": 1}
            get.return_value.json.return_value = {"data": [row]}
            previous = MagicMock(id="old")
            previous.to_dict.return_value = {"utm_source": "test@example.org", "order_id": "abc"}
            db.collection.return_value.where.return_value.stream.return_value = [previous]
            result = self.client.get("/api/postback?transaction_id=42&order_id=abc")
            self.assertEqual(result.status_code, 200)
            db.collection.return_value.document.assert_called_once_with("old")
            saved = db.transaction.return_value.update.call_args.args[1]
            self.assertEqual(saved["confirmed"], 1)
            self.assertEqual(saved["reward"], 15000)
            db.reset_mock()
            get.return_value.json.return_value = {"data": [row, dict(row, conversion_id=43)]}
            self.assertEqual(self.client.get("/api/postback?transaction_id=42&order_id=abc").status_code, 503)
            db.collection.assert_called_once_with("postback_review")

    def test_day_filter_includes_today_in_vietnam(self):
        from datetime import datetime, timezone
        with patch.object(webhook, "AT_API_KEY", "test"), patch.object(webhook.requests, "get") as get, \
                patch.object(webhook, "datetime", wraps=datetime) as clock:
            clock.max.time.return_value = datetime.max.time()
            get.return_value.status_code = 200
            get.return_value.json.return_value = {"data": []}
            for hour, day in [(9, "02"), (18, "03")]:
                clock.now.return_value = datetime(2027, 1, 2, hour, tzinfo=timezone.utc)
                with self.assertRaises(HTTPException):
                    webhook.verified_access_trade("789", "12")
                params = get.call_args.kwargs["params"]
                self.assertEqual(params["until"], f"2027-01-{day}T23:59:59Z")
                self.assertEqual(params["since"], f"2026-01-{day}T00:00:00Z")

    def test_tiktok_pair_replay_and_cancellation(self):
        with patch.object(webhook, "AT_API_KEY", "test"), patch.object(webhook, "db") as db, \
                patch.object(webhook.requests, "get") as get:
            get.return_value.status_code = 200
            item = dict(merchant="tiktok_cps", transaction_id="789", conversion_id=12,
                        product_id="456", product_price=3000, commission=0,
                        utm_source="test@example.org", status=1, is_confirmed=1)
            bonus = dict(item, conversion_id=11, product_id="456_bonus", product_price=90, commission=58)
            get.return_value.json.return_value = {"total": 2, "data": [bonus, item]}
            orders = db.collection.return_value
            orders.document.return_value.get.return_value.exists = False
            tx = db.transaction.return_value
            result = self.client.post("/api/postback", json={
                "transaction_id": "tiktok_cps_11_789_456_bonus", "reward": 99999})
            self.assertEqual(result.json()["result"], "created")
            orders.document.assert_called_once_with("12")
            saved = tx.create.call_args.args[1]
            self.assertEqual((saved["product_price"], saved["reward"], saved["confirmed"]), (3090, 58, 1))
            doc = MagicMock(id="12")
            doc.to_dict.return_value = saved
            orders.where.return_value.stream.return_value = [doc]
            get.return_value.json.return_value["data"].reverse()
            url = "/api/postback?transaction_id=12&order_id=789"
            self.assertEqual(self.client.get(url).json()["result"], "unchanged")
            tx.create.assert_called_once()
            tx.update.assert_not_called()
            for line in [item, bonus]:
                line.update(status=2, is_confirmed=0)
            self.assertEqual(self.client.get(url).json()["result"], "updated")
            update = tx.update.call_args.args[1]
            self.assertEqual((update["confirmed"], update["status"]), (0, 2))
            self.assertNotIn("created_at", update)

    def test_reject_inconsistent_tiktok_lines(self):
        item = dict(merchant="tiktok_cps", transaction_id="789", conversion_id=12,
                    product_id="456", product_price=3000, commission=0,
                    utm_source="test@example.org", status=0, is_confirmed=0)
        bonus = dict(item, conversion_id=11, product_id="456_bonus", product_price=90, commission=58)
        for changes in ({"conversion_id": 12}, {"transaction_id": "321"}, {"product_id": "111_bonus"},
                        {"utm_source": "other@example.org"}, {"status": 1}, {"commission": "NaN"}):
            with self.subTest(changes=changes), self.assertRaises(HTTPException):
                webhook.publisher_order({"data": [item, dict(bonus, **changes)]}, "789", "12")
        with self.assertRaises(HTTPException):
            webhook.publisher_order({"total": 3, "data": [item, bonus]}, "789", "12")

    def test_ecomobi_review_and_form(self):
        payload = {"transaction_id": "sale-1", "sub1": "test@example.org", "payout": "90", "status": "approved"}
        with patch.object(webhook, "db") as db, patch.dict(os.environ, POSTBACK_SECRET="a"*32):
            result = self.client.post("/api/postback", data=payload)
            self.assertEqual(result.json()["status"], "pending_verification")
            db.collection.assert_called_once_with("postback_review")
            db.reset_mock()
            payload["postback_secret"] = "a"*32
            result = self.client.post("/api/postback", data=payload)
            self.assertEqual(result.status_code, 200)
            db.collection.assert_called_once_with("orders")
            saved = db.collection.return_value.document.return_value.set.call_args.args[0]
            self.assertNotIn("postback_secret", saved["raw"])
            self.assertEqual(saved["confirmed"], 1)

    def test_marketplace_redirects(self):
        validate_product_url("https://shopee.vn/product/1/2", "shopee")
        with self.assertRaises(HTTPException):
            validate_product_url("https://shopee.vn.example.org/", "shopee")
        # Giữ lại tham số chức năng (evcode, promotionId, signature, preSource) trên link mã giảm giá/search, chỉ lọc tham số tracking
        voucher_search = normalize_shopee_product_url(
            "https://shopee.vn/search?evcode=MTcxMkZBMTAwSw%3D%3D&preSource=voucher&mmp_pid=an_123&utm_campaign=xyz"
        )
        self.assertIn("evcode=MTcxMkZBMTAwSw%3D%3D", voucher_search)
        self.assertIn("preSource=voucher", voucher_search)
        self.assertNotIn("mmp_pid", voucher_search)
        self.assertNotIn("utm_campaign", voucher_search)
        # Link sản phẩm vẫn chuẩn hóa về /product/shop/item
        self.assertEqual(
            normalize_shopee_product_url("https://shopee.vn/opaanlp/123/456?mmp_pid=an_1"),
            "https://shopee.vn/product/123/456",
        )
        for clean, url in [(clean_lazada_url, "https://s.lazada.vn/x"), (clean_shopee_url, "https://s.shopee.vn/x")]:
            with patch.object(requests, "get") as get:
                get.return_value.status_code = 302
                get.return_value.headers = {"Location": "https://example.org"}
                with self.assertRaises(HTTPException):
                    clean(url)
                get.assert_called_once()

    def test_bot_api_key_conversion_security_and_rate_limits(self):
        valid_key = "b" * 64
        allowed_email = "bot-admin@example.org"
        bot_headers = {"X-Bot-Key": valid_key}
        valid_body = dict(
            platform="shopee",
            original_url="https://shopee.vn/product/123/456",
            user_email=allowed_email,
        )

        with patch.dict(
            os.environ,
            {"BOT_API_KEY": valid_key, "BOT_ALLOWED_EMAIL": allowed_email},
        ):
            # 1. Không có thông tin xác thực -> 401
            self.assertEqual(self.client.post("/api/convert", json=valid_body).status_code, 401)

            # 2. Sai khóa -> 401
            self.assertEqual(
                self.client.post("/api/convert", json=valid_body, headers={"X-Bot-Key": "x" * 64}).status_code,
                401,
            )

            # 3. Đúng khóa nhưng giả mạo email khác -> 403
            spoof_body = dict(valid_body, user_email="victim@example.org")
            self.assertEqual(
                self.client.post("/api/convert", json=spoof_body, headers=bot_headers).status_code,
                403,
            )

            # 4. Khóa bot tuyệt đối không truy cập được ví, lịch sử, rút tiền hay Admin -> 401
            self.assertEqual(self.client.get("/api/user/wallet", headers=bot_headers).status_code, 401)
            self.assertEqual(self.client.get("/api/user/history", headers=bot_headers).status_code, 401)
            self.assertEqual(
                self.client.post(
                    "/api/withdrawals",
                    json={"amount": 30000, "user_email": allowed_email, "bank_info": "test bank"},
                    headers=bot_headers,
                ).status_code,
                401,
            )
            self.assertEqual(self.client.get("/api/admin/users", headers=bot_headers).status_code, 401)

            # 5. Bot đúng khóa, đúng email -> vượt qua auth & kiểm tra URL bình thường
            # Đồng thời gửi 15 lần liên tiếp KHÔNG bị giới hạn nhầm ở mức 12 lần/phút
            bad_url_body = dict(valid_body, original_url="https://example.org")
            for _ in range(15):
                resp = self.client.post("/api/convert", json=bad_url_body, headers=bot_headers)
                self.assertEqual(resp.status_code, 400)

            # 6. Khóa ngắn hơn 32 ký tự -> bị từ chối 401
            with patch.dict(os.environ, {"BOT_API_KEY": "short_key_123"}):
                self.assertEqual(
                    self.client.post("/api/convert", json=valid_body, headers={"X-Bot-Key": "short_key_123"}).status_code,
                    401,
                )

            # 7. Web user đăng nhập Firebase vẫn hoạt động bình thường và giữ nguyên giới hạn 12 lần/phút
            app.state.limiter.reset()
            web_body = dict(platform="shopee", original_url="https://example.org", user_email="test@example.org")
            for _ in range(12):
                self.assertEqual(
                    self.client.post("/api/convert", json=web_body, headers=self.headers).status_code,
                    400,
                )
            self.assertEqual(
                self.client.post("/api/convert", json=web_body, headers=self.headers).status_code,
                429,
            )
