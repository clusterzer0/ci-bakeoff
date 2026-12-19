#!/usr/bin/env bash
# The stage contract. Jenkins, GitHub Actions and Harness all call THIS script, one stage per call, so the arms differ only in
# orchestration (triggers, scheduling, where steps run, how they are defined), not in what a stage does.
#
#   lint | test | build | deploy-staging | smoke-staging | deploy-prod | smoke-prod | rollback | reset-cold | all
#
# Environment: ARM (required: jenkins | actions | harness; namespaces every volume, container and network so arms never share
# caches), GIT_SHA (defaults to `git rev-parse HEAD`). Needs: docker, tar, bash, GNU date. No host paths are bind-mounted (the source
# is streamed into containers), so it works when this script itself runs inside a container that has the host's docker socket.
# Every stage prints one `BAKEOFF_METRIC {json}` line: tool-neutral timings for the collector.
set -euo pipefail

ARM="${ARM:?set ARM to jenkins, actions or harness}"
SHA="${GIT_SHA:-$(git rev-parse HEAD 2>/dev/null || echo dev)}"
SHORT="${SHA:0:12}"
RUST_IMAGE="rust:1.94"
CURL_IMAGE="curlimages/curl:latest"
NET="bakeoff-$ARM"
IMAGE="bakeoff-service:$SHORT"
STAGING="bakeoff-$ARM-staging"
PROD="bakeoff-$ARM-prod"
PREV="bakeoff-$ARM-prod-prev"

now_ms() { date +%s%3N; }

stage() {
  local name="$1"; shift
  local s e rc=0
  s=$(now_ms); "$@" || rc=$?; e=$(now_ms)
  echo "BAKEOFF_METRIC {\"arm\":\"$ARM\",\"sha\":\"$SHORT\",\"stage\":\"$name\",\"start_ms\":$s,\"end_ms\":$e,\"rc\":$rc}"
  return "$rc"
}

# Failure injection for the bake-off: ci/inject holds the name of one stage to fail ("test" or "smoke-prod"), or is absent/empty.
injected() { [ "$(cat ci/inject 2>/dev/null || true)" = "$1" ]; }

source_stream() { tar -cf - --exclude=./target --exclude=./.git --exclude=./dist --exclude=./bench .; }

# Run a command string in the pinned rust image against a copy of the source. Cargo registry, rustup and target are per-arm named
# volumes: that is the cache, identical for every arm.
in_rust() {
  source_stream | docker run --rm -i \
    -v "bakeoff-$ARM-cargo:/usr/local/cargo/registry" -v "bakeoff-$ARM-rustup:/usr/local/rustup" -v "bakeoff-$ARM-target:/w/target" \
    -e CARGO_TERM_COLOR=never -e GIT_SHA="$SHA" "$RUST_IMAGE" \
    bash -ec "mkdir -p /w && tar -xf - -C /w && cd /w && $1"
}

do_lint()  { in_rust "rustup component add rustfmt clippy >/dev/null 2>&1; cargo fmt --check && cargo clippy --all-targets --locked -- -D warnings"; }
do_test()  {
  if injected test; then echo "test: injected failure (ci/inject)" >&2; return 1; fi
  in_rust "cargo test --locked"
}
do_build() {
  mkdir -p dist
  source_stream | docker run --rm -i \
    -v "bakeoff-$ARM-cargo:/usr/local/cargo/registry" -v "bakeoff-$ARM-rustup:/usr/local/rustup" -v "bakeoff-$ARM-target:/w/target" \
    -e CARGO_TERM_COLOR=never -e GIT_SHA="$SHA" "$RUST_IMAGE" \
    bash -ec "mkdir -p /w && tar -xf - -C /w >&2 && cd /w && cargo build --release --locked >&2 && cat target/release/bakeoff-service" > dist/bakeoff-service
  chmod +x dist/bakeoff-service
  cp Dockerfile dist/Dockerfile
  docker build -q -t "$IMAGE" --build-arg GIT_SHA="$SHA" dist >/dev/null
}

ensure_net() { docker network inspect "$NET" >/dev/null 2>&1 || docker network create "$NET" >/dev/null; }
run_svc()    { ensure_net; docker run -d --name "$1" --network "$NET" --label "bakeoff.sha=$SHA" --read-only --cap-drop ALL --memory 128m "$IMAGE" >/dev/null; }

# Smoke runs on the private docker network: nothing is published on the LAN.
smoke() {
  local target="$1" out
  if [ "$target" = "$PROD" ] && injected smoke-prod; then echo "smoke: injected failure for $target (ci/inject)" >&2; return 1; fi
  for _ in $(seq 1 40); do
    if out=$(docker run --rm --network "$NET" "$CURL_IMAGE" -fsS "http://$target:8080/version" 2>/dev/null) && [ -n "$out" ]; then
      case "$out" in *"$SHA"*) docker run --rm --network "$NET" "$CURL_IMAGE" -fsS "http://$target:8080/healthz" >/dev/null && return 0;; esac
      echo "smoke: $target reports the wrong version: $out" >&2; return 1
    fi
    sleep 0.5
  done
  echo "smoke: $target never became healthy" >&2; return 1
}

do_deploy_staging() { docker rm -f "$STAGING" >/dev/null 2>&1 || true; run_svc "$STAGING"; }
do_deploy_prod() {
  docker rm -f "$PREV" >/dev/null 2>&1 || true
  if docker inspect "$PROD" >/dev/null 2>&1; then docker rename "$PROD" "$PREV"; docker stop "$PREV" >/dev/null; fi
  run_svc "$PROD"
}
do_rollback() {
  # Only undo a deploy that this run made: a run that failed before deploy-prod must leave production alone.
  local cur
  cur=$(docker inspect -f '{{index .Config.Labels "bakeoff.sha"}}' "$PROD" 2>/dev/null || true)
  if [ "$cur" != "$SHA" ]; then echo "rollback: production is not this run's deploy; nothing to do" >&2; return 0; fi
  docker inspect "$PREV" >/dev/null 2>&1 || { echo "rollback: nothing to roll back to" >&2; return 1; }
  docker rm -f "$PROD" >/dev/null 2>&1 || true
  docker rename "$PREV" "$PROD"; docker start "$PROD" >/dev/null
}
do_reset_cold() {
  docker rm -f "$STAGING" "$PROD" "$PREV" >/dev/null 2>&1 || true
  docker volume rm -f "bakeoff-$ARM-cargo" "bakeoff-$ARM-rustup" "bakeoff-$ARM-target" >/dev/null 2>&1 || true
  docker image ls -q "bakeoff-service" | xargs -r docker image rm -f >/dev/null 2>&1 || true
  docker builder prune -af >/dev/null 2>&1 || true
}

case "${1:-}" in
  lint)           stage lint do_lint ;;
  test)           stage test do_test ;;
  build)          stage build do_build ;;
  deploy-staging) stage deploy-staging do_deploy_staging ;;
  smoke-staging)  stage smoke-staging smoke "$STAGING" ;;
  deploy-prod)    stage deploy-prod do_deploy_prod ;;
  smoke-prod)     stage smoke-prod smoke "$PROD" ;;
  rollback)       stage rollback do_rollback ;;
  reset-cold)     stage reset-cold do_reset_cold ;;
  all) for s in lint test build deploy-staging smoke-staging deploy-prod smoke-prod; do "$0" "$s"; done ;;
  *) echo "usage: ARM=<arm> $0 lint|test|build|deploy-staging|smoke-staging|deploy-prod|smoke-prod|rollback|reset-cold|all" >&2; exit 2 ;;
esac
