import uuid
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


def _resolve_request_id(request: Request) -> str:
    req_id = getattr(request.state, "request_id", None)
    if isinstance(req_id, str) and req_id:
        return req_id
    incoming = request.headers.get("X-Request-ID", "").strip()
    return incoming or str(uuid.uuid4())


NOINDEX_PATH_PREFIXES = (
    "/v1/",
    "/webhooks/",
    "/billing/",
)


def _prepare_error_headers(request: Request, initial_headers: dict | None = None) -> tuple[str, dict]:
    request_id = _resolve_request_id(request)
    headers = dict(initial_headers or {})
    headers["X-Request-ID"] = request_id
    if request.url.path.startswith(NOINDEX_PATH_PREFIXES):
        headers["X-Robots-Tag"] = "noindex, nofollow"
    return request_id, headers


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
        request_id, headers = _prepare_error_headers(request, exc.headers)
        detail = exc.detail if isinstance(exc.detail, str) else "Request failed."
        payload = {
            "error": {
                "type": "http_error",
                "status_code": exc.status_code,
                "detail": detail,
                "request_id": request_id,
            },
            "detail": detail,
            "request_id": request_id,
        }
        return JSONResponse(status_code=exc.status_code, content=payload, headers=headers)

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        request_id, headers = _prepare_error_headers(request)
        payload = {
            "error": {
                "type": "validation_error",
                "status_code": 422,
                "detail": "Invalid request payload.",
                "request_id": request_id,
            },
            "detail": "Invalid request payload.",
            "request_id": request_id,
        }
        return JSONResponse(status_code=422, content=payload, headers=headers)

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        request_id, headers = _prepare_error_headers(request)
        payload = {
            "error": {
                "type": "internal_error",
                "status_code": 500,
                "detail": "Internal server error.",
                "request_id": request_id,
            },
            "detail": "Internal server error.",
            "request_id": request_id,
        }
        return JSONResponse(status_code=500, content=payload, headers=headers)
