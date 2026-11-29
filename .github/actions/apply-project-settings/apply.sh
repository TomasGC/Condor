#!/usr/bin/env bash
# Writes the job's variables, then runs its tool scripts in order, stopping at the first failure.
set -uo pipefail

if ! tools="$(python "$(dirname "$0")/apply_settings.py")"; then
  echo "::error::The project settings could not be applied; see the message above"
  exit 1
fi

# The list is read on its own file descriptor, so a tool that reads its input cannot swallow it.
while IFS=$'\t' read -r name script <&3; do
  [ -n "$name" ] || continue
  echo "::group::Tool $name ($script)"
  if ! bash "$script" </dev/null 3<&-; then
    echo "::endgroup::"
    echo "::error::tool $name failed: $script"
    exit 1
  fi
  echo "::endgroup::"
done 3<<<"$tools"
