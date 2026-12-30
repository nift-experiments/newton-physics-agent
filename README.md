# Newton Physics — agent-optimised Nift migration

**Operation Imagineering · unofficial Nift Labs experiment · Nift v4.24.0**  
Not affiliated with, authorised by, sponsored by or endorsed by Newton Physics or any related company or foundation.

## Pinned inputs and licences

- Upstream: https://github.com/newton-physics/newton @ `59871638a8bf8c8a13b8cd3fe25c4a8b1d5809ca` (1.10.0.dev0)
- Stack: Sphinx / Python / Warp API documentation
- Licences: Apache-2.0 experiment code; upstream docs CC-BY-4.0
- See `ATTRIBUTION.md`, `upstream-provenance.json` and `LICENSE` (experiment tooling Apache-2.0).


## Architecture (agent-optimised · agent-primary maintenance)

The same Sphinx compatibility stage produces cleaned route contexts (body HTML, navigation tree, TOC), but publication uses one small Nift template, a dependency-free vanilla sidebar/search/theme controller and only the assets actually referenced by content. PyData theme JS/CSS and per-page Sphinx shell are removed while notebook outputs, math, API signatures, cross references and Sphinx heading anchors are preserved.

Nift remains a build/publication and dependency layer; upstream compilers/parsers/generators listed above continue to own their domains. No Nift core modifications were made.

## Verified results

- Site verification: **0 issues**; route parity 295 expected / 295 produced; content mismatches 0; link audit 10290 links / 7764 anchors / 0 issues.
- API verification: **0 issues**; 243/243 API pages, 3122 symbols/signatures (baseline 3122).

Full structured reports: `verification/verify-site.json`, `verification/verify-api.json`, `verification/negative-site.json`; raw benchmark samples: `benchmarks/results.json`.

## Measured performance (single Linode g6-dedicated-4, 4 dedicated vCPU / 8 GiB, us-sea, Ubuntu 24.04)

- Upstream baseline (Sphinx, complete cold): **405.97 s**, peak RSS 1382 MiB; 298 HTML files, 50.0 MB, JS 1.2 MB.
- This variant (agent) complete cold pipeline with Sphinx stage: **437.07 s** (Sphinx 405.97 s + prepare/render 31.10 s). Nift render alone: **0.19 s**; no-change Nift build: **0.211 s (n=5; range 0.203–0.241)**; template edit Nift: **0.208 s (n=5; range 0.207–0.211)**; targeted guide/API page: **8.3 ms / 8.0 ms**.
- Upstream warm Sphinx was not repeated after baseline (notebook execution dominates); Nift-stage warm no-change is 31.08 s (prepare 31.01 s + Nift 0.19 s). Agent search-index stage: 7.7644 s.
- Output: 296 HTML pages, 320 files, 17.8 MB, JS 9.1 KB, CSS 27.9 KB; 294 canonical pages + 3 static meta HTML files; all 295 canonical routes match upstream content exactly (0 mismatches).

Medians with sample counts/range are in `benchmarks/results.json`; expensive upstream pipelines are qualified observations as noted. Benchmark scripts are in `verification/` (copied from campaign scripts) and `scripts/`.

## Reproduce

```sh
# 1. Obtain the pinned upstream source and lockfiles (see investigation/EXTERNAL-INPUTS.md)
# 2. Generate the required upstream stage (Sphinx / Doxygen XML / sbt mdoc / Eleventy source / Next build reference)
# 3. Prepare Nift contexts (paths depend on local checkout)
python3 scripts/prepare.py --help   # project-specific options; see investigation/BASELINE.md
# 4. Publish and verify
nift build --all
python3 verification/verify_sites.py --help
```

The published repository intentionally omits generated pages, dependency trees, lock caches and (for Disney) upstream copyrighted content. Upstream build outputs and source checkouts for OpenUSD/Newton are large and acquired from the pinned revisions; Doxygen extraction is performed by `scripts/doxygen_extract.py` where applicable. Full commands and tool versions are recorded in `investigation/BASELINE.md` and the campaign evidence.

## Known divergences and limitations

- Sphinx cold build executes notebook cells and prints CUDA warnings on CPU-only host; it succeeded without GPU (405.97 s). If GPU-only cells are later required, they must remain an explicit separately identified preparation stage.
- Upstream warm Sphinx/no-change timing was not re-measured because notebooks dominate; Nift-stage warm and incremental times are measured directly.
- Agent variant removes PyData Sphinx theme JS/CSS and uses a compact search index; notebook outputs, math, API docstrings and navigation links are preserved.

## Maintenance and reproduction notes

- Main migration workbook: `MIGRATION.md`; operational handover: `HANDOVER.md`; agent instructions: `AGENTS.md`.
- Incremental behaviour uses Nift tracked-page/dependency state; generated contexts, outputs, subject caches and large acquired inputs are not committed.
- See `investigation/` for baseline, external inputs, parity contract, known divergences and status.

## Licence

Experiment tooling, templates and newly authored scripts: Apache-2.0. Upstream content remains under its upstream licence/notice; see `ATTRIBUTION.md`.
