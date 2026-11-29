"""One job's part of the project settings: its variables go to GITHUB_ENV, its tools are listed for apply.sh.

Standard library only: it runs in every test job, on Linux and Windows.
"""
import json
import os
import sys

JOBS = ("unit", "integration-mock", "integration-real", "coverage", "android", "windows", "linux")


def main() -> int:
    # Line feeds only: on Windows a carriage return would end up in the script path bash reads.
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    job = os.environ["CONDOR_JOB"]
    try:
        settings = json.loads(os.environ.get("CONDOR_SETTINGS") or "{}")
    except json.JSONDecodeError as error:
        print(f"::error::project-settings is not JSON: {error.msg}", file=sys.stderr)
        return 1
    if job not in JOBS:
        print(f"::error::unknown job '{job}'; known: {', '.join(JOBS)}", file=sys.stderr)
        return 1
    variables = (settings.get("env") or {}).get(job) or {}
    if variables:
        with open(os.environ["GITHUB_ENV"], "a", encoding="utf-8", newline="\n") as env_file:
            env_file.writelines(f"{name}={value}\n" for name, value in variables.items())
        print(f"Variables for {job}: {', '.join(variables)}", file=sys.stderr)
    for tool in settings.get("tools") or []:
        if job in tool["jobs"]:
            print(f"{tool['name']}\t{tool['script']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
