"""Device endpoints. Routers deal with HTTP only, the logic lives in services."""

from typing import Annotated

from fastapi import APIRouter, Query

from app.database import SessionDep
from app.schemas import DeviceCreate, DeviceOut, DeviceStatus, DeviceUpdate
from app.services import devices as service

router = APIRouter(prefix="/devices", tags=["devices"])


@router.post("", status_code=201, summary="Register a device")
async def create_device(data: DeviceCreate, session: SessionDep) -> DeviceOut:
    return await service.create_device(session, data)


@router.get("", summary="List devices with their latest reading")
async def list_devices(
    session: SessionDep,
    status: Annotated[DeviceStatus | None, Query(description="Filter by status")] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[DeviceOut]:
    return await service.list_devices(session, status=status, limit=limit, offset=offset)


@router.get("/{device_id}", summary="Get one device")
async def get_device(device_id: str, session: SessionDep) -> DeviceOut:
    return await service.get_device_details(session, device_id)


@router.patch("/{device_id}", summary="Change a device's name or location")
async def update_device(device_id: str, data: DeviceUpdate, session: SessionDep) -> DeviceOut:
    return await service.update_device(session, device_id, data)


@router.delete("/{device_id}", status_code=204, summary="Delete a device and its readings")
async def delete_device(device_id: str, session: SessionDep) -> None:
    await service.delete_device(session, device_id)
