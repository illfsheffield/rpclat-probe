"""JSON-RPC latency and block freshness probe."""

from .cli import main
from .models import Endpoint, EndpointError, EndpointReport, Sample
from .probe import head_lag, probe_all, probe_endpoint, probe_once

__all__ = [
    "Endpoint",
    "EndpointError",
    "EndpointReport",
    "Sample",
    "head_lag",
    "main",
    "probe_all",
    "probe_endpoint",
    "probe_once",
]
