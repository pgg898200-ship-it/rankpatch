"""Compare installed fusion packages on cold and shared string-ID catalogs."""
from collections import Counter
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
import platform
from statistics import median
from time import perf_counter_ns

import rankops
from rankpatch.catalog import CatalogFusion, DocumentCatalog


FIXTURE = Path(__file__).with_name("fixture.json")
DIGEST = "6c1d660559972a67ae9ae7f00b03c24deeaa9532f3eba956dbd6edf875dc63bb"
SOURCES = ("lexical", "vector")
SEQUENCE = (("lexical", 0, "bm25"), ("vector", 0, "hamming"),
            ("lexical", 1, "bm25-hamming"), ("vector", 1, "hamming-cosine_float"))
POINTS = tuple(range(32, 0, -1))
K = 10


def patch(batch, catalog, stream, strategy):
    output = []
    for runs in batch:
        fusion = CatalogFusion(sources=SOURCES, documents=catalog, rank_points=POINTS,
                               k=K, strategy=strategy)
        schedule = SEQUENCE if stream else SEQUENCE[-2:]
        for source, revision, method in schedule:
            fusion.replace(source, revision, (doc for doc, _ in runs[method]))
            if stream or method == schedule[-1][2]:
                output.append([(hit.id, hit.score) for hit in fusion.top()])
    return output


def full_scores(active):
    scores = Counter()
    for rows in active:
        for (doc, _), points in zip(rows, POINTS):
            scores[doc] += points
    return scores


def batch_fusion(batch, stream, mode):
    output = []
    for runs in batch:
        active = {source: [] for source in SOURCES}
        schedule = SEQUENCE if stream else SEQUENCE[-2:]
        for source, _, method in schedule:
            active[source] = runs[method]
            if stream or method == schedule[-1][2]:
                lists = list(active.values())
                if mode == "native":
                    rows = rankops.borda_multi(lists, K)
                elif mode == "canonical":
                    rows = sorted(rankops.borda_multi(lists), key=lambda row: (-row[1], row[0]))[:K]
                elif mode == "scores":
                    rows = full_scores(lists)
                else:
                    rows = sorted(full_scores(lists).items(), key=lambda row: (-row[1], row[0]))[:K]
                output.append(rows)
    return output


def main():
    if (version("rankpatch"), version("rankops")) != ("0.2.0", "0.1.26"):
        raise ValueError("Install the pinned release wheels")
    data = FIXTURE.read_bytes()
    if sha256(data).hexdigest() != DIGEST:
        raise ValueError("FiQA fixture hash differs")
    queries = [{method: [tuple(row) for row in rows] for method, rows in runs.items()}
               for runs in json.loads(data).values()]
    docs = {doc: doc for runs in queries for rows in runs.values() for doc, _ in rows}
    warm_catalog = DocumentCatalog(docs)
    report = {"python": platform.python_version(), "platform": platform.platform(),
              "catalog_ids": len(docs), "fixture_sha256": DIGEST, "cases": []}
    for count in (1, len(queries)):
        batch = queries[:count]
        for stream in (False, True):
            methods = {
                "buffered": lambda: patch(batch, DocumentCatalog(docs), stream, "buffered"),
                "steady": lambda: patch(batch, DocumentCatalog(docs), stream, "steady"),
                "warm_buffered": lambda: patch(batch, warm_catalog, stream, "buffered"),
                "warm_steady": lambda: patch(batch, warm_catalog, stream, "steady"),
                "rankops_native": lambda: batch_fusion(batch, stream, "native"),
                "rankops_canonical": lambda: batch_fusion(batch, stream, "canonical"),
                "rebuild": lambda: batch_fusion(batch, stream, "rebuild"),
            }
            expected = methods["rebuild"]()
            native = methods["rankops_native"]()
            for name in ("buffered", "steady", "warm_buffered", "warm_steady", "rankops_canonical"):
                if methods[name]() != expected:
                    raise ValueError(f"{name} differs from full rebuild")
            if len(native) != len(expected):
                raise ValueError("Snapshot count differs")
            for hits, scores in zip(native, batch_fusion(batch, stream, "scores")):
                if (len({key for key, _ in hits}) != len(hits)
                        or any(scores.get(key) != pts for key, pts in hits)
                        or [pts for _, pts in hits] != sorted(scores.values(), reverse=True)[:K]):
                    raise ValueError("Invalid native top-k")
            order = list(methods)
            samples = {name: [] for name in methods}
            for trial in range(42):
                offset = trial % len(order)
                for name in order[offset:] + order[:offset]:
                    start = perf_counter_ns()
                    methods[name]()
                    elapsed = perf_counter_ns() - start
                    if trial >= 7:
                        samples[name].append(elapsed / len(expected) / 1000)
            report["cases"].append({"queries": count, "stream": stream, "reads": len(expected),
                                    "native_canonical_matches": sum(x == y for x, y in zip(native, expected)),
                                    "median_us": {n: median(v) for n, v in samples.items()},
                                    "samples_us": samples})
    print(json.dumps(report))


if __name__ == "__main__":
    main()
