# Reproduce the research artefact

The directory containing this file is the payload root. Verify it first, keep it immutable, and create new outputs in its parent. All experiments use controlled synthetic fixtures. Code can delete generated files in its own temporary workspaces; run only trusted source in a dedicated local environment. Do not execute archived binaries. No elevated privileges or network intervention are needed after installing dependencies. The verified historical Linux environment used Python 3.13.5, GCC/G++, NumPy 2.3.5 and SciPy 1.17.0; use a compatible Linux environment for the timed and native suites. Windows PowerShell 5.1 can invoke the standard-library evidence checks, but native Windows operation has not been validated. Verify all output semantically, not by requiring identical times, RSS or arbitrary numerical witnesses. A subsequent full native replay was interrupted; the targeted checks below do not replace the original full campaign.

## 1. Integrity and smallest certificate

From the payload root (same commands in PowerShell with `python` installed or Linux):

```sh
python -B verify_manifest.py
python -B -O verify_manifest.py
python -B experiments/certification/kernel/checker.py experiments/certification/examples/instance.json experiments/certification/examples/certificate.json
python -B -O experiments/certification/kernel/checker.py experiments/certification/examples/instance.json experiments/certification/examples/certificate.json
python -B tests/independent/independent_small.py --kernel experiments/certification/kernel --out ../CAP_differential
python -B -O tests/independent/independent_small.py --kernel experiments/certification/kernel --out ../CAP_differential_O
```

Compare the three outputs with `tests/independent/independent_normal` and `independent_opt`, allowing platform line endings. Expected 64 cases, 48 OPTIMAL, 16 IMPOSSIBLE; the 2048 enumerated architectures are not benchmark timings. To compare deterministic JSON semantically use `python -B tools/compare_json.py FILE_A FILE_B`. Keep any unexpected verdict and report it rather than filtering it.

## 2. Earlier evidence and pilot

Earlier finite models and experiments are in `foundations/`; the dependency modules are directly available in the distributed directories. See the evidence index and the commands below. Original model/schema identifiers remain unchanged. The original timed checker and its later hardening are separate.

```sh
python -B experiments/exploratory_compensation/prototype/experiment.py --out ../CAP_pilot_reproduced
python -B experiments/exploratory_compensation/prototype/crosscheck_canonical.py --history foundations --certificates experiments/exploratory_compensation/results/normal/certificates.json --out ../CAP_pilot_crosscheck.json
python -B experiments/certification/kernel/run_audit.py --out ../CAP_certification_normal
python -B -O experiments/certification/kernel/run_audit.py --out ../CAP_certification_optimised
python -B experiments/certification/compare_results.py ../CAP_certification_normal ../CAP_certification_optimised
```

Compare the four deterministic outputs with `experiments/certification/results/normal/`. The exploratory crosscheck reports the relocated source paths; its decision counts must agree. The optional direct numerical baseline needs NumPy/SciPy. Use `python -B experiments/certification/baseline/audit_direct.py --out ../CAP_direct_baseline`. Numeric infeasibility is not a proof.

## 3. Solver comparison: archived proofs and full benchmark

```sh
python -B -O experiments/solver_comparison/code/audit_replay.py --benchmark experiments/solver_comparison/results/benchmark --historical experiments/certification/results/normal/certificates.json --out ../CAP_benchmark_audit.json
python -B experiments/solver_comparison/code/generate.py ../CAP_benchmark_cases.json
```

Compare the audit with `tests/independent/7C_audit.json`, and the corpus with the frozen `experiments/solver_comparison/corpus/cases.json`. The benchmark is a separate, longer Linux run. The commands below generate new outputs, not replacements of the published raw records. Use a user-space virtual environment if dependencies need installing; no sudo. `requirements.txt` lists numerical/figure dependencies. The scheduler uses process timeouts and Linux RSS; do not compare times across machines as if identical.

```sh
python -B experiments/solver_comparison/code/benchmark.py --out ../CAP_benchmark_reproduced
python -B experiments/solver_comparison/code/analyse.py --benchmark ../CAP_benchmark_reproduced --out ../CAP_benchmark_analysis
python -B experiments/solver_comparison/code/intersection_audit.py --out ../CAP_intersection.csv
```

