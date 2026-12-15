# Architecture - Condor

**Purpose**: Workflow structure, design decisions, and cross-repo usage patterns
**Last Updated**: 2026-11-30

---

## Repository Structure

```
.github/
├── actions/
│   ├── check-coverage/                    # Composite + check_coverage.py: line coverage vs threshold, missing-report diagnosis
│   ├── check-docs-only/                   # Composite: detect if push contains only .md changes
│   ├── commit-checksums/                  # Composite + commit.sh: commit verification metadata to a bot branch
│   ├── merge-checksums/                   # Composite + merge_checksums.py: accept only added checksums
│   ├── start-emulator/                    # Composite: API 30 emulator (android environment and checksums)
│   ├── run-gradle-tasks/                  # Composite + run.sh: one ./gradlew call per task of a JSON array
│   ├── validate-inputs/                   # Composite + validate.py + specs/<module>.json: inputs checked against a spec
│   └── warm-gradle-wrapper/               # Composite + warm.sh: ./gradlew --version with retry, backoff and jitter
├── scripts/
│   └── release.py                         # Cuts a release commit off main with internal refs pinned to the tag
└── workflows/
    ├── common-context-check.yml           # Verify context files updated with code changes (dir + path regexes are inputs)
    ├── common-context-comment.yml         # Post PR comment if context files missing
    ├── common-pr-ci.yml                   # Orchestrator: PR validation, called from a pull_request workflow
    ├── common-pr-title-validation.yml     # Validate #123: type: description format
    ├── common-security-checks.yml         # TruffleHog secret scan of the PR's changes
    ├── kotlin-build-apk.yml               # Debug APK build + size check
    ├── kotlin-cd.yml                      # Orchestrator: release pipeline
    ├── kotlin-coverage.yml                # Kover coverage report + threshold enforcement; report tasks and paths are inputs
    ├── kotlin-detect-changes.yml          # Detect Kotlin/Gradle file changes + docs-only check
    ├── kotlin-env-android.yml             # Android environment: emulator tests in 2 shards + E2E (android) summary job
    ├── kotlin-env-desktop.yml             # Desktop environment on one OS (windows or linux): E2E (<os>)
    ├── kotlin-lint-checks.yml             # Android lint, ktlint, detekt, OWASP, TruffleHog
    ├── kotlin-nvd-refresh.yml             # Scheduled NVD database refresh (OWASP)
    ├── kotlin-push-ci.yml                 # Orchestrator: full Kotlin pipeline
    ├── kotlin-record-checksums.yml        # Dependabot branches: record checksums, commit, start the checks
├── kotlin-gradle-tier.yml              # One test tier: matrix of Gradle commands (empty list skips)
    ├── kotlin-validation.yml              # Branch name, commit format, TODO, large files
    ├── python-coverage.yml                # unit + integration_mock + integration_real coverage, 80% gate
    ├── python-detect-changes.yml          # Detect Python file changes + docs-only check
    ├── python-lint-checks.yml             # flake8, black, isort, pylint, mypy, bandit, pip-audit, vulture
    ├── python-push-ci.yml                 # Orchestrator: the one Python pipeline of every project
    └── python-pytest.yml                  # One pytest run: dir, requirements, marker, extra args (one per tier)
```

---

## Design Principles

### 1. Single Concern Per File

Each reusable workflow does exactly one thing. Orchestrators (`push-ci.yml`, `pr-ci.yml`, `cd.yml`) only define job ordering and data flow — no business logic.

### 2. Structured Inputs Over Free-Form Strings

```yaml
# Bad — caller injects arbitrary shell
pre-instrumented-command: "adb push archives/ /sdcard/otter && do_other_thing"

# Good — explicit, validated, composable
pre-test-command: python scripts/manage.py create archives --rpa-only
archives-local-dir: archives/
device-archives-path: /sdcard/otter
```

### 2b. Inputs Are Validated Before Use

