#!/usr/bin/env bash
# Commits the verification metadata to a bot's branch, if it changed, then hands over to start-checks.sh: a push made
# with the workflow token starts no checks by itself. A re-run of the job starts from the same commit, so it finds
# its checksums already on the branch and goes on from there. Values reach this script through the environment only.
set -euo pipefail

readonly METADATA="gradle/verification-metadata.xml"
readonly AUTHOR="github-actions[bot]"
readonly EMAIL="41898282+github-actions[bot]@users.noreply.github.com"
# Lets Dependabot rebase over this commit; its next push records again.
readonly SKIP_NOTE="[dependabot skip]"

fail() {
  echo "::error::$1"
  exit 1
}

[[ "$CONDOR_BRANCH" == dependabot/* ]] || fail "branch: checksums are committed to dependabot/ branches only"
[[ "$CONDOR_MESSAGE" =~ ^#[0-9]+:\ chore:\ [^[:cntrl:]]+$ ]] ||
  fail "commit-message: must be one line like '#123: chore: record checksums'"
[[ "$CONDOR_CHECKS_WORKFLOW" =~ ^[A-Za-z0-9_][A-Za-z0-9_.-]*\.ya?ml$ ]] ||
  fail "checks-workflow: must be the file name of a workflow, e.g. push-ci.yml"

if git diff --quiet -- "$METADATA"; then
  echo "No new checksums: nothing to commit"
else
  start="$(git rev-parse HEAD)"
  git -c "user.name=$AUTHOR" -c "user.email=$EMAIL" commit --quiet \
    --message "$CONDOR_MESSAGE" --message "$SKIP_NOTE" -- "$METADATA"
  if ! git push --quiet origin "HEAD:refs/heads/$CONDOR_BRANCH"; then
    # Accepted only if the branch is one commit past the start and holds exactly what was about to be pushed.
    git fetch --quiet origin "$CONDOR_BRANCH"
    [[ "$(git rev-parse FETCH_HEAD^)" == "$start" &&
      "$(git rev-parse "FETCH_HEAD^{tree}")" == "$(git rev-parse "HEAD^{tree}")" ]] ||
      fail "branch: it holds something else than when this run started"
    git checkout --quiet --detach FETCH_HEAD
    echo "These checksums are already on the branch"
  fi
fi

exec bash "$(dirname "${BASH_SOURCE[0]}")/start-checks.sh"
