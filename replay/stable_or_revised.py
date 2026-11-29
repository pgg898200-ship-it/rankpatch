"""Replay fixed pages and subsequent whole-list revisions with exact RRF at depth four."""
import csv
from fractions import Fraction
from hashlib import sha256
from math import lcm
from pathlib import Path
import sys

from rankfence import Fence
from rankpatch.catalog import CatalogFusion


DEPTH = 4
C = 60
INITIAL = ("bm25", "cosine_int8", "hamming")
REVISED = ("bm25-hamming", "cosine_float", "hamming-cosine_float")
SCALE = lcm(*range(C + 1, C + DEPTH + 1))
POINTS = [SCALE // (C + rank) for rank in range(1, DEPTH + 1)]


def exhaustive(rows):
    scores = {}
    for row in rows:
        for rank, doc in enumerate(row, 1):
            scores[doc] = scores.get(doc, 0) + Fraction(1, C + rank)
    winner = min(scores, key=lambda doc: (-scores[doc], doc))
    return winner, scores[winner]


def replay(runs):
    rows = [runs[m] for m in INITIAL]
    fence = Fence(len(rows), k=1, c=C)
    for i in range(DEPTH):
        for source, row in enumerate(rows):
            fence.push(source, [row[i]], done=i + 1 == DEPTH)
        certified = fence.ordered()
        if certified is not None:
            break
    initial, _ = exhaustive(rows)
    if certified != (initial,):
        raise ValueError("Fixed-page certificate differs from exhaustive RRF")

    catalog = {doc: doc for row in runs.values() for doc in row}
    fusion = CatalogFusion(sources=INITIAL, documents=catalog, rank_points=POINTS, k=1)
    active = [[] for _ in INITIAL]
    winners = []
    for revision, methods in enumerate((INITIAL, REVISED)):
        for source, method in enumerate(methods):
            active[source] = runs[method]
            if not fusion.replace(INITIAL[source], revision, active[source]):
                raise ValueError("Fresh revision rejected")
            winner, score = exhaustive(active)
            hit, = fusion.top()
            if hit.id != winner or Fraction(hit.score, SCALE) != score:
                raise ValueError("Revision snapshot differs from exhaustive RRF")
            winners.append(winner)
    return sum(fence.depths), initial, winners[-1], any(doc != initial for doc in winners[3:])


def main():
    data = Path(__file__).with_name("scifact.txt").read_bytes()
    if sha256(data).hexdigest() != "2c01f62b83a0e38e782298fa85d63f179495ad132abd485e8574bd91f24a6891":
        raise ValueError("Expected the pinned SciFact fixture")
    queries = {}
    for line in data.decode("ascii").splitlines():
        query, method, *ids = line.split()
        queries.setdefault(query, {})[method] = ids[:DEPTH]
    out = csv.writer(sys.stdout, lineterminator="\n")
    out.writerow(("query", "fixed_ids_read", "initial_winner", "final_winner", "changed_during_revisions"))
    for query, runs in queries.items():
        out.writerow((query, *replay(runs)))


if __name__ == "__main__":
    main()
