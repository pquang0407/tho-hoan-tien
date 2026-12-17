import os
import secrets
from fastapi import Request, HTTPException
from firebase_admin import auth as firebase_auth
from config.settings import (
    ADMIN_EMAIL,
    ADMIN_EMAIL2,
    ADMIN_EMAIL3,
    ADMIN_EMAIL4,
    BOT_API_KEY,
    BOT_ALLOWED_EMAIL,
    user_ratio,
    admin_ratio,
    cashback_percent,
)

MIN_BOT_API_KEY_LENGTH = 32

def get_user_ratios(email: str):
    """
    Trả về (user_ratio, admin_ratio, cashback_percent) động theo email.
    Các tài khoản Admin (ADMIN_EMAIL, ADMIN_EMAIL2, ADMIN_EMAIL3, ADMIN_EMAIL4) được hưởng trọn 100% hoa hồng.
    """
    if email:
        email_clean = email.strip().lower()
        admin_list = {
            adm.strip().lower()
            for adm in [ADMIN_EMAIL, ADMIN_EMAIL2, ADMIN_EMAIL3, ADMIN_EMAIL4]
            if adm
        }
        if email_clean in admin_list:
            return 1.0, 0.0, 100
    return user_ratio, admin_ratio, cashback_percent

def verified_email(request: Request, claimed: str = None) -> str:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not token or len(token) > 8192:
        raise HTTPException(401, "Vui lòng đăng nhập lại.")
    try:
        decoded = firebase_auth.verify_id_token(token, check_revoked=True)
    except Exception:
        raise HTTPException(401, "Phiên đăng nhập không hợp lệ.")
    email = (decoded.get("email") or "").strip().lower()
    if not email or decoded.get("email_verified") is not True:
        raise HTTPException(403, "Vui lòng xác minh email.")
    if claimed is not None and claimed.strip().lower() != email:
        raise HTTPException(403, "Tài khoản không khớp.")
    request.state.identity = decoded
    return email


def verify_admin(request: Request):
    email = verified_email(request)
    admins = {a.strip().lower() for a in (ADMIN_EMAIL, ADMIN_EMAIL2, ADMIN_EMAIL3, ADMIN_EMAIL4) if a}
    if email not in admins:
        raise HTTPException(403, "Forbidden")
    return request.state.identity


def verify_conversion_identity(request: Request, claimed: str = None) -> tuple[str, bool]:
    """
    Xác thực danh tính riêng cho POST /api/convert.
    - Nếu có header X-Bot-Key: chỉ chấp nhận khóa >= 32 ký tự khớp BOT_API_KEY (compare_digest)
      và email đúng BOT_ALLOWED_EMAIL. Tuyệt đối không dùng hàm này cho ví, rút tiền, lịch sử hay Admin.
    - Nếu không có header X-Bot-Key: tiếp tục xác thực Firebase ID Token qua verified_email().
    Trả về: (email_đã_xác_thực, is_bot).
    """
    bot_key = request.headers.get("x-bot-key")
    if bot_key is not None and bot_key != "":
        expected_key = (os.getenv("BOT_API_KEY") if os.getenv("BOT_API_KEY") is not None else BOT_API_KEY).strip()
        allowed_email = (os.getenv("BOT_ALLOWED_EMAIL") if os.getenv("BOT_ALLOWED_EMAIL") is not None else BOT_ALLOWED_EMAIL).strip().lower()
        if (
            len(expected_key) < MIN_BOT_API_KEY_LENGTH
            or not allowed_email
            or len(bot_key) > 256
            or not secrets.compare_digest(bot_key.strip(), expected_key)
        ):
            raise HTTPException(401, "Khóa xác thực bot không hợp lệ.")
        if claimed is not None and claimed.strip().lower() != allowed_email:
            raise HTTPException(403, "Tài khoản không khớp.")
        request.state.identity = {"email": allowed_email, "auth_type": "bot"}
        return allowed_email, True

    email = verified_email(request, claimed)
    return email, False
