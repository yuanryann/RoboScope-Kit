# RoboTwin episode setup and render-cache reuse

Kit's single-episode work items used to clear SAPIEN's render cache after every
scene, forcing expensive first rendering even when upstream would retain its
resources. Bounded reuse keeps scene teardown intact and improves throughput
by 24.4% at matched K=8, or 6.2% against the fastest measured valid main
configuration, on the partial workload below. It uses more VRAM; the repeated
comparison reports that cost and excludes OOM-recovered runs.

## What the profile measures

On 2026-12-10, Kit `0.13.0.dev0` at `bac0f02` was measured on one RTX 4090
48 GiB, driver 595.71.05 (driver-reported CUDA 13.2), and a Xeon Platinum
8470Q with a 20-core container quota. The simulator uses the manifest's
unchanged `robotwin2-native-step-lim-v3` seed generations. The Policy is
`StarVLA/Qwen3-VL-OFT-RoboTwin2-All`, `steps_140000`, BF16, action horizon
and observation stride 50, one replica, strict mode, native rendering,
no MPS, and run cache off.

External `perf_counter` wrappers timed the actual task-specific `setup_demo`
and its stages without editing the installed simulator. A separate cProfile
capture covered `check_stable`. These are CPU wall timers, not an Nsight GPU
capture; RoboTwin's Nsight coverage remains unverified.

The initial K=1 profile ran two episodes each of `adjust_bottle`,
`open_laptop`, `put_bottles_dustbin`, and `stack_blocks_two` (8 episodes,
3,318 actions, 7 successes). Median stage wall times were:

| Stage | Seconds |
| --- | ---: |
| `setup_scene` | 0.0004 |
| `create_table_and_wall` | 0.0354 |
| `load_robot` | 0.0671 |
| `load_camera` | 0.0083 |
| `move_to_homestate` | <0.0001 |
| `together_open_gripper` | 0.1124 |
| `set_origin_endpose` | 0.0003 |
| `load_actors` | 0.2587 |
| `get_cluttered_table` | 0.1567 |
| `check_stable` | 0.1097 |
| Whole `setup_demo` | 0.834 |

Medians of individual stages do not sum to the median total. In the first
`check_stable` capture, all 2,500 physics steps took about 0.049 s inside a
0.106 s call; 2,800 quaternion-distance comparisons took about 0.043 s
(inclusive times overlap). The 2,000 settling and 500 monitored steps remain
unchanged. Reducing them would change the benchmark.

The 11.53 s regression intercept reported in #265 spans setup through episode
completion and does not isolate `setup_demo`. First rendering is a larger
fixed cost: in the cache experiment it took about 7.9 s for the first scene,
1.7–3.3 s for subsequent scenes, and 7.1 s after a cache clear. The extra
per-work-item clear in Kit invalidates resources even when the upstream
`clear_cache_freq: 5` would retain them.

## Bounded reuse

Central rendering keeps its previous per-item clears.
The native long-lived eval session now always drops the finished evaluator's
namespace and runs garbage collection. This frees its scene before another
scene is constructed. It retains unreferenced SAPIEN render resources across
work items for a budget of five **scheduled episodes**, matching both shipped
RoboTwin task configurations. It clears those resources:

- before a work item would cross the remaining episode budget;
- after an item reaches or exceeds the budget;
- after a failed item and at normal session EOF, including an incomplete group
  at EOF or an invalid next spec.

Counts come from each work item's `ROBOTWIN_TEST_NUM`, not the previous item's
environment. A missing count clears conservatively. A larger work item keeps
all upstream per-episode clears and is cleared at its boundary. This budget is
an upper bound on reuse across work-item boundaries, not a byte-level VRAM
limit; rejected setup attempts inside an item still follow upstream behavior.

`ROBOTWIN_RENDER_CACHE_EPISODES=1` restores Kit's previous per-item clearing for
A/B comparisons or machines with tight VRAM headroom. Positive integer values
select another budget. The default trades some VRAM for fewer render warmups,
so validate the desired Worker count on the actual GPU. No scene, camera,
physics state, RNG state, seed entry, Policy observation, action, or scoring
rule is reused or changed. Original `close_env(clear_cache=...)` calls remain
untouched.

Install this launcher in an existing runtime through the canonical builder:

```bash
roboscope build robotwin <runtime-dir>
roboscope check robotwin <runtime-dir>
```

## Validation

The regression tests exercise scene collection on every item (including cyclic
references), single- and multi-episode budgets, per-item fallback, missing and
invalid counts, upstream clears, Policy-close failures, task exceptions, and
session EOF. Real-model parity and uninstrumented repeated throughput results
are recorded below with the raw evidence and exact commands.

The seven-episode `dump_bin_bigbin` profile separately timed the unchanged
stability phases: medians 0.216 s for the first 2,000 steps and 0.066 s for the
500 monitored steps plus comparisons. An external forwarding scene proxy
counts all 2,500 calls; these diagnostic timings include that wrapper overhead.

The expanded randomized comparison runs the first two frozen episodes of all
50 tasks (100 episodes, K=8). Both arms finish with 89 successes, 11 failures,
and 25,497 actions. All 100 post-setup scene/RNG snapshots, all 642 full native
observations, every input and output of 553 Policy calls, and every executed
action match exactly. There are no Worker failures, OOMs, missing records or
duplicates. Candidate peak VRAM is 46.42 GiB across multiple cache cycles.
This instrumented run is parity evidence, not part of the timing comparison.

Real special-case comparisons also passed:

