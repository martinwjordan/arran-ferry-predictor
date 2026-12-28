#!/usr/bin/env bash
# One GitHub issue per data outage (CalMac's feed empty, stale forecasts, and so on), not a failed run
# and an email every 20 minutes. GitHub emails the repo owner when the issue opens and when it closes.
# Usage: data_problem_issue.sh <open|close|hold> <path to sanity.json> [failing since, UK time]
set -euo pipefail

decision="${1:?usage: data_problem_issue.sh <open|close|hold> <sanity.json>}"
sanity="${2:?usage: data_problem_issue.sh <open|close|hold> <sanity.json>}"
label="data-problem"
since="${3:-$(date -u +'%H:%M %-d %b')}"
repo="${GITHUB_REPOSITORY:?GITHUB_REPOSITORY not set}"
run_url="${GITHUB_SERVER_URL:-https://github.com}/${repo}/actions/runs/${GITHUB_RUN_ID:-}"

open=$(gh issue list --repo "$repo" --label "$label" --state open --json number --jq '.[0].number // empty')

case "$decision" in
  open)
    if [ -n "$open" ]; then
      echo "Data problem already reported in issue #${open}."
      exit 0
    fi
    gh label create "$label" --repo "$repo" --color D93F0B --description "Data failed its sanity checks" 2>/dev/null || true
    problems=$(python -c 'import json, sys
out = json.load(open(sys.argv[1]))
print("\n".join("- " + c["message"] for c in out["checks"] if c["status"] == "fail"))' "$sanity")
    gh issue create --repo "$repo" --label "$label" \
      --title "Data problem: sanity checks failing since ${since}" \
      --body "The collect job's sanity checks have failed two runs in a row.

${problems}

The phone page shows the red \"Data problem\" banner and the Home Assistant alert is on. If the data itself is at fault, the affected routes are left out of training and scoring. Collect keeps running every 20 minutes; this issue closes itself when the checks pass again.

First reported by ${run_url}"
    ;;
  close)
    if [ -n "$open" ]; then
      gh issue comment "$open" --repo "$repo" --body "Sanity checks passing again at $(TZ=Europe/London date +'%H:%M %-d %b') (${run_url}). Closing."
      gh issue close "$open" --repo "$repo"
    fi
    ;;
  hold)
    echo "No change to the data-problem issue."
    ;;
  *)
    echo "Unknown decision: ${decision}" >&2
    exit 2
    ;;
esac
