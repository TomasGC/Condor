"""Bot branches: who gets the fixtures, what records the checksums and with which rights."""
import re
from pathlib import Path

import pytest
import yaml

GITHUB = Path(__file__).resolve().parents[2] / ".github"
WORKFLOWS = GITHUB / "workflows"
RECORD = "kotlin-record-checksums.yml"
CONDOR = "TomasGC/Condor/.github/actions/"
FIXTURE_JOBS = [
    "unit-tests",
    "integration-mock",
    "integration-real",
    "coverage",
    "e2e-android",
    "e2e-windows",
    "e2e-linux",
]


def load(name):
    return yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))


def action(name):
    return yaml.safe_load((GITHUB / "actions" / name / "action.yml").read_text(encoding="utf-8"))


@pytest.mark.parametrize("job", FIXTURE_JOBS)
def test_every_test_job_gets_the_fixtures_settings_from_the_config_job(job):
    caller = load("kotlin-push-ci.yml")["jobs"][job]["with"]
    assert caller["fixtures-repo"] == "${{ needs.config.outputs.fixtures-repo }}"
    assert caller["fixtures-environment"] == "${{ needs.config.outputs.fixtures-environment }}"
    assert caller["require-fixtures"] == "${{ needs.config.outputs.require-fixtures == 'true' }}"


def test_the_config_job_outputs_what_its_step_decided():
    outputs = load("kotlin-push-ci.yml")["jobs"]["config"]["outputs"]
    assert outputs["fixtures-repo"] == "${{ steps.fixtures.outputs.repository }}"
    assert outputs["fixtures-environment"] == "${{ steps.fixtures.outputs.environment }}"
    assert outputs["require-fixtures"] == "${{ steps.fixtures.outputs.require }}"


def record_jobs():
    return load(RECORD)["jobs"]


def record_steps(job="record"):
    return record_jobs()[job]["steps"]


def test_the_workflow_starts_with_no_rights():
    assert load(RECORD)["permissions"] == {}


@pytest.mark.parametrize("job", ["config", "record", "commit"])
def test_every_job_runs_on_a_bot_branch_only(job):
    assert record_jobs()[job]["if"] == "startsWith(github.ref_name, 'dependabot/')"


@pytest.mark.parametrize("job", ["config", "record"])
def test_the_jobs_before_the_commit_can_only_read(job):
    assert record_jobs()[job]["permissions"] == {"contents": "read"}


def test_the_job_that_builds_keeps_no_token_in_the_checkout():
    checkout = record_steps()[0]
    assert checkout["uses"].startswith("actions/checkout@")
    assert checkout["with"] == {"persist-credentials": False}


def test_nothing_in_the_workflow_reads_a_secret():
    assert "secrets." not in (WORKFLOWS / RECORD).read_text(encoding="utf-8")


def test_linux_and_windows_both_record_from_an_empty_cache():
    job = record_jobs()["record"]
    assert [entry["name"] for entry in job["strategy"]["matrix"]["include"]] == ["linux", "windows"]
    setup = [step for step in job["steps"] if "setup-gradle" in step.get("uses", "")]
    assert [step["with"] for step in setup] == [{"cache-disabled": True}]


def test_the_projects_commands_record_checksums():
    steps = [s for s in record_steps() if "run-gradle-tasks" in s.get("uses", "")]
    assert [s["with"] for s in steps] == [{"tasks": "${{ matrix.tasks }}", "write-checksums": "true"}]


def test_the_emulator_runs_on_linux_when_an_android_task_is_named():
    wanted = "matrix.name == 'linux' && inputs.android-task != ''"
    emulator = [s for s in record_steps() if "start-emulator" in s.get("uses", "")]
    assert [s["if"] for s in emulator] == [wanted]
    tests = [s for s in record_steps() if "--write-verification-metadata sha256" in s.get("run", "")]
    assert [s["if"] for s in tests] == [wanted]
    assert "${{" not in tests[0]["run"]


# GitHub allows a re-run for 30 days; the commit job needs the recorded files then.
def test_the_recorded_files_are_kept_as_long_as_a_job_can_be_run_again():
    upload = [s for s in record_steps() if "upload-artifact" in s.get("uses", "")]
    assert [s["with"]["retention-days"] for s in upload] == [30]


def test_the_job_that_commits_runs_no_build():
    job = record_jobs()["commit"]
    assert job["needs"] == "record"
    assert job["permissions"] == {"contents": "write", "actions": "write", "statuses": "write"}
    assert job["timeout-minutes"] >= 90  # it waits for the checks it starts
    assert [step.get("uses", "") for step in job["steps"]] == [
        "actions/checkout@v4",
        "actions/download-artifact@v4",
        CONDOR + "merge-checksums@main",
        CONDOR + "commit-checksums@main",
    ]


@pytest.mark.parametrize("name", ["merge-checksums", "commit-checksums", "start-emulator"])
def test_no_value_becomes_script_text_in_the_new_actions(name):
    for step in action(name)["runs"]["steps"]:
        assert "${{ inputs." not in step.get("run", "")


@pytest.mark.parametrize("workflow", ["kotlin-env-android.yml", RECORD])
def test_the_emulator_is_started_by_one_action(workflow):
    text = (WORKFLOWS / workflow).read_text(encoding="utf-8")
    assert CONDOR + "start-emulator@main" in text
    assert "avdmanager" not in text


def guarded(secret):
    return "${{ !startsWith(github.ref_name, 'dependabot/') && secrets." + secret + " || '' }}"


# A job receives every secret it mentions, used or not: on a bot branch the called job must be handed nothing.
@pytest.mark.parametrize("job", FIXTURE_JOBS)
def test_no_test_job_is_handed_a_secret_on_a_bot_branch(job):
    wanted = {"FIXTURES_DEPLOY_KEY": guarded("FIXTURES_DEPLOY_KEY")}
    if job == "coverage":
        wanted["COVERAGE_GIST_ID"] = guarded("COVERAGE_GIST_ID")
    assert load("kotlin-push-ci.yml")["jobs"][job]["secrets"] == wanted


@pytest.mark.parametrize(
    "workflow", ["kotlin-gradle-tier.yml", "kotlin-coverage.yml", "kotlin-env-android.yml", "kotlin-env-desktop.yml"]
)
def test_each_test_workflow_declares_the_secrets_it_reads(workflow):
    text = (WORKFLOWS / workflow).read_text(encoding="utf-8")
    read = set(re.findall(r"secrets\.([A-Z_]+)", text)) - {"GITHUB_TOKEN"}
    declared = load(workflow)[True]["workflow_call"]["secrets"]
    assert set(declared) == read
    assert all(entry == {"required": False} for entry in declared.values())


def test_the_merge_action_says_how_many_it_added():
    manifest = action("merge-checksums")
    assert manifest["outputs"]["added"]["value"] == "${{ steps.merge.outputs.added }}"
    assert manifest["runs"]["steps"][0]["id"] == "merge"


def test_condor_records_merges_and_verifies_on_linux_and_windows():
    jobs = load("condor-test-record-checksums.yml")["jobs"]
    for job in ("record", "verify"):
        assert jobs[job]["strategy"]["matrix"]["os"] == ["ubuntu-latest", "windows-latest"]
    used = [step.get("uses", "") for job in jobs.values() for step in job["steps"]]
    assert "./.github/actions/run-gradle-tasks" in used
    assert used.count("./.github/actions/merge-checksums") == 2
    assert not [u for u in used if u.startswith("TomasGC/Condor/")]
