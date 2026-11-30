"""Which private-fixtures settings the test jobs get: the project's own, except on a bot branch, which gets none."""
import os
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

WORKFLOW = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "kotlin-push-ci.yml"


def fixtures_step():
    steps = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]["config"]["steps"]
    found = [step for step in steps if step.get("id") == "fixtures"]
    assert len(found) == 1, "the config job needs one step with id 'fixtures'"
    return found[0]


def run(tmp_path, branch, repo="Owner/App-fixtures", environment="fixtures", require="true"):
    step = fixtures_step()
    output, summary = tmp_path / "output", tmp_path / "summary"
    env = {
        **os.environ,
        "BRANCH": branch,
        "REPOSITORY": repo,
        "ENVIRONMENT": environment,
        "REQUIRE": require,
        "GITHUB_OUTPUT": output.as_posix(),
        "GITHUB_STEP_SUMMARY": summary.as_posix(),
    }
    result = subprocess.run(
        [shutil.which("bash"), "-c", step["run"]], env=env, capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
    outputs = dict(line.split("=", 1) for line in output.read_text(encoding="utf-8").splitlines())
    said = result.stdout + (summary.read_text(encoding="utf-8") if summary.exists() else "")
    return outputs, said


@pytest.mark.parametrize("branch", ["feature/1-x", "bugfix/2-y", "main", "feature/3-dependabot/z"])
def test_any_other_branch_keeps_the_projects_settings(tmp_path, branch):
    outputs, said = run(tmp_path, branch)
    assert outputs == {"repository": "Owner/App-fixtures", "environment": "fixtures", "require": "true"}
    assert said == ""


def test_a_bot_branch_gets_no_repository_environment_or_requirement_and_says_so(tmp_path):
    outputs, said = run(tmp_path, "dependabot/gradle/junit-6.2.0")
    assert outputs == {"repository": "", "environment": "", "require": "false"}
    assert "::notice" in said
    assert "tests that need the private fixtures are skipped" in said


def test_a_bot_branch_of_a_project_without_fixtures_says_nothing(tmp_path):
    outputs, said = run(tmp_path, "dependabot/gradle/junit-6.2.0", repo="", environment="", require="false")
    assert outputs == {"repository": "", "environment": "", "require": "false"}
    assert said == ""


def test_the_step_takes_its_values_through_the_environment_only():
    step = fixtures_step()
    assert "${{" not in step["run"]
    assert step["env"] == {
        "BRANCH": "${{ github.ref_name }}",
        "REPOSITORY": "${{ inputs.fixtures-repo }}",
        "ENVIRONMENT": "${{ inputs.fixtures-environment }}",
        "REQUIRE": "${{ inputs.require-fixtures }}",
    }