`validate-inputs` checks a module's inputs against `specs/<module>.json` (JSON Schema) as the first step that can run. Inputs reach a shell only through `env:`, never as `${{ }}` inside `run:`. The one exception is `pre-test-command`, a shell command the caller hands to Condor on purpose. Older inputs are not under a spec yet.

### 2c. Additive Contract, Versioned Releases

From `v1` on a change adds an input with a default; defaults are frozen. `release.py` makes the release commit (internal refs pinned to the exact tag); `@v1` moves, `@v1.N.0` never does. Rules and commands: README, "Versioning and compatibility".

### 3. Cross-Repo Context

When a caller repo (e.g., otter) references condor workflows:
```yaml
uses: TomasGC/Condor/.github/workflows/kotlin-push-ci.yml@main
```

GitHub executes condor's YAML but `actions/checkout` checks out the **caller's** code. This means:
- `python scripts/manage.py` runs against otter's `scripts/` directory ✅
- Condor cannot reference its own scripts — all scripts must live in the caller repo ✅
- Nested `uses: ./` inside condor resolves to condor's own workflows ✅

### 4. The Caller's Event Reaches the Called Workflow

A called workflow's `github` context is the caller's: `github.event_name` and `github.event.*` are those of the
event that started the caller. `common-pr-ci.yml` reads the PR (number, title, head SHA) from
`github.event.pull_request` and needs no input for it; its first job fails when the caller was not started by
`pull_request`. Inputs are for what the event cannot say: a project's layout and conventions.

### 5. Android Environment (Self-Contained Shards, One Check)

`kotlin-env-android.yml` uses a single self-contained matrix job (no separate avd-setup), then one job that sums the shards:

```
instrumented (matrix: shard-index [0, 1]) — each shard runs on its own runner
    (image, emulator and boot below are the start-emulator action)
    ├── Cache system image  → key: android-system-image-api30-default-x86_64-v1
    ├── Install system image via ./gradlew pixel4api30Setup (cache miss only)
    ├── Cache Android emulator → key: android-emulator-v1
    ├── Install emulator via sdkmanager (cache miss only)
    │     Note: pixel4api30Setup installs system image only, not the emulator binary
    ├── Create AVD + cold boot (-no-snapshot-load -no-snapshot-save)
    └── ./gradlew <android-e2e-task> -PnumShards=2 -PshardIndex={shard}
e2e = E2E (android): adds both shards' JUnit XML into one summary; red if a shard failed or no result was left
```

**Why no AVD snapshot cache**: AVD snapshots encode QEMU machine state (CPU, memory layout). GitHub Actions runners are ephemeral VMs with non-deterministic hardware — restoring a snapshot on a different hypervisor/CPU configuration causes emulator boot failure (`adb wait-for-device` timeout 124). Removed; cold boot is reliable and fits in the 60-min job timeout.

### 6. App Environments

`app-environments` lists the environments; `validate-environments` is the first job and rejects an unknown name. One stanza per known environment in `kotlin-push-ci.yml`, gated by `contains(fromJSON(inputs.app-environments), '<name>')`, calls its file: android → `kotlin-env-android.yml`, windows and linux → `kotlin-env-desktop.yml` with `os`. A new environment is one file and one stanza. The summary script is inline in both environment files, because scripts cannot live in Condor for a cross-repo call.

**Savings vs baseline** (system image + emulator cache hit, both shards parallel): ~11min saved (~2min system image + ~4min cold boot × 2 shards + ~5min per half-suite).

### 6. Private Fixtures (Optional)

A project whose tests need files that must not be public sets `fixtures-repo`; with no input there is no step, no environment and no change. `.github/actions/fetch-fixtures` clones the repository over ssh with a read-only deploy key into the runner's temp folder (outside the workspace, so no `**/build/` upload glob can reach it), strips `.git` and exports `FIXTURES_DIR` (and `REQUIRE_FIXTURES=1` when asked). It runs in the four workflows that run tests: `kotlin-gradle-tier`, `kotlin-coverage`, `kotlin-env-desktop` and `kotlin-env-android` (which also pushes the folder to the device and passes `requireFixtures=1`). The action is referenced as `TomasGC/Condor/...@main`, like `check-docs-only`, because `./` in a `uses:` of an action resolves in the caller's checkout.

