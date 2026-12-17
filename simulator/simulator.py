"""Simulates five IoT devices that publish temperature and humidity over MQTT.

Each device is its own asyncio task with its own broker connection, like five
separate pieces of hardware. A real device does the same three things:

    1. Register once through the REST API.
    2. Connect to the broker, leaving a "last will" behind.
    3. Publish a reading every few seconds.
"""

import asyncio
import json
import logging
import math
import os
import random
import signal
import sys
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

import aiomqtt
import httpx

API_URL = os.getenv("API_URL", "http://localhost:8000")
MQTT_HOST = os.getenv("MQTT_HOST", "localhost")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
MQTT_USERNAME = os.getenv("MQTT_USERNAME") or None
MQTT_PASSWORD = os.getenv("MQTT_PASSWORD") or None
INTERVAL_SECONDS = float(os.getenv("SIM_INTERVAL_SECONDS", "3"))
DROPOUT_CHANCE = float(os.getenv("SIM_DROPOUT_CHANCE", "0.004"))
BACKFILL_HOURS = float(os.getenv("SIM_BACKFILL_HOURS", "6"))
RETRY_SECONDS = 3

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
)
# httpx logs every request at INFO, which is more than we need.
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger("simulator")


@dataclass
class SimulatedDevice:
    device_id: str
    name: str
    location: str
    temperature: float  # typical value
    humidity: float  # typical value
    daily_swing: float  # how many degrees warmer mid-afternoon is than average
    _drift: float = field(default=0.0, init=False)

    @property
    def topic(self) -> str:
        return f"edgehub/devices/{self.device_id}"

    def read_sensor(self, at: datetime) -> dict:
        """Invent a believable reading for a moment in time."""
        # A daily cycle that peaks at 15:00 UTC...
        hour = at.hour + at.minute / 60
        cycle = math.cos((hour - 15) / 24 * 2 * math.pi)
        # ...plus a slow random walk. The 0.995 keeps pulling it back towards zero.
        self._drift = self._drift * 0.995 + random.gauss(0, 0.03)
        temperature = self.temperature + self.daily_swing * cycle + self._drift
        # Warmer air holds more water, so relative humidity falls as it heats up.
        humidity = (
            self.humidity
            - 1.8 * (temperature - self.temperature)
            + random.gauss(0, 0.15)
        )
        return {
            "temperature": round(temperature, 2),
            "humidity": round(min(max(humidity, 0), 100), 2),
            "timestamp": at.isoformat(),
        }


DEVICES = [
    SimulatedDevice("cold-storage", "Cold storage", "Building A", 4.0, 62, 0.4),
    SimulatedDevice("server-room", "Server room", "Building A", 21.5, 42, 0.6),
    SimulatedDevice("assembly-line", "Assembly line", "Building B", 24.5, 48, 2.2),
    SimulatedDevice("paint-shop", "Paint shop", "Building B", 27.0, 55, 1.6),
    SimulatedDevice("loading-dock", "Loading dock", "Building C", 14.0, 68, 4.5),
]


async def register(device: SimulatedDevice) -> bool:
    """Register through the REST API. Returns True if the device is new."""
    body = {
        "device_id": device.device_id,
        "name": device.name,
        "location": device.location,
    }
    async with httpx.AsyncClient(base_url=API_URL, timeout=10) as http:
        while True:
            try:
                response = await http.post("/api/v1/devices", json=body)
                if response.status_code == 409:  # already registered by an earlier run
                    return False
                response.raise_for_status()
                logger.info("Registered %s", device.device_id)
                return True
            except httpx.HTTPError as exc:
                logger.warning(
                    "Could not register %s (%s), retrying", device.device_id, exc
                )
                await asyncio.sleep(RETRY_SECONDS)


async def publish_reading(
    client: aiomqtt.Client, device: SimulatedDevice, at: datetime
) -> None:
    # QoS 1 = "at least once": publish() waits until the broker confirms.
    await client.publish(
        f"{device.topic}/telemetry", json.dumps(device.read_sensor(at)), qos=1
    )


async def publish_backlog(client: aiomqtt.Client, device: SimulatedDevice) -> None:
    """Upload readings the device "buffered" before it was connected.

    Edge devices really do this after losing their network (store and forward). Here
    it also means the charts are not empty the first time you open the dashboard.
    """
    now = datetime.now(UTC)
    minutes = int(BACKFILL_HOURS * 60)
    for minutes_ago in range(minutes, 0, -1):
        await publish_reading(client, device, now - timedelta(minutes=minutes_ago))
    logger.info("%s uploaded %s buffered readings", device.device_id, minutes)


async def publish_forever(client: aiomqtt.Client, device: SimulatedDevice) -> None:
    while True:
        if random.random() < DROPOUT_CHANCE:
            pause = random.uniform(120, 240)
            logger.info("%s goes silent for %.0f s", device.device_id, pause)
            await asyncio.sleep(pause)
        await publish_reading(client, device, datetime.now(UTC))
        # A little randomness, so the devices do not move in lockstep.
        await asyncio.sleep(INTERVAL_SECONDS * random.uniform(0.9, 1.1))


async def run_device(device: SimulatedDevice) -> None:
    has_backlog = await register(device)

    # The broker keeps this message and publishes it for us if the connection drops
    # without a goodbye: power cut, crash, lost Wi-Fi.
    will = aiomqtt.Will(f"{device.topic}/status", payload="offline", qos=1, retain=True)

    while True:
        try:
            async with aiomqtt.Client(
                hostname=MQTT_HOST,
                port=MQTT_PORT,
                username=MQTT_USERNAME,
                password=MQTT_PASSWORD,
                identifier=f"sim-{device.device_id}",
                will=will,
            ) as client:
                # retain=True: the broker shows the last status to late subscribers.
                await client.publish(
                    f"{device.topic}/status", "online", qos=1, retain=True
                )
                logger.info("%s connected", device.device_id)
                try:
                    if has_backlog:
                        await publish_backlog(client, device)
                        has_backlog = False
                    await publish_forever(client, device)
                except asyncio.CancelledError:
                    # A clean disconnect cancels the last will, so say goodbye ourselves.
                    await client.publish(
                        f"{device.topic}/status", "offline", qos=1, retain=True
                    )
                    raise
        except aiomqtt.MqttError as exc:
            logger.warning(
                "%s lost its connection (%s), retrying", device.device_id, exc
            )
            await asyncio.sleep(RETRY_SECONDS)


async def main() -> None:
    # Docker stops containers with SIGTERM. Turn that into a normal cancellation so
    # the devices can say goodbye. Windows does not support this, hence the check.
    if sys.platform != "win32":
        asyncio.get_running_loop().add_signal_handler(
            signal.SIGTERM, asyncio.current_task().cancel
        )
    # TaskGroup runs all devices at once and cleans up the rest if one crashes.
    async with asyncio.TaskGroup() as group:
        for device in DEVICES:
            group.create_task(run_device(device))


if __name__ == "__main__":
    # The MQTT library needs the selector event loop, which is not Windows' default.
    loop_factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    try:
        asyncio.run(main(), loop_factory=loop_factory)
    except (KeyboardInterrupt, asyncio.CancelledError):
        logger.info("Simulator stopped")
