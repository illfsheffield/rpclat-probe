"""Command line entry point for sampling JSON-RPC endpoints."""

from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path

from .models import Endpoint, EndpointError
from .probe import head_lag, probe_all


def load_endpoints(path: Path) -> list[Endpoint]:
    """Read endpoint lines, skipping comments and duplicate URLs."""
    endpoints: list[Endpoint] = []
    seen: set[str] = set()
    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        try:
            endpoint = Endpoint.from_line(stripped)
        except EndpointError as exc:
            raise SystemExit(f"{path}:{number}: {exc}") from exc
        if endpoint.url in seen:
            continue
        seen.add(endpoint.url)
        endpoints.append(endpoint)
    if not endpoints:
        raise SystemExit(f"{path}: no usable endpoints")
    return endpoints


def render_table(reports, lags) -> str:
    """Format one aligned row per endpoint report."""
    header = ("endpoint", "ok", "fail", "median_ms", "p95_ms", "head", "lag")
    rows = [header]
    for report in reports:
        lag = lags.get(report.endpoint.label)
        rows.append(
            (
                report.endpoint.label,
                str(len(report.good)),
                str(report.failures),
                "-" if report.median_ms is None else f"{report.median_ms:.2f}",
                "-" if report.p95_ms is None else f"{report.p95_ms:.2f}",
                "-" if report.head is None else str(report.head),
                "-" if lag is None else str(lag),
            )
        )
    widths = [max(len(row[index]) for row in rows) for index in range(len(header))]
    lines = [
        "  ".join(cell.ljust(widths[index]) for index, cell in enumerate(row)).rstrip()
        for row in rows
    ]
    return "\n".join(lines)


def store_samples(path: Path, reports) -> None:
    """Append every sample to a sqlite database."""
    with sqlite3.connect(path) as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS samples ("
            "endpoint TEXT NOT NULL, latency_ms REAL NOT NULL, "
            "block_number INTEGER NOT NULL, error TEXT)"
        )
        rows = [
            (report.endpoint.label, sample.latency_ms, sample.block_number, sample.error)
            for report in reports
            for sample in report.samples
        ]
        conn.executemany("INSERT INTO samples VALUES (?, ?, ?, ?)", rows)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rpclat",
        description="Measure JSON-RPC latency and block freshness.",
    )
    parser.add_argument("endpoints", type=Path, help="file with one endpoint per line")
    parser.add_argument("--samples", type=int, default=5, help="requests per endpoint (default: 5)")
    parser.add_argument("--sqlite", type=Path, help="write every sample to this database")
    parser.add_argument("--timeout", type=float, default=None, help="override the per-endpoint timeout")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.samples < 1:
        raise SystemExit("--samples must be at least 1")
    endpoints = load_endpoints(args.endpoints)
    if args.timeout is not None:
        if args.timeout <= 0:
            raise SystemExit("--timeout must be positive")
        endpoints = [
            Endpoint(url=endpoint.url, label=endpoint.label, timeout=args.timeout)
            for endpoint in endpoints
        ]
    reports = probe_all(endpoints, samples=args.samples)
    lags = head_lag(reports)
    print(render_table(reports, lags))
    if args.sqlite is not None:
        store_samples(args.sqlite, reports)
    return 0 if all(report.good for report in reports) else 1
