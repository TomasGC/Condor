#!/usr/bin/env bash
# Starts the project's checks on a bot's branch, waits for them and writes the result on the commit as a status.
# A pull request does not list a run started this way: without the status, failed checks would leave it green.
# Called by commit.sh, which has already validated CONDOR_BRANCH and CONDOR_CHECKS_WORKFLOW.
set -euo pipefail

readonly CONTEXT="Checks started by Condor ($CONDOR_CHECKS_WORKFLOW)"
readonly POLL_SECONDS="${CONDOR_POLL_SECONDS:-60}"
readonly APPEAR_TRIES=30
readonly APPEAR_SECONDS=$((POLL_SECONDS < 10 ? POLL_SECONDS : 10))
# Failed reads in a row before giving up.
readonly READ_TRIES=10
readonly REPOSITORY_URL="$GITHUB_SERVER_URL/$GITHUB_REPOSITORY"

sha="$(git rev-parse HEAD)"
readonly sha
url="$REPOSITORY_URL/actions/workflows/$CONDOR_CHECKS_WORKFLOW"

write_status() {
  gh api "repos/$GITHUB_REPOSITORY/statuses/$sha" \
    -f "state=$1" -f "context=$CONTEXT" -f "description=$2" -f "target_url=$url" >/dev/null
}

give_up() {
  write_status error "$1"
  echo "::error::$1"
  exit 1
}

# Runs of the checks started by hand or by a workflow on this commit, newest first.
list_runs() {
  gh run list --workflow "$CONDOR_CHECKS_WORKFLOW" --branch "$CONDOR_BRANCH" --event workflow_dispatch \
    --commit "$sha" --limit 20 --json databaseId --jq '.[].databaseId'
}

# A re-run after the checks were run again by hand: nothing to start, only the status to correct.
passed="$(gh run list --workflow "$CONDOR_CHECKS_WORKFLOW" --branch "$CONDOR_BRANCH" --event workflow_dispatch \
  --commit "$sha" --limit 20 --json databaseId,status,conclusion \
  --jq '.[0] | select(.status == "completed" and .conclusion == "success") | .databaseId' || true)"
if [ -n "$passed" ]; then
  url="$REPOSITORY_URL/actions/runs/$passed"
  write_status success "Passed"
  echo "The checks already passed on this commit: $url"
  exit 0
fi

write_status pending "Starting"
older=" $(list_runs | tr '\n' ' ')"

gh workflow run "$CONDOR_CHECKS_WORKFLOW" --ref "$CONDOR_BRANCH" || give_up "The checks could not be started"
echo "Started $CONDOR_CHECKS_WORKFLOW on $CONDOR_BRANCH"

run=""
for ((try = 0; try < APPEAR_TRIES && ${#run} == 0; try++)); do
  sleep "$APPEAR_SECONDS"
  for id in $(list_runs || true); do
    if [[ "$older " != *" $id "* ]]; then
      run="$id"
      break
    fi
  done
done
[ -n "$run" ] || give_up "The started checks did not appear"

url="$REPOSITORY_URL/actions/runs/$run"
write_status pending "Running"

failures=0
while true; do
  if answer="$(gh run view "$run" --json status,conclusion --jq '"\(.status) \(.conclusion)"')"; then
    failures=0
    read -r status conclusion <<<"$answer"
    [ "$status" != "completed" ] || break
  else
    failures=$((failures + 1))
    [ "$failures" -lt "$READ_TRIES" ] || give_up "The result of the checks could not be read"
  fi
  sleep "$POLL_SECONDS"
done

case "$conclusion" in
  success)
    write_status success "Passed"
    echo "The checks passed: $url"
    ;;
  cancelled | skipped)
    give_up "The checks were $conclusion"
    ;;
  *)
    write_status failure "Failed: $conclusion"
    echo "::error::The checks failed ($conclusion): $url"
    exit 1
    ;;
esac
