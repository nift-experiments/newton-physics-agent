#!/usr/bin/env python3
"""Fingerprint external Newton inputs for Nift v4.25 task cache keys.

The upstream repository, documentation source, notebook seed and compiler /
notebook environment live outside the migration repository. This uncached
staging task computes content hashes over every external input used by the
cached publication task and writes a project-local manifest whose hash is a
declared input of publication.
"""
from __future__ import annotations
import hashlib, json, os, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]

def sha_file(p: Path):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''): h.update(chunk)
    return h.hexdigest()

def tree(root: Path, patterns=None, exclude_dirs=('.git', '__pycache__', '.nvenv', 'node_modules')):
    out = {}
    if not root.exists(): return out
    for p in sorted(root.rglob('*')):
        if not p.is_file(): continue
        rel = p.relative_to(root).as_posix()
        if any(part in exclude_dirs for part in Path(rel).parts): continue
        if patterns and not any(p.match(x) for x in patterns): continue
        out[rel] = [p.stat().st_size, sha_file(p)]
    return out

def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    return {'command': cmd, 'returncode': p.returncode, 'output': (p.stdout + p.stderr).strip()[:4000]}

def main():
    docs = Path(os.environ.get('NEWTON_DOCS_ROOT', '/data/upstream/newton/docs'))
    repo = Path(os.environ.get('NEWTON_REPO', '/data/upstream/newton'))
    seed = Path(os.environ.get('NEWTON_SEED_DIR', '/data/work/newton-executed'))
    py = os.environ.get('NEWTON_EXEC_PYTHON', '/data/upstream/newton/.venv/bin/python')
    sphinx = os.environ.get('NEWTON_SPHINX_BUILD', '/data/upstream/newton/.venv/bin/sphinx-build')
    manifest = {
        'schema': 'newton-external-inputs-v1',
        'docs_root': {'path': str(docs), 'files': tree(docs)},
        'newton_package': {'path': str(repo / 'newton'), 'files': tree(repo / 'newton', ['*.py'])},
        'notebook_seed': {'path': str(seed), 'files': tree(seed, ['*.ipynb', '*.fingerprint'])},
        'toolchains': [run([py, '--version']), run([sphinx, '--version']),
                       run([py, '-c', 'import newton, warp, nbconvert; print(getattr(newton,"__version__","?"), warp.__version__, nbconvert.__version__)'])],
        'env': {k: os.environ.get(k, '') for k in ('NEWTON_SPHINX_BUILD', 'WARP_CACHE_PATH', 'WARP_PRELOAD')},
    }
    data = json.dumps(manifest, sort_keys=True, separators=(',', ':')).encode()
    target = ROOT / '.task-inputs.json'
    if target.exists() and target.read_bytes() == data:
        print(json.dumps({'changed': False, 'bytes': len(data)}))
    else:
        tmp = target.with_suffix('.tmp')
        tmp.write_bytes(data); os.replace(tmp, target)
        print(json.dumps({'changed': True, 'bytes': len(data)}))
if __name__ == '__main__':
    main()
