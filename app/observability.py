"""Request tracing: every request gets an id (X-Request-ID) and one structured JSON log line with its latency."""
import json
import logging
import re
import time
import uuid

log = logging.getLogger("evalforge.access")
_VALID_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def setup_logging() -> None:
    if not log.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(message)s"))
        log.addHandler(handler)
        log.setLevel(logging.INFO)
        log.propagate = False


async def request_context(request, call_next):
    incoming = request.headers.get("x-request-id", "")
    request_id = incoming if _VALID_ID.match(incoming) else uuid.uuid4().hex[:16]  # never trust arbitrary text in logs
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        log.error(json.dumps({"event": "request", "request_id": request_id, "method": request.method,
                              "path": request.url.path, "status": 500,
                              "ms": round((time.perf_counter() - started) * 1000, 1)}))
        raise
    response.headers["X-Request-ID"] = request_id
    log.info(json.dumps({"event": "request", "request_id": request_id, "method": request.method,
                         "path": request.url.path, "status": response.status_code,
                         "ms": round((time.perf_counter() - started) * 1000, 1)}))
    return response
