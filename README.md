# CAP: certified recovery restoration

Research artefact for *Same Function, Lost Recovery Guarantees: Certified Minimum-Cost Restoration in Software Evolution*.

**Version:** 1.0.0 · **Author:** Antonio Clim, Bucharest University of Economic Studies ([ORCID](https://orcid.org/0000-0003-4745-0431)).

CAP checks whether a software update preserves prospective recovery guarantees under partial observation. It searches a declared finite catalogue of architectural edits for a minimum-cost restoration and checks the resulting certificate independently. The edit costs and fault fixtures are controlled experimental inputs, not measured industrial costs or failure rates.

## Start here

Run from the root with Python 3.13 (the recorded reference environment used Python 3.13.5):

```sh
python -B verify_manifest.py
python -B experiments/certification/kernel/checker.py experiments/certification/examples/instance.json experiments/certification/examples/certificate.json
```

The example returns `VERIFIED_OPTIMAL` at cost 2. See [REPRODUCE.md](REPRODUCE.md) for all computational checks and experiments. The independent checker does not require the numerical optimisation libraries. Use a disposable user-owned directory for native recovery tests; the tests delete generated files in their own temporary fixtures. This is research software, not a production update mechanism or arbitrary-code sandbox.

## Contents

- `experiments/`: exploratory construction, certified compensation, comparison benchmark and concrete recovery experiments.
- `foundations/`: supporting finite models, earlier regression and boundary experiments, independent audits and checker hardening.
- `tests/independent/`: differential enumeration, archived audit results and targeted native checks.
- `figures/`: article figures, editable ODG files, vector and high-resolution raster exports, and source data.
- `tools/`: metric recomputation and figure generation.
- `docs/EVIDENCE_INDEX.md`: map from scientific results to executable evidence.

Raw positive, negative and UNKNOWN outcomes are retained, including all three recorded runs of the earlier boundary benchmark. Internal model/schema labels are unchanged for compatibility with the archived evidence. The computational subset is distributed as inspectable files rather than nested project archives. See `docs/RELEASE_SCOPE.md` for the scope of the distribution and the small path/packaging adaptations.

## Citation and rights

Cite the versioned artefact using `CITATION.cff`. Version identifier: https://doi.org/10.5281/zenodo.24751843. The identifier is reserved until the deposit is published. Original source code: MIT; original research data, documentation and figures: CC BY 4.0. See `LICENSE_SCOPE.csv`, `LICENSES/` and `docs/RELEASE_SCOPE.md`. No specific funding.
