"""The merge action's shell step: the candidate list reaches the script as separate files."""
import os
import shutil
import subprocess
from pathlib import Path

import yaml

ACTION = Path(__file__).resolve().parents[2] / ".github" / "actions" / "merge-checksums"
EMPTY = "<verification-metadata><components/></verification-metadata>"


def run(tmp_path, candidates):
    step = yaml.safe_load((ACTION / "action.yml").read_text(encoding="utf-8"))["runs"]["steps"][0]
    stub = tmp_path / "python3"
    stub.write_text('#!/usr/bin/env bash\nshift\nprintf "[%s]" "$@"\n', encoding="utf-8", newline="\n")
    stub.chmod(0o755)
    env = {
        **os.environ,
        "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}",
        "CONDOR_BASE": "base.xml",
        "CONDOR_CANDIDATES": candidates,
        "ACTION_PATH": ACTION.as_posix(),
    }
    return subprocess.run(
        [shutil.which("bash"), "-eo", "pipefail", "-c", step["run"]],
        env=env, capture_output=True, text=True, check=False,
    )


def test_one_file_per_line_or_space(tmp_path):
    result = run(tmp_path, "/t/linux/m.xml\n/t/windows/m.xml\n")
    assert result.returncode == 0, result.stderr
    assert result.stdout == "[base.xml][/t/linux/m.xml][/t/windows/m.xml]"
