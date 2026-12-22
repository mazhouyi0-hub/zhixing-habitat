"""Measure real Python API times on generated cards. No model or network involved."""

import argparse
import json
import statistics
import tempfile
import time
from pathlib import Path

from zhixing_habitat import Habitat


def measure(size, queries):
    if not 8 <= size <= 500 or not 8 <= queries <= 500:
        raise ValueError("choose 8..500 cards and 8..500 queries")
    deck = [
        dict(
            key=f"id{i}",
            title=f"Instrument{i} 序列{i}",
            tags=[f"item{i}"],
            source=f"sheet-{i}",
            body=f"Observe the display and compare with reading {i}.",
        )
        for i in range(size)
    ]
    streams = [f"instrument{i}" for i in range(5)] + [
        ("absent" if i % 7 == 0 else f"item{i % size}") for i in range(queries)
    ]
    times = {"plain": [], "auto": []}
    with tempfile.TemporaryDirectory() as directory:
        roots = [Path(directory) / k for k in times]
        for k, path in zip(times, roots, strict=True):
            path.mkdir()
            Habitat.init(path, auto=k == "auto")
            with Habitat(path) as h:
                h.load(deck)
        with Habitat(roots[0]) as plain, Habitat(roots[1]) as auto:
            handles = {"plain": plain, "auto": auto}
            engines = {}
            for i, query in enumerate(streams):
                seen = {}
                for mode in list(times) if i % 2 else list(reversed(times)):
                    begin = time.perf_counter_ns()
                    result = handles[mode].recall(query)
                    elapsed = time.perf_counter_ns() - begin
                    if i >= 5:
                        times[mode].append(elapsed)
                        if mode == "auto":
                            engine = result["engine"]
                            engines[engine] = engines.get(engine, 0) + 1
                    seen[mode] = {k: v for k, v in result.items() if k != "engine"}
                if seen["plain"] != seen["auto"]:
                    raise RuntimeError(f"result mismatch on query {i}")
            return {
                "cards": size,
                "equivalent": len(streams),
                "timed_after_five": queries,
                "median_api_us": {
                    k: round(statistics.median(v) / 1000, 1) for k, v in times.items()
                },
                "mean_api_us": {k: round(statistics.mean(v) / 1000, 1) for k, v in times.items()},
                "engine": auto.engine(),
                "observed_plans": engines,
                "limits": "Synthetic data. Open handles. Includes SQLite transactions. No LLM usage measured.",
            }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cards", type=int, default=128)
    parser.add_argument("--queries", type=int, default=64)
    args = parser.parse_args()
    print(json.dumps(measure(args.cards, args.queries), indent=2))
