# Optimisers coupled with ETABS and SAP2000: review data and reproducibility benchmark

Companion repository for

> S. Katruksa, A. Petchsasithon. *Optimisers coupled with ETABS and SAP2000 for member sizing: a systematic review and a reproducibility benchmark.* Submitted to Advances in Engineering Software (2026).

It contains everything needed to repeat the numbers in the paper except the two commercial programs:
the scripts that build the benchmark frames in **ETABS 21 and SAP2000 25 through the CSI OAPI**, an **open evaluator**
(frame analysis + AISC 360-16 checks, no commercial code), the **optimisers**, all **run results**, and the
**screening and extraction tables** of the systematic review.

## Contents

| Path | What it is |
|---|---|
| `frames.py` | The three planar steel frames of Degertekin (2008): geometry, loads, member groups, published GA / ACO / HS designs |
| `bench_eval.py` | Builds each frame in ETABS and SAP2000 via the OAPI, assigns the published designs, runs AISC 360-16 LRFD design; `noshear` neglects shear deformation |
| `sens.py` | Sensitivity of the published designs to unreported settings: shear deformation, rigid end zones (0.5, 1.0), P-Δ, direct analysis method |
| `parity.py` | Same 3D test model in both programs; forces and design compared |
| `pyframe.py` | Open evaluator: 2D stiffness analysis and AISC 360-16 member checks, validated member by member against SAP2000 |
| `optimisers.py` | GA, PSO, DE, HS, WOA and an SLSQP gradient method behind one problem definition, one penalty and one budget of unique analyses |
| `run_opt.py` | 6 methods × 30 seeds × 3 frames (budgets D3 1 000, D10 10 000, D24 15 000 analyses) |
| `run_*.bat` | Windows launchers |
| `results/benchmark/` | Published designs checked in ETABS and SAP2000 (`bench_*.json`, member-level design tables `detail_*.csv`), validation of the open evaluator |
| `results/sensitivity/` | Sensitivity runs (`sens_*.json`; `sensitivity_long.csv` is the tidy table behind Table 4) |
| `results/opt/` | `opt_all.zip`: one JSON per optimiser run (best design, weight, feasibility, convergence history); `optimiser_runs.csv` and `optimiser_summary.csv` (Table 5) |
| `results/recheck/` | Best design of each optimiser checked in ETABS and SAP2000, with and without shear deformation (Table 6) |
| `recheck.py` | Rebuilds the best optimiser designs in ETABS and SAP2000 |
| `run_opt_shear.py` | v1.1: the D10 and D24 runs repeated with shear deformation included (Section 5.4); writes one JSON per run to `results/opt_shear/` |
| `recheck_shear.py` | v1.1: checks the best shear-included design of each method in ETABS and SAP2000; reads `results/opt_shear/*.json` |
| `results/opt_shear_all.zip`, `results/optimiser_runs_shear.csv`, `results/optimiser_summary_shear.csv` | v1.1: runs optimised with shear deformation included (Table 7); unzip `opt_shear_all.zip` into `results/opt_shear/` before running `recheck_shear.py` |
| `results/recheck_shear_compare.txt` | v1.1: best shear-included design of each method checked in ETABS and SAP2000 (Table 7) |
| `review/*_v2.csv` | Corrected extraction and reporting-completeness tables used in the paper |
| `results/models/` | Text exports of the ETABS (`.$et`) and SAP2000 (`.$2k`) models |
| `review/` | PRISMA counts, screening decisions, full-text extraction of the 129 assessed and 86 included studies, reporting-completeness table, and the screening/extraction protocols |

## Requirements

- Windows, Python 3.11, `numpy`, `scipy`, `comtypes` (see `requirements.txt`)
- ETABS 21 and/or SAP2000 25 with a licence, for `bench_eval.py`, `sens.py` and `parity.py`
- The CSI section database `AISC16.xml` (installed with the programs; not redistributed here). `run_opt.py` reads it from
  the SAP2000 25 installation folder or from the path in the environment variable `AISC_XML`.

`pyframe.py`, `optimisers.py` and `run_opt.py` run without ETABS or SAP2000.

## Reproducing the paper

```bat
run_bench.bat        :: Table 3 - published designs in ETABS and SAP2000
run_sens.bat         :: Table 4 - sensitivity to analysis settings
run_opt.bat          :: Section 5 - optimiser benchmark (one process per core; numpy limited to 1 thread each)
```

Each optimiser run is saved as `results/opt/<frame>_<method>_<seed>.json` and skipped if it exists, so runs can be
stopped and restarted.

## Checklist for coupling an optimiser with the ETABS / SAP2000 API

Problems met while building this benchmark; each changes results without an error message.

1. **Verify every imported section and its material.** ETABS 21 `PropFrame.ImportProp` returned 0 while creating
   nothing, and in another run attached the program's default steel instead of the material passed.
   Read back `GetSectProps` and `GetMaterial` after import.
2. **Shear deformation** is included by default; the classic benchmark papers neglected it. On the 10-storey frame it
   raises drift by about 10 %.
3. **End offsets / rigid zones.** A rigid-zone factor of 0.5 reduced drift by 10–15 %, a factor of 1.0 by 19–27 %.
   Setting `AutoOffset=True` through the API did not apply the rigid-zone factor in our runs; set offsets explicitly.
4. **Second-order analysis and stability method.** The default is the Direct Analysis Method; most literature uses the
   Effective Length method. ETABS 21 exposes no `AISC360_16` preference object: edit the
   `Steel Frame Design Preferences - AISC 360-16` table. The overwrites table has no rows until a design has run once.
5. **Design combinations.** Use load patterns of type *Other* or switch off auto-generated combinations.
6. **Who checks the members, and to which code edition.**
7. **Count unique analyses**, report how repeated designs were counted, the number of independent runs and the time.

## Validation of the open evaluator

Against SAP2000 25 (shear deformation neglected, 7 published designs, 456 members): 98.7 % of member stress ratios
agree within 0.005; largest difference 0.058 (members where SAP2000 uses AISC 360-16 H1.3, which `pyframe.py` does
not use); inter-storey drifts agree to the reported precision.

## AI assistance

Scripts, screening and data extraction were produced with the assistance of Claude (Anthropic) under the authors'
direction; see the declaration in the paper. All ETABS and SAP2000 runs were made by the authors on licensed installations.

## Licence

Code: MIT (see `LICENSE`). Data in `results/` and `review/`: CC BY 4.0. Bibliographic records in `review/` come from
Scopus (titles, authors, DOIs only; abstracts are not redistributed). `AISC16.xml` belongs to CSI and is not included.

## How to cite

See `CITATION.cff`, or cite the paper and the Zenodo DOI of this release.
