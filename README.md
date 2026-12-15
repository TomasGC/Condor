# Condor

Reusable GitHub Actions workflow hub. Use the full pipelines to get a complete CI/CD setup in minutes, or pick individual reusable workflows for specific needs.

---

## Usage

### Full pipelines (recommended for new projects)

Call the top-level orchestrators from your repo:

```yaml
# .github/workflows/push-ci.yml
jobs:
  kotlin-pipeline:
    uses: TomasGC/Condor/.github/workflows/kotlin-push-ci.yml@main
    secrets: inherit
    with:
      pre-test-command: python scripts/manage.py create archives --rpa-only
      archives-local-dir: archives/
      device-archives-path: /sdcard/myapp
      app-environments: '["android"]'
      app-name: myapp

  python-pipeline:
    uses: TomasGC/Condor/.github/workflows/python-push-ci.yml@main
    with:
      skip-on-no-changes: true
```

The Python pipeline is the same for every project; only the layout inputs differ. A repo whose Python code
lives at the root with tests next to each component, for example:

```yaml
  python-pipeline:
    uses: TomasGC/Condor/.github/workflows/python-push-ci.yml@<sha>
    with:
      scripts-dir: .
      requirements: scripts/requirements.txt tools/requirements.txt
      source-dirs: agents scripts skills
      exclude-dirs: fixtures
      exclude-marker: live_ai
```

```yaml
# .github/workflows/pr-ci.yml
name: PR-CI

on:
  pull_request:
    types: [opened, reopened, synchronize, edited]   # edited: a title change re-runs the checks

permissions:
  contents: read
  pull-requests: write   # context comment

concurrency:
  group: pr-ci-${{ github.event.pull_request.number }}
  cancel-in-progress: true

jobs:
  pr-checks:
    uses: TomasGC/Condor/.github/workflows/common-pr-ci.yml@main
    # Non-Android project: its own context dir and code paths
    # with:
    #   contexts-dir: contexts
    #   code-paths: '\.py$'
    #   test-paths: '(^|/)tests/'
```

PR-CI runs on the pull request itself: its checks sit on the PR's head commit, in the PR's checks list, so branch
protection can require them next to Push-CI's (the push pipeline's checks are on the same commit). A PR opened after
its branch's last push is checked when it opens. PR-CI does not wait for Push-CI: none of its checks reads the build.

```yaml
# .github/workflows/cd.yml
jobs:
  release:
    uses: TomasGC/Condor/.github/workflows/kotlin-cd.yml@main
    secrets: inherit
    with:
      app-name: myapp
```

### Individual reusables (pick what you need)

```yaml
# PR title validation only
jobs:
  validate-title:
    uses: TomasGC/Condor/.github/workflows/common-pr-title-validation.yml@main
    with:
      pr-title: ${{ github.event.pull_request.title }}
```

```yaml
# Secret scan only
jobs:
  security:
    uses: TomasGC/Condor/.github/workflows/common-security-checks.yml@main
    with:
      head-sha: ${{ github.event.pull_request.head.sha }}
```

```yaml
# One pytest run per test tier, any project layout
jobs:
  unit:
    uses: TomasGC/Condor/.github/workflows/python-pytest.yml@<sha>
    with:
      requirements: scripts/requirements.txt requirements-test.txt
      marker: unit and not live_ai
```

Reusable workflows must sit directly in `.github/workflows/` (GitHub does not resolve subdirectories), so every
file is flat and named `<language>-<stage>.yml`. Pin a caller to a commit SHA (`@<sha>`) for reproducible runs;
`@main` follows every change.

---

## Versioning and compatibility

Every project uses Condor, so a change must never break a caller that did not ask for it. These rules apply
from `v1` on.

- **Additive only.** A change adds an input with a default, an output, a workflow or an action. It never
  removes or renames an input, changes an input's type, or changes a default. A change that cannot be
  additive waits for the next major version (`v2`).
