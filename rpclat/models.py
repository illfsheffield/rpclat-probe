"""Typed records for endpoints, latency samples, and aggregate results."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from statistics import median
from urllib.parse import urlparse

DEFAULT_METHOD = "eth_blockNumber"
DEFAULT_TIMEOUT = 5.0


class EndpointError(ValueError):
    """Raised when an endpoint line cannot be parsed or validated."""


def label_for(url: str) -> str:
    """Derive a short stable label from a URL netloc."""
    host = urlparse(url).netloc or url
    return host.replace(":", "_") or "endpoint"


@dataclass(frozen=True)
class Endpoint:
    """A single JSON-RPC endpoint with an optional timeout."""

    url: str
    label: str = ""
    timeout: float = DEFAULT_TIMEOUT

    def __post_init__(self) -> None:
        if not self.url.startswith(("http://", "https://")):
            raise EndpointError(f"unsupported scheme: {self.url!r}")
        if self.timeout <= 0:
            raise EndpointError("timeout must be positive")
        if not self.label:
            object.__setattr__(self, "label", label_for(self.url))

    @classmethod
    def from_line(cls, line: str, default_timeout: float = DEFAULT_TIMEOUT) -> "Endpoint":
        """Parse `url [label] [timeout]` from one file line."""
        parts = line.split()
        if not parts:
            raise EndpointError("empty endpoint line")
        if len(parts) > 3:
            raise EndpointError("too many fields on endpoint line")
        timeout = default_timeout
        if len(parts) == 3:
            try:
                timeout = float(parts[2])
            except ValueError as exc:
                raise EndpointError(f"bad timeout: {parts[2]!r}") from exc
        label = parts[1] if len(parts) >= 2 else ""
        return cls(url=parts[0], label=label, timeout=timeout)


@dataclass(frozen=True)
class Sample:
    """One request attempt: round-trip time plus the observed block head."""

    latency_ms: float
    block_number: int = -1
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None and self.block_number >= 0


@dataclass
class EndpointReport:
    """All samples collected for one endpoint."""

    endpoint: Endpoint
    samples: list[Sample] = field(default_factory=list)

    @property
    def good(self) -> list[Sample]:
        return [sample for sample in self.samples if sample.ok]

    @property
    def failures(self) -> int:
        return len(self.samples) - len(self.good)

    @property
    def head(self) -> int | None:
        heads = [sample.block_number for sample in self.good]
        return max(heads) if heads else None

    @property
    def median_ms(self) -> float | None:
        values = [sample.latency_ms for sample in self.good]
        return round(median(values), 2) if values else None

    @property
    def p95_ms(self) -> float | None:
        values = sorted(sample.latency_ms for sample in self.good)
        if not values:
            return None
        index = max(0, math.ceil(0.95 * len(values)) - 1)
        return round(values[index], 2)
