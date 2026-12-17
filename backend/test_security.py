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
    from routes import admin
    from routes import user
    from utils.url_cleaner import clean_lazada_url, clean_shopee_url, validate_product_url
    from fastapi import HTTPException


class SecurityTests(unittest.TestCase):
    def setUp(self):
        modules = patch.dict(sys.modules, {"routes.user": user, "routes.admin": admin})
        modules.start()
        self.addCleanup(modules.stop)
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

    def test_webhook(self):
        with patch.dict(os.environ, POSTBACK_SECRET=""):
            self.assertEqual(self.client.get("/api/postback").status_code, 503)
        with patch.dict(os.environ, POSTBACK_SECRET="a"*32):
            self.assertEqual(self.client.get("/api/postback").status_code, 403)
            headers = {"X-Postback-Secret": "a"*32}
            self.assertEqual(self.client.post("/api/postback", json={}, headers=headers).status_code, 200)
            self.assertEqual(self.client.get("/api/postback?transaction_id=1&reward=NaN", headers=headers).status_code, 400)

    def test_marketplace_redirects(self):
        validate_product_url("https://shopee.vn/product/1/2", "shopee")
        with self.assertRaises(HTTPException):
            validate_product_url("https://shopee.vn.example.org/", "shopee")
        for clean, url in [(clean_lazada_url, "https://s.lazada.vn/x"), (clean_shopee_url, "https://s.shopee.vn/x")]:
            with patch.object(requests, "get") as get:
                get.return_value.status_code = 302
                get.return_value.headers = {"Location": "https://example.org"}
                with self.assertRaises(HTTPException):
                    clean(url)
                get.assert_called_once()