- **Defaults are frozen.** A project that sets nothing runs the way it did on the day it adopted the version.
- **Deprecation.** An input that is going away is marked "Deprecated: use X" in this README and in its
  description, keeps working for at least one minor version, and is removed only in the next major version.
- **Fixes.** A bug fix changes behaviour only where the old behaviour was wrong (a gate that passed on a
  missing report), and the release notes say so.
- **Undeclared inputs.** A caller that passes an input the workflow does not declare fails at startup: no
  job is created and the run shows only `startup_failure`. Removing or renaming an input breaks every caller
  that passes it, which is why it waits for a major version.

**Pinning.** `@v1` gets every additive change and no breaking one. `@v1.4.0` or a release commit never
changes. `@main` is the development line and carries no guarantee.

**A release** is cut from a clean `main` that equals `origin/main`:

    python .github/scripts/release.py 1.4.0 --push

It makes a commit that is not on `main`, in which every internal reference
(`TomasGC/Condor/.github/...@main`) points at `@v1.4.0`, tags it `v1.4.0`, and moves `v1` to it unless a newer
release of the same major version exists. A caller on `@v1` therefore runs the workflows and actions of one
release, and nothing floats on `main`. The script refuses a dirty tree, a `main` that differs from origin, a
tag that already exists and a reference to a branch under test; `--dry-run` counts the files to rewrite and
changes nothing.

---

## Input validation

A workflow checks its inputs against a spec before anything uses them. A bad value fails in the first job, before a Gradle task or a shell step runs, with one line per rejected input:

    ::error::coverage-xml-path: a relative path made of letters, digits and _ . / - (no '..', not starting with '/' or '-') (got '../a.xml')

Specs are JSON Schema files in `.github/actions/validate-inputs/specs/<module>.json`, named after the module. Today: `kotlin-coverage` and `kotlin-record-checksums`. The other inputs still rely on the type GitHub gives them; migrating them is tracked separately.

### Adding an input or a module

An input to a module that already has a spec:
1. Add the property to `specs/<module>.json` with its type, its limits and an `x-rule` (the sentence an error shows), and add it to `required`.
2. Give the workflow input a default. After a release the default never changes.
3. Forward it from the orchestrator (`kotlin-push-ci.yml`) to the workflow.
4. Add accepted and rejected rows to `tests/unit/test_validate_inputs.py` and the default to `tests/unit/test_workflow_contract.py`.
5. Add the row to this README.

A new module: the same, with a new `specs/<module>.json`, a `validate-inputs` step as the first step of the workflow (`values: ${{ toJSON(inputs) }}`), and a row in `condor-test-validate-inputs.yml`. The validator does not change.

---

## Available Workflows

### Common

| Workflow | Description |
|----------|-------------|
| `common-pr-ci.yml` | Full PR validation pipeline (title, context files, secret scan), called from a `pull_request` workflow |
| `common-pr-title-validation.yml` | Validate `#123: type: description` format |
| `common-context-check.yml` | Verify context files (default `.claude/contexts/`) updated with code changes |
| `common-context-comment.yml` | Post PR comment listing missing context files |
| `common-security-checks.yml` | TruffleHog secret scan of the PR's changes |

### Kotlin / Android

