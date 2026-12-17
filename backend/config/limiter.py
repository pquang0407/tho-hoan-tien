import hashlib

from fastapi import HTTPException
from limits import parse
from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address)
ACCOUNT_LIMITS = {
    "convert": parse("12/minute"),
    "withdraw": parse("3/minute"),
}


def check_account_limit(action, email):
    key = hashlib.sha256(email.encode()).hexdigest()
    if not limiter.limiter.hit(ACCOUNT_LIMITS[action], action, key):
        raise HTTPException(429, "Thao tác quá nhanh. Vui lòng thử lại sau một phút.")
