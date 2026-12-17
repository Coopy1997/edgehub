"""Connects to the MQTT broker and passes each message to the handler."""

import asyncio
import logging

import aiomqtt
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import Settings
from app.mqtt.handler import handle_message
from app.mqtt.topics import SUBSCRIPTIONS

logger = logging.getLogger(__name__)


class MqttConsumer:
    def __init__(
        self, settings: Settings, session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        self._settings = settings
        self._session_factory = session_factory
        self.connected = False  # reported by GET /health

    async def run(self) -> None:
        """Stay connected forever, reconnecting whenever the broker goes away."""
        while True:
            try:
                await self._listen()
            except aiomqtt.MqttError as exc:
                logger.warning(
                    "MQTT connection lost (%s), retrying in %s seconds",
                    exc,
                    self._settings.mqtt_reconnect_seconds,
                )
            finally:
                self.connected = False
            await asyncio.sleep(self._settings.mqtt_reconnect_seconds)

    async def _listen(self) -> None:
        # A fixed client id with clean_session=False gives us a persistent session:
        # while the backend restarts, the broker queues QoS 1 messages for us.
        # The catch is that a client id must be unique, so run only one backend.
        async with aiomqtt.Client(
            hostname=self._settings.mqtt_host,
            port=self._settings.mqtt_port,
            username=self._settings.mqtt_username,
            password=self._settings.mqtt_password,
            identifier=self._settings.mqtt_client_id,
            clean_session=False,
        ) as client:
            for topic in SUBSCRIPTIONS:
                await client.subscribe(topic, qos=1)
            self.connected = True
            logger.info("Connected to MQTT broker at %s", self._settings.mqtt_host)

            # While this waits for the next message, the event loop serves HTTP requests.
            async for message in client.messages:
                await handle_message(
                    str(message.topic), bytes(message.payload), self._session_factory
                )
