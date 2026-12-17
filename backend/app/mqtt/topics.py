"""MQTT topic layout.

    edgehub/devices/<device_id>/telemetry   sensor readings
    edgehub/devices/<device_id>/status      "online" or "offline"

In a subscription, "+" matches exactly one level, so a single subscription covers
every device, including ones registered later.
"""

PREFIX = "edgehub/devices"
TELEMETRY = "telemetry"
STATUS = "status"

SUBSCRIPTIONS = [f"{PREFIX}/+/{TELEMETRY}", f"{PREFIX}/+/{STATUS}"]


def parse_topic(topic: str) -> tuple[str, str] | None:
    """Return (device_id, kind), or None if the topic is not one of ours."""
    parts = topic.split("/")
    if len(parts) != 4 or "/".join(parts[:2]) != PREFIX:
        return None
    device_id, kind = parts[2], parts[3]
    if not device_id or kind not in (TELEMETRY, STATUS):
        return None
    return device_id, kind