The key is a repository secret of the caller, passed by `secrets: inherit`: an Environment's secret does not reach a called workflow, because a job that calls one cannot declare an environment (measured on Osprey run 41132448779). The job-level `environment:` only gates which branches may run the job. The paths use forward slashes (`${RUNNER_TEMP//\\//}`): Git Bash on Windows eats the backslashes. `condor-lint.yml` runs `.github/scripts/check_fixtures_uploads.py`, which fails when a step uploads from the temp folder or anything called fixtures, and proves itself on a clean and a leaky fixture under `tests/fixtures/`.

### 7. Project Settings (Optional)

A project's own needs live in its `.github/condor.yml`, not in inputs of the shared pipeline. The `config` job of `kotlin-push-ci.yml` (after `detect-changes`) runs `read-project-settings` (Python, PyYAML on a safe loader that also refuses duplicate keys) and outputs JSON; each test workflow takes it as `project-settings` and runs `apply-project-settings` after checkout and before the fixtures key is used: the job's variables go to `GITHUB_ENV`, then its tool scripts run with `bash`. Condor holds no knowledge of any tool. The values reach the steps through the environment only, never inside script text. Both actions are self-contained (nothing Condor-specific beyond the file name and job names), so the reader can move elsewhere.

### 6. Docs-Only Push Detection

Both `kotlin-detect-changes.yml` and `python-detect-changes.yml` output a `docs-only` flag. When true, all downstream jobs are skipped.

The Kotlin source folders are one input, `source-dirs` (space-separated, default `app/src`), forwarded by `kotlin-push-ci.yml` to the change detection, the TODO/FIXME scan and ktlint; a project with more modules than `app` names them all (#48). Android lint, detekt and the tests are Gradle tasks and need no folder.

**Why not `paths-ignore` in caller repos**: that only applies to the top-level trigger, not reusable workflow jobs individually.

**Why not `dorny/paths-filter`**: in nested `workflow_call` context, dorny has no push event range — it falls back to branch-vs-main comparison, which is always true on feature branches.

**Solution**: composite action `.github/actions/check-docs-only` runs `git diff --name-only $BEFORE $AFTER` using `github.event.before`/`after` push SHAs. Outputs `true` only if every changed file ends with `.md`.

```yaml
# kotlin-detect-changes.yml / python-detect-changes.yml
- uses: actions/checkout@v4
- uses: TomasGC/Condor/.github/actions/check-docs-only@main
  id: docs-check
  with:
    before: ${{ github.event.before }}
    after: ${{ github.event.after }}

# kotlin-push-ci.yml / python-push-ci.yml — each downstream job:
if: needs.detect-changes.outputs.docs-only != 'true' && ...
```

**Edge cases handled**:
- Initial push (before SHA = `0000...`): `docs-only=false` (run pipeline)
- Empty diff: `docs-only=false` (run pipeline)
- All `.md`: `docs-only=true` (skip pipeline)
- Mixed `.md` + code: `docs-only=false` (run pipeline)

---

### 7. Pre-Release Detection

`cd.yml` uses hyphen-suffix convention — no hardcoded suffixes:

```bash
VERSION=${TAG#v}
[[ "$VERSION" == *-* ]] && IS_PRERELEASE=true || IS_PRERELEASE=false
```

`v1.0.0` → stable, `v1.0.0-alpha` / `v1.0.0-rc1` / `v1.0.0-beta.2` → pre-release.

---

## Dependency Bot Branches

Dependabot does not write Gradle's verification metadata (dependabot-core#1996), so `kotlin-record-checksums.yml` does,
on `push` to `dependabot/**`: `config` -> `record` (Linux and Windows, `--write-verification-metadata sha256`, no
Gradle cache so nothing is left out; the emulator on Linux when an instrumented task is named) -> `commit`.

The split is the security boundary. `record` runs unreviewed code with a read token, no persisted credentials and no
secret. `commit` has the write rights and runs no build: it treats the two files as untrusted input (`merge-checksums`
builds new elements from validated values; nothing is copied from a candidate), then commits and starts the checks with
`gh workflow run`, because a push made with the workflow token starts none.

A pull request's check list leaves out runs started by `workflow_dispatch` (seen on the first real bot pull
request: 26 jobs on the head commit, none listed). `start-checks.sh` therefore waits for the run and writes its
result as a commit status, which the pull request does list; anything it cannot know is an `error`, never a pass.

