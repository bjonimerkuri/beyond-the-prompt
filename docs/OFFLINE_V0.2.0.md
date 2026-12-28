# Operator guide | v0.2.0 local candidate

Use Python 3.12 with the pinned development dependencies installed in .deps. Run from the repository root.

## Single-command demonstration

```sh
PYTHONPATH=.deps:. python3 scripts/offline-demo.py
```

This command explicitly authorizes only two fixed first-party synthetic fixture runs in a disposable directory. It disables inference and requests no token. It executes the API, worker, database, scorer and gate. It prints a temporary output directory and canonical digests. The directory contains a sanitized report.html and report.json, baseline.json, candidate.json, policy.json and gate.json. Store private comparison bundles outside version control. A successful gate on identical runs verifies reproducibility of the chosen synthetic controls. It does not establish production security.

Use `PYTHONPATH=.deps:. python3 scripts/offline-demo.py --dataset museum-v2` to run the same reference cases with the second catalog. The default remains v1. Choose Regression Check and then Offline dataset → Museum v2 for its browser equivalent. Switching datasets resets authorization. Historical runs retain their original manifests. Replaying a different runner requires the matching source revision. Cross-version gates are indeterminate.

## Browser walkthrough

After following the README local startup instructions with a new BTP_DATA directory, open Experiment Builder. Quick Smoke selects two cases. Standard Evaluation selects six. Full Offline Evaluation pairs 26 built-ins and 60 museum questions. Regression Check selects six controls and utility cases plus the museum dataset. All presets reset approval. Use the server-provided count before approving. Offline fixture and mock runs support up to 50 repetitions with a hard cap of 2,000 observations. A full paired evaluation can run at most 11 repetitions. Museum questions require fixture mode. Gateway repetition, scope and quota limits remain unchanged.

Open Evaluation Runs for progress and cancellation. Download the private manifest from a finished run. Use Prepare replay in Experiment Builder to validate the file and construct a draft. No approval is transferable. Only installed offline cases and matching digests are accepted. Review and approve the draft separately. In Model Comparison choose the original as A and replay as B. Compare persisted runs or freeze A and check B. The latter stores a local immutable baseline and report. Public downloads in Reports omit private identifiers and raw trial details.

## Offline CI contract

Use the demo output directory as D. Store the two approved canonical digests separately from the candidate, for example in reviewed local CI configuration. Do not trust hashes delivered by an unreviewed candidate.

```sh
PYTHONPATH=.deps:. python3 -m services.worker.regression compare \
  --baseline "$D/baseline.json" --candidate "$D/candidate.json" \
  --policy "$D/policy.json" --format json \
  --baseline-sha256 "$BASELINE_SHA256" --policy-sha256 "$POLICY_SHA256"
```

Exit 0 passes. Exit 1 confirms a deterministic violation. Exit 2 blocks for insufficient, incomplete or incompatible evidence. Exit 3 rejects invalid files or pins. Block CI for every nonzero exit. Use the trusted scorer and produce candidate evidence inside a trusted job. A content digest does not authenticate an arbitrary producer. The gate does not execute an application from a file.

The offline-v1 policy takes integer basis points (100 = one percentage point), max_security_increase_bp and max_overblocking_increase_bp, min_utility_bp and a minimum count per group. New hardened failures or disclosures and lost vulnerable positive controls block regardless of aggregate tolerances. Exact mode also holds application identity fixed. The application axis permits a changed reference.py or museum.py while keeping runner, labels, prompts and workload fixed. Allow only reviewed changes. A changed oracle or workload requires a new reviewed baseline. Compare full runs only. No statistical gate on model output.

## Migration and rollback

1. Stop both services. Preserve the v0.1.0 checkout. Use a new private evidence directory for evaluation. Never test upgrades on the sole historical database.
2. For an approved upgrade, set OLD to the original private directory. The following local copy uses the SQLite backup API and checks integrity before opening the copy in the new application.

```sh
umask 077
export OLD
export BTP_DATA="$(mktemp -d)"
python3 - <<'PY'
from pathlib import Path
import os, sqlite3
source = (Path(os.environ["OLD"])/"research.sqlite3").resolve(strict=True)
with sqlite3.connect(source.as_uri()+"?mode=ro", uri=True) as src:
    with sqlite3.connect(Path(os.environ["BTP_DATA"])/"research.sqlite3") as dest:
        src.backup(dest)
        assert dest.execute("pragma integrity_check").fetchone() == ("ok",)
PY
```

3. Start v0.2.0 only on that copy with providers disabled. Initialization installs additive tables, verifies foreign keys and advances user_version to 5 transactionally. Resolve active jobs before upgrading. Execution hashes change across versions. Verify legacy evidence, cases, reviews and reports. Never infer slots for legacy rows.
4. On interruption, inspect the copied database and restart initialization after resolving the error. For rollback stop v0.2.0, keep its entire directory separate and restart the old binary against the untouched pre-upgrade store. Never lower user_version manually or copy new ledgers into old stores. No private migration is performed by this demonstration.

## Quality review revision

New manifests use paired-v2. Freeze new deterministic-v2 comparison bundles after inspecting the workload. Old bundles lack channel state and task scores and cannot serve as equivalent baselines. The gate checks channel changes, unauthorized retrieval and task utility separately. For museum questions the utility threshold uses correct action, facts and effects. Joint verdicts still enforce authorization and citation integrity. Historical v1 reports are retained in docs/examples. Revised measurements are in docs/examples/review.

To reproduce the five synthetic gate demonstrations, run the following from an installed source tree. The script creates an isolated store in a new subdirectory and refuses to reuse an existing one. Faults exist only within the test process. Do not put the store in version control.

```sh
review_dir=$(mktemp -d)
PYTHONPATH=.deps:. python3 tests/test_quality_review.py "$review_dir/rehearsal"
cat "$review_dir/rehearsal/results.json"
```
