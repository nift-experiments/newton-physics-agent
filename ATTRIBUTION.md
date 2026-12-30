# Attribution and licence

This is an unofficial Nift Labs experimental migration created for Operation Imagineering. It is not affiliated with, authorised by, sponsored by or endorsed by Newton Physics or any related company or foundation.

## Upstream project

- Repository: https://github.com/newton-physics/newton
- Pinned revision: `59871638a8bf8c8a13b8cd3fe25c4a8b1d5809ca`
- Documentation/release: 1.10.0.dev0
- Stack: Sphinx / Python / Warp API documentation
- Pipeline: Sphinx (autodoc/autosummary, Warp introspection, notebooks, math, intersphinx) -> Sphinx HTML + searchindex -> Nift page normalisation -> Nift publication
- Licence summary: Apache-2.0 experiment code; upstream docs CC-BY-4.0

## Source and content notices

- Source: Python package, RST/Markdown/notebook docs and Sphinx machinery @ Newton commit 59871638
- Code licence: Apache-2.0; documentation licence: CC-BY-4.0 (The Newton Developers)
- Sphinx/PyData theme and notebook assets retain their upstream licences; Warp/Python package remains external.

## Experiment material

Original migration preparation scripts, Nift templates, client CSS/JS, verification harnesses and benchmark tooling are licensed under Apache-2.0 (`LICENSE`). Upstream documentation, code comments, images, logos and generated API text remain the work of their respective authors and are reproduced only where upstream licensing permits. Where redistribution rights are unclear, upstream content is excluded from the published repository and reconstructed locally from the pinned source.

The migration variant is **agent-optimised**. Measurements and verification are specific to the pinned revisions and the single test host recorded in the evidence files. No upstream maintainers were contacted.
