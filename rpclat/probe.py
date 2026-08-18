"""JSON-RPC sampling over the standard library HTTP client."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from typing import Any, Iterable, Sequence

from .models import Endpoint, EndpointReport, Sample

DEFAULT_METHOD = "eth_blockNumber"
REQUEST_ID = 1
HEADERS = {"Content-Type": "application/json", "Accept": "application/json"}


def build_payload(method: str = DEFAULT_METHOD, params: Sequence[Any] | None = None) -> bytes:
    """Serialize a JSON-RPC 2.0 request body."""
    body = {"jsonrpc": "2.0", "id": REQUEST_ID, "method": method, "params": list(params or [])}
    return json.dumps(body, separators=(",", ":")).encode("utf-8")


def parse_block_number(result: Any) -> int:
    """Decode a hex quantity (or a plain integer) into a block height."""
    if isinstance(result, bool):
        raise ValueError("boolean block payload")
    if isinstance(result, int):
        return result
    if not isinstance(result, str) or not result.startswith("0x"):
        raise ValueError(f"unexpected block payload: {result!r}")
    return int(result, 16)


def probe_once(endpoint: Endpoint, method: str = DEFAULT_METHOD) -> Sample:
    """Issue one request and capture latency, head, or a failure reason."""
    request = urllib.request.Request(
        endpoint.url,
        data=build_payload(method),
        headers=HEADERS,
        method="POST",
    )
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=endpoint.timeout) as response:
            raw = response.read()
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        return Sample(latency_ms=elapsed_ms, error=type(exc).__name__)
    elapsed_ms = (time.perf_counter() - started) * 1000.0
    try:
        payload = json.loads(raw.decode("utf-8"))
        block = parse_block_number(payload.get("result"))
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError, AttributeError) as exc:
        return Sample(latency_ms=elapsed_ms, error=str(exc) or type(exc).__name__)
    return Sample(latency_ms=elapsed_ms, block_number=block)


def probe_endpoint(endpoint: Endpoint, samples: int = 5) -> EndpointReport:
    """Run a fixed number of samples against one endpoint."""
    report = EndpointReport(endpoint=endpoint)
    for _ in range(max(1, samples)):
        report.samples.append(probe_once(endpoint))
    return report


def probe_all(endpoints: Iterable[Endpoint], samples: int = 5) -> list[EndpointReport]:
    """Probe every endpoint in order and collect one report each."""
    return [probe_endpoint(endpoint, samples=samples) for endpoint in endpoints]


def head_lag(reports: Sequence[EndpointReport]) -> dict[str, int | None]:
    """Blocks behind the freshest head, or None when nothing succeeded."""
    heads = {report.endpoint.label: report.head for report in reports}
    known = [head for head in heads.values() if head is not None]
    if not known:
        return {label: None for label in heads}
    best = max(known)
    return {label: None if head is None else best - head for label, head in heads.items()}
