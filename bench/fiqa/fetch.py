"""Extract ranked IDs for 16 FiQA queries from four pinned scrydb-eval runs."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen
import hashlib
import json

HERE = Path(__file__).resolve().parent
REVISION = "ea5a009b6b0af4f2d164e95abca057090210db77"
METHODS = ("bm25", "hamming", "bm25-hamming", "hamming-cosine_float")
SIZE = 2 * 1024 * 1024


def fetch(method):
    url = (f"https://huggingface.co/datasets/breuert/scrydb-eval/resolve/{REVISION}"
           f"/runs/beir/fiqa-{method}.txt?download=true")
    request = Request(url, headers={"Range": f"bytes=0-{SIZE - 1}"})
    with urlopen(request, timeout=90) as response:
        if response.status != 206 or not response.headers["Content-Range"].startswith(f"bytes 0-{SIZE - 1}/"):
            raise ValueError("Expected the requested byte range")
        data = response.read(SIZE + 1)
    if len(data) != SIZE:
        raise ValueError("Incomplete response")
    queries = {}
    for line in data[:data.rindex(b"\n")].decode("ascii").splitlines():
        query, _, doc, rank, score, _ = line.split()
        if int(rank) <= 32:
            queries.setdefault(query, {})[int(rank)] = [doc, float(score)]
    return queries


def main():
    with ThreadPoolExecutor(max_workers=4) as pool:
        runs = list(pool.map(fetch, METHODS))
    complete = [{q for q, rows in run.items() if len(rows) == 32} for run in runs]
    queries = sorted(set.intersection(*complete), key=int)[:16]
    if len(queries) != 16:
        raise ValueError("Expected 16 complete queries")
    fixture = {}
    for query in queries:
        fixture[query] = {}
        for method, run in zip(METHODS, runs):
            rows = [run[query][i] for i in range(1, 33)]
            if len({doc for doc, _ in rows}) != len(rows):
                raise ValueError("Duplicate document in a ranked list")
            fixture[query][method] = rows
    data = (json.dumps(fixture, separators=(",", ":")) + "\n").encode()
    print(hashlib.sha256(data).hexdigest())
    (HERE / "fixture.json").write_bytes(data)


if __name__ == "__main__":
    main()
