# ci-bakeoff

The same CI/CD work run on three tools, on one machine, with the timings, the pipelines and the scripts that produced them: **Jenkins**, **GitHub Actions** on a self-hosted runner, and **Harness** with a local delegate and Docker Runner.

**Scope.** One 6-vCPU VM, one small Rust service, one private 16-crate Rust workspace, two to six runs per cell. These are leads, not results, and say nothing about other hardware, repos, plans or tool versions. Nothing here is a ranking.

## What is in this repository

| Path | What it is |
|---|---|
| `src/`, `Cargo.*`, `Dockerfile` | A small Rust web service (`/healthz`, `/version`) used as the workload. It does nothing interesting on purpose. |
| `ci/stage.sh` | The **stage contract**: `lint`, `test`, `build`, `deploy-staging`, `smoke-staging`, `deploy-prod`, `smoke-prod`, `rollback`. Every tool calls this script, so the build work is identical by construction and only the orchestration differs. |
| `Jenkinsfile`, `.github/workflows/ci-actions.yml`, `harness/pipeline.yaml` | The three pipelines for that service. All three ran. The workflow targets a self-hosted runner, so here it is manual-dispatch only; use it on a private fork or a runner group restricted to private repositories. |
| `harness/pipeline-merged.yaml` | The Harness pipeline with all stages in one step (see the step-cost section). |
| `jenkins/` | A throwaway Jenkins controller as code: pinned image, plugin list, configuration as code. |
| `.github/workflows/null10.yml` | Ten empty steps, to measure each platform's cost per step. |
| `bench/collect/` | The orchestrator, triggers, collectors and summarisers. Standard library Python. |
| `bench/results/` | The CSVs and summaries behind every number below. |

## Method

- **Host:** one VM with 6 vCPU and 16 GiB on a dual Xeon E5-2620 v3 (2.4 GHz). One run at a time, in a fresh random order each round, so drift over the day lands on all three tools.
- **Contention:** the VM's own CPU accounting is sampled around each run. Steal was at most 0.6% in the recorded runs.
- **Versions:** Jenkins 2.580.3 LTS with a permanent agent, the GitHub Actions runner 2.339.1, Harness (hosted control plane) with delegate 26.11.90508 and Docker Runner 0.1.34, on Ubuntu 26.04.
- **Cold and warm:** a cold run clears the tool's caches and the container builder cache first. A warm run changes a source file and keeps the caches.
- **Failures:** a committed file (`ci/inject`) names one stage to fail, so failure handling is measured at a known point.

## Results: the small service

Seconds, trigger to done, median. The service's stages take about 12 s of actual work warm.

| | Actions | Jenkins | Harness |
|---|---|---|---|
| Warm run (6 rounds) | 23.5 | 22.4 | 41.0 |
| Cold run (4 rounds) | 88.0 | 83.8 | 102.0 |
| Warm, paired against Actions in the same round | n/a | −1.1 (faster in 4 of 6) | +16.4 (faster in 0 of 6) |
| Cold, paired against Actions | n/a | −2.6 (2 of 4) | +13.0 (0 of 4) |
| Time beyond the script itself (warm) | 11.4 | 6.2 | 26.3 |
| One empty step | under 0.1 | 0.43 | 1.67 local, 2.00 on Harness's hosted runtime |
| Push to run start (5 pushes) | 1.2 | 30.4 (polling) | 1.7 |
| Failed `test` stage, time to red (2 runs) | 13.0 | 7.2 | 23.2 |
| Failed production smoke test, including rollback (2 runs) | 22.5 | 20.5 | 45.4 |
| Idle memory | 127 MiB | 677 MiB | 1.16 GiB plus 32 MiB |

- **Actions and Jenkins tied. Harness was slower in every paired round**, and the gap is overhead: its script time matched (13.6 s against 12.2 s warm).
- **The overhead is per step.** An empty step costs 1.67 s on a local runner and 2.00 s on Harness's own hosted runtime, so it is not an artefact of the local setup. Hosted stages also needed 28 s to start a VM.
- **Batching recovers about half of it.** Putting all seven stages into one step saved 8.4 s per warm run (four paired rounds).
- **Triggering differs in kind.** Actions and Harness started within 2 s of a push with nothing inbound to the network. Jenkins had no inbound path from GitHub in this setup, so it polled once a minute (5.6 to 63.7 s over five pushes).
- **All twelve injected failures** (six at `test`, six at the production smoke test) ended red where intended. A separate one-off run per tool checked that a failed production smoke test restores the previous release, by comparing the production commit before and after.

## Results: a real repository

A private Rust workspace of 16 crates and about 145 locked dependencies. Its CI is three checks: formatting, lints and tests in debug and release; a build on an older compiler; and a dependency audit. One run takes about 24 minutes. Each tool ran its own definition: the project's real Jenkinsfile and workflow (edited only to drop two stages that need the host's Docker daemon, and to point at the test runner), and for Harness a pipeline written as its docs suggest (a clone through a connector, three container steps). Those definitions belong to the private project and are not published here.

