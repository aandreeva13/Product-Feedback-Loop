from __future__ import annotations

import time
from dataclasses import dataclass


def _fmt_duration_s(seconds: float) -> str:
    # Keep it human-friendly but stable.
    return f"{seconds:.3f}s"


@dataclass
class StageTimer:
    prefix: str
    run_id: int
    start_ts: float

    @classmethod
    def start(cls, *, prefix: str, run_id: int) -> "StageTimer":
        ts = time.perf_counter()
        print(f"{prefix} start run_id={run_id}")
        return cls(prefix=prefix, run_id=run_id, start_ts=ts)

    def done(self, **metrics: object) -> float:
        end_ts = time.perf_counter()
        dur_s = end_ts - self.start_ts
        parts = [f"{self.prefix} done", f"run_id={self.run_id}", f"duration={_fmt_duration_s(dur_s)}"]
        for k, v in metrics.items():
            parts.append(f"{k}={v}")
        print(" ".join(parts))
        return dur_s

    def failed(self, *, error: Exception) -> float:
        end_ts = time.perf_counter()
        dur_s = end_ts - self.start_ts
        print(
            f"{self.prefix} failed run_id={self.run_id} duration={_fmt_duration_s(dur_s)} error={type(error).__name__}: {error}"
        )
        return dur_s
