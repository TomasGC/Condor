"""The branch-name check of kotlin-validation.yml, run as the shell script the workflow holds."""
import os
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

WORKFLOW = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "kotlin-validation.yml"


def name_step():
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]["branch-name"]["steps"][0]


def check(branch):
    # A runner substitutes an expression left in the script; the test does the same.
    script = name_step()["run"].replace("${{ github.ref_name }}", branch)
    env = {**os.environ, "BRANCH": branch}
    return subprocess.run([shutil.which("bash"), "-c", script], env=env, capture_output=True, text=True, check=False)


@pytest.mark.parametrize(
    "branch",
    [
        "feature/28-dependabot",
        "bugfix/9-crash_on_start",
        "dependabot/gradle/androidx.core-core-ktx-1.19.0",
        "dependabot/gradle/gradle-8cbf5f1c2a",
        "dependabot/github_actions/actions/checkout-5",
    ],
)
def test_an_accepted_branch(branch):
    result = check(branch)
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize(
    "branch",
    [
        "main",
        "feature/no-number",
        "chore/28-x",
        "dependabot",
        "dependabot/gradle",
        "dependabot/gradle/",
        "renovate/gradle/x-1",
        "feature/28-x/dependabot/gradle/y",
        "my-dependabot/gradle/y",
    ],
)
def test_a_refused_branch(branch):
    result = check(branch)
    assert result.returncode == 1
    assert "Invalid branch name" in result.stdout


def test_the_branch_name_never_becomes_script_text():
    step = name_step()
    assert "${{" not in step["run"]
    assert step["env"] == {"BRANCH": "${{ github.ref_name }}"}