| Workflow | Description |
|----------|-------------|
| `kotlin-push-ci.yml` | Full Kotlin pipeline: validation and lint beside the unit tier; unit, integration-mock and integration-real tiers chained; build and coverage, then one end-to-end check per app environment |
| `kotlin-cd.yml` | Release pipeline (unit tests + signed APK + GitHub Release) |
| `kotlin-nvd-refresh.yml` | Scheduled NVD database refresh for OWASP dependency checks |
| `kotlin-validation.yml` | Branch name, commit format, TODO check, large files (Gradle's checksum file excepted) |
| `kotlin-lint-checks.yml` | Android lint, ktlint, detekt, OWASP, TruffleHog |
| `kotlin-gradle-tier.yml` | One test tier: one matrix job per Gradle command, an empty list skips the tier |
| `kotlin-build-apk.yml` | Debug APK build + size check; runs only when `android` is an app environment |
| `kotlin-coverage.yml` | Kover coverage report + threshold enforcement |
| `kotlin-env-android.yml` | The android environment: emulator tests in 2 shards + archive push, summed into `E2E (android)` |
| `kotlin-env-desktop.yml` | A desktop environment on one OS (`windows` or `linux`): the desktop end-to-end task, `E2E (<os>)` |
| `kotlin-detect-changes.yml` | Detect Kotlin/Gradle file changes |
| `kotlin-record-checksums.yml` | On a Dependabot branch: record the new checksums, commit them, start the checks (see [Dependabot](#dependabot)) |

### Python

| Workflow | Description |
|----------|-------------|
| `python-push-ci.yml` | The Python pipeline of every project: detect-changes → lint → unit → integration_mock → integration_real → coverage + e2e |
| `python-detect-changes.yml` | Detect Python file changes (code, requirements, tool settings) |
| `python-lint-checks.yml` | flake8, black, isort, pylint, mypy, bandit, pip-audit, vulture |
| `python-pytest.yml` | One pytest run: working directory, requirement files, marker expression, extra args; each test tier is one call |
| `python-coverage.yml` | unit + integration_mock + integration_real coverage, 80% gate |
| `python-test-markers.yml` | Collection guard: fails when tests carry no tier marker or the suite collects nothing |

Each tier is selected by its pytest marker (`-m "<tier> and not <exclude-marker>"`), so a project marks every test
with its tier: a root `conftest.py` that applies the tier directory (`tests/<tier>/`) as the marker, and the four
markers (`unit`, `integration_mock`, `integration_real`, `e2e`) registered in `pytest.ini`. The collection guard
(`python-test-markers.yml`) runs before the tiers and fails when a test carries no tier marker, since no tier job
would run it, or when nothing is collected at all.

---

## Inputs Reference

### `kotlin-push-ci.yml`

| Input | Type | Default | Description |
|-------|------|---------|-------------|
| `skip-on-no-changes` | boolean | `false` | Skip pipeline if no Kotlin/Gradle files changed |
| `source-dirs` | string | `app/src` | Space-separated source folders: scanned for TODO/FIXME, linted by ktlint, and watched by the change detection (e.g. `core/src desktop/src app/src`) |
| `unit-tasks` | string | `'[]'` | JSON array of Gradle commands for the unit tier, e.g. `[":core:test", ":app:testDebugUnitTest"]` |
| `integration-mock-tasks` | string | `'[]'` | JSON array of Gradle commands for the integration-mock tier |
| `integration-real-tasks` | string | `'[]'` | JSON array of Gradle commands for the integration-real tier |
| `app-environments` | string | `'[]'` | JSON list of where the app runs: `android`, `windows`, `linux`. One end-to-end check per name; an unknown name fails the run at the start |
| `android-e2e-task` | string | `:app-instrumented:connectedDebugAndroidTest` | Gradle task of the android end-to-end tests |
| `desktop-e2e-task` | string | `:desktop:e2e` | Gradle task of the desktop end-to-end tests, run once per desktop environment |
| `java-version` | string | `21` | JDK version |
| `python-version` | string | `3.12` | Python version (for archive generation) |
| `pre-test-command` | string | `''` | Command to run before each JVM test job (e.g. generate test archives) |
| `archives-local-dir` | string | `''` | Local directory with archives to push to device |
| `device-archives-path` | string | `''` | Device path where archives are pushed |
| `fixtures-repo` | string | `''` | Private repository of test files, e.g. `TomasGC/Osprey-fixtures`; empty means no fixtures and no step (see [Private fixtures](#private-fixtures)) |
| `require-fixtures` | boolean | `false` | Set `REQUIRE_FIXTURES=1`, so a test that needs the fixtures fails instead of being skipped |
| `fixtures-environment` | string | `''` | GitHub Environment of the caller whose branch rules gate the jobs that read the fixtures |
| `android-fixtures-device-path` | string | `''` | Device folder the fixtures are pushed to before the android end-to-end tests; the tests get `requireFixtures=1` when `require-fixtures` is set |
| `android-instrumentation-arguments` | string | `''` | Space-separated `key=value` pairs handed to the android end-to-end tests as instrumentation arguments, e.g. `grantViaPicker=1` |
| `coverage-threshold` | number | `80` | Minimum coverage percentage |
| `coverage-report-tasks` | string | `'["koverXmlReportDebug", "koverHtmlReportDebug"]'` | JSON array of Gradle tasks that write the coverage report. One `./gradlew` call per task, in order, all required; leave the HTML task out to skip the HTML report (see [Naming the coverage report](#naming-the-coverage-report)) |
| `coverage-xml-path` | string | `app/build/reports/kover/reportDebug.xml` | XML report the threshold is read from; Kover names it `report<Variant>.xml` after the variant |
| `coverage-artifact-path` | string | `app/build/reports/kover/` | Folder uploaded as the `coverage-report` artifact |
| `apk-size-limit-mb` | number | `50` | Maximum APK size in MB |
| `app-name` | string | `app` | App name for coverage badge and artifact naming |
| `retention-days` | number | `7` | Artifact retention days |

### Project settings

Condor knows how to apply a setting; the project says which, in an optional `.github/condor.yml` that
`kotlin-push-ci.yml` reads. A project without the file runs with no tools and no extra variables.

```yaml
# .github/condor.yml
tools:
  ffmpeg:
    jobs: [integration-real, coverage, linux, windows]
    script: .github/tools/ffmpeg.sh
env:
  unit:
    JAVA_TOOL_OPTIONS: -Duser.timezone=Asia/Kolkata
```

- **Job names:** `unit`, `integration-mock`, `integration-real`, `coverage`, `android`, `windows`, `linux`. The
  coverage job runs the JVM tiers again with its own settings: a variable set on `unit` only is not set there.
- **`tools`:** each has a name, the `jobs` that need it and a `script` of the project (relative path, forward
  slashes). The script runs with `bash` after checkout and before the tests, in the order of the file; the first
  failure stops the job and names the tool. It must handle each system it is listed for (`RUNNER_OS`) and fail on
  any other. A folder it appends to `GITHUB_PATH` is visible to the tests. It is given no secret, and it does not
  see the `env` variables.
- **Line endings:** add `*.sh text eol=lf` to the project's `.gitattributes`. A Windows runner would otherwise
  check the script out with Windows line endings, which `bash` cannot run.
- **`env`:** variables per job, one line of text each, taken literally; quote numbers and booleans. Names starting
  with `GITHUB_` or `RUNNER_`, and `PATH`, `FIXTURES_DIR`, `REQUIRE_FIXTURES`, are refused. On `android` the
  variables are set on the runner, not on the device.
- **No secrets.** The file is part of the repository and the settings are printed in the log.
- **A file that cannot be used** (unknown key or job, missing script, bad YAML, a key given twice) fails the
  `Project settings` job with a message naming it, before any test job.
- **Replaces `install-ffmpeg`.** That input is removed in `v2`: a project that passed it names a script instead.

### Naming the coverage report

The defaults read the `debug` variant of Kover. A project whose report has another variant names it with the three inputs; the XML file name follows the variant, so the tasks and the path name the same one:

```yaml
    with:
      coverage-report-tasks: '["koverXmlReportMerged", "koverHtmlReportMerged"]'
      coverage-xml-path: app/build/reports/kover/reportMerged.xml
```

- **All tasks are required.** A failing task fails the job; nothing is skipped silently.
- **A missing report** fails with the path, the reminder that the variant decides the file name, and the XML files found next to it.
- **A task name** is one Gradle task: no options (`-x`, `--init-script`), no spaces. The value is checked before anything runs (see [Input validation](#input-validation)).

### Gradle download retries

Every Kotlin job runs the `warm-gradle-wrapper` action right after `setup-gradle`. It runs `./gradlew --version`, which downloads the Gradle distribution named by the project's wrapper, and retries a failed download up to 4 times. The wait starts at 10 seconds and doubles after each failure, plus up to a quarter of jitter, so parallel jobs do not retry together.

- **A failed try** prints a warning naming the attempt. The last failure prints an error with Gradle's own output above it, so a failure that is not a download is not hidden.
- **A caller sets nothing.** The step is part of every Kotlin workflow and changes no input. A project that calls the action directly has `attempts` (1 to 10), `backoff-seconds` (0 to 120) and `working-directory`.
- **The project's wrapper settings still apply** to the download itself: `networkTimeout` bounds each try, and `retries` (Gradle 9 and later) adds tries inside it.

### App environments

A project says where its app runs, and the pipeline works out the rest:

```yaml
    with:
      app-environments: '["android", "windows", "linux"]'
```

- **One check per environment**, named `E2E (android)`, `E2E (windows)`, `E2E (linux)`, in parallel after the integration-real tier. A failing end-to-end test turns only its own environment's check red.
- **Convention:** android runs `:app-instrumented:connectedDebugAndroidTest`, desktop runs `:desktop:e2e`; `android-e2e-task` and `desktop-e2e-task` override them when a project's modules are named differently.
- **Each check reports its own summary** (job summary and log line): tests passed, failed and skipped, and the test time. Skipped is shown on purpose: tests that skip without a folder grant or a device hide gaps. A check that finds no results at all is red.
- **The APK build runs only when `android` is listed.** Coverage stays one merged number from the unit and integration tiers; the end-to-end checks are not part of it and have no threshold.
- **Adding an environment** is one new `kotlin-env-<kind>.yml` and one stanza in `kotlin-push-ci.yml` (`uses:` cannot take an expression); no project changes.
- **Breaking change:** `instrumented-task` is gone. Replace `instrumented-task: X` with `app-environments: '["android"]'` and, when X is not the default, `android-e2e-task: X`.

### Private fixtures

A project can need test files that must not be public (real photos). They live in a private repository and the
pipeline reads them with a read-only deploy key; nothing changes for a project that sets no `fixtures-repo`.

```yaml
    secrets: inherit
    with:
      fixtures-repo: TomasGC/Osprey-fixtures
      require-fixtures: true
      fixtures-environment: fixtures
      android-fixtures-device-path: /data/local/tmp/osprey-fixtures
```

- **Setup:** a read-only deploy key on the fixtures repository; its private half is a repository secret named
  `FIXTURES_DEPLOY_KEY` in the calling project, passed down by `secrets: inherit`. An environment secret does not
  reach a called workflow, so the Environment named by `fixtures-environment` only gates the jobs: its branch rules
  (for example `feature/**`, `bugfix/**`, `main`) decide which branches may run them.
- **What the jobs get:** the repository is cloned (without its history) into the runner's temp folder and the path
  is exposed to the Gradle tiers as `FIXTURES_DIR`, plus `REQUIRE_FIXTURES=1` when asked. The android environment also
  pushes the folder to `android-fixtures-device-path` and passes `requireFixtures=1` to the instrumented tests.
- **Bot branches:** on `dependabot/` branches the fixtures are not used at all (see [Dependabot](#dependabot)).
- **Forks:** a pull request from a fork gets no secrets, so the jobs fail fast with a message on the missing key; a
  project that wants forks to pass leaves `require-fixtures` off and has its tests skip without the folder.
- **Nothing derived from the files leaves the runner:** artifacts are test result files and coverage only. The key is
  written to a temporary file for the clone and removed. `condor-lint.yml` fails when any step uploads from the
  fixtures folder or the runner's temp folder.
- **Replacing the key:** generate a pair, add the public half as a deploy key, delete the old one, and set the secret
  again; nothing else changes.

### Dependabot

Dependabot opens a pull request per update but does not update `gradle/verification-metadata.xml`, so the build of
that pull request cannot pass. `kotlin-record-checksums.yml` records the new checksums on the bot's branch, commits
them, starts the project's checks and writes their result on the commit. A project without Dependabot changes nothing.

Templates, with a standing issue number (here `#123`) so titles and commits pass the checks:

```yaml
# .github/dependabot.yml
version: 2
updates:
  - package-ecosystem: gradle          # version catalog and wrapper
    directory: /
    schedule:
      interval: monthly
    commit-message:
      prefix: "#123: chore"
    groups:
      gradle:
        patterns: ["*"]
  - package-ecosystem: github-actions
    directory: /
    schedule:
      interval: monthly
    commit-message:
      prefix: "#123: chore"
    groups:
      actions:
        patterns: ["*"]
```

```yaml
# .github/workflows/dependabot-checksums.yml
name: Dependabot checksums

on:
  push:
    branches: ['dependabot/**']

permissions:
  contents: write   # used by the commit job only; the jobs that build ask for read
  actions: write    # to start the checks
  statuses: write   # to show their result on the pull request

concurrency:
  group: dependabot-checksums-${{ github.ref }}
  cancel-in-progress: true

jobs:
  checksums:
    uses: TomasGC/Condor/.github/workflows/kotlin-record-checksums.yml@v2
    with:
      linux-tasks: '["build"]'
      windows-tasks: '[":desktop:test"]'
      android-task: ':app-instrumented:connectedDebugAndroidTest'
      android-instrumentation-arguments: 'package=no.such.package'   # runs no test; libraries are still downloaded
      commit-message: '#123: chore: record checksums'
```

Then add `workflow_dispatch:` to the triggers of the project's `push-ci.yml`, **without** adding `dependabot/**` to
its push branches: the bot's own push has no checksums yet.

| Input | Type | Default | Description |
|-------|------|---------|-------------|
| `linux-tasks` | string | required | JSON array of Gradle tasks that resolve everything built or tested on Linux |
| `windows-tasks` | string | required | The same for Windows: each system downloads its own files |
| `android-task` | string | `''` | Instrumented-test task, run on an emulator: its libraries resolve only then. Empty: no emulator |
| `android-instrumentation-arguments` | string | `''` | Space-separated `key=value` pairs, as in `kotlin-push-ci.yml` |
| `commit-message` | string | required | `#123: chore: ...`, one line |
| `checks-workflow` | string | `push-ci.yml` | Workflow started afterwards |
| `java-version` | string | `21` | JDK version |
| `avd-name` | string | `app_test_avd` | Virtual device name |

Rules:

- **What is built is not trusted.** The jobs that build run new library versions nobody has reviewed: their token only
  reads, none stays in the checkout, and they get no secret. The job that commits builds nothing and accepts added
  `sha256` entries only; a changed or removed checksum, or any other difference in the file, fails it.
- **A recorded checksum is what was downloaded that day.** It pins the file from then on; it does not say the file is
  good. Read the pull request before merging it.
- **No private fixtures on `dependabot/` branches.** `kotlin-push-ci.yml` fetches none, uses no Environment, hands no
  secret to a test job and says that the tests needing them are skipped. The coverage threshold must hold without them.
- **Keep the repository's default workflow token read-only.** The started run is not Dependabot's, so its jobs get the
  repository's ordinary token.
- **The started workflow must be on the default branch** with `workflow_dispatch`, or GitHub cannot start it.
- **Read the status, not only the green ticks.** A pull request does not list a run started this way, so the
  commit job waits for it and writes `Checks started by Condor (push-ci.yml)` on the commit: pending, then passed,
  failed or error, with a link to the run. The job holds a runner while the checks run. A pull request without that
  line has not been checked.
- **A status still failed after the checks passed on a re-run.** Only the commit job writes it. Re-run the failed
  jobs of the checks, then the failed job of the `Dependabot checksums` run: it finds its checksums on the branch,
  sees that the checks passed and rewrites the status. If they have not passed, it starts them again. GitHub allows
  this for 30 days.
- **The pull request's own checks wait for approval** on the recorded commit: press `Approve workflows to run`.
- **Tasks are all required.** A task that fails records nothing and starts nothing; the run on the pull request shows it.
- **Your own commits on a bot's branch** record again and start the checks again. The recorded commit carries
  `[dependabot skip]`, so Dependabot may still rebase over it.
- **A bad input fails in the first job**, before anything is built.
- **Read the list of what was added**, in the run summary of the commit job. A line marked `ALREADY PINNED, new file`
  is a file added to a version the project already trusted: often another system's variant, but look at it.
- **Old entries stay.** The file grows with each update; the large-files check skips
  `gradle/verification-metadata.xml`.

### `kotlin-cd.yml`

| Input | Type | Required | Description |
|-------|------|----------|-------------|
| `app-name` | string | ✅ | App name for APK filename (e.g. `otter`) |
| `java-version` | string | — | JDK version (default: `21`) |

**Tag conventions**: `v1.0.0` = stable release, `v1.0.0-alpha` / `v1.0.0-rc1` = pre-release (any hyphen suffix)

### `python-push-ci.yml`

Inputs describe the layout only. Python 3.12, line length 120, pylint 7, coverage 80% are the same for every
project; a project's own tool settings (`.flake8`, `pyproject.toml`) are read too. The lint tools are pinned
(`*_VERSION` in `python-lint-checks.yml`): a new release cannot change every project's verdict at once, and a
project formats locally with the same versions.

| Input | Type | Default | Description |
|-------|------|---------|-------------|
| `skip-on-no-changes` | boolean | `true` | Skip pipeline if no Python file, requirement file or tool setting changed |
| `scripts-dir` | string | `scripts` | Directory the tools and pytest run from; `.` for the repo root |
| `requirements` | string | `requirements-test.txt` | Requirement files, space-separated, relative to `scripts-dir` |
| `source-dirs` | string | `src` | Source directories: linted, type-checked, scanned, measured by coverage (tests/ is linted too) |
| `exclude-dirs` | string | `''` | Directory names never linted, e.g. deliberately flawed test fixtures |
| `exclude-marker` | string | `local_only` | Marker of tests needing a local-only resource; deselected in every tier and in coverage |

mypy runs on the source dirs without `--exclude` (on the command line it would replace the project's own
setting): a project whose source dirs also hold tests or fixtures excludes them in its mypy config.

### `common-pr-ci.yml`

| Input | Type | Required | Description |
|-------|------|----------|-------------|
| `title-pattern` | string | — | Passed to `common-pr-title-validation.yml`: extended regex the title must match; empty keeps `#123: type: description` |
| `contexts-dir` | string | — | Passed to `common-context-check.yml` / `common-context-comment.yml` (default `.claude/contexts`) |
| `code-paths`, `test-paths` | string | — | Passed to `common-context-check.yml` (defaults: Android `app/src/` layout) |
| `context-check` | boolean | `true` | `false` skips `common-context-check.yml` and `common-context-comment.yml`, for a project whose context lives outside the repo (a wiki); the title check and secret scan still run |

The PR (number, title, head commit) comes from the `pull_request` event; a call from any other event fails its first
job. Its child workflows are called with `./` paths, so pinning `common-pr-ci.yml` to a SHA pins the whole PR pipeline.

### `python-pytest.yml`

| Input | Type | Default | Description |
|-------|------|---------|-------------|
| `python-version` | string | `3.12` | Python version |
| `working-directory` | string | `.` | Directory pytest runs from |
| `requirements` | string | `''` | Requirement files, space- or newline-separated, relative to `working-directory`; empty installs pytest only |
| `marker` | string | `''` | Marker expression for `-m` (e.g. `unit and not live_ai`) |
| `extra-args` | string | `''` | Extra pytest arguments, split on whitespace (no quoting) |
| `allow-no-tests` | boolean | `false` | Treat "no tests collected" (exit code 5) as success |

### `common-security-checks.yml`

| Input | Type | Default | Description |
|-------|------|---------|-------------|
| `head-sha` | string | `''` | Commit to scan; empty uses `github.sha` |

Dependency vulnerabilities are scanned in Push-CI's lint stage (OSV-Scanner), the APK size in `kotlin-build-apk.yml`
(`apk-size-limit-mb`).

### `common-context-check.yml`

Checks that the context files are updated alongside code changes:

| File | Requirement |
|------|-------------|
| `kanban.md` | **Mandatory** — any change matching `code-paths` |
| `architecture.md` | Warning — when new classes/interfaces/DI detected in those changes |
| `tests.md` | Warning — when a change matches `test-paths` |

| Input | Type | Default | Description |
|-------|------|---------|-------------|
| `head-sha` | string | — | Commit to check (required) |
| `contexts-dir` | string | `.claude/contexts` | Directory holding the three files |
| `code-paths` | string | `^app/src/` | Extended regex for changed files that count as code |
| `test-paths` | string | `^app/src/(test\|androidTest)/` | Extended regex for changed files that count as tests |

`common-context-comment.yml` takes the same `contexts-dir`, so its comment names the right files.

### `python-test-markers.yml`

| Input | Type | Default | Description |
|-------|------|---------|-------------|
| `scripts-dir` | string | `scripts` | Directory pytest runs from |
| `requirements` | string | `requirements-test.txt` | Requirement files, space-separated |
| `fail-on-violation` | boolean | `true` | `false` reports `total-count` and `unmarked-count` (outputs) without failing |

---

## Testing Condor

Condor runs its own pipelines on itself:

| Workflow | Trigger | Checks |
|----------|---------|--------|
| `condor-lint.yml` | every push | actionlint + shellcheck (warnings and up) on every workflow |
| `condor-test-python.yml` | every push | `python-push-ci.yml` on `tests/fixtures/python-project` (all gates, four tiers, coverage; a `local_only` test fails if it ever runs) and the collection guard on `tests/fixtures/python-project-unmarked` |
| `condor-test-pr.yml` | Condor's PRs | `common-pr-ci.yml` on the PR itself, called like the caller template: title (`#N: type: description`), context files, secret scan |
| `condor-test-scripts.yml` | every push | pytest: unit; integration_mock (the `run-gradle-tasks` and `warm-gradle-wrapper` actions against a stub `gradlew`, `apply-project-settings` with example tool scripts); integration_real (the release script on a temporary remote, a real Gradle and Kover build of `tests/fixtures/kotlin-project`, the wrapper download against an unreachable URL) |
| `condor-test-validate-inputs.yml` | every push | the `validate-inputs` action on a runner: inputs that must pass, and bad values that must fail with the expected number of rejections |
| `condor-test-record-checksums.yml` | every push | recording on Linux and Windows on the Kotlin sample project, the merge of both, the refusal of a changed checksum, and a build with the merged file on both (not the emulator, not the commit) |
| `condor-test-project-settings.yml` | every push | the project settings actions on Linux and Windows: a good file, no file, files that must be refused, a failing tool |

The Kotlin pipelines are tested in pieces: the actions on a Gradle and Kover fixture. The whole pipeline, with the emulator jobs, runs on a consuming project (Osprey, pinned to the Condor branch under test), not in Condor.

---

## Required Secrets

| Secret | Used by | Description |
|--------|---------|-------------|
| `GITHUB_TOKEN` | All workflows | Standard GitHub token (auto-provided) |
| `KEYSTORE_PASSWORD` | `kotlin-cd.yml` | Android release keystore password |
| `KEY_PASSWORD` | `kotlin-cd.yml` | Android release key password |
| `GIST_SECRET` | `kotlin-coverage.yml` | Token for updating coverage badge gist |
| `NVD_API_KEY` | `kotlin-nvd-refresh.yml` | NVD API key for OWASP dependency check |
