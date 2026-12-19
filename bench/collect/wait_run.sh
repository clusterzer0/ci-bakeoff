#!/usr/bin/env bash
# wait_run.sh <repo> <workflow-file> <after-epoch>: print the id of the first run of that workflow created after <after-epoch>, once completed.
set -euo pipefail
repo="$1"; wf="$2"; after="$3"
for _ in $(seq 1 120); do
  r=$(gh run list --repo "$repo" --workflow "$wf" --limit 5 --json databaseId,status,createdAt -q ".[]|select((.createdAt|fromdateiso8601) > $after)|[.databaseId,.status]|@tsv" | tail -1)
  case "$r" in *completed*) echo "${r%%	*}"; exit 0;; esac
  sleep 8
done
echo "timeout" >&2; exit 1
