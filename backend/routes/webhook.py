from fastapi import APIRouter, Request, HTTPException
from firebase_admin import firestore
from config.database import db
from datetime import datetime

router = APIRouter()

@router.api_route("/api/postback", methods=["GET", "POST"])
async def global_postback(request: Request):
    p = dict(request.query_params)
    if request.method == "POST":
        try:
            body_json = await request.json()
            p.update(body_json)
        except Exception as ex:
            print(f"Error parsing POST JSON body: {ex}")

    def safe_float(val):
        try: return float(val) if val else 0.0
        except ValueError: return 0.0
        
    def safe_int(val):
        try: return int(val) if val else 0
        except ValueError: return 0

    # --- ACCESSTRADE WEBHOOK ---
    transaction_id = p.get("transaction_id")
    if not transaction_id:
        return {"success": True, "message": "Ping ok"}

    is_ecomobi = "sub1" in p or "payout" in p

    try:
        if is_ecomobi:
            email = p.get("sub1", "")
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
                "utm_source": str(p.get("utm_source", "")),
                "utm_campaign": str(p.get("utm_campaign", "")),
                "utm_medium": str(p.get("utm_medium", "")),
                "utm_content": str(p.get("utm_content", "")),
                "browser": str(p.get("browser", "")),
                "platform": str(p.get("conversion_platform", "")),
                "ip": str(p.get("ip", "")),
                "created_at": firestore.SERVER_TIMESTAMP,
                "raw": p
            }

            # Nếu đơn hàng với order_id này đã tồn tại trên Firestore thì cập nhật trực tiếp lên document gốc (tránh tạo đơn trùng)
            updated_existing = False
            if order_id_str:
                existing_docs = list(db.collection("orders").where("order_id", "==", order_id_str).stream())
                if existing_docs:
                    for ex_doc in existing_docs:
                        update_fields = {k: v for k, v in payload_doc.items() if k not in ("transaction_id", "created_at")}
                        db.collection("orders").document(ex_doc.id).set(update_fields, merge=True)
                    updated_existing = True

            if not updated_existing:
                db.collection("orders").document(str(transaction_id)).set(payload_doc, merge=True)

            # Xóa cache ví user & báo cáo Admin để số liệu cập nhật tức thì trên web
            try:
                from routes.user import USER_WALLETS_CACHE, USER_HISTORY_CACHE, LEADERBOARD_CACHE
                from routes.admin import ADMIN_REPORTS_CACHE, ADMIN_USERS_CACHE
                email_key = str(p.get("utm_source", "")).strip().lower()
                if email_key:
                    USER_WALLETS_CACHE.pop(email_key, None)
                    USER_HISTORY_CACHE.pop(email_key, None)
                LEADERBOARD_CACHE["last_updated"] = 0
                ADMIN_REPORTS_CACHE["last_updated"] = 0
                ADMIN_USERS_CACHE["last_updated"] = 0
            except Exception:
                pass
            
    except Exception as db_err:
        print(f"ERROR: Failed to save order to Firestore: {db_err}")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Database write failure: {str(db_err)}")

    return {"success": True}
