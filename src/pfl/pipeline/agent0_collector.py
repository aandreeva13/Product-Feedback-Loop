from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime

from pfl.config import Settings
from pfl.connectors.base import Connector
from pfl.pipeline.collector import Collector

logger = logging.getLogger("pfl.agent0")


@dataclass(frozen=True)
class Agent0Collector:
    """Logical pipeline stage 0: collection.

    Wraps [`src/pfl/pipeline/collector.py`](src/pfl/pipeline/collector.py:1) to expose
    the required API shape: `collect(run_id, source, target, limit, since=None)`.

    This is in-process (not a separate worker/process).
    """

    settings: Settings
    connector: Connector

    async def collect(
        self,
        *,
        run_id: int,
        source: str,
        target: str,
        limit: int,
        since: datetime | None = None,
    ) -> dict:
        logger.debug(
            "agent0.collect.wrapper_start",
            extra={"run_id": run_id, "source": source, "target": target, "limit": limit, "since": str(since) if since else None},
        )
        collector = Collector(settings=self.settings, connector=self.connector)
        out = await collector.collect(run_id=run_id, source=source, target=target, limit=limit, since=since)
        logger.debug("agent0.collect.wrapper_done", extra={"run_id": run_id, **out})
        return out