| Cases | Episodes | Policy calls | Executed actions | Agreement |
| --- | ---: | ---: | ---: | --- |
| `dump_bin_bigbin`, including dynamic-light seed 100019 | 7 | 46 | 2,165 | Exact scene/RNG, every Policy input/chunk/action, success and steps |
| `demo_clean` `adjust_bottle` and `click_bell`, three episodes each, shard size 2 | 6 | 33 | 1,533 | Same exact checks; all 36 persisted full observations also match |

The grouped clean run covers both two-episode work items and short final
one-episode items. Every repeated throughput run also checks 50 unique records
against main's success and terminal steps; no valid arm has missing records,
duplicates, recovery events or changes in concurrency.

## Repeated uninstrumented A/B

Baseline launcher: `bac0f028b436eb12b4dbe2582215d9334a410be3` (`main`).
Candidate implementation: `f0b8e44`, including `25856a8`; later documentation
commits do not change this launcher. Both use the same SDK source, pinned
simulator, checkpoint and Policy. The StarVLA source is clean at
`7e4a47360093d79dc42b883885c04fbe790c5b60`; simulator PyTorch is 2.4.1+cu121,
SAPIEN 3.0.0b1, Policy PyTorch 2.6.0 and Transformers 4.57.0.

Each arm runs all 50 tasks with their first frozen evaluation episode:
**50 / 5,000 episodes, a partial evaluation**. Each finishes exactly once,
with 46 successes and 11,855 executed actions. Three repeats per configuration
run back to back on the same host, with reversed ordering in the second round.
There is one Policy replica, no CUDA MPS, strict observations, horizon/stride 50,
native rendering and no run cache or profiling wrappers. No other GPU workload
runs alongside them.

| Configuration | Evaluation seconds, median [min, max] | Steps/s | Episodes/hour | Peak VRAM GiB, median [min, max] |
| --- | ---: | ---: | ---: | ---: |
| main, K=8 | 147.82 [144.93, 148.55] | 80.20 | 1217.7 | 39.17 [39.17, 39.17] |
| candidate, K=8 | 118.87 [117.58, 121.22] | 99.73 | 1514.3 | 46.17 [46.16, 46.66] |
| main, K=10 | 126.27 [124.12, 128.54] | 93.89 | 1425.5 | 46.11 [46.11, 46.11] |

Throughput uses `phase_timings.evaluation_s`, excluding Policy load, runtime
preparation and cleanup. It includes the Workers' startup and first render.
The raw `result.steps_per_s` uses a slightly longer runtime interval and is
preserved in the evidence. At matched K=8 the throughput ratio is **1.244x**
(24.4% higher; 19.6% less evaluation time). Comparing the measured valid default
settings main K=10 and candidate K=8 gives **1.062x** (6.2% higher; 5.9% less
evaluation time). Retaining resources costs about 7 GiB at K=8; the gain is
smaller when main uses the extra memory for more Workers.

The fixed-K grid measured main K=6, 8, 10, 11 and candidate K=6, 8, 9, 10.
Main K=11 completed without recovery but took 239.56 s, substantially slower
than K=10. Candidate K=9 also ran out of Vulkan memory and backed off to K=8;
it is excluded. Thus K=10 / K=8 are the fastest measured valid default-budget
settings. The extra boundary points are single tuning probes, not additional
repeats of the three reported configurations. Candidate K=10 ran out of Vulkan memory (`cannot create buffer`), automatically backed
off to 9 and then 8, and is excluded from performance statistics. Both recovered runs are retained as rejected probes, including
their recovery events. Some terminal step counts also changed after OOM recovery, so recovered
runs must not serve as parity evidence. Optional budgets 2 and 3 both passed K=9 (117.78 s / 44.59 GiB and 114.07 s / 46.97 GiB,
respectively); these are single exploratory runs with different settings,
not the repeated default-budget comparison above.

These results are for a partial workload on one GPU, not a full 5,000-episode
score or a guarantee that the same K fits every GPU or episode selection.

## Reproduction and evidence

The [raw evidence branch](https://github.com/yuanryann/RoboScope-Kit/tree/review-evidence/issue265)
contains `robotwin-setup-demo-evidence.tar.gz` and `SHA256SUMS`. It includes
all commands, manifest copies, unchanged main and candidate launcher sources,
run summaries, Worker/Policy logs, unique per-record agreement, post-setup
state snapshots, per-request input/chunk hashes, action arrays, first images,
CPU profiles, resource samples, and the external collector/analysis scripts.
Identical first-image arrays are stored once; `image-index.json` maps every
original image path to its array-digest-named blob.
No model weights or third-party simulator files are redistributed.

The archive's `run-arm.py` records the actual argv, environment, source commit,
launcher SHA-256, start/end times and process result for every arm. The original
host uses these paths (adjust only paths when reproducing):

```bash
PY=/workspace/ryanli/.venv-review312/bin/python
EVIDENCE=/workspace/ryanli/review-evidence/issue265

# Same settings for every arm; main and candidate differ only in launcher source.
"$PY" "$EVIDENCE/run-arm.py" repeat-main baseline --k 8 --episodes 1
"$PY" "$EVIDENCE/run-arm.py" repeat-candidate candidate --k 8 --episodes 1
"$PY" "$EVIDENCE/run-arm.py" repeat-main-best baseline --k 10 --episodes 1

# Formal ordering and exact per-record analysis, as executed:
bash "$EVIDENCE/formal-ab.sh"
"$PY" "$EVIDENCE/summarize-ab.py"

# State, image, action and outcome comparison uses external instrumentation:
"$PY" "$EVIDENCE/compare-arms.py" all50-baseline-k8 all50-candidate-k8
```

`formal-ab.sh` uses fresh directories; choose new names before repeating it in
an already populated evidence directory. `summarize-ab.py` writes medians and
ranges to `ab-summary.json` and fails if an arm recovers a Worker, changes K, loses or duplicates a
record, or differs in success or terminal steps.