The commit job can be run again: a re-run starts from the same commit, so its push is refused, and it carries on only
if the branch is one commit further with exactly the same content. Checks already passed on that commit are reported
without a new run. The recorded files are kept 30 days for this. Pushing the status from the checks themselves was
left out: every caller of `kotlin-push-ci.yml` with a read token would break.

`condor-test-record-checksums.yml` proves record, merge, refusal and verification on Linux and Windows runners; the
emulator and the commit are only proven on a consuming project.

That started run is not Dependabot's, so GitHub gives it the repository's secrets. `kotlin-push-ci.yml` therefore
empties the fixtures settings in its `config` job on `dependabot/` branches, and passes secrets to the test workflows
by name, empty there: a job receives every secret it mentions, whether or not the step that uses it runs.

---

## PR Validation Pipeline

```
pull_request (opened, reopened, synchronize, edited)
    └── common-pr-ci.yml
            ├── pull-request          → fails unless started by pull_request
            ├── pr-validation         → validates the title (default #123: type: description)
            ├── context-check         → checks: kanban.md (mandatory), architecture.md + tests.md (warnings); skipped when `context-check: false`
            ├── context-comment       → posts PR comment if context files missing; skipped with the check
            └── security-checks       → TruffleHog secret scan
```

Why `pull_request`, not `workflow_run` after Push-CI (#19): a `workflow_run` run is attached to the default branch,
so its result never reached the PR's checks list and could not be required; and a PR opened after its branch's last
push was never checked (Push-CI's completion found no PR, nothing re-ran). On `pull_request` the checks sit on the
PR's head commit, next to Push-CI's (a push run is on the same commit), and `edited` re-runs them on a title change.
PR-CI no longer waits for Push-CI: its two build-dependent jobs were removed. The APK size check duplicated
`kotlin-build-apk.yml`'s and, under `workflow_run`, read an empty `github.head_ref`, so it checked the latest Push-CI
run of any branch. The dependency scan ran a Gradle task (`dependencyCheckAnalyze`) no caller has had since #10 and
passed on the missing report; Push-CI's lint stage scans dependencies with OSV-Scanner.

### Context Check Rules

| File | Trigger | Level |
|------|---------|-------|
| `<contexts-dir>/kanban.md` | Any change matching `code-paths` | Mandatory (fails CI) |
| `<contexts-dir>/architecture.md` | New classes/interfaces/DI detected in those changes | Warning (comment only) |
| `<contexts-dir>/tests.md` | Any change matching `test-paths` | Warning (comment only) |

Defaults describe an Android app (`.claude/contexts`, `^app/src/`, `^app/src/(test|androidTest)/`); a caller with
another layout passes its own, e.g. Meerkat: `contexts`, Python sources, `tests/` directories.

A project that keeps its context outside the repository (Osprey: GitHub wiki) passes `context-check: false`; the
`contexts-dir`, `code-paths` and `test-paths` inputs are then unused.

### One Python Pipeline, Tiers by Marker

Every project's Python code (the Kotlin apps' `scripts/`, Meerkat's whole repo) goes through the same
`python-push-ci.yml`: same tools, same thresholds (pylint 7, coverage 80, line length 120). Projects differ only by
layout inputs (`scripts-dir`, `requirements`, `source-dirs`, `exclude-dirs`, `exclude-marker`).

Each tier is one `python-pytest.yml` call selecting `-m "<tier> and not <exclude-marker>"`; every project marks its
tests from the tier directory (root `conftest.py` rule, markers registered in `pytest.ini`). The per-directory tier
workflows this replaced ran only `tests/unit/{android,cli,common}/`, so tests elsewhere in a tier never ran in CI
(29 in Otter). Inputs reach the shell through `env`, never interpolated into the script, so a marker expression
cannot inject commands; space-separated inputs are split with `read -r -a`. Lint tool versions are pinned in
`python-lint-checks.yml`, so a tool release changes nothing until the pin is bumped.

A collection guard (`python-test-markers.yml`) runs before the tiers. Each tier tolerates an empty selection (a project may
have no integration_mock tests), so without it a test outside every tier directory would run nowhere and a project
with no marked tests would stay green while running nothing.

### Condor Tests Itself

`condor-lint.yml` (actionlint + shellcheck and the no-upload-from-fixtures check, every push), `condor-test-python.yml` (the Python pipeline on fixture
projects under `tests/fixtures/`, every push) and `condor-test-pr.yml` (the PR pipeline on Condor's own PRs). A
reusable workflow cannot be asserted to fail from its caller (`continue-on-error` is not allowed on a `uses:` job), so
the negative case runs the guard with `fail-on-violation: false` and asserts its outputs. `condor-test-scripts.yml` runs pytest (unit, integration_mock with a stub `gradlew`, integration_real with a real
Gradle and Kover build of `tests/fixtures/kotlin-project`: a `debug` variant at 66% and a `merged` one at 60% of
lines, so a test can tell which report was read) and `condor-test-validate-inputs.yml` runs the validator on a
runner. The Kotlin pipelines as a whole have no self-test (emulator, Android SDK): a pinned run on Osprey stands in.

`common-pr-ci.yml` calls its children with `./` paths: they come from the same Condor commit, so a caller pinning it
to a SHA pins the whole PR pipeline. (Composite actions are the exception: `./` in a `uses:` of an action resolves
in the caller's checkout, so `check-docs-only` stays referenced as `TomasGC/Condor/...@main`.)

---

## Kotlin Pipeline Flow

```
validate-environments (an unknown name, or a bad coverage input, fails the run here)
    │
detect-changes
    │
    ├── validation (branch, commit, TODO, large files)   ┐ parallel
    ├── lint-checks (android lint, ktlint, detekt, OWASP, TruffleHog) ┘
    │
    ├── unit (matrix: one job per unit-tasks command)
    │       └── integration-mock (matrix)
    │               └── integration-real (matrix)
    │                       ├── build-apk ──→ e2e-android (only if android is listed)
    │                       ├── e2e-windows, e2e-linux (one JVM job each, if listed)
    │                       └── coverage (validates its inputs again, runs coverage-report-tasks, then check-coverage)
    └── (all blocked by detect-changes gate if skip-on-no-changes=true; an empty tier is skipped, not failed)
```

---

## Known Gaps and Direction

- Pipeline logic is mostly inline shell in workflow YAML: the split into a CI-agnostic core and per-platform adapters, with a local runner, is #29.
- A cold runner can fail on the Gradle distribution download (seen twice on Osprey, a third time on the `@v1` probe: HTTP 500). Every Kotlin job now retries it through `warm-gradle-wrapper` (#30). Not done: the cache decision (a prepare job, or a default-branch cache) waits for a cold-branch measurement, and the per-project wrapper settings are the projects' own changes.
- Older inputs, and the injection-shaped `${{ }}` in `run:` lines of the older workflows, are not under a spec yet (follow-up issues).

---

## Adding a New Language Pipeline

1. Create `.github/workflows/<lang>-<stage>.yml` per concern (reusable workflows must sit directly in `.github/workflows/`)
2. Create `<lang>-push-ci.yml` orchestrator with `uses: ./.github/workflows/<lang>-<stage>.yml`
3. Document inputs in `README.md`
4. Update this file

---

**End of Architecture Documentation**
