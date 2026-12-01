"""The commit step, and what it tells the pull request, against a real git repository and remote, with a stub gh."""
import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / ".github" / "actions" / "commit-checksums" / "commit.sh"
BRANCH = "dependabot/gradle/junit-6.2.0"
METADATA = "gradle/verification-metadata.xml"
MESSAGE = "#96: chore: record checksums"
STARTED = f"workflow run push-ci.yml --ref {BRANCH}"
CONTEXT = "Checks started by Condor (push-ci.yml)"
RUN_URL = "https://example.invalid/Owner/App/actions/runs/12"
# One line per call. Run 11 is an older run of the same commit; run 12 appears once the workflow is started.
# STUB_VIEWS holds what `run view` answers, one word group per call, the last one repeating.
# STUB_PASSED is the newest run of the commit when it already passed; empty otherwise.
STUB_GH = """#!/usr/bin/env bash
echo "$*" >> "$GH_LOG"
case "$1 $2" in
  "workflow run")
    [ -z "$STUB_REFUSE" ] || { echo "HTTP 422: no workflow_dispatch" >&2; exit 1; }
    : > "$GH_LOG.started" ;;
  "run list")
    if [[ "$*" == *conclusion* ]]; then echo "$STUB_PASSED"; exit 0; fi
    if [ -f "$GH_LOG.started" ] && [ -z "$STUB_NEVER_APPEARS" ]; then echo 12; fi
    echo 11 ;;
  "run view")
    [ "$3" = "12" ] || exit 9
    calls=$(grep -c '^run view' "$GH_LOG")
    IFS=',' read -ra answers <<< "$STUB_VIEWS"
    index=$(( calls <= ${#answers[@]} ? calls - 1 : ${#answers[@]} - 1 ))
    answer="${answers[$index]}"
    [ "$answer" != "boom" ] || exit 1
    echo "$answer" ;;
esac
"""


def git(cwd, *args):
    return subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, check=True).stdout.strip()


@pytest.fixture
def repo(tmp_path):
    remote, work, stub = tmp_path / "remote.git", tmp_path / "work", tmp_path / "bin"
    subprocess.run(["git", "init", "--bare", "-q", str(remote)], check=True)
    subprocess.run(["git", "clone", "-q", str(remote), str(work)], check=True, capture_output=True)
    git(work, "config", "user.name", "someone")
    git(work, "config", "user.email", "someone@example.invalid")
    git(work, "config", "core.autocrlf", "false")
    (work / "gradle").mkdir()
    (work / METADATA).write_text("old\n", encoding="utf-8")
    git(work, "add", "-A")
    git(work, "commit", "-q", "-m", "start")
    git(work, "push", "-q", "origin", f"HEAD:refs/heads/{BRANCH}")
    git(work, "checkout", "-q", "--detach")
    stub.mkdir()
    gh = stub / "gh"
    gh.write_text(STUB_GH, encoding="utf-8", newline="\n")
    gh.chmod(gh.stat().st_mode | stat.S_IXUSR)
    return remote, work, stub, tmp_path / "gh.log"


def run(repo, branch=BRANCH, message=MESSAGE, checks="push-ci.yml", views="completed success", **fake):
    _, work, stub, log = repo
    env = {
        **os.environ,
        "PATH": f"{stub}{os.pathsep}{os.environ['PATH']}",
        "GH_LOG": log.as_posix(),
        "CONDOR_BRANCH": branch,
        "CONDOR_MESSAGE": message,
        "CONDOR_CHECKS_WORKFLOW": checks,
        "CONDOR_POLL_SECONDS": "0",
        "GITHUB_REPOSITORY": "Owner/App",
        "GITHUB_SERVER_URL": "https://example.invalid",
        "STUB_VIEWS": views,
        "STUB_PASSED": fake.get("passed", ""),
        "STUB_REFUSE": fake.get("refuse", ""),
        "STUB_NEVER_APPEARS": fake.get("never_appears", ""),
    }
    result = subprocess.run(
        [shutil.which("bash"), SCRIPT.as_posix()], cwd=work, env=env, capture_output=True, text=True, check=False
    )
    return result, log.read_text(encoding="utf-8").splitlines() if log.exists() else []


