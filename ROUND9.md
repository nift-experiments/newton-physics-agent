# Round 9 — engineering, certification and task caching

Compact durable execution evidence for Round 9 is in `benchmarks/round9-results.json` and `verification/round9-*.json`; campaign-wide raw evidence is in the Operation Imagineering campaign `evidence/round9/` directory.

## Round 9 changes and results
- Warp module precompilation (`scripts/warp_preload.py`, `--warp-preload-jobs`) fans module compilation across workers; cached modules compile once into the shared Warp cache instead of lazy serial compilation.
- Complete cache-empty orchestration (`scripts/complete_pipeline.py`) measures API regeneration, documentation conversion, precompilation, notebook execution and Nift publication separately and supports sequential/concurrent scheduling.
- Scheduling matrix (8 dedicated vCPU, 16 GiB, empty Warp cache): best complete wall **243.4 s** (concurrent, Sphinx workers 1, notebook workers 2), sequential 4/1 **371.8 s**, 4/2 **329.6 s**, 2/1 concurrent **298.1 s**, 2/2 concurrent **247.3 s**, 4/2 concurrent **255.0 s**, 8/1 sequential **358.5 s**, 8/1 concurrent **305.8 s**, 8/2 concurrent **260.6 s**. Target <180 s missed; remaining wall time is API Sphinx regeneration plus notebook simulation/compilation.
- Scientific equivalence: both notebooks executed all code cells (13/13 and 34/34) with 0 errors; 0 non-stream data differences, identical module sets and image hashes versus original sequential cold execution; timing differences <=3.1% (ignored); only Warp cache path provenance line differs.
- Newton API mutation regression fix: removing a route from the API model now deletes stale route JSON/HTML; add/rename/delete/inheritance closure verified against clean rebuilds (see `benchmarks/round9-results.json`).
- API verification against fresh Sphinx baseline: 243 pages, 3,122 symbols, 0 missing symbols, 0 signature mismatches (both variants); site verification 0 issues; negative controls 3/3 (4/4 agent).

## Task runner (Nift v4.25.0)
`stage-external-inputs` (where required) runs uncached and content-hashes every external source tree, toolchain identity and environment value into `.task-inputs.json`, which is a declared input of the cached `publish` task. External edits with preserved mtimes therefore invalidate publication; reverting restores the prior cache hit. Cache schema version is recorded in `verification/task-cache-schema.json`. Where no external inputs exist, local authored sources, scripts, templates, schema file and toolchains are declared directly.

Tested: clean execution, unchanged up-to-date, deleted-output restoration, local-state loss restoration, preserved-mtime input change and revert, corrupt cache object detection (`cache verify` fails) with `cache-corrupt` fallback execution and correct output, relocated worktree cache reuse, and (for selected small variants) cross-machine restoration on a second Linux host with matching toolchain identity. Cache stores remain local under `.nift/task-cache/`; no external mutable deployment state is cached.
