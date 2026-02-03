from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from pfl.config import Settings
from pfl.connectors.base import Connector
from pfl.pipeline.collector import Collector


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
        collector = Collector(settings=self.settings, connector=self.connector)
        return await collector.collect(run_id=run_id, source=source, target=target, limit=limit, since=since)