def tip(repo):
    return git(repo[0], "log", "-1", "--format=%an|%s|%b", BRANCH)


def statuses(calls):
    """(commit, state) of each status written on a commit, in order."""
    found = []
    for call in calls:
        if call.startswith("api repos/Owner/App/statuses/"):
            assert f"context={CONTEXT}" in call
            sha = call.split()[1].rsplit("/", 1)[1]
            found.append((sha, call.split("state=")[1].split()[0]))
    return found


def head(repo):
    return git(repo[0], "rev-parse", BRANCH)


def record(repo, text="new\n"):
    (repo[1] / METADATA).write_text(text, encoding="utf-8")


def test_new_checksums_are_committed_pushed_and_the_checks_started(repo):
    record(repo)
    (repo[1] / "stray.txt").write_text("not ours\n", encoding="utf-8")
    result, started = run(repo)
    assert result.returncode == 0, result.stderr
    assert tip(repo) == f"github-actions[bot]|{MESSAGE}|[dependabot skip]"
    assert git(repo[0], "show", "--name-only", "--format=", BRANCH) == METADATA
    assert STARTED in started


def test_nothing_new_means_no_commit_but_the_checks_still_start(repo):
    before = tip(repo)
    result, started = run(repo)
    assert result.returncode == 0, result.stderr
    assert tip(repo) == before
    assert "No new checksums" in result.stdout
    assert STARTED in started


def test_a_branch_that_moved_meanwhile_fails_and_starts_nothing(repo, tmp_path):
    other = tmp_path / "other"
    subprocess.run(["git", "clone", "-q", "-b", BRANCH, str(repo[0]), str(other)], check=True, capture_output=True)
    git(other, "-c", "user.name=x", "-c", "user.email=x@example.invalid", "commit", "-q", "--allow-empty", "-m", "m")
    git(other, "push", "-q")
    record(repo)
    result, started = run(repo)
    assert result.returncode != 0
    assert started == []


@pytest.mark.parametrize(
    "bad",
    [
        {"branch": "main"},
        {"branch": "feature/1-x"},
        {"message": "chore: record checksums"},
        {"message": "#96: feat: record checksums"},
        {"message": "#96: chore: x\nmore"},
        {"checks": "--repo=other/repo"},
        {"checks": "-x.yml"},
        {"checks": "a/b.yml"},
    ],
    ids=["main", "feature", "no-number", "not-chore", "two-lines", "option", "dash", "path"],
)
def test_a_bad_value_changes_nothing(repo, bad):
    before = tip(repo)
    record(repo)
    result, started = run(repo, **bad)
    assert result.returncode == 1
    assert "::error::" in result.stdout
    assert tip(repo) == before
    assert started == []


def test_the_result_is_written_on_the_pushed_commit_with_a_link_to_the_run(repo):
    record(repo)
    result, calls = run(repo, views="queued ,in_progress ,completed success")
    assert result.returncode == 0, result.stdout + result.stderr
    assert statuses(calls) == [(head(repo), "pending"), (head(repo), "pending"), (head(repo), "success")]
    assert f"target_url={RUN_URL}" in calls[-1]


def test_with_nothing_new_the_result_goes_on_the_branchs_commit(repo):
    result, calls = run(repo)
    assert result.returncode == 0, result.stdout + result.stderr
    assert statuses(calls)[-1] == (head(repo), "success")


def test_pending_is_written_before_the_checks_are_started(repo):
    _, calls = run(repo)
    assert calls.index(STARTED) > next(i for i, call in enumerate(calls) if "state=pending" in call)


@pytest.mark.parametrize(
    ("conclusion", "state"), [("failure", "failure"), ("timed_out", "failure"), ("cancelled", "error")]
)
def test_checks_that_did_not_pass_fail_the_step_and_say_so_on_the_commit(repo, conclusion, state):
    result, calls = run(repo, views=f"completed {conclusion}")
    assert result.returncode == 1
    assert statuses(calls)[-1] == (head(repo), state)


