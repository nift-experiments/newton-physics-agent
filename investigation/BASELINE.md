# Baseline

- Upstream project: Newton Physics
- Upstream repo/commit: https://github.com/newton-physics/newton @ `59871638a8bf8c8a13b8cd3fe25c4a8b1d5809ca`
- Version: 1.10.0.dev0
- Upstream architecture: Sphinx / Python / Warp API documentation
- Complete upstream pipeline: Sphinx (autodoc/autosummary, Warp introspection, notebooks, math, intersphinx) -> Sphinx HTML + searchindex -> Nift page normalisation -> Nift publication
- Licences: Apache-2.0 experiment code; upstream docs CC-BY-4.0
- Verification: see `../verification/` and `../benchmarks/results.json`.
- Baseline was frozen as source revision + lockfiles/tool versions + measured build commands; generated upstream output is kept on the benchmark host only and summarised in `README.md` and evidence files.
