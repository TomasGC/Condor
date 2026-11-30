"""The large-files check of kotlin-validation.yml, run on a project folder as the shell script the workflow holds."""
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

WORKFLOW = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "kotlin-validation.yml"
OVER = b"x" * (600 * 1024)


def check(project, name):
    path = project / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(OVER)
    script = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]["large-files"]["steps"][1]["run"]
    return subprocess.run(
        [shutil.which("bash"), "-c", script], cwd=project, capture_output=True, text=True, check=False
    )


def test_gradles_checksum_file_may_be_large(tmp_path):
    result = check(tmp_path, "gradle/verification-metadata.xml")
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize(
    "name",
    [
        "app/src/big.bin",
        "verification-metadata.xml",
        "app/gradle/verification-metadata.xml",
        "gradle/other.xml",
    ],
)
def test_any_other_large_file_is_refused(tmp_path, name):
    result = check(tmp_path, name)
    assert result.returncode == 1
    assert "Large files detected" in result.stdout
