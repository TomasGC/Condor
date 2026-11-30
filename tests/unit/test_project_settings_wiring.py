"""Every Kotlin test job gets the project's settings, applies its own part, and waits for them to be read."""
from pathlib import Path

import pytest
import read_settings
import yaml

GITHUB = Path(__file__).resolve().parents[2] / ".github"
WORKFLOWS = GITHUB / "workflows"
OUTPUT = "${{ needs.config.outputs.settings }}"
SAME_SKIP = (
    "needs.detect-changes.outputs.docs-only != 'true' && "
    "(inputs.skip-on-no-changes == false || needs.detect-changes.outputs.kotlin == 'true')"
)

# job of kotlin-push-ci.yml -> the job name it hands to its reusable workflow (None: the workflow knows its own).
CALLERS = {
    "unit-tests": "unit",
    "integration-mock": "integration-mock",
    "integration-real": "integration-real",
    "coverage": None,
    "e2e-android": None,
    "e2e-windows": None,
    "e2e-linux": None,
}

# reusable workflow -> (its test job, the job name it applies)
APPLIERS = {
    "kotlin-gradle-tier.yml": ("tests", "${{ inputs.job-name }}"),
    "kotlin-coverage.yml": ("coverage", "coverage"),
    "kotlin-env-android.yml": ("instrumented", "android"),
    "kotlin-env-desktop.yml": ("e2e", "${{ inputs.os }}"),
}


def load(name):
    return yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))


def jobs():
    return load("kotlin-push-ci.yml")["jobs"]


def position(steps, found):
    matches = [index for index, step in enumerate(steps) if found(step)]
    assert matches, "step not found"
    return matches[0]


def test_the_config_job_reads_the_settings_of_the_checked_out_project():
    config = jobs()["config"]
    assert config["needs"] == "detect-changes"
    assert config["if"] == SAME_SKIP
    uses = [step.get("uses", "") for step in config["steps"]]
    assert uses == ["actions/checkout@v4", "TomasGC/Condor/.github/actions/read-project-settings@main", ""]
    assert config["outputs"]["settings"] == "${{ steps.read.outputs.settings }}"
    assert config["steps"][1]["id"] == "read"


@pytest.mark.parametrize(("job", "job_name"), CALLERS.items())
def test_each_test_job_waits_for_the_settings_and_receives_them(job, job_name):
    caller = jobs()[job]
    assert "config" in caller["needs"]
    assert caller["with"]["project-settings"] == OUTPUT
    assert caller["with"].get("job-name") == job_name


@pytest.mark.parametrize(("workflow", "expected"), APPLIERS.items())
def test_each_test_workflow_applies_its_part_after_checkout_and_before_the_fixtures_key(workflow, expected):
    job, job_name = expected
    document = load(workflow)
    declared = document[True]["workflow_call"]["inputs"]["project-settings"]
    assert (declared["type"], declared["default"]) == ("string", "{}")

    steps = document["jobs"][job]["steps"]
    apply = position(steps, lambda s: s.get("uses", "").endswith("actions/apply-project-settings@main"))
    assert steps[apply]["with"] == {"settings": "${{ inputs.project-settings }}", "job": job_name}
    assert position(steps, lambda s: s.get("uses") == "actions/checkout@v4") < apply
    assert apply < position(steps, lambda s: "actions/fetch-fixtures@" in s.get("uses", ""))
    assert "secrets." not in str(steps[apply])


def test_the_job_names_the_workflows_use_are_the_ones_the_file_accepts():
    used = {name for name in CALLERS.values() if name} | {"coverage", "android", "windows", "linux"}
    assert used == set(read_settings.JOBS)


def test_both_actions_know_the_same_job_names():
    import apply_settings

    assert apply_settings.JOBS == read_settings.JOBS


def test_condor_installs_no_tool_of_its_own():
    assert not (GITHUB / "actions" / "install-ffmpeg").exists()
    offenders = [path.name for path in WORKFLOWS.glob("*.yml") if "ffmpeg" in path.read_text(encoding="utf-8")]
    assert offenders == []


@pytest.mark.parametrize("workflow", ["kotlin-push-ci.yml", *APPLIERS])
def test_the_settings_never_reach_a_shell_script_as_text(workflow):
    for job in load(workflow)["jobs"].values():
        for step in job.get("steps", []):
            script = step.get("run", "")
            assert "project-settings" not in script and "config.outputs" not in script
