"""Scaling probe for the two hot-path algorithms in the platform.

Measures wall-clock cost of:
  1. CRISPR off-target search — brute force O(genome_len * gRNA_len) vs k-mer index
  2. Genome assembly       — greedy overlap O(reads^2 * read_len * overlap)

Run:  python benchmarks/scaling_probe.py
Outputs JSON to stdout so numbers quoted in docs are reproducible.
"""

from __future__ import annotations

import json
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.crispr.grna_design import (  # noqa: E402
    find_off_target_sites,
    find_off_target_sites_indexed,
)
from src.genomics.variant_calling import (  # noqa: E402
    Variant,
    assemble_contigs,
    phase_variants,
)

BASES = "ACGT"


def _rand_seq(rng: random.Random, n: int) -> str:
    return "".join(rng.choice(BASES) for _ in range(n))


def probe_offtarget(sizes: list[int]) -> list[dict]:
    rng = random.Random(42)
    grna = _rand_seq(rng, 20)
    rows = []
    for size in sizes:
        genome = _rand_seq(rng, size)
        # Plant one exact target so both paths must find something.
        target_pos = size // 2
        genome = genome[:target_pos] + grna + genome[target_pos + 20 :]

        t0 = time.perf_counter()
        hits_naive = find_off_target_sites(grna, genome)
        t_naive = time.perf_counter() - t0

        t0 = time.perf_counter()
        hits_indexed = find_off_target_sites_indexed(grna, genome)
        t_indexed = time.perf_counter() - t0

        rows.append(
            {
                "genome_len": size,
                "naive_ms": round(t_naive * 1000, 2),
                "indexed_ms": round(t_indexed * 1000, 2),
                "speedup": round(t_naive / t_indexed, 2) if t_indexed else None,
                "naive_hits": len(hits_naive),
                "indexed_hits": len(hits_indexed),
            }
        )
    return rows


def probe_assembly(read_counts: list[int]) -> list[dict]:
    rng = random.Random(7)
    # Reads drawn from a 2 kb source so overlaps exist and merging progresses.
    source = _rand_seq(rng, 2000)
    rows = []
    for count in read_counts:
        reads = [source[i * 20 : i * 20 + 60] for i in range(count)]
        t0 = time.perf_counter()
        contigs = assemble_contigs(reads, min_overlap=10)
        elapsed = time.perf_counter() - t0
        rows.append(
            {
                "reads": count,
                "read_len": 60,
                "elapsed_ms": round(elapsed * 1000, 2),
                "contigs_out": len(contigs),
            }
        )
    return rows


def probe_phasing(variant_counts: list[int], n_reads: int = 80) -> list[dict]:
    """phase_variants walks every variant against every haplotype and read."""
    rng = random.Random(11)
    reads = [_rand_seq(rng, 200) for _ in range(n_reads)]
    rows = []
    for count in variant_counts:
        variants = [
            Variant(chrom="chr1", pos=rng.randint(1, 190), ref="A", alt="G")
            for _ in range(count)
        ]
        t0 = time.perf_counter()
        haps = phase_variants(variants, reads)
        elapsed = time.perf_counter() - t0
        rows.append(
            {
                "variants": count,
                "reads": n_reads,
                "elapsed_ms": round(elapsed * 1000, 2),
                "haplotypes_out": len(haps),
            }
        )
    return rows


if __name__ == "__main__":
    out = {
        "offtarget": probe_offtarget([10_000, 50_000, 200_000, 500_000]),
        "assembly": probe_assembly([10, 30, 60, 100, 150]),
        "phasing": probe_phasing([20, 40, 80, 160]),
    }
    print(json.dumps(out, indent=2))