| Wall clock, seconds | Runs | Result | Main stage | Older compiler | Audit | Cache |
|---|---|---|---|---|---|---|
| Jenkins (no cache, by the Jenkinsfile's own design) | 3 | **1436** (1436 to 1437) | 760 | 448 | 178 | n/a |
| Harness (local runner, no cache) | 2 | **1460** (1439 to 1482) | 786 | 454 | 188 | n/a |
| Actions, cache restored | 3 | **935** (899 to 968) | 475 | 316 | 2 | 65 |
| Actions, first run, nothing cached | 1 | **1501** | 695 | 452 | 3 | 302 |

- **At this size the per-step cost disappears.** Harness was within 2% of Jenkins: three steps at about 1.7 s is noise against about 1,000 seconds of compiling.
- **Jenkins and Harness tied because they did the same thing** every run: a fresh container, a toolchain install and a build from scratch.
- **Actions with a cache was 35% faster, and that is not the engine.** Its main stage ran 285 s shorter and its older-compiler stage 132 s shorter, mostly from the restored build directory (about 19 s of each is the toolchain install that the containers repeat). The runner's home directory also still held the audit tool from earlier attempts, so that check took 2 s against about 180 s. Excluding the audit check, Actions with a cache was still about 26% faster (933 s against 1258 to 1273 s).
- **The first, uncached Actions run was the slowest.** Saving the cache took 302 s, because the project's workflow uploads its build directory to GitHub's cache over a home connection. It paid back (about 290 s net per later run, after the 65 s to restore it).
- **One runner serialises the three jobs** that the workflow defines as parallel; one Jenkins executor does the same.
- Harness's Cache Intelligence is documented as supported on Harness Cloud and Kubernetes and "not supported on local (self-managed) build infrastructure", and its fully supported tools do not include Rust. We did not test it.

## What it took to get each tool running

None of this is a verdict on a tool: it is the distance between a definition written for one environment and running it in another.

- **Actions** needed what hosted images assume: a default Rust toolchain, `~/.cargo/bin` on the runner's `PATH`, and a real `/usr/bin/env` (Ubuntu 26.04 ships Rust coreutils, where it is a symlink, and one test required a regular file). Three runs were discarded before the first valid one.
- **Jenkins** needed two plugins for the real Jenkinsfile and a permanent agent. That Jenkinsfile skips a build whose head commit says `[skip ci]`; ours did, so the first build was `NOT_BUILT`. A job defined by Job DSL in configuration as code does not appear until a second restart. Configuration copied into the home volume is shadowed by the volume's older copy after the first start.
- **Harness** ran step containers as root, and the project's tests behave differently as root. `runAsUser` sets only the user ID (the group stays root), so each step drops to 1000:1000 itself with `setpriv`. Two runs failed first. Step names cannot contain parentheses; an SSH-backed GitHub connector needs a PEM key; a GitHub-type webhook trigger needs a connector to resolve the repository, while a custom trigger with a GitHub webhook did not.
- **Harness local runner, security:** its API on port 3000 has no authentication (its own log says "RUNNING IN INSECURE MODE") and starts containers, so it must be firewalled. Three of its four helper downloads publish no checksum.

## Limits

- One host, one workload family, small samples. The paired comparisons and the per-step benchmark are the sturdier figures.
- The tools ran with different isolation: Jenkins on a separate agent, Actions as an unprivileged user on the host, Harness in containers.
- The shared stage script deliberately avoids each tool's own caching, so the small-service numbers say nothing about caching features.
- Not measured: more than one runner or executor, queueing under load, parallel stages, upgrades, cost, Harness caching and test features, approvals and branch protection.

## Reproduce

The scripts assume nothing about your environment; set these first.

| Variable | Used for |
|---|---|
| `BAKEOFF_SSH_HOST`, `BAKEOFF_SSH_KEY` | The build VM (`user@host` and its key), for host counters and the Jenkins API |
| `BAKEOFF_JENKINS_JOB`, `BAKEOFF_JENKINS_PW_FILE` | The Jenkins job name and the file holding its admin password on the VM |
| `HARNESS_API_KEY`, `HARNESS_PROJECT` (`HARNESS_ORG`) | A Harness token and project |
| `BAKEOFF_SERVICE_DIR`, `BAKEOFF_REPO` | A local checkout of the service repository and its `ORG/REPO` |
| `BAKEOFF_REAL_REPO`, `BAKEOFF_REAL_JENKINS_JOB`, `BAKEOFF_REAL_HARNESS_PIPELINE` | Only for a real-repository trial: your own repository and its Jenkins job and Harness pipeline |

```
python3 bench/collect/run_trial.py --trial T --plan warm,warm,cold,fail-test,fail-smoke --seed 7
python3 bench/collect/summarize.py bench/results/T
```

Run `python3 bench/collect/run_real.py --trial T --rounds 3`, then `parse_real.py` and `summarize_real.py`, for a real repository. `null10.yml` and `harness_timeline.py` produce the per-step figures.

## What was left out, and why

The raw API payloads and build logs are not published: they contain account identifiers and the output of a private project's CI. Everything reported here comes from the CSVs in `bench/results/`. The real repository's pipeline definitions are not published for the same reason.

## AI assistance

Parts of this repository were designed, written and tested with AI tools. A person reviews what is merged and is responsible for it. AI-assisted commits carry an `Assisted-by:` line.

## Licence

Apache-2.0. See `LICENSE`.
