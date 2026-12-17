"""Logging setup.

Logs go to stdout, not to a file: in a container, Docker collects stdout for us
(`docker compose logs backend`).
"""

import logging


def configure_logging(level: str) -> None:
    logging.basicConfig(
        level=level.upper(),
        format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
    )
