# String-ID fusion on FiQA retrieval runs

On this two-retriever replay, native rankops 0.1.26 had the lowest median in all four cases. For 16 streaming queries it took 9.14 µs per top-ten read. Its tie handling returned the exact score-descending, string-ID-ascending result on 38 of 64 reads. All 64 were valid score-based top tens. When the application required that exact tie order, RankPatch 0.2.0 steady took 9.98 µs with a prepared catalog and 14.04 µs with catalog preparation included. Sorting the full rankops result into the same order took 15.29 µs.

For a single final merge starting from an unprepared catalog, even the Python rebuild (16.86 µs) beat constructing the RankPatch catalog and steady index (197.69 µs). Applications that already know their catalog can prepare it once. For this case that reduced steady to 14.49 µs, still above native rankops at 10.30 µs.

## Median microseconds per emitted top ten

| Queries | Reads per query | Buffered incl. setup | Steady incl. setup | Buffered prepared | Steady prepared | rankops native | rankops sorted | Python rebuild |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 1 | 199.55 | 197.69 | 15.25 | 14.49 | 10.30 | 16.42 | 16.86 |
| 1 | 4 | 60.24 | 58.54 | 9.50 | 9.14 | 8.64 | 14.38 | 15.52 |
| 16 | 1 | 30.63 | 29.93 | 15.29 | 14.81 | 9.93 | 16.37 | 17.61 |
| 16 | 4 | 14.23 | 14.04 | 10.07 | 9.98 | 9.14 | 15.29 | 15.52 |

All methods start with the same in-memory ordered lists of 32 (string ID, retrieval score) pairs. Borda fusion gives 32 points to the first hit down to one for the last. The one-read schedule merges two final reranked lists. The four-read schedule publishes BM25, Hamming, the BM25-to-Hamming rerank, then the Hamming-to-float rerank, replacing the corresponding source. Rankings come from public FiQA runs. Arrival order and revisions are simulated.

The supplied document dictionary contains all 1,122 IDs in this evaluation. This models an application with a known bounded catalog. Its construction from the fixture is outside timing for every method. The setup columns include building the string-to-row mapping once per batch. The prepared columns reuse that mapping. Every RankPatch case creates a fresh native index per query and includes ID conversion, hit materialization, and conversion to the common ID/score result. rankops consumes active lists directly. Its sorted variant requests all scores and applies the same lexical tie order. A full Python rebuild checks every emitted result, including IDs, scores and allowed boundary ties. No ranking quality or retrieval latency is measured.

## Reproduce

Use CPython 3.12 on Linux x86-64. From the repository root:

```sh
python3.12 -m venv /tmp/fiqa-fusion
/tmp/fiqa-fusion/bin/python -m pip install --no-deps --require-hashes -r bench/fiqa/requirements.txt
/tmp/fiqa-fusion/bin/python bench/fiqa/fetch.py
/tmp/fiqa-fusion/bin/python bench/fiqa/compare.py
```

The fetcher extracts the numerically first 16 complete common queries from the first 2 MiB of four pinned TREC files. The comparator verifies the fixture SHA-256 before running. The one-query case uses the first of those 16 queries and the same catalog. Three fresh processes were pinned to CPU 0 on a shared AMD EPYC 9V74, Linux x86-64, CPython 3.12.14 on November 28, 2026. Each discarded seven warmups, then rotated seven methods over 35 timed batches. The table gives medians of process medians. Each timing sample is batch time divided by emitted reads. Differences near a microsecond may vary by machine and workload. This is a maintainer-run comparison of local Python fusion. [Raw samples in µs per read](samples.csv)

Rankings are from [breuert/scrydb-eval, pinned revision](https://huggingface.co/datasets/breuert/scrydb-eval/tree/ea5a009b6b0af4f2d164e95abca057090210db77/runs/beir), distributed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), using the BEIR FiQA collection. The replay selects and reformats ranked IDs and scores. [Earlier SciFact comparison](../rankops/README.md)
