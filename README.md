# Issue #179 evidence

Correctness evidence for RoboTwin central camera-size negotiation.

- GPU-tested source: 2dbf2553daff4e670ff84b1e1dd7929312e1c88f
- PR source after rebase: 1cd9ad56f657d35c195c83cf2b29e00cbf8b8e61
- GPU baseline: c70060e20c0989a74c5f0f726eaa59a72df4749e
- Archive SHA-256: a646dc63d9abb7a2ae70ee3bc8294148c1db4531e51cddc0421ba21c9d29ba3e

Seven complete four-episode GPU runs, four comparisons with exact input/chunk/action equality,
per-record outcomes and step counts, runtime build/self-test logs, reproduction harness and arm
manifests, plus pre- and post-rebase full test logs. The completed default baseline includes only
the CPU-worker cache-cleanup guard; untouched-main crash traces are retained separately.

No model weights or simulator asset archives are included.
