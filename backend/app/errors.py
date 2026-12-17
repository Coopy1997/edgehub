"""Application errors and how they become HTTP responses.

Services raise these plain Python exceptions and know nothing about HTTP. That is
why the MQTT code can call the same services: it just catches and logs them.
"""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class DeviceNotFoundError(Exception):
    def __init__(self, device_id: str) -> None:
        super().__init__(f"Device '{device_id}' was not found")


class DeviceAlreadyExistsError(Exception):
    def __init__(self, device_id: str) -> None:
        super().__init__(f"Device '{device_id}' is already registered")


def register_error_handlers(app: FastAPI) -> None:
    # {"detail": ...} is the same shape FastAPI uses for its own errors.
    @app.exception_handler(DeviceNotFoundError)
    async def not_found(_: Request, exc: DeviceNotFoundError) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(DeviceAlreadyExistsError)
    async def conflict(_: Request, exc: DeviceAlreadyExistsError) -> JSONResponse:
        return JSONResponse(status_code=409, content={"detail": str(exc)})
