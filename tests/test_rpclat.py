"""Tests for endpoint parsing, JSON-RPC payloads, and latency statistics."""

import json
import tempfile
import unittest
from pathlib import Path

from rpclat.cli import load_endpoints
from rpclat.models import Endpoint, EndpointError, EndpointReport, Sample
from rpclat.probe import build_payload, head_lag, parse_block_number


class EndpointLineTest(unittest.TestCase):
    def test_url_only_derives_label(self):
        endpoint = Endpoint.from_line("http://127.0.0.1:8545")
        self.assertEqual(endpoint.url, "http://127.0.0.1:8545")
        self.assertEqual(endpoint.label, "127.0.0.1_8545")
        self.assertEqual(endpoint.timeout, 5.0)

    def test_label_and_timeout(self):
        endpoint = Endpoint.from_line("https://rpc.node-a.internal primary 2.5")
        self.assertEqual(endpoint.label, "primary")
        self.assertEqual(endpoint.timeout, 2.5)

    def test_bad_timeout_rejected(self):
        with self.assertRaises(EndpointError):
            Endpoint.from_line("https://rpc.node-a.internal primary fast")

    def test_extra_fields_rejected(self):
        with self.assertRaises(EndpointError):
            Endpoint.from_line("https://rpc.node-a.internal primary 2.5 extra")

    def test_non_http_scheme_rejected(self):
        with self.assertRaises(EndpointError):
            Endpoint(url="ws://rpc.node-a.internal")

    def test_blank_line_rejected(self):
        with self.assertRaises(EndpointError):
            Endpoint.from_line("   ")


class PayloadTest(unittest.TestCase):
    def test_default_payload_shape(self):
        payload = json.loads(build_payload())
        self.assertEqual(payload["jsonrpc"], "2.0")
        self.assertEqual(payload["method"], "eth_blockNumber")
        self.assertEqual(payload["params"], [])

    def test_custom_params_serialized(self):
        payload = json.loads(build_payload("eth_getBlockByNumber", ["latest", False]))
        self.assertEqual(payload["params"], ["latest", False])

    def test_hex_block_number(self):
        self.assertEqual(parse_block_number("0x1f"), 31)

    def test_integer_block_number(self):
        self.assertEqual(parse_block_number(42), 42)

    def test_bad_block_payload(self):
        for value in (None, "0xzz", True, {"number": 1}):
            with self.assertRaises(ValueError):
                parse_block_number(value)


class ReportStatsTest(unittest.TestCase):
    def build(self):
        report = EndpointReport(endpoint=Endpoint(url="http://127.0.0.1:8545"))
        report.samples.extend(
            [
                Sample(latency_ms=10.0, block_number=100),
                Sample(latency_ms=30.0, block_number=101),
                Sample(latency_ms=20.0, block_number=102),
                Sample(latency_ms=99.0, error="TimeoutError"),
            ]
        )
        return report

    def test_median_ignores_failures(self):
        self.assertEqual(self.build().median_ms, 20.0)

    def test_p95_uses_sorted_successes(self):
        self.assertEqual(self.build().p95_ms, 30.0)

    def test_head_and_failures(self):
        report = self.build()
        self.assertEqual(report.head, 102)
        self.assertEqual(report.failures, 1)

    def test_empty_report_has_no_stats(self):
        report = EndpointReport(endpoint=Endpoint(url="http://127.0.0.1:8545"))
        self.assertIsNone(report.median_ms)
        self.assertIsNone(report.head)


class HeadLagTest(unittest.TestCase):
    def test_lag_against_best_head(self):
        fresh = EndpointReport(endpoint=Endpoint(url="http://127.0.0.1:8545", label="fresh"))
        fresh.samples.append(Sample(latency_ms=5.0, block_number=500))
        stale = EndpointReport(endpoint=Endpoint(url="http://127.0.0.1:8546", label="stale"))
        stale.samples.append(Sample(latency_ms=5.0, block_number=497))
        down = EndpointReport(endpoint=Endpoint(url="http://127.0.0.1:8547", label="down"))
        down.samples.append(Sample(latency_ms=5.0, error="URLError"))
        self.assertEqual(head_lag([fresh, stale, down]), {"fresh": 0, "stale": 3, "down": None})


class LoadEndpointsTest(unittest.TestCase):
    def test_skips_comments_and_dedupes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "endpoints.txt"
            path.write_text(
                "# primary pool\n\nhttp://127.0.0.1:8545\nhttp://127.0.0.1:8545\nhttp://127.0.0.1:8546 backup\n",
                encoding="utf-8",
            )
            endpoints = load_endpoints(path)
        self.assertEqual([endpoint.label for endpoint in endpoints], ["127.0.0.1_8545", "backup"])

    def test_empty_file_exits(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "endpoints.txt"
            path.write_text("# nothing here\n", encoding="utf-8")
            with self.assertRaises(SystemExit):
                load_endpoints(path)


if __name__ == "__main__":
    unittest.main()
