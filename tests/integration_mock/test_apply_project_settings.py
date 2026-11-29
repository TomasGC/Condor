"""Applying the settings in a job, with a real bash: variables for the later steps, then the job's tool scripts."""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

APPLY_SH = Path(__file__).resolve().parents[2] / ".github" / "actions" / "apply-project-settings" / "apply.sh"


@pytest.fixture(scope="module", autouse=True)
def need_bash():
    missing = [tool for tool in ("bash", "python") if shutil.which(tool) is None]
    if missing and os.environ.get("CI"):
        pytest.fail(f"{missing} must be installed on the runner: the tier would otherwise be skipped silently")
    if missing:
        pytest.skip(f"{missing} not installed")


def script(project, name, body):
    path = project / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body + "\n", encoding="utf-8", newline="\n")
    return name


def tool(project, name, jobs, body=None):
    path = script(project, f".github/tools/{name}.sh", body or f"echo {name} >> calls.log")
    return {"name": name, "script": path, "jobs": jobs}


def apply(project, settings, job):
    env_file = project / "github_env"
    env = {
        **os.environ,
        "CONDOR_SETTINGS": settings if isinstance(settings, str) else json.dumps(settings),
        "CONDOR_JOB": job,
        "GITHUB_ENV": env_file.as_posix(),
    }
    result = subprocess.run(
        [shutil.which("bash"), APPLY_SH.as_posix()],
        cwd=project, env=env, capture_output=True, text=True, encoding="utf-8", check=False,
    )
    calls = project / "calls.log"
    written = env_file.read_bytes() if env_file.exists() else b""
    return result, calls.read_text(encoding="utf-8").split() if calls.exists() else [], written


@pytest.mark.parametrize("settings", ["", "{}", '{"tools": [], "env": {}}'])
def test_nothing_to_apply_does_nothing(tmp_path, settings):
    result, calls, written = apply(tmp_path, settings, "unit")
    assert result.returncode == 0, result.stdout + result.stderr
    assert calls == []
    assert written == b""


def test_only_the_tools_of_this_job_run_in_the_order_given(tmp_path):
    settings = {
        "tools": [
            tool(tmp_path, "second-by-name", ["unit"]),
            tool(tmp_path, "elsewhere", ["linux"]),
            tool(tmp_path, "first-by-name", ["linux", "unit"]),
        ],
        "env": {},
    }
    result, calls, _ = apply(tmp_path, settings, "unit")
    assert result.returncode == 0, result.stdout + result.stderr
    assert calls == ["second-by-name", "first-by-name"]


def test_only_the_variables_of_this_job_are_written_and_literally(tmp_path):
    odd = "a b 'c' \"d\" $HOME `x` <<EOF é"
    settings = {"tools": [], "env": {"unit": {"A": odd, "B": ""}, "linux": {"C": "c"}}}
    result, _, written = apply(tmp_path, settings, "unit")
    assert result.returncode == 0, result.stdout + result.stderr
    assert written == f"A={odd}\nB=\n".encode()


def test_a_failing_tool_is_named_and_stops_the_job(tmp_path):
    settings = {
        "tools": [tool(tmp_path, "breaks", ["unit"], "exit 7"), tool(tmp_path, "never", ["unit"])],
        "env": {},
    }
    result, calls, _ = apply(tmp_path, settings, "unit")
    assert result.returncode == 1
    assert calls == []
    assert "::error::tool breaks failed" in result.stdout


def test_a_script_path_with_a_space_stays_one_argument(tmp_path):
    path = script(tmp_path, ".github/tools/my tool.sh", "echo ran >> calls.log")
    result, calls, _ = apply(tmp_path, {"tools": [{"name": "t", "script": path, "jobs": ["unit"]}], "env": {}}, "unit")
    assert result.returncode == 0, result.stdout + result.stderr
    assert calls == ["ran"]


def test_a_tool_does_not_eat_the_list_of_the_next_ones(tmp_path):
    settings = {"tools": [tool(tmp_path, "reads", ["unit"], "cat > /dev/null"), tool(tmp_path, "after", ["unit"])], "env": {}}
    result, calls, _ = apply(tmp_path, settings, "unit")
    assert result.returncode == 0, result.stdout + result.stderr
    assert calls == ["after"]


@pytest.mark.parametrize(("settings", "job"), [("not json", "unit"), ("{}", "e2e")])
def test_unreadable_settings_or_an_unknown_job_fail(tmp_path, settings, job):
    result, calls, written = apply(tmp_path, settings, job)
    assert result.returncode == 1
    assert "::error::" in result.stdout
    assert calls == [] and written == b""
