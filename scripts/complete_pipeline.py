#!/usr/bin/env python3
"""Complete cache-empty Newton documentation pipeline with controlled scheduling.

Stages: source-driven API regeneration (Sphinx autodoc -> validated API model),
source documentation conversion, executable tutorial execution with parallel
Warp module precompilation, then Nift publication. Supports sequential or
concurrent API/notebook scheduling and records every stage wall time.
"""
from __future__ import annotations
import argparse, json, os, re, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--docs-root', required=True)
    ap.add_argument('--newton-repo', required=True)
    ap.add_argument('--exec-python', required=True)
    ap.add_argument('--sphinx-build', default='/data/upstream/newton/.venv/bin/sphinx-build')
    ap.add_argument('--api-model', default=str(ROOT / 'source' / 'api-model.json.gz'))
    ap.add_argument('--nift', default='/root/nift425/nift')
    ap.add_argument('--api-jobs', type=int, default=4)
    ap.add_argument('--notebook-workers', type=int, default=1)
    ap.add_argument('--preload-jobs', type=int, default=8)
    ap.add_argument('--scheduling', choices=['sequential', 'concurrent'], default='concurrent')
    ap.add_argument('--seed-dir')
    a = ap.parse_args()
    wall0 = time.perf_counter()
    api_cmd = [sys.executable, str(SCRIPTS / 'regenerate_api.py'), '--docs-root', a.docs_root,
               '--sphinx-build', a.sphinx_build, '--model', a.api_model, '--full', '--jobs', str(a.api_jobs)]
    import prepare2
    kwargs = dict(docs_root=a.docs_root, api_model=a.api_model, seed_dir=a.seed_dir,
                  exec_python=a.exec_python, newton_repo=a.newton_repo,
                  notebook_workers=a.notebook_workers, warp_preload_jobs=a.preload_jobs)
    result = {'scheduling': a.scheduling, 'api_jobs': a.api_jobs, 'notebook_workers': a.notebook_workers,
              'preload_jobs': a.preload_jobs}
    if a.scheduling == 'sequential':
        t = time.perf_counter()
        r = subprocess.run(api_cmd, capture_output=True, text=True)
        if r.returncode != 0:
            sys.stderr.write(r.stdout + r.stderr); raise SystemExit(r.returncode)
        result['api_regen_seconds'] = round(time.perf_counter() - t, 3)
        t = time.perf_counter()
        prep = prepare2.prepare(**kwargs)
        result['prepare_seconds'] = round(time.perf_counter() - t, 3)
    else:
        t_api = time.perf_counter()
        api_proc = subprocess.Popen(api_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        t = time.perf_counter()
        prep = prepare2.prepare(stages='docs,notebooks', **kwargs)
        result['docs_notebooks_seconds'] = round(time.perf_counter() - t, 3)
        out, err = api_proc.communicate()
        result['api_regen_seconds'] = round(time.perf_counter() - t_api, 3)
        if api_proc.returncode != 0:
            sys.stderr.write(out + err); raise SystemExit(api_proc.returncode)
        t = time.perf_counter()
        prep2 = prepare2.prepare(stages='api,chrome,search,track', **kwargs)
        prep = {**prep, **prep2}
        result['post_prepare_seconds'] = round(time.perf_counter() - t, 3)
    nb = prep.get('notebooks', {}) if isinstance(prep.get('notebooks'), dict) else {}
    result.update({
        'precompile_seconds': nb.get('precompile_seconds', 0.0),
        'notebook_exec_seconds': nb.get('exec_seconds', 0.0),
        'notebooks_executed': nb.get('executed', 0),
        'notebook_timings': nb.get('notebook_timings', {}),
        'prep': prep,
    })
    t = time.perf_counter()
    p = subprocess.run([a.nift, 'build'], cwd=str(ROOT), capture_output=True, text=True)
    if p.returncode != 0:
        sys.stderr.write(p.stdout + p.stderr); raise SystemExit(p.returncode)
    result['nift_seconds'] = round(time.perf_counter() - t, 3)
    m = re.search(r'📦 (\d+) files? (?:re)?built', p.stdout)
    result['rebuilt'] = int(m.group(1)) if m else 0
    result['wall_seconds'] = round(time.perf_counter() - wall0, 3)
    print(json.dumps(result, default=str))

if __name__ == '__main__':
    main()
