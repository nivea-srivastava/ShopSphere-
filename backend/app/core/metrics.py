import time

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

HTTP_REQUESTS = Counter(
    "shopsphere_http_requests_total",
    "Total HTTP requests handled by ShopSphere API",
    ["method", "path", "status"],
)
HTTP_LATENCY = Histogram(
    "shopsphere_http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "path"],
)


class PrometheusMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if request.url.path == "/metrics":
            return await call_next(request)
        start = time.perf_counter()
        response = await call_next(request)
        HTTP_REQUESTS.labels(request.method, request.url.path, str(response.status_code)).inc()
        HTTP_LATENCY.labels(request.method, request.url.path).observe(time.perf_counter() - start)
        return response


def metrics_response() -> Response:
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
