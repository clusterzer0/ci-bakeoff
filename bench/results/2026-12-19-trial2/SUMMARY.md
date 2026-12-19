# Summary of results/2026-12-19-trial2

42 runs, 14 rounds; 0 run(s) with host steal > 1.5%.

## warm: seconds, median [min–max]

| arm | n | trigger→done | job | script time | tool overhead (done − script) |
|---|---|---|---|---|---|
| actions | 6 | 23.5 [23.0–27.0] | 20.5 [19.0–24.0] | 12.2 [11.2–17.0] | 11.4 [10.0–12.4] |
| harness | 6 | 41.0 [38.4–42.8] | 38.8 [35.9–40.5] | 13.6 [13.3–15.3] | 26.3 [25.1–29.3] |
| jenkins | 6 | 22.4 [18.7–23.8] | 22.4 [18.6–23.8] | 16.4 [12.2–16.8] | 6.2 [5.9–7.0] |

Paired within round, **arm minus actions** (trigger→done, seconds; negative = faster than Actions):

| arm | rounds | median diff [min–max] | rounds faster than Actions |
|---|---|---|---|
| harness | 6 | 16.4 [13.6–18.8] | 0 |
| jenkins | 6 | -1.1 [-8.3–0.8] | 4 |

## cold: seconds, median [min–max]

| arm | n | trigger→done | job | script time | tool overhead (done − script) |
|---|---|---|---|---|---|
| actions | 4 | 88.0 [85.0–90.0] | 85.0 [81.0–87.0] | 76.5 [72.1–77.2] | 12.1 [11.4–12.9] |
| harness | 4 | 102.0 [99.9–103.3] | 99.5 [98.0–101.1] | 71.9 [71.0–72.4] | 30.1 [27.5–32.3] |
| jenkins | 4 | 83.8 [77.5–92.4] | 83.8 [77.5–92.4] | 75.8 [70.5–83.5] | 8.1 [7.0–8.9] |

Paired within round, **arm minus actions** (trigger→done, seconds; negative = faster than Actions):

| arm | rounds | median diff [min–max] | rounds faster than Actions |
|---|---|---|---|
| harness | 4 | 13.0 [11.9–18.3] | 0 |
| jenkins | 4 | -2.6 [-12.5–4.4] | 2 |

## Stages: median tool seconds, warm / cold

| stage | actions | harness | jenkins |
|---|---|---|---|
| checkout | 2.0 / 2.0 | 3.0 / 2.9 | 0.9 / 0.9 |
| lint | 2.0 / 24.5 | 3.8 / 26.9 | 2.2 / 25.1 |
| test | 2.0 / 17.0 | 4.0 / 19.0 | 1.8 / 18.0 |
| build | 4.0 / 29.0 | 7.0 / 27.6 | 9.1 / 29.5 |
| deploy-staging | 1.0 / 1.0 | 3.0 / 2.5 | 1.3 / 0.9 |
| smoke-staging | 1.5 / 1.5 | 3.0 / 3.5 | 1.7 / 1.8 |
| deploy-prod | 1.0 / 0.5 | 3.0 / 2.2 | 1.3 / 1.0 |
| smoke-prod | 1.5 / 2.0 | 3.0 / 3.6 | 1.7 / 1.7 |

## Failure handling

| kind | arm | n | ended red | trigger→done | rollback step |
|---|---|---|---|---|---|
| fail-test | actions | 2 | 2 | 13.0 [12.0–14.0] | 0.0 [0.0–0.0] |
| fail-test | harness | 2 | 2 | 23.2 [22.8–23.7] | 1.8 [1.4–2.1] |
| fail-test | jenkins | 2 | 2 | 7.2 [6.9–7.6] | 0.1 [0.1–0.1] |
| fail-smoke | actions | 2 | 2 | 22.5 [22.0–23.0] | 1.0 [1.0–1.0] |
| fail-smoke | harness | 2 | 2 | 45.4 [41.9–48.9] | 3.0 [2.8–3.1] |
| fail-smoke | jenkins | 2 | 2 | 20.5 [18.1–22.9] | 0.8 [0.8–0.9] |

## Host contention (guest view over each run)

| arm | steal % median [min–max] | iowait % median [min–max] |
|---|---|---|
| actions | 0.0 [0.0–0.2] | 0.6 [0.1–0.8] |
| harness | 0.0 [0.0–0.3] | 0.5 [0.1–1.0] |
| jenkins | 0.1 [0.0–0.2] | 1.1 [0.8–1.3] |

## Push to run start (real pushes to main)

| arm | pushes | seconds, median [min–max] | each push |
|---|---|---|---|
| actions | 5 | 1.2 [1.0–1.6] | 1.5, 1.6, 1.2, 1.2, 1.0 |
| harness | 5 | 1.7 [1.6–2.0] | 1.9, 2.0, 1.6, 1.7, 1.6 |
| jenkins | 5 | 30.4 [5.6–63.7] | 5.6, 63.7, 30.4, 28.4, 31.2 |