The 60-case frozen primary corpus and 26-case exploratory intersection audit remain separate. The 347 saved certificates and all 1224 rows, including UNKNOWN, are included.

## 4. Concrete recovery (Linux, GCC)

```sh
python -S -B -O experiments/concrete_recovery/code/verify_results.py --out ../CAP_concrete_audit.json
python -S -B -O tests/independent/targeted_native.py --phase experiments/concrete_recovery --out ../CAP_targeted_native
python -S -B experiments/concrete_recovery/code/native_trials.py --out ../CAP_native_reproduced
python -S -B experiments/concrete_recovery/code/admission_trials.py --native ../CAP_native_reproduced --out ../CAP_admission_reproduced
```

The first command audits archived evidence; the second recompiles and performs 14 targeted recovery trajectories; the third and fourth are the full physical/simulated campaigns. Compare semantic JSON with archived results, not native executable hashes. Full campaign time may be substantial. If interrupted, retain the log and retry in a new directory, without representing the interruption as a successful reproduction.

The following Bash commands rebuild the auxiliary AST and C++17 demonstrators (not Windows-native instructions):

```bash
python -S -B experiments/concrete_recovery/code/ast_transform.py --out ../CAP_extensions
for f in old updated wrong badabi; do
  g++ -std=c++17 -O2 -Wall -Wextra -Werror -shared -fPIC ../CAP_extensions/$f.cpp -o ../CAP_extensions/$f.so || exit 1
done
g++ -std=c++17 -O2 -Wall -Wextra -Werror -pthread experiments/concrete_recovery/code/hot_swap.cpp -ldl -o ../CAP_extensions/host.exe
../CAP_extensions/host.exe ../CAP_extensions/{old,updated,wrong,badabi}.so
```

The distribution contains source, inputs, semantic records and provenance, not precompiled native executables. The auxiliary C++ test is not a certified runtime replacement system.

## 5. Article data and figures

```sh
python -B tools/recompute.py --inputs experiments --out ../CAP_recomputed
```

Compare `recomputed.json`, `paired_times.csv`, `native_summary.csv` with `figures/data/`. This recalculates archived observations, not a new experiment. For regeneration of the four ODG/SVG/PDF/PNG sets copy the entire payload to a separate disposable directory, then run `python -B tools/make_figures.py` there; it writes into `figures/`. Use odfpy, Pillow, CairoSVG, Liberation Sans and Cairo-compatible system libraries. The existing ODG files are native shapes and text, not an embedded single image. Open in LibreOffice Draw and use Save As on a working copy. Figure data and the exact scene descriptions are included. Visually inspect any changed render and check physical resolution. SVG/PDF serialization and fonts may vary; byte equality is not a universal rendering condition.

## 6. Supporting finite models and earlier experiments

Use a disposable copy for scripts that write in their own directories. The following commands run from the distribution root and verify archived evidence, with native recompilation for the regression atlas:

```sh
python -B foundations/deterministic_repair/verify_artifacts.py
python -B -O foundations/adversarial_recovery/verify_artifacts.py
python -B -O foundations/dsl_recovery/verify_artifacts.py
python -B -O foundations/regression_atlas/verify_artifacts.py --dir foundations/regression_atlas/results --native
python -B -O foundations/boundary_benchmark/verify_results.py
python -B foundations/checker_hardening/audit/reviewer_checks.py foundations foundations/boundary_benchmark ../CAP_projection
python -B foundations/checker_hardening/audit/hardening/test_hardening.py foundations/boundary_benchmark ../CAP_hardening
```

Run the original deterministic pilot/verifier only without `-O`; the associated adversarial audit demonstrates its assertion-related weakness. To reproduce earlier experiments, use each experiment script in its module directory and specify a new output directory where supported. The earlier benchmark's `PROTOCOL_LOCK.txt` verifies the distributed computational protocol text; the frozen design, algorithm and result data are unchanged. The dependency audit uses the distributed sibling manifests rather than the original nested archive bytes. Compare semantic results, not those container hashes or measured times.

## 7. End

Recheck the sealed payload `python -B verify_manifest.py`; never put new outputs into it. Report failed and UNKNOWN runs. See `docs/RELEASE_SCOPE.md` and `LICENSE_SCOPE.csv` for scope and licence boundaries.
