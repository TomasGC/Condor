"""The commit step against a real git repository and remote, with a stub gh."""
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
STARTED = f"[workflow][run][push-ci.yml][--ref][{BRANCH}]"
STUB_GH = """#!/usr/bin/env bash
printf '[%s]' "$@" >> "$GH_LOG"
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


def run(repo, branch=BRANCH, message=MESSAGE, checks="push-ci.yml"):
    _, work, stub, log = repo
    env = {
        **os.environ,
        "PATH": f"{stub}{os.pathsep}{os.environ['PATH']}",
        "GH_LOG": log.as_posix(),
        "CONDOR_BRANCH": branch,
        "CONDOR_MESSAGE": message,
        "CONDOR_CHECKS_WORKFLOW": checks,
    }
    result = subprocess.run(
        [shutil.which("bash"), SCRIPT.as_posix()], cwd=work, env=env, capture_output=True, text=True, check=False
    )
    return result, log.read_text(encoding="utf-8") if log.exists() else ""


def tip(repo):
    return git(repo[0], "log", "-1", "--format=%an|%s|%b", BRANCH)


def record(repo, text="new\n"):
    (repo[1] / METADATA).write_text(text, encoding="utf-8")


def test_new_checksums_are_committed_pushed_and_the_checks_started(repo):
    record(repo)
    (repo[1] / "stray.txt").write_text("not ours\n", encoding="utf-8")
    result, started = run(repo)
    assert result.returncode == 0, result.stderr
    assert tip(repo) == f"github-actions[bot]|{MESSAGE}|[dependabot skip]"
    assert git(repo[0], "show", "--name-only", "--format=", BRANCH) == METADATA
    assert started == STARTED


def test_nothing_new_means_no_commit_but_the_checks_still_start(repo):
    before = tip(repo)
    result, started = run(repo)
    assert result.returncode == 0, result.stderr
    assert tip(repo) == before
    assert "No new checksums" in result.stdout
    assert started == STARTED


def test_a_branch_that_moved_meanwhile_fails_and_starts_nothing(repo, tmp_path):
    other = tmp_path / "other"
    subprocess.run(["git", "clone", "-q", "-b", BRANCH, str(repo[0]), str(other)], check=True, capture_output=True)
    git(other, "-c", "user.name=x", "-c", "user.email=x@example.invalid", "commit", "-q", "--allow-empty", "-m", "m")
    git(other, "push", "-q")
    record(repo)
    result, started = run(repo)
    assert result.returncode != 0
    assert started == ""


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
    assert started == ""
