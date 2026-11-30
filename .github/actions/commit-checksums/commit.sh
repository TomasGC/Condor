#!/usr/bin/env bash
# Commits the verification metadata to a bot's branch, if it changed, and starts the checks on that branch: a push
# made with the workflow token starts none by itself. Values reach this script through the environment only.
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
  git -c "user.name=$AUTHOR" -c "user.email=$EMAIL" commit --quiet \
    --message "$CONDOR_MESSAGE" --message "$SKIP_NOTE" -- "$METADATA"
  git push --quiet origin "HEAD:refs/heads/$CONDOR_BRANCH"
fi

gh workflow run "$CONDOR_CHECKS_WORKFLOW" --ref "$CONDOR_BRANCH"
echo "Started $CONDOR_CHECKS_WORKFLOW on $CONDOR_BRANCH"