@pytest.mark.parametrize("stub", [{"refuse": "yes"}, {"never_appears": "yes"}], ids=["refused", "never-appears"])
def test_checks_that_never_ran_are_an_error_on_the_commit(repo, stub):
    result, calls = run(repo, **stub)
    assert result.returncode == 1
    assert "::error::" in result.stdout
    assert statuses(calls)[-1] == (head(repo), "error")
    assert not [call for call in calls if call.startswith("run view")]


def test_a_passing_hiccup_while_waiting_is_tried_again(repo):
    result, calls = run(repo, views="boom,boom,completed success")
    assert result.returncode == 0, result.stdout + result.stderr
    assert statuses(calls)[-1] == (head(repo), "success")


def test_a_result_that_cannot_be_read_is_an_error_not_a_pending_forever(repo):
    result, calls = run(repo, views="boom")
    assert result.returncode == 1
    assert statuses(calls)[-1] == (head(repo), "error")


def rerun_checkout(repo, tmp_path, start):
    """What a re-run of the job gets: a fresh shallow checkout of the commit the first attempt started from."""
    again = tmp_path / "again"
    subprocess.run(["git", "init", "-q", str(again)], check=True)
    git(again, "config", "core.autocrlf", "false")
    git(again, "remote", "add", "origin", repo[0].as_uri())
    git(again, "fetch", "-q", "--depth=1", "origin", start)
    git(again, "checkout", "-q", "--detach", "FETCH_HEAD")
    return repo[0], again, repo[2], repo[3]


def push_from_elsewhere(repo, tmp_path, text, parents_between=0):
    """Someone else moves the bot's branch, leaving the metadata with the given content."""
    other = tmp_path / "other"
    subprocess.run(["git", "clone", "-q", "-b", BRANCH, str(repo[0]), str(other)], check=True, capture_output=True)
    git(other, "config", "core.autocrlf", "false")
    identity = ["-c", "user.name=x", "-c", "user.email=x@example.invalid"]
    for _ in range(parents_between):
        git(other, *identity, "commit", "-q", "--allow-empty", "-m", "between")
    (other / METADATA).write_text(text, encoding="utf-8")
    git(other, *identity, "commit", "-q", "-am", "theirs")
    git(other, "push", "-q")


def test_a_rerun_finds_its_checksums_on_the_branch_and_reports_again(repo, tmp_path, monkeypatch):
    start = head(repo)
    record(repo)
    first, _ = run(repo, views="completed failure")
    assert first.returncode == 1
    recorded = head(repo)
    repo[3].unlink()
    Path(f"{repo[3]}.started").unlink()
    again = rerun_checkout(repo, tmp_path, start)
    record(again)
    # A later time, as on a runner: within the same second the second commit would be the first one again.
    monkeypatch.setenv("GIT_COMMITTER_DATE", "2030-01-01T00:00:00Z")
    result, calls = run(again)
    assert result.returncode == 0, result.stdout + result.stderr
    assert head(repo) == recorded
    assert "already on the branch" in result.stdout
    assert STARTED in calls
    assert statuses(calls)[-1] == (recorded, "success")


@pytest.mark.parametrize(
    ("text", "between"), [("theirs\n", 0), ("new\n", 1)], ids=["other-content", "more-than-one-commit"]
)
def test_a_branch_that_holds_something_else_is_left_alone(repo, tmp_path, text, between):
    push_from_elsewhere(repo, tmp_path, text, between)
    before = head(repo)
    record(repo)
    result, calls = run(repo)
    assert result.returncode == 1
    assert "::error::" in result.stdout
    assert head(repo) == before
    assert calls == []


def test_checks_that_already_passed_on_the_commit_are_reported_without_another_run(repo):
    result, calls = run(repo, passed="11")
    assert result.returncode == 0, result.stdout + result.stderr
    assert STARTED not in calls
    assert statuses(calls) == [(head(repo), "success")]
    assert "target_url=https://example.invalid/Owner/App/actions/runs/11" in calls[-1]
    # The whole question, as asked: the stub answers anything, the real gh refuses a stray word.
    assert calls[0] == (
        f"run list --workflow push-ci.yml --branch {BRANCH} --event workflow_dispatch --commit {head(repo)} "
        "--limit 20 --json databaseId,status,conclusion "
        '--jq .[0] | select(.status == "completed" and .conclusion == "success") | .databaseId'
    )
