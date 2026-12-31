# Bottleneck Discovery Report — Genetic Engineering Platform

- **Generated:** 2026-12-31 (UTC)
- **Grounding:** verified against `master` at commit `c9b3421` (`git rev-parse HEAD`)
- **Scope:** computational + operational bottlenecks in this repository and in the domain it models
- **Method:** `parallel-bottleneck-discovery` (shallow profile — 8 parallel web searches + 3 measured scaling probes), `swarm-grounding` (every number below is from a command run on this tree or a cited source)

## Goal

Identify what actually gates this platform: which algorithms in `src/` break first at real-world input sizes, which domain problems are NP-hard and therefore only approximable, and how much work the hardening is.

## Hardware Profile

| Field | Value | Source |
|---|---|---|
| CPU | Apple M3, 8 logical cores | `sysctl -n hw.ncpu` |
| RAM | 8 GB | `sysctl -n hw.memsize` |
| GPU | none exposed (no CUDA) | — |
| Python | 3.12.10 (project venv) | `.venv/bin/python -V` |
| Concurrent agent budget | 8–12 searches (skill cap for 8-core / 8 GB) | `parallel-bottleneck-discovery` |

## Method note

This is the **shallow** path, not a 50–500 agent dispatch. The domain is well documented and the
repo is 17.7 kLOC of Python, so 8 targeted searches plus measured probes give the same citation
quality as a fan-out at a fraction of the cost. Nothing here was estimated from memory: the
in-repo numbers come from `benchmarks/scaling_probe.py`, the domain figures carry a URL.

---

## 1. Measured bottlenecks in this repository

Reproduce with:

```bash
python benchmarks/scaling_probe.py
```

### 1.1 CRISPR off-target search — linear in genome size, two paths

`find_off_target_sites` scans every position of the genome and counts mismatches
(`src/crispr/grna_design.py:103`); `find_off_target_sites_indexed` builds an 8-mer index and only
verifies candidates (`:263`). Wall clock, single gRNA, one run on the host above:

| Genome length | Brute force | k-mer indexed | Speedup |
|---|---|---|---|
| 10 kb | 10.8 ms | 4.0 ms | 2.7× |
| 50 kb | 49.4 ms | 8.8 ms | 5.6× |
| 200 kb | 183 ms | 49 ms | 3.7× |
| 500 kb | 466 ms | 124 ms | 3.8× |

Both are O(genome) — the index cuts the constant, not the exponent. **Extrapolation (not a
measurement):** a 3.01 Gb human genome is ~6 000× the 500 kb point → ~47 min brute force /
~12 min indexed *per gRNA*, in pure Python. That is why genome-wide tools are written in C++/GPU
(Cas-OFFinder reports 76–114 s for **100** targets over the 3.01 Gb human genome on GPU).
**Bottleneck: throughput, not correctness.**

### 1.2 Genome assembly — greedy overlap is quadratic

`assemble_contigs` (`src/genomics/variant_calling.py:136`) loops over every pair of contigs and
every overlap length, and repeats passes until nothing merges:

| Reads (60 nt) | Elapsed | Contigs out |
|---|---|---|
| 10 | 0.24 ms | 1 |
| 30 | 1.57 ms | 1 |
| 60 | 6.43 ms | 1 |
| 100 | 17.7 ms | 1 |
| 150 | 20.2 ms | 51 |

10 → 100 reads (10×) is 74× the time — consistent with O(R²). At 150 reads the merge stops
converging (51 fragments), because the greedy pass cannot resolve ambiguity once reads overlap
several partners. **Bottleneck: quadratic cost and quality collapse, both at read counts that are
four to five orders of magnitude below a real sequencing run.**

### 1.3 Haplotype phasing — quadratic grouping, no optimisation objective

`phase_variants` (`:436`) walks each variant against every existing haplotype and every read to
decide co-occurrence. Small inputs are fast (160 variants over 80 reads → 1.4 ms), but the loop is
O(V² · R) and there is no MEC/cut objective anywhere in the module — it is a greedy grouping, and
the counts above show it producing 1–2 haplotypes where a real diploid sample has 2. **Bottleneck:
algorithmic quality, not speed.**

### 1.4 Available solver paths that are not wired

