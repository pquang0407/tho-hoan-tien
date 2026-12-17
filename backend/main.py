from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from slowapi import _rate_limit_exceeded_handler

from config.limiter import limiter
from routes.redirect import router as redirect_router
from routes.webhook import router as webhook_router
from routes.admin import router as admin_router
from routes.user import router as user_router

# 1. Initialize FastAPI app
app = FastAPI(openapi_url=None)

# 2. Attach Rate Limiter
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(SlowAPIMiddleware)

@app.exception_handler(RequestValidationError)
async def invalid_request(request, exc):
    return JSONResponse({"detail": "Dữ liệu gửi lên không hợp lệ."}, status_code=422)


@app.middleware("http")
async def protect_requests(request, call_next):
    if request.method == "POST":
        limit = 10 * 1024 * 1024 if request.url.path == "/api/admin/import-shopee-report" else 32768
        body = bytearray()
        async for chunk in request.stream():
            if len(body) + len(chunk) > limit:
                return JSONResponse({"detail": "Dữ liệu quá lớn."}, status_code=413)
            body.extend(chunk)
        # Replay the bounded stream for Starlette JSON and multipart parsing.
        request._body = bytes(body)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store"
    return response


# 3. Add CORS Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "https://tho-hoan-tien.vercel.app",
        "https://www.tho-hoantien.com",
        "https://tho-hoantien.com",
    ],
    allow_credentials=True,
    allow_methods=["GET", "HEAD", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)

# 4. Mount Modular Routers
app.include_router(redirect_router)
app.include_router(webhook_router)
app.include_router(admin_router)
app.include_router(user_router)

if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)