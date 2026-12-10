# RoboTwin setup profiling and render-cache evidence (#265)

Raw evidence for [the implementation](https://github.com/yuanryann/RoboScope-Kit/commit/84d03292be4e9ee964923c2d23a9de776d037456).
Main baseline: `bac0f028b436eb12b4dbe2582215d9334a410be3`.
Measured final launcher: `f0b8e44` (the final documentation commit does not change it).

All runs use the same RTX 4090 48 GiB, driver 595.71.05, 20-core Xeon Platinum
8470Q quota, native RoboTwin rendering, one StarVLA replica, BF16, horizon/stride
50, strict mode, no CUDA MPS and no run cache. The checkpoint is the public
`StarVLA/Qwen3-VL-OFT-RoboTwin2-All`, steps 140000; its SHA-256 and configuration
are included, without weights. StarVLA source is clean at `7e4a473`.

## Repeated throughput

Each uninstrumented arm runs the first frozen episode of every task (50/5000
cases), three times, back to back on the same host. Every arm has exactly 50
records, 46 successes and 11855 actions, with identical per-record success and
terminal steps and no OOM, Worker recovery or concurrency reduction.

| Arm | Evaluation seconds, median [min, max] | Steps/s | Episodes/hour | Median peak VRAM GiB |
| --- | ---: | ---: | ---: | ---: |
| main K=8 | 147.82 [144.93, 148.55] | 80.20 | 1217.7 | 39.17 |
| candidate K=8 | 118.87 [117.58, 121.22] | 99.73 | 1514.3 | 46.17 |
| main K=10 | 126.27 [124.12, 128.54] | 93.89 | 1425.5 | 46.11 |

Throughput uses `phase_timings.evaluation_s` (Policy load, runtime preparation
and cleanup excluded; Worker startup and first render included). Matched K=8
improves throughput by 24.4%; fastest measured valid main K=10 versus candidate
K=8 improves by 6.2%. The VRAM cost is material. Main K=11 completes in 239.56 s,
while candidate K=9 and K=10 hit OOM and reduce K; those rejected probes are
retained but excluded. OOM-recovered records also change some terminal steps.
Budgets 2 and 3 at K=9 are separate single exploratory runs, not the repeated
default-budget comparison.

## Exact comparisons

- All 50 tasks, first two frozen episodes each: 100 records, 89 successes,
  25497 actions; all post-setup scene/RNG hashes, all 642 complete native
  observations, all inputs/outputs of 553 Policy calls, and all executed action
  arrays match main exactly. No OOM or recovery. Candidate peak VRAM 46.42 GiB.
- Seven `dump_bin_bigbin` episodes, including dynamic-light seed 100019:
  all setup states, 46 Policy inputs/chunks, 2165 actions, outcomes and steps match.
- Six `demo_clean` episodes in groups of two with short final items:
  all setup states, 36 native observations, 33 Policy inputs/chunks, 1533 actions,
  outcomes and steps match.
- Canonical runtime rebuild/self-test passes; full tests: 1339 passed, 2 skipped;
  Ruff and diff checks pass. No new third-party inference dependencies.

This is partial evaluation evidence, not a complete 5000-episode score or a
claim that the tested concurrency fits every episode on every GPU.

## Inspecting the archive

```bash
sha256sum -c SHA256SUMS
tar -xzf robotwin-setup-demo-evidence.tar.gz
python issue265/compare-arms.py all100-baseline-k8 all100-candidate-k8
```

The last command needs NumPy. `artifact-files.json` lists original file hashes.
Identical first-image arrays are stored once under `first-images/`;
`image-index.json` maps all original paths to array-digest-named blobs. There
are 358 original first-image files and 109 unique image arrays. All action arrays
and post-setup pickle snapshots remain under their original relative paths.
Earlier profiler arms flush observation timings at the next setup; complete
persisted native-observation comparisons use the clean-group and all100 arms.
Policy request/action traces are complete in every reported exact comparison.

`run-arm.py`, `formal-ab.sh`, `extra-parity.sh`, `extended-checks.sh`,
`summarize-ab.py`, the external collector, per-arm `command.json`, manifests,
launcher snapshots and raw logs describe the exact commands. Absolute paths
refer to the original remote host; adjust them before rerunning elsewhere.
`baseline-profile` and `cache5-profile` use unchanged main with external
release-cache filtering (`SETUP_CACHE_INTERVAL=1` and `5`). `small-candidate`
and `all50-candidate-k8` use `candidate-v1-launcher.py`; later runs snapshot
their launcher into each arm. The simulator itself was changed only
through the canonical builder, never patched by hand.
