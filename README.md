# RoboTwin MessagePack transport evidence

Source change: [22add98](https://github.com/yuanryann/RoboScope-Kit/commit/22add98794e032d05be6eeaef16162d0206e907b).
Baseline: a71a5efc6e0b443d074d8e1e03685731300aeced.
Measured on 2026-12-10.

[Download the evidence archive](issue146-review-evidence.tar.gz?raw=true).

SHA-256: \`6fc9b44288cbd25d2f06e8a33369ebc4a21ba8acf953af70f994f85f5939c505\`

The archive contains six same-host GPU run summaries/logs, per-request hashes and RTTs,
executed action arrays, raw microbenchmark timing samples, exact scripts/configuration,
source snapshots, and verification logs. It excludes checkpoint weights and simulator assets.

- SDK tests: 1248 passed, 2 skipped; Ruff and runtime self-test passed.
- GPU: three runs per arm, four demo_clean episodes each, 4/4 successes and 791 steps
  each run; all observations, action chunks, executed actions, outcomes and terminal steps match.
- Evaluation median: JSON 62.429 s; MessagePack 62.635 s. No measured end-to-end speedup.
- Zero-inference transport RTT (three 240x320 RGB images): JSON 6.424 ms;
  MessagePack 0.374 ms (median of three trial means).

The branch stores review artifacts only; its commits are not part of the source PR.
