"""Inputs of kotlin-record-checksums.yml are refused before anything is built, not after 40 minutes."""
import json
from pathlib import Path

import pytest
import validate
import yaml

WORKFLOW = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "kotlin-record-checksums.yml"
MODULE = "kotlin-record-checksums"
GOOD = {
    "linux-tasks": '["build", "detekt"]',
    "windows-tasks": '[":desktop:test"]',
    "android-task": ":app-instrumented:connectedDebugAndroidTest",
    "android-instrumentation-arguments": "grantViaPicker=1 annotation=a.b.Missing",
    "commit-message": "#96: chore: record checksums",
    "checks-workflow": "push-ci.yml",
}


def check(**overrides):
    return validate.validate(MODULE, json.dumps({**GOOD, **{k.replace("_", "-"): v for k, v in overrides.items()}}))


def test_good_values_are_accepted():
    assert check() == []


def test_the_optional_ones_may_be_empty():
    assert check(android_task="", android_instrumentation_arguments="") == []


def test_the_workflows_defaults_are_accepted():
    declared = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))[True]["workflow_call"]["inputs"]
    defaults = {name: entry["default"] for name, entry in declared.items() if name in GOOD and "default" in entry}
    assert validate.validate(MODULE, json.dumps({**GOOD, **defaults})) == []


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("linux-tasks", "[]"),
        ("linux-tasks", "build"),
        ("linux-tasks", '["--init-script=x"]'),
        ("windows-tasks", '["a b"]'),
        ("windows-tasks", "[1]"),
        ("android-task", "--offline"),
        ("android-task", "a b"),
        ("android-task", "task\n"),
        ("android-instrumentation-arguments", "novalue"),
        ("android-instrumentation-arguments", "a=$(id)"),
        ("android-instrumentation-arguments", "a=1;b=2"),
        ("commit-message", "record checksums"),
        ("commit-message", "#96: feat: record checksums"),
        ("commit-message", "#96: chore: "),
        ("commit-message", "#96: chore: x\nmore"),
        ("commit-message", "#96: chore: x\n"),
        ("checks-workflow", "-x.yml"),
        ("checks-workflow", "a/b.yml"),
        ("checks-workflow", "push-ci"),
    ],
)
def test_a_bad_value_is_refused_and_named(name, value):
    errors = validate.validate(MODULE, json.dumps({**GOOD, name: value}))
    assert len(errors) == 1
    assert errors[0].startswith(f"::error::{name}: ")


def test_the_first_job_checks_them_before_anything_else():
    first = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]["config"]["steps"][0]
    assert first["uses"] == "TomasGC/Condor/.github/actions/validate-inputs@main"
    assert first["with"] == {"module": MODULE, "values": "${{ toJSON(inputs) }}"}
