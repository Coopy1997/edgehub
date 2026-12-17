"""Sensor data endpoints."""

from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import AwareDatetime

from app.database import SessionDep
from app.models import SensorReading
from app.schemas import HistoryOut, HistoryRange, ReadingOut
from app.services import readings as service

router = APIRouter(tags=["readings"])


@router.get(
    "/devices/{device_id}/readings",
    response_model=list[ReadingOut],
    summary="Raw readings, newest first",
)
async def list_readings(
    device_id: str,
    session: SessionDep,
    start: Annotated[AwareDatetime | None, Query(description="Include from this time")] = None,
    end: Annotated[AwareDatetime | None, Query(description="Exclude from this time")] = None,
    limit: Annotated[int, Query(ge=1, le=1000)] = 100,
) -> list[SensorReading]:
    return await service.list_readings(session, device_id, start=start, end=end, limit=limit)


@router.get("/devices/{device_id}/history", summary="Averaged readings for charts")
async def get_history(
    device_id: str,
    session: SessionDep,
    range: Annotated[HistoryRange, Query(description="Period to cover")] = HistoryRange.HOUR,
) -> HistoryOut:
    return await service.get_history(session, device_id, range)


@router.get("/trends", summary="Recent temperatures for every device")
async def get_trends(
    session: SessionDep,
    minutes: Annotated[int, Query(ge=5, le=180)] = 60,
) -> dict[str, list[float]]:
    return await service.get_trends(session, minutes)
