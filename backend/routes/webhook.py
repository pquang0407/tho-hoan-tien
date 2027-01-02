import hashlib
import os
import re
import requests
from limits import parse
from starlette.concurrency import run_in_threadpool
from urllib.parse import parse_qsl
from config.settings import AT_API_KEY
import secrets
import math
from fastapi import APIRouter, Request, HTTPException
from firebase_admin import firestore
from config.database import db
from config.limiter import limiter
from datetime import datetime, timedelta, timezone

router = APIRouter()

LOOKUP_LIMIT = parse("60/minute")
REVIEW_LIMIT = parse("30/minute")
IDENTIFIER = re.compile(r"[A-Za-z0-9._:-]{1,128}")


def verified_access_trade(order_id, conversion_id):
    """Use only publisher API fields. The unsigned callback is just a lookup hint."""
    if not AT_API_KEY:
        raise HTTPException(503, "Publisher API chưa cấu hình.")
    if not limiter.limiter.hit(LOOKUP_LIMIT, "postback-lookup"):
        raise HTTPException(429, "Too many lookups")
    # Include the entire Vietnamese reporting day even when the publisher
    # compares timezone-less local sale times against the ISO date filters.
    now = datetime.now(timezone.utc)
    report_day = now.astimezone(timezone(timedelta(hours=7))).date()
    until = datetime.combine(report_day, datetime.max.time(), tzinfo=timezone.utc)
    try:
        response = requests.get(
            "https://api.accesstrade.vn/v1/transactions",
            headers={"Authorization": f"Token {AT_API_KEY}", "Content-Type": "application/json"},
            params={
                "transaction_id": order_id,
                "since": (until - timedelta(days=366) + timedelta(seconds=1)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "until": until.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "limit": 100,
            },
            timeout=(3, 7), allow_redirects=False,
        )
        if response.status_code != 200:
            raise HTTPException(503, "Publisher API unavailable")
        result = response.json()
    except (requests.RequestException, ValueError):
        raise HTTPException(503, "Publisher API unavailable")
    if not isinstance(result, dict) or result.get("success") is False or not isinstance(result.get("data"), list):
        raise HTTPException(503, "Invalid publisher response")
    return publisher_order(result, order_id, conversion_id)


def publisher_order(result, order_id, conversion_id):
    """Combine a complete TikTok item/bonus pair, independent of callback order."""
    rows = result["data"]
    if (len(rows) not in (1, 2) or str(result.get("total", len(rows))) != str(len(rows))
            or any(not isinstance(r, dict) or str(r.get("transaction_id")) != order_id for r in rows)):
        raise HTTPException(503, "Chưa đủ dữ liệu đơn hàng.")
    ids = {str(r.get("conversion_id")) for r in rows}
    if len(ids) != len(rows) or conversion_id not in ids or not all(i.isdecimal() for i in ids):
        raise HTTPException(503, "Không khớp mã chuyển đổi.")

    def owner(r):
        return str(r.get("utm_source") or r.get("_utm_source") or "").strip().lower()

    def state(r):
        return str(r.get("status")), str(r.get("is_confirmed"))

    def bonus(r):
        return (str(r.get("product_id", "")).endswith("_bonus")
                or r.get("is_brand_bonus") is True or r.get("product_category") == "bonus")

    row = rows[0]
    if len(rows) == 2:
        row, extra = sorted(rows, key=bonus)
        product = str(row.get("product_id") or "")
        extra_product = str(extra.get("product_id") or "")
        if (not product or bonus(row) or not bonus(extra)
                or extra_product not in (product, product + "_bonus")
                or owner(row) != owner(extra) or state(row) != state(extra)
                or any("tiktok" not in str(r.get("merchant") or r.get("utm_medium") or "").lower()
                       for r in rows)):
            raise HTTPException(503, "Cặp sản phẩm và hoa hồng cần đối soát.")
    elif bonus(row) and "tiktok" in str(row.get("merchant") or row.get("utm_medium")).lower():
        raise HTTPException(503, "Thiếu dòng sản phẩm TikTok.")

    email = owner(row)
    status, confirmed = state(row)
    if not email or status not in ("0", "1", "2") or confirmed not in ("0", "1"):
        raise HTTPException(503, "Incomplete publisher response")

    def total(field):
        try:
            values = [float(r[field]) for r in rows]
            if any(not math.isfinite(v) or v < 0 or v > 10**15 for v in values):
                raise ValueError
            return math.fsum(values)
        except (TypeError, ValueError, KeyError, OverflowError):
            raise HTTPException(503, "Invalid publisher amount")

    # Both callbacks must select the same Firestore document even on first delivery.
    conversion_id = str(row["conversion_id"])
    return {
        "transaction_id": conversion_id, "order_id": order_id,
        "utm_source": email, "utm_medium": row.get("utm_medium", ""),
        "utm_content": row.get("utm_content", ""), "utm_campaign": row.get("utm_campaign", ""),
        "campaign_id": row.get("campaign_id") or row.get("merchant", ""),
        "product_id": row.get("product_id", ""), "quantity": row.get("product_quantity", 1),
        "product_price": total("product_price") if len(rows) > 1 else row.get("product_price", 0),
        "reward": total("commission"), "conversion_ids": sorted(ids),
        "status": status, "is_confirmed": int(status == "1" and confirmed == "1"),
        "sales_time": row.get("transaction_time", ""),
    }


def record_for_review(provider, transaction_id, order_id):
    # Never store caller-provided amounts, identities or credentials as trusted orders.
    if not limiter.limiter.hit(REVIEW_LIMIT, "postback-review"):
        raise HTTPException(429, "Too many pending notifications")
    key = hashlib.sha256(f"{provider}|{transaction_id}|{order_id}".encode()).hexdigest()
    db.collection("postback_review").document(key).set({
        "provider": provider, "transaction_id": transaction_id,
        "order_id": order_id, "received_at": firestore.SERVER_TIMESTAMP,
    }, merge=True)
    return {"success": True, "status": "pending_verification"}


@router.api_route("/api/postback", methods=["GET", "POST"])
@limiter.limit("120/minute")
async def global_postback(request: Request):
    p = dict(request.query_params)
    supplied = request.headers.get("X-Postback-Secret")
    if "postback_secret" in p:
        raise HTTPException(400, "Không truyền khóa qua URL.")
    if request.method == "POST" and await request.body():
        try:
            if request.headers.get("content-type", "").split(";")[0].strip().lower() == "application/x-www-form-urlencoded":
                payload = dict(parse_qsl((await request.body()).decode(), max_num_fields=100))
            else:
                payload = await request.json()
        except ValueError:
            raise HTTPException(400, "Invalid payload")
        if not isinstance(payload, dict):
            raise HTTPException(400, "Invalid payload")
        body_secret = payload.pop("postback_secret", None)
        if body_secret is not None:
            if supplied is not None or not isinstance(body_secret, str):
                raise HTTPException(400, "Invalid credentials")
            supplied = body_secret
        p.update(payload)
    if any(isinstance(value, (dict, list)) for value in p.values()):
        raise HTTPException(400, "Invalid payload")
    if supplied is not None:
        secret = os.getenv("POSTBACK_SECRET", "")
        if len(secret) < 32:
            raise HTTPException(503, "Webhook chưa cấu hình.")
        if not secrets.compare_digest(secret.encode(), supplied.encode()):
            raise HTTPException(403, "Forbidden")
    if not p:
        return {"success": True, "message": "Ping ok", "tiktok_pairs": True, "report_day": "VN"}
    return await run_in_threadpool(process_postback, p, supplied is not None)


def process_postback(p, authenticated):
    def safe_float(val):
        try: return float(val) if val else 0.0
        except ValueError: return 0.0
        
    def safe_int(val):
        try: return int(val) if val else 0
        except (ValueError, OverflowError): return 0

    transaction_id = str(p.get("transaction_id") or "").strip()
    order_id = str(p.get("order_id") or "").strip()
    if not IDENTIFIER.fullmatch(transaction_id) or transaction_id in (".", ".."):
        raise HTTPException(400, "Invalid transaction")
    is_ecomobi = "sub1" in p or "payout" in p
    composite = re.fullmatch(r"tiktok_cps_([0-9]+)_([0-9]+)_[0-9]+(?:_bonus)?", transaction_id)
    if composite and not is_ecomobi:
        if order_id and order_id != composite[2]:
            raise HTTPException(400, "Mã đơn không khớp.")
        transaction_id, order_id = composite.groups()
        authenticated = False  # Individual export lines require the complete publisher report.
    if not authenticated:
        if order_id and not IDENTIFIER.fullmatch(order_id):
            raise HTTPException(400, "Invalid order")
        if is_ecomobi:
            if not p.get("sub1") or "payout" not in p:
                raise HTTPException(400, "Incomplete notification")
            return record_for_review("ecomobi", transaction_id, order_id)
        if not order_id or not transaction_id.isdecimal():
            raise HTTPException(400, "Missing order or conversion ID")
        try:
            p = verified_access_trade(order_id, transaction_id)
            transaction_id = p["transaction_id"]
        except HTTPException as exc:
            if exc.status_code == 503:
                record_for_review("accesstrade", transaction_id, order_id)
            raise

    for key in ("reward", "product_price", "sale_amount", "payout", "quantity", "is_confirmed"):
        try:
            value = float(p.get(key) or 0)
            if not math.isfinite(value) or abs(value) > 10**15:
                raise ValueError
        except (TypeError, ValueError, OverflowError):
            raise HTTPException(400, "Invalid number")
    try:
        if is_ecomobi:
            email = str(p.get("sub1") or "").strip().lower()
            reward = safe_float(p.get("payout"))
            product_price = safe_float(p.get("sale_amount"))
            status_str = str(p.get("status", "")).lower()
            
            confirmed = 0
            status_code = 0
            if status_str in ["approved", "complete", "completed", "success"]:
                confirmed = 1
                status_code = 1
            elif status_str in ["rejected", "cancel", "cancelled", "fail", "failed"]:
                confirmed = 0
                status_code = 2
            else:
                confirmed = 0
                status_code = 0
                
            db.collection("orders").document(str(transaction_id)).set({
                "transaction_id": str(transaction_id),
                "order_id": str(p.get("order_id", transaction_id)),
                "campaign_id": "TikTok Shop (Ecomobi)",
                "product_id": "",
                "quantity": 1,
                "product_price": product_price,
                "reward": reward,
                "sales_time": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
                "status": status_code,
                "confirmed": confirmed,
                "utm_source": email,
                "utm_content": p.get("sub2", ""),
                "utm_medium": "tiktok",
                "created_at": firestore.SERVER_TIMESTAMP,
                "raw": p
            }, merge=True)
        else:
            # --- ACCESSTRADE WEBHOOK ---
            sales_time_str = str(p.get("sales_time", ""))
            if sales_time_str:
                sales_time_str = sales_time_str.replace(" ", "T")

            order_id_str = str(p.get("order_id", "")).strip()
            payload_doc = {
                "transaction_id": str(transaction_id),
                "order_id": order_id_str,
                "campaign_id": str(p.get("campaign_id", "")),
                "product_id": str(p.get("product_id", "")),
                "quantity": safe_int(p.get("quantity")),
                "product_price": safe_float(p.get("product_price")),
                "reward": safe_float(p.get("reward")),
                "sales_time": sales_time_str,
                "status": safe_int(p.get("status")),
                "confirmed": safe_int(p.get("is_confirmed")),
                "utm_source": str(p.get("utm_source") or "").strip().lower(),
                "utm_campaign": str(p.get("utm_campaign", "")),
                "utm_medium": str(p.get("utm_medium", "")),
                "utm_content": str(p.get("utm_content", "")),
                "browser": str(p.get("browser", "")),
                "platform": str(p.get("conversion_platform", "")),
                "ip": str(p.get("ip", "")),
                "created_at": firestore.SERVER_TIMESTAMP,
                "raw": p
            }

            if not authenticated:
                try:
                    outcome = save_verified_order(payload_doc)
                except HTTPException as exc:
                    if exc.status_code == 409:
                        record_for_review("accesstrade", transaction_id, order_id)
                    raise
            else:
                orders = db.collection("orders")
                docs = list(orders.where("order_id", "==", order_id_str).stream()) if order_id_str else []
                if docs:
                    changes = {k: v for k, v in payload_doc.items() if k not in ("transaction_id", "created_at")}
                    for doc in docs:
                        orders.document(doc.id).set(changes, merge=True)
                else:
                    orders.document(transaction_id).set(payload_doc, merge=True)

        from routes.user import USER_WALLETS_CACHE, USER_HISTORY_CACHE, LEADERBOARD_CACHE
        from routes.admin import ADMIN_REPORTS_CACHE, ADMIN_USERS_CACHE
        email_key = email if is_ecomobi else payload_doc["utm_source"]
        USER_WALLETS_CACHE.pop(email_key, None)
        USER_HISTORY_CACHE.pop(email_key, None)
        LEADERBOARD_CACHE["last_updated"] = 0
        ADMIN_REPORTS_CACHE["last_updated"] = 0
        ADMIN_USERS_CACHE["last_updated"] = 0
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=500, detail="Database write failure") from None

    if not authenticated and not is_ecomobi:
        return {"success": True, "verified": True, "result": outcome}
    return {"success": True}


def save_verified_order(payload):
    orders = db.collection("orders")
    order_id = payload["order_id"]

    @firestore.transactional
    def write(transaction):
        docs = list(orders.where("order_id", "==", order_id).stream(transaction=transaction))
        if len(docs) > 1:
            raise HTTPException(409, "Đơn hàng cần đối soát.")
        target = orders.document(docs[0].id if docs else payload["transaction_id"])
        snapshot = docs[0] if docs else target.get(transaction=transaction)
        if not snapshot.exists:
            transaction.create(target, payload)
            return "created"
        original = snapshot.to_dict()
        if (str(original.get("order_id")) != order_id or
                str(original.get("utm_source") or "").strip().lower() != payload["utm_source"]):
            raise HTTPException(409, "Đơn hàng cần đối soát.")
        changes = {k: v for k, v in payload.items() if k not in ("transaction_id", "created_at")
                   and original.get(k) != v}
        if not changes:
            return "unchanged"
        transaction.update(target, changes)
        return "updated"

    return write(db.transaction())
