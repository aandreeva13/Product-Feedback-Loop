from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime

from pfl.schemas import RawReview, Source


@dataclass(frozen=True)
class CollectParams:
    source: Source
    target: str
    limit: int = 50
    since: datetime | None = None
    # Agent0 optimization knobs
    max_pages: int = 5
    concurrency: int = 4


class Connector(ABC):
    source: Source

    @abstractmethod
    async def collect(self, params: CollectParams) -> list[RawReview]:
        raise NotImplementedError
