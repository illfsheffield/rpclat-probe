# rpclat-probe

Samples JSON-RPC endpoints over HTTP and reports median and p95 round-trip
time for `eth_blockNumber`, plus how far each provider's head trails the
freshest one.

```sh
python -m rpclat endpoints.txt --samples 5
```

`endpoints.txt` holds one entry per line: `url [label] [timeout]`. Blank lines
and `#` comments are skipped, duplicate URLs collapse to the first entry, and
the label defaults to the URL host.

```
endpoint         ok  fail  median_ms  p95_ms  head      lag
127.0.0.1_8545   5   0     41.20      58.90   21834102  0
node-b           5   1     88.75      140.10  21834099  3
```

Pass `--sqlite runs.db` to persist every sample, or `--timeout 2` to override
the per-endpoint timeout. Tests run with `python -m unittest discover -s tests`.
