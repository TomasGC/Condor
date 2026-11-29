"""Reads a project's .github/condor.yml, refuses anything it does not understand and outputs it as JSON.

The file says what a project needs; this module knows nothing about any project or tool.
"""
import json
import os
import re
import sys
from pathlib import Path, PurePosixPath

import yaml

SETTINGS_FILE = ".github/condor.yml"
JOBS = ("unit", "integration-mock", "integration-real", "coverage", "android", "windows", "linux")
TOOL_NAME = re.compile(r"[A-Za-z0-9._-]+")
VARIABLE_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
# Set by the runner or by Condor itself. Compared in upper case: Windows ignores the case of a variable name.
RESERVED_NAMES = frozenset({"PATH", "FIXTURES_DIR", "REQUIRE_FIXTURES"})
RESERVED_PREFIXES = ("GITHUB_", "RUNNER_")


class SettingsError(Exception):
    """The file cannot be used; the message names the place and the rule."""


class _UniqueKeyLoader(yaml.SafeLoader):
    """A key given twice is refused: the plain loader would silently keep the last one."""


def _unique_mapping(loader, node):
    keys = [loader.construct_object(key, deep=True) for key, _ in node.value]
    for position, key in enumerate(keys):
        if key in keys[:position]:
            raise SettingsError(f"key '{key}' is given twice (line {node.value[position][0].start_mark.line + 1})")
    return loader.construct_mapping(node, deep=True)


_UniqueKeyLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _unique_mapping)


def load(root: Path) -> dict:
    """The settings of the project at `root`; no file, or an empty one, means no tools and no variables."""
    path = root / SETTINGS_FILE
    document = _parse(path.read_text(encoding="utf-8")) if path.is_file() else None
    top = _mapping(document, "the file", ("tools", "env"))
    return {"tools": _tools(top.get("tools"), root), "env": _env(top.get("env"))}


def _parse(text: str):
    try:
        return yaml.load(text, Loader=_UniqueKeyLoader)  # nosec B506: a SafeLoader subclass
    except yaml.YAMLError as error:
        raise SettingsError("not valid YAML: " + " ".join(str(error).split())) from error


def _mapping(value, where: str, allowed=None) -> dict:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise SettingsError(f"{where} must be a mapping")
    for key in value:
        if allowed is not None and key not in allowed:
            raise SettingsError(f"{where} has an unknown key '{key}'; known: {', '.join(allowed)}")
    return value


def _tools(value, root: Path) -> list:
    tools = []
    for name, entry in _mapping(value, "tools").items():
        if not isinstance(name, str) or not TOOL_NAME.fullmatch(name):
            raise SettingsError(f"tool name '{name}' may hold letters, digits, '.', '_' and '-' only")
        where = f"tools.{name}"
        fields = _mapping(entry, where, ("jobs", "script"))
        tools.append(
            {"name": name, "script": _script(fields.get("script"), where, root), "jobs": _jobs(fields.get("jobs"), where)}
        )
    return tools


def _jobs(value, where: str) -> list:
    if not isinstance(value, list) or not value:
        raise SettingsError(f"{where}.jobs must be a non-empty list of job names")
    for position, job in enumerate(value):
        _known_job(job, where + ".jobs")
        if job in value[:position]:
            raise SettingsError(f"{where}.jobs names '{job}' twice")
    return value


def _known_job(job, where: str) -> None:
    if job not in JOBS:
        raise SettingsError(f"{where}: unknown job '{job}'; known: {', '.join(JOBS)}")


def _script(value, where: str, root: Path) -> str:
    rule = f"{where}.script must be the path of a file of the project, relative, with forward slashes and no '..'"
    if not isinstance(value, str) or not value or any(character in value for character in "\\:\t\r\n\0"):
        raise SettingsError(f"{rule}: {value!r}")
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts:
        raise SettingsError(f"{rule}: '{value}'")
    file = root / path
    if not file.is_file() or not file.resolve().is_relative_to(root.resolve()):
        raise SettingsError(f"{rule}: '{value}' is not such a file")
    return value


def _env(value) -> dict:
    env = {}
    for job, variables in _mapping(value, "env").items():
        _known_job(job, "env")
        env[job] = {
            _variable_name(name, job): _variable_value(text, f"env.{job}.{name}")
            for name, text in _mapping(variables, f"env.{job}").items()
        }
    return env


def _variable_name(name, job: str) -> str:
    if not isinstance(name, str) or not VARIABLE_NAME.fullmatch(name):
        raise SettingsError(f"env.{job}: '{name}' is not a variable name")
    if name.upper() in RESERVED_NAMES or name.upper().startswith(RESERVED_PREFIXES):
        raise SettingsError(f"env.{job}: '{name}' is reserved by the runner or by Condor")
    return name


def _variable_value(value, where: str) -> str:
    if not isinstance(value, str) or any(character in value for character in "\r\n\0"):
        raise SettingsError(f"{where} must be one line of text (quote numbers and booleans)")
    return value


def main() -> int:
    try:
        settings = load(Path(os.environ.get("CONDOR_DIRECTORY") or "."))
    except SettingsError as error:
        print(f"::error::{SETTINGS_FILE}: " + " ".join(str(error).split()))
        return 1
    print("Project settings (never put a secret in the file, it is printed here):")
    print(json.dumps(settings, indent=2))
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8", newline="\n") as output:
        output.write("settings=" + json.dumps(settings) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