| Domain claim | What the code actually does | Gap |
|---|---|---|
| Protein folding | k-mer hash embeddings (`src/aiml/protein_lm.py`) | no structure model; README diagram said "ESM/AlphaFold" — corrected in this commit |
| MSA | none (`grep -rn "align" src/` → only pileup + conservation on pre-aligned input) | no aligner |
| Phylogenetic tree | none | not implemented |
| RNA inverse folding | none | not implemented |
| Strain design (MILP) | FBA via `scipy.optimize.linprog` (`src/metabolic/fba.py:248`), LP relaxation only | no integer knockouts |

---

## 2. Domain bottlenecks (cited)

| # | Bottleneck | Why it bites | Source |
|---|---|---|---|
| 1 | **Genome assembly** | Shortest-common-superstring and de Bruijn superwalk formulations are NP-hard; repeat structure (double repeats) is the practical barrier, and short reads make ambiguity worse | [arxiv.org/html/2405.05734v1](https://arxiv.org/html/2405.05734v1), [link.springer.com/article/10.1186/1471-2105-14-S5-S7](https://link.springer.com/article/10.1186/1471-2105-14-S5-S7) |
| 2 | **Whole-genome off-target search** | Candidate enumeration is linear per guide but the constant is genome-scale; GPU C++ tools report 76–114 s for 100 targets against a 3.01 Gb genome, and indel-aware search can cost orders of magnitude more | [academic.oup.com/bioinformatics/article/30/10/1473/267560](https://academic.oup.com/bioinformatics/article/30/10/1473/267560), [pmc.ncbi.nlm.nih.gov/articles/PMC13557715/](https://pmc.ncbi.nlm.nih.gov/articles/PMC13557715/) |
| 3 | **Inverse protein folding** | NP-hard. A 100-residue design at ~100 rotamers/position spans 10^200 states; production tools fall back to Monte Carlo / simulated annealing with no convergence guarantee | [pmc.ncbi.nlm.nih.gov/articles/PMC2894634/](https://pmc.ncbi.nlm.nih.gov/articles/PMC2894634/), [nature.com/articles/s43586-025-00383-1](https://www.nature.com/articles/s43586-025-00383-1) |
| 4 | **Strain design (OptKnock / MILP)** | Bilevel optimisation reformulated to MILP; general MILP is NP-hard and runtime grows exponentially with the number of allowed reaction modifications | [pmc.ncbi.nlm.nih.gov/articles/PMC13908148/](https://pmc.ncbi.nlm.nih.gov/articles/PMC13908148/), [pmc.ncbi.nlm.nih.gov/articles/PMC5629566/](https://pmc.ncbi.nlm.nih.gov/articles/PMC5629566/) |
| 5 | **Genetic circuit design** | Design space for N promoters × M transcripts with up to K pairs is (NM)^K; exhaustive enumeration is intractable past toy libraries, so genetic algorithms are the standard escape | [pmc.ncbi.nlm.nih.gov/articles/PMC2324073/](https://pmc.ncbi.nlm.nih.gov/articles/PMC2324073/), [pmc.ncbi.nlm.nih.gov/articles/PMC12393561/](https://pmc.ncbi.nlm.nih.gov/articles/PMC12393561/) |
| 6 | **Haplotype assembly (MEC)** | NP-hard even for gapless fragments (APX-hard in the 1-gap case); equivalent to MAXCUT minimisation, so every practical tool is a heuristic | [arxiv.org/html/q-bio/0508012v1](https://arxiv.org/html/q-bio/0508012v1), [pmc.ncbi.nlm.nih.gov/articles/PMC7292361/](https://pmc.ncbi.nlm.nih.gov/articles/PMC7292361/) |
| 7 | **DNA synthesis** | Per-base writing is no longer the wall — Twist lists gene fragments at **$0.07/bp**, NGS-verified clonal genes ≈ $0.09/bp (2025). What still gates scale is length: fragments ≤ ~5 kb, oligopools ~300 bp, so chromosomes require hierarchical assembly and per-step verification | [investors.twistbioscience.com/node/15631/pdf](https://investors.twistbioscience.com/node/15631/pdf), [pmc.ncbi.nlm.nih.gov/articles/PMC13196743/](https://pmc.ncbi.nlm.nih.gov/articles/PMC13196743/) |
| 8 | **AAV biomanufacturing** | Yield, not design, is the constraint: ~1×10^14 vg/L productivity, one 200 L batch covers ≈2 patients at clinical dose; empty capsids and downstream purification drive cost (Hemgenix $3.5M/dose) | [faseb.onlinelibrary.wiley.com/doi/full/10.1002/bit.28412](https://faseb.onlinelibrary.wiley.com/doi/full/10.1002/bit.28412), [pmc.ncbi.nlm.nih.gov/articles/PMC11975191/](https://pmc.ncbi.nlm.nih.gov/articles/PMC11975191/) |
| 9 | **Sequence-based biosecurity screening** | Identity-based screens miss AI-designed homologs with low sequence identity; best current screens catch ~50-nt fragments at best, pushing the field toward function prediction | [frontiersin.org/articles/10.3389/fbioe.2026.1858951/full](https://frontiersin.org/articles/10.3389/fbioe.2026.1858951/full) (also summarised in `research/cluster1_biosecurity.md`) |
| 10 | **Phasing without an objective** | Local code, not literature: `phase_variants` has no MEC objective and no switch-error metric, so its output cannot be compared with any published phasing benchmark | `src/genomics/variant_calling.py:436` |

---

## 3. NP-hard problems in scope — repo status

| Problem | Complexity | Best known approach | Status in this repo |
|---|---|---|---|
| Genome assembly | NP-hard (SCS, de Bruijn superwalk) | Greedy / de Bruijn graph heuristics | Greedy overlap merge — **implemented, quadratic** |
| Off-target search | Polynomial (linear scan), constant-factor wall | k-mer index / GPU | Brute force **and** k-mer indexed — both present |
| Haplotype assembly | NP-hard (MEC ≡ MAXCUT) | FPT / ILP / heuristics | Greedy co-occurrence grouping — **no MEC objective** |
| Metabolic strain design | NP-hard (bilevel MILP) | MILP solver, GDLS, OptGene | FBA via `linprog` (LP) — **no integer design** |
| Gene circuit design | Combinatorial, (NM)^K | GA / beam search | Logic-gate simulator + BFS path — **no search over topologies** |
| Protein design (inverse folding) | NP-hard | Monte Carlo, DL inverse-folding | Heuristic k-mer score only |
| MSA | NP-hard (sum-of-pairs) | Progressive alignment | **Not implemented** |
| Phylogenetic tree | NP-hard | Neighbour-joining, ML heuristics | **Not implemented** |
| RNA inverse folding | NP-hard | DP / sampled heuristics | **Not implemented** |

---

## 4. Time estimates

### 4.1 Skill-formula ceiling

Inputs: 5 critical bottlenecks (assembly, strain design, circuit design, MEC phasing, protein
design), 3 high (off-target throughput, screening evasion, assembly error correction), 2 medium
(AAV yield, synthesis assembly), 5 NP-hard problems, 8 GB RAM.

`bottleneck_multiplier = 1 + 5×0.5 + 3×0.3 + 2×0.1 = 4.6`
`np_hard_multiplier = 1 + 5×0.4 = 3.0`
`hw_multiplier = 1.1` (RAM < 16 GB)

| Phase | Base (person-days) | Adjusted |
|---|---|---|
| Implementation | 5 | 75.9 |
| Enhancement | 3 | 45.5 |
| Deepening | 7 | 106.3 |
| Refinement | 4 | 60.7 |
| **Total** | 19 | **288.4** |

This is a **ceiling, and it is a loose one** — the formula adds a full 0.5 per critical item on top
of a 3.0 NP-hard multiplier, so the two terms double-count the same difficulty. Use it to rank, not
to plan.

### 4.2 Calibrated estimate (engineering judgement, one engineer on the same host)

| Workstream | Scope | Days |
|---|---|---|
| Off-target throughput | keep the index, add PAM-aware prefilter, vectorise mismatch count with numpy, batch guide interface | 2–3 |
| Assembly | k-mer / de Bruijn assembler behind the existing `assemble_contigs` signature, keep greedy as fallback | 5–8 |
| Phasing | MEC (or greedy max-cut) objective + switch-error metric on synthetic reads | 3–5 |
| Strain design | `scipy.optimize.milp` knockout selection with the existing FBA as inner LP | 5–8 |
| Circuit design | GA / beam search over topologies using the existing `LogicGate` evaluator | 5–7 |
| Protein design | keep heuristic, label it as heuristic, no DL dependency | 0.5 |
| Docs/claims | relabel unimplemented solvers, add this benchmark to CI | 1 |
| **Total** | | **21–32 (≈ 1–1.5 months solo)** |

---

## 5. Recommendations

1. **Fix the cheap throughput gap first.** `find_off_target_sites` is still the default path in
   `design_grna`; route all callers through `find_off_target_sites_indexed` and add a PAM-aware
   prefilter. Two days of work removes the only O(genome) inner loop shipped as default.
2. **Replace the greedy assembler, not tune it.** The 150-read collapse (51 fragments) is a
   structural failure of greedy merging, not a tuning problem; 5–8 days buys a de Bruijn path.
3. **Give phasing an objective.** Without a MEC score and a switch-error metric the module is
   unbenchmarkable against SHAPEIT4/WhatsHap — a correctness gap that no speed work closes.
4. **Wire one real mixed-integer solve.** `scipy` is already a dependency and ships `milp` since
   1.9; a single MILP knockout example turns the "strain optimisation" claim from LP relaxation
   into something a reviewer can run.
5. **Keep the unimplemented items labelled.** Do not add ESM/AlphaFold, MSA or phylogenetics to the
   module table until there is code — the corrected README now marks them as roadmap.
6. **Track the domain wall honestly.** DNA writing is $0.07/bp while AAV yield is ~2 patients per
   200 L batch; no software in this repo moves either number. Say so when quoting cost/timeline
   features in `src/sizing/`.

---

## Citations

1. On the Coverage Required for Diploid Genome Assembly — https://arxiv.org/html/2405.05734v1
2. De Bruijn Superwalk with Multiplicities Problem is NP-hard — https://link.springer.com/article/10.1186/1471-2105-14-S5-S7
3. Cas-OFFinder (Bioinformatics 30:1473, 2014) — https://academic.oup.com/bioinformatics/article/30/10/1473/267560
4. SpacerScope: binary-vectorised genome-wide off-target profiling — https://pmc.ncbi.nlm.nih.gov/articles/PMC13557715/
5. Computational Methods for De novo Protein Design (search space, NP-hardness) — https://pmc.ncbi.nlm.nih.gov/articles/PMC2894634/
6. Computational protein design — Nature Reviews Methods Primers (2025) — https://www.nature.com/articles/s43586-025-00383-1
7. Prior-Guided Gene Rankings for Efficient Genome-Scale Metabolic Network Design (MILP NP-hard) — https://pmc.ncbi.nlm.nih.gov/articles/PMC13908148/
8. Robust mutant strain design by pessimistic optimization (bilevel NP-hard) — https://pmc.ncbi.nlm.nih.gov/articles/PMC5629566/
9. OptCircuit: optimization-based design of genetic circuits — https://pmc.ncbi.nlm.nih.gov/articles/PMC2324073/
10. GCAD: mammalian genetic program CAD (combinatorial intractability, GA) — https://pmc.ncbi.nlm.nih.gov/articles/PMC12393561/
11. On the Complexity of the Single Individual SNP Haplotyping Problem — https://arxiv.org/html/q-bio/0508012v1
12. Minimum error correction-based haplotype assembly — https://pmc.ncbi.nlm.nih.gov/articles/PMC7292361/
13. Twist Bioscience — Gene Fragments at $0.07/bp (investor release, 2025) — https://investors.twistbioscience.com/node/15631/pdf
14. Scalable and cost-efficient custom gene library assembly from oligopools — https://pmc.ncbi.nlm.nih.gov/articles/PMC13196743/
15. Critical challenges and advances in rAAV biomanufacturing — https://faseb.onlinelibrary.wiley.com/doi/full/10.1002/bit.28412
16. Chromatography in downstream processing of rAAV — https://pmc.ncbi.nlm.nih.gov/articles/PMC11975191/
17. The limits of sequence-based biosecurity screening tools in the age of AI-assisted protein design — https://frontiersin.org/articles/10.3389/fbioe.2026.1858951/full

*This report was generated with AI assistance. Numbers from this repository were produced by the
commands shown; domain figures are cited and not independently re-measured here.*
