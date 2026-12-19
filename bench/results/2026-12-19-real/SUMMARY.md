# Real-repo trial: a private Rust workspace, rust + msrv + deny checks

9 green runs, 3 that did not produce a valid result (listed below).

## Per run, seconds

| arm | round | wall | rust | msrv | deny | before first check | cache | between checks | host steal % |
|---|---|---|---|---|---|---|---|---|---|
| actions | 1 | **1501** | 695 | 452 | 3 | 3 | 302 | 46 | 0.21 |
| actions | 2 | **899** | 475 | 314 | 2 | 4 | 65 | 39 | 0.03 |
| actions | 3 | **935** | 478 | 321 | 2 | 4 | 81 | 49 | 0.55 |
| actions | 4 | **968** | 475 | 316 | 2 | 4 | 61 | 110 | 0.04 |
| harness | 3 | **1482** | 808 | 458 | 193 | 16 | 0 | 8 | 0.46 |
| harness | 4 | **1439** | 763 | 451 | 182 | 14 | 0 | 29 | 0.03 |
| jenkins | 2 | **1436** | 760 | 448 | 179 | 12 | 0 | 37 | 0.03 |
| jenkins | 3 | **1437** | 781 | 451 | 165 | 10 | 0 | 29 | 0.1 |
| jenkins | 4 | **1436** | 755 | 444 | 178 | 11 | 0 | 47 | 0.05 |

## Medians of the green runs (Actions split: round 1 had no cache, later rounds restored it)

| arm | n | wall | rust | msrv | deny | before first check | cache | between checks |
|---|---|---|---|---|---|---|---|---|
| actions (cache restored) | 3 | **935** | 475 | 316 | 2 | 4 | 65 | 49 |
| actions (no cache, first run) | 1 | **1501** | 695 | 452 | 3 | 3 | 302 | 46 |
| harness | 2 | **1460** | 786 | 454 | 188 | 15 | 0 | 18 |
| jenkins | 3 | **1436** | 760 | 448 | 178 | 11 | 0 | 37 |

## Same work, adjusted for what the host kept between runs

The Actions runner's user kept `~/.cargo/bin/cargo-deny` and a preinstalled stable toolchain from earlier attempts; the Jenkins and Harness containers start clean every run (the repo's own Jenkinsfile is built that way). Removing the `deny` check from the totals puts the arms on the same footing:

| arm | wall without the deny check | note |
|---|---|---|
| actions (cache restored) | 933 | |
| actions (no cache, first run) | 1498 | |
| harness | 1273 | |
| jenkins | 1258 | |

## Runs that did not produce a valid result (kept as evidence of setup friction)

- jenkins round 1: not_built, 38 s
- harness round 1: failed, 632 s
- harness round 2: failed, 527 s
