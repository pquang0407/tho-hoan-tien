import hashlib

from fastapi import HTTPException
from limits import parse
from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address)
ACCOUNT_LIMITS = {
    "convert": parse("12/minute"),
    "convert_bot": parse("60/minute"),
    "convert_web_ip": parse("12/minute"),
    "convert_bot_key_ip": parse("60/minute"),
    "withdraw": parse("3/minute"),
}


def check_account_limit(action, email):
    key = hashlib.sha256(email.encode()).hexdigest()
    if not limiter.limiter.hit(ACCOUNT_LIMITS[action], action, key):
        raise HTTPException(429, "Thao tác quá nhanh. Vui lòng thử lại sau một phút.")


def check_convert_limit(request, email: str, is_bot: bool):
    ip = get_remote_address(request) or "unknown"
    if is_bot:
        bot_key = (request.headers.get("x-bot-key") or "").strip()
        key_ip_hash = hashlib.sha256(f"{bot_key}:{ip}".encode()).hexdigest()
        if not limiter.limiter.hit(ACCOUNT_LIMITS["convert_bot_key_ip"], "convert_bot_key_ip", key_ip_hash):
            raise HTTPException(429, "Bot thao tác quá nhanh. Vui lòng thử lại sau một phút.")
        check_account_limit("convert_bot", email)
    else:
        ip_hash = hashlib.sha256(ip.encode()).hexdigest()
        if not limiter.limiter.hit(ACCOUNT_LIMITS["convert_web_ip"], "convert_web_ip", ip_hash):
            raise HTTPException(429, "Thao tác quá nhanh. Vui lòng thử lại sau một phút.")
        check_account_limit("convert", email)
