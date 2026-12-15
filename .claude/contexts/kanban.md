# KANBAN - Condor

Track of work sessions and completed tasks linked to consuming project issues.

---

2026-12-15 - [#48] Let the Kotlin pipeline scan every source folder
- The TODO/FIXME scan, ktlint and the change detection read only `app/src`, so a project with more modules (Osprey: `:core`, `:controllers`, `:desktop`) had them unchecked
- New `source-dirs` input of `kotlin-push-ci.yml` (space-separated, default `app/src`, as in the Python pipeline), forwarded to `kotlin-validation.yml`, `kotlin-lint-checks.yml` and `kotlin-detect-changes.yml`; the value reaches the shell through `env`
- ktlint gets one `dir/**/*.kt` pattern per folder and resolves `**` itself; it stays non-blocking
- Contract tests: default frozen at `app/src`, forwarding, no expression in a shell step
- To release with the next tag; Osprey then passes its modules
tags: #kotlin #ktlint #inputs
Ref: https://github.com/TomasGC/Condor/issues/48

---

2026-12-01 - [#28] Correct a failed status by running the commit job again
- Found on the first real Dependabot pull request: the checks passed on a re-run and the status stayed failed
- The commit job accepts its own checksums already on the branch, reports checks that already passed without starting
  them, and the recorded files are kept 30 days
tags: #kotlin #dependabot #bugfix
Ref: https://github.com/TomasGC/Condor/issues/28

---

2026-11-30 - [#28] Show the result of the started checks on the bot's pull request
- Found on the first real Dependabot pull request: Push-CI started by the workflow was not in the check list, so a failure would have left it green
- The commit job now waits for the run and writes a commit status with its result and a link; it needs `statuses: write`
tags: #kotlin #dependabot #bugfix
Ref: https://github.com/TomasGC/Condor/issues/28

---

2026-11-30 - [#28] Run the Kotlin pipelines on Dependabot branches and record their checksums
- `dependabot/` branch names pass the branch check; the branch name reaches the script through `env`
- On those branches: no private fixtures, deploy key or Environment, no secret handed to a test job, and a notice that the tests needing the fixtures are skipped
- New `kotlin-record-checksums.yml` (Linux, Windows, emulator when asked) with `merge-checksums` and `commit-checksums`: added `sha256` entries only, then the checks are started
- Inputs checked in the first job, added checksums listed in the run summary, the checksum file exempt from the large-files check, and a self-test on Linux and Windows runners
- The emulator setup moved to `start-emulator`, used by the android environment too; `run-gradle-tasks` can record checksums
- To release as `v2.1.0` only after a real Dependabot pull request (Osprey#96)
tags: #kotlin #dependabot #security
Ref: https://github.com/TomasGC/Condor/issues/28

---

2026-11-29 - [#41] Read a project's own settings in the Kotlin pipelines
- New optional `.github/condor.yml`: `tools` (name, jobs, a project script run with `bash`) and `env` per job, read by a `config` job; a bad file fails it with a message before any test job
- New actions `read-project-settings` and `apply-project-settings`; every Kotlin test workflow applies its part
- Breaking: `install-ffmpeg` input and action removed, to be released as `v2.0.0`; Anglerfish, Otter and Raven are not kept compatible
- PyYAML 6.0.4; self-test workflow on Linux and Windows
- Trial on Osprey: Android 171, Windows 32, Linux 32 passed; tool and variable only in their listed jobs; a bad file stopped the run; the `config` job takes 9 s. A project's scripts need `eol=lf`
tags: #kotlin #settings #breaking
Ref: https://github.com/TomasGC/Condor/issues/41

---

2026-11-09 - [#30] Retry the Gradle distribution download before a job's first Gradle call
- New `warm-gradle-wrapper` action: `./gradlew --version` with up to 4 attempts, a 10 s wait that doubles plus jitter, a warning per failed attempt and an error with Gradle's own output on the last; `attempts`, `backoff-seconds` and `working-directory` are checked as numbers and never echoed
- Run right after every `setup-gradle` step of the Kotlin workflows (10 steps, 8 files); no input of any workflow changes, and a contract test fails if a step is left without it
- Tests: 24 new (stub `gradlew` and `sleep`; a real wrapper pointed at an unreachable URL) and 10 contract cases, 238 on Linux; each was red first and six deliberate breaks of `warm.sh` were caught
- Measured on Osprey, fresh branch, pinned to this change: 25 of 25 jobs green, 6 of the 15 jobs with the step downloaded Gradle in the first wave and 9 restored it from the cache, 0 retries; the retry path is proven by tests, not by a real failure
- Not done: cache strategy kept as is (a once-per-OS prepare job is possible later if retries show up in real runs); project wrapper settings (`networkTimeout`, `retries`) are each project's own change
tags: #gradle #ci #resilience
Ref: https://github.com/TomasGC/Condor/issues/30
Commit: d0d4a3b

---

2026-11-09 - [#27] Let a project name its Kover tasks and report path, under a versioned contract
- `kotlin-coverage.yml` and `kotlin-push-ci.yml` take `coverage-report-tasks`, `coverage-xml-path` and `coverage-artifact-path`; the defaults are the old values, so a caller that sets none sees no change. Tasks run one `./gradlew` call each through `run-gradle-tasks`; the threshold check moved into `check-coverage`, whose missing-report error names the path, the variant-naming hint and the XML files found; a threshold of `nan` no longer passes every report
- `validate-inputs` checks a module's inputs against a JSON Schema spec before anything uses them (early in push-ci, again in the coverage job): `::error::<input>: <rule> (got '<value>')`. A new input or module is a spec file plus test rows, not a change to the action
- Contract: additive only, frozen defaults, a moving `@v1`; `release.py` cuts a release commit off `main` whose internal refs point at the exact tag. Rehearsed on a scratch remote; the first real release comes after the merge
- Tests: a Gradle and Kover fixture (`debug` 66%, `merged` 60%), a stub-`gradlew` mock tier, 202 tests; each new test was red first and the code was broken on purpose to see it fail
- Osprey pinned runs (#99): defaults and merged values (88%, 3319/3764), a bad value stopped before Gradle, a missing report and a failed threshold with a non-default artifact folder
- Not run: Anglerfish, Otter, Raven. Found on the way: the Gradle download flake (#30), the core/adapters split (#29)
tags: #versioning #validation #coverage #kover #security
Ref: https://github.com/TomasGC/Condor/issues/27
Commits: ad48b46, 6d66fc7, 6830042, 42fcc29, 198978e, 0ecd66c

---

2026-10-31 - [#25] Let the Kotlin pipelines read a private fixtures repository
- `kotlin-push-ci.yml` takes `fixtures-repo`, `require-fixtures`, `fixtures-environment`, `install-ffmpeg` and `android-fixtures-device-path`; with none of them nothing changes. `.github/actions/fetch-fixtures` clones the private repository with a read-only deploy key into the runner's temp folder and exports `FIXTURES_DIR` (and `REQUIRE_FIXTURES=1`); the android environment pushes it to the emulator and passes `requireFixtures=1`; `.github/actions/install-ffmpeg` installs ffmpeg (apt on Linux, choco on Windows) for tests that decode with it
- Measured on Osprey: an Environment's secret does not reach a called workflow (a calling job cannot declare an environment), so the key is a repository secret passed by `secrets: inherit` and the Environment only gates the branches; Git Bash on Windows eats the backslashes of `RUNNER_TEMP`, so the paths use forward slashes
- `condor-lint.yml` fails when a step uploads from the temp folder or anything called fixtures, and proves itself on a clean and a leaky fixture; README documents the inputs and the setup
- Verified on Osprey Push-CI pinned to the branch: key masked in the log, clone and `FIXTURES_DIR` set, `E2E (windows)` 7 passed, `E2E (linux)` 7 passed, `E2E (android)` 30 passed with the real-photo tests run (not skipped) on the API 30 emulator; no input: the pipeline ran as before
tags: #kotlin #fixtures #security #ffmpeg
Ref: https://github.com/TomasGC/Osprey/issues/76
Commits: 1ad64a9, 4390707, e11b7af, 1b54fe8

---

2026-10-29 - [#23] Declare app environments, one workflow file per environment
- `kotlin-push-ci.yml` takes `app-environments` (JSON list: android, windows, linux) instead of `instrumented-task`; each environment gets one end-to-end check named `E2E (<environment>)`, in parallel after the integration-real tier; `android-e2e-task` and `desktop-e2e-task` override the convention; the APK build runs only when android is listed; an unknown name fails the run at the start
- `kotlin-env-android.yml` (the old instrumented file; the 2 emulator shards are kept, plus the `E2E (android)` job that sums them) and `kotlin-env-desktop.yml` (one JVM job with an `os` input: windows-latest or ubuntu-latest); each check writes passed/failed/skipped/test time to its job summary and log, and is red when it finds no results
- Breaking on purpose: `instrumented-task` is gone; Anglerfish, Otter and Raven are updated when next worked on
- Verified from throwaway Osprey branches pinned to the branch: three parallel checks all green (android 23 passed, 10 skipped: the tests that need a folder grant); a test failing only on Windows turned only `E2E (windows)` red; a project without android ran no APK or android job; `["macos"]` failed at the start with the message and nothing else ran
tags: #kotlin #environments #e2e #breaking
Ref: https://github.com/TomasGC/Osprey/issues/64
Commits: 0d057ca, babed81

---

2026-10-26 - [#21] Let a caller turn the context check off
- `common-pr-ci.yml` gets a boolean input `context-check` (default `true`); `false` skips the `context-check` and `context-comment` jobs, the title check and secret scan still run. Existing callers are unchanged
- For a project whose context lives in a wiki, with no `contexts/` folder: the check failed every code PR and could not be skipped
- Removing the context check altogether later: the two jobs, this input, `contexts-dir`, `code-paths`, `test-paths` and the two `common-context-*.yml` files
tags: #pr-ci #context-check
Ref: https://github.com/TomasGC/Osprey/issues/53
Commit: be064b8

---

2026-10-07 - [#19] Run PR-CI on pull request events and report it on the PR
- Callers run `pr-ci.yml` on `pull_request` (opened, reopened, synchronize, edited) instead of `workflow_run` after Push-CI: the checks sit on the PR's head commit, show in its checks list and can be required; a PR opened after its last push is checked; a title edit re-runs them
- `common-pr-ci.yml` reads the PR from `github.event.pull_request` (a called workflow shares the caller's `github` context) and fails its first job outside a pull request; inputs are only `title-pattern`, `contexts-dir`, `code-paths`, `test-paths`. Breaking: every caller's `pr-ci.yml` changes
- Removed the two jobs that tied PR-CI to Push-CI, both false greens: the APK size check read the latest Push-CI run of any branch (`github.head_ref` is empty under `workflow_run`) and duplicated `kotlin-build-apk.yml`; the dependency scan ran a Gradle task callers no longer have and passed on the missing report (OSV-Scanner in Push-CI covers it). `common-check-pr-exists.yml` deleted, `common-security-checks.yml` is the secret scan
- Self-test `condor-test-pr.yml` calls the pipeline exactly like the README caller template
- Condor's own conventions, now that it has its own board: commits `#N: type: description`, docs commits `docs: description`, branches `feature/N-description` (no `#`, which breaks a `uses:` ref), kanban titles `[#N]` with a consuming project's issue in Refs; the self-test uses the default title pattern
tags: #pr-ci #pull-request #security #breaking
Refs: https://github.com/TomasGC/Condor/issues/19, https://github.com/TomasGC/Meerkat/pull/56
Commit: 803a2ae

2026-10-07 - [condor] #17 Kover coverage merges multi-module projects without artifact-path assumptions
- `kotlin-coverage.yml` takes the same `unit-tasks`/`integration-mock-tasks`/`integration-real-tasks` inputs as `kotlin-push-ci.yml` and runs them itself, in one Gradle invocation, right before `koverXmlReportDebug`; no cross-job artifact download, no reliance on `actions/upload-artifact` preserving a module's own `build/` path
- Fixed a latent bug found while verifying: the threshold check read the first `<counter type="LINE">` in the XML (a per-class count) instead of the report's own rolled-up total, which is the last one. Anglerfish's merged report went from a meaningless "100% (5/5 lines)" to the real "47% (592/1248 lines)"
- `kotlin-gradle-tier.yml` drops its now-unused coverage-data artifact upload
- Trade-off: the JVM tests run twice (tier job for pass/fail, coverage job for the report). Correctness over CI minutes, for now
- Verified on a throwaway Anglerfish branch pinned to the commit, with Kover applied to `:core` and merged into `:app`'s report (TomasGC/Anglerfish#57)
tags: #ci #kotlin #coverage #kover #condor
Ref: https://github.com/TomasGC/Condor/issues/17
Commit: 1ce6780

---
2026-10-06 - [condor] #15 Generic Kotlin push pipeline with test tiers as inputs
- `kotlin-gradle-tier.yml`: one test tier, one matrix job per Gradle command (JSON list input); an empty list skips the tier
- `kotlin-push-ci.yml`: validation and lint beside the unit tier; unit, integration-mock and integration-real chained; build-apk and coverage after integration-real; instrumented-tests when `instrumented-task` is set
- Inputs `unit-tasks`, `integration-mock-tasks`, `integration-real-tasks`, `instrumented-task`; `kotlin-instrumented-tests.yml` takes `test-task`. Removed `unit-job`/`mock-job` and the three tier workflows
- Verified from a throwaway Anglerfish branch pinned to the commit: unit matrix, integration tiers, coverage, build-apk and both instrumented shards green
tags: #ci #kotlin #matrix #condor
Ref: https://github.com/TomasGC/Condor/issues/15
Commit: 8c80945

---
2026-10-05 - [meerkat] #2 Run the test suites on GitHub Actions from any checkout
- `python-push-ci.yml` is the one Python pipeline of every project (Kotlin apps' scripts, Meerkat): each tier, coverage included, selects tests by marker (`<tier> and not <exclude-marker>`) through the new `python-pytest.yml`; projects differ only by layout inputs (`scripts-dir`, `requirements`, `source-dirs`, `exclude-dirs`, `exclude-marker`), thresholds are the same for all
- The per-directory tier workflows are removed: they ran only `tests/unit/{android,cli,common}/` (29 Otter unit tests never ran in CI). Breaking for Otter, Raven, Anglerfish: each must mark tests by tier directory (one issue per repo, step 1 pins Condor)
- `common-pr-ci.yml` calls its children with `./` paths (a SHA pin covers the whole PR pipeline) and forwards `contexts-dir`, `code-paths`, `test-paths`, `dependency-check`, `apk-size-check`; `common-security-checks.yml` and the context check/comment take them, defaults unchanged
- Lint tools pinned in one place (isort 9 had re-sorted imports isort 8 accepted); pip upgraded before pip-audit, which audits the runner's own pip
- Collection guard (`python-test-markers.yml`): fails on tests without a tier marker or an empty suite, so missing markers can no longer pass silently; `title-pattern` input for the PR title check
- Condor tests itself: actionlint + shellcheck on every push (six unparseable pushes of `kotlin-push-ci.yml` on 2026-10-04 went unnoticed), the Python pipeline on fixture projects, the PR pipeline on Condor's own PRs; the static check found a branch-name script injection in `common-security-checks.yml` and a dead `softprops/action-gh-release@v1` in `kotlin-cd.yml`, both fixed
- Validated end to end: Meerkat's Push-CI green on GitHub against this branch, after a Linux rehearsal of every job script
- README: every `uses:` path is the flat file GitHub resolves (`kotlin-push-ci.yml`, not `kotlin/push-ci.yml`), SHA pinning note, inputs of the new and changed workflows
tags: #python #pytest #markers #security #context-check #docs
Refs: https://github.com/TomasGC/Meerkat/issues/2, https://github.com/TomasGC/Condor/issues/8
Commits: ebb9aab, ecaf9ed, 26d7561, 62868cc, 5587017, db39438, 5072c52, 451224a, dc63df3, cbdba97
---

2026-08-06 - [otter] #36 File Type Icons and Folder Content Counts
- Added docs-only pipeline skip: push with only .md changes skips all kotlin and python pipeline jobs
- Extracted docs-only detection into shared composite action (.github/actions/check-docs-only/action.yml); called by kotlin-detect-changes and python-detect-changes via push SHA diff (git diff --name-only before..after)
- Replaced dorny/paths-filter non-docs approach (broken in nested workflow_call context — falls back to branch-vs-main comparison) with shell-based approach using github.event.before/after
tags: #ci-cd #docs-only #composite-action
Ref: https://github.com/TomasGC/otter/issues/36
Commit: c1c367e

---

2026-08-05 - [otter] #38 Enable Test Parallelization
- Removed avd-setup job: AVD snapshots unreliable across ephemeral runners (different hardware/hypervisor → QEMU state invalid)
- Each shard is now self-contained: install emulator + create AVD + cold boot + run tests on same runner
- Cache system image (reliable cross-runner, just files) but no AVD snapshot cache
- Added explicit sdkmanager --install "emulator" step (pixel4api30Setup only installs system image, not emulator binary)
- 2-shard parallel test execution via numShards/shardIndex; emulator timeout 600s per shard
tags: #instrumented-tests #emulator #caching #sharding #performance
Ref: https://github.com/TomasGC/otter/issues/38
Commit: bb57e3d

---

2026-06-23 - [otter] #44 Migrate otter CI/CD to condor and scaffold hub
- Scaffolded kotlin pipeline: push-ci, cd, nvd-refresh and reusable stages (validation, lint, unit/integration/instrumented tests, build, coverage)
- Scaffolded python pipeline: push-ci and reusable stages (detect-changes, lint, unit/integration/e2e tests, coverage)
- Added common/pr-ci.yml orchestrator and reusable workflows (check-pr-exists, pr-title-validation, context-check, security-checks)
- Replaced free-form pre-instrumented-command with structured pre-test-command + archives-local-dir + device-archives-path; fixed adb push to file-by-file loop
- Converted kotlin-nvd-refresh.yml to workflow_call to fix OWASP NVD cache bootstrap from otter context
- Updated cd.yml: hyphen suffix = pre-release; fixed PR-CI noise by adding check-pr job before condor call
tags: #scaffold #kotlin #python #common #ci-cd #pr-validation #security #owasp #nvd #adb
Ref: https://github.com/TomasGC/otter/issues/44
Commits: 611c8cc, 06c2d43

---

## Notes

- **One entry per issue** — updated each time you work on it
- **Date** — last update date
- **Title line**: `YYYY-MM-DD - [#ID] Title`; a related project issue goes in Refs
- **Description** — bullet points describing work done (max 6 lines)
- **Tags** — `tag:` (singular) or `tags:` (plural) with # prefix
- **Ref/Refs** — link to consuming project's issue
- **Commit/Commits** — short hashes (7 chars)
- **Language**: English only
