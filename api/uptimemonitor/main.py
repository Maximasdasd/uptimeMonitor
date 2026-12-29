from uuid import uuid4

from fastapi import FastAPI, Request

from uptimemonitor.error_handlers import exception_handlers
from uptimemonitor.routers.account_pages import pages
from uptimemonitor.routers.auth import authrouter
from uptimemonitor.routers.users import usersrouter

app = FastAPI(
    title="UptimeMonitor",
    version="0.1.0",
    description="API для сервиса мониторинг сайтов",
    exception_handlers=exception_handlers,
)


@app.middleware("http")
async def request_id_middleware(request: Request, call_next):
    request.state.request_id = str(uuid4())
    response = await call_next(request)

    response.headers["X-Request-ID"] = request.state.request_id
    return response


app.include_router(pages)
app.include_router(authrouter, prefix="/api/v1/auth", tags=["Auth"])
app.include_router(usersrouter, prefix="/api/v1", tags=["Users"])


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
