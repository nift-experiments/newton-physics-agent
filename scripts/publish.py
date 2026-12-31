#!/usr/bin/env python3
from __future__ import annotations
import argparse,json,re,subprocess,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
ROOT=Path(__file__).resolve().parents[1]
NIFT='/root/bin/nift' if Path('/root/bin/nift').exists() else '/home/nick/.local/bin/nift'
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--docs-root'); ap.add_argument('--api-model'); ap.add_argument('--seed-dir'); ap.add_argument('--exec-python'); ap.add_argument('--newton-repo')
    ap.add_argument('--nift',default=NIFT); ap.add_argument('--all',action='store_true'); ap.add_argument('--stage',default='all'); ap.add_argument('--notebook-workers',type=int,default=1)
    ap.add_argument('--warp-preload-jobs',type=int,default=0)
    ap.add_argument('--api-jobs',type=int,default=1)
    ap.add_argument('--regenerate-api',action='store_true'); ap.add_argument('--api-modules',nargs='*',default=[]); ap.add_argument('--sphinx-build',default='/data/upstream/newton/.venv/bin/sphinx-build')
    a=ap.parse_args(); t0=time.perf_counter()
    if a.regenerate_api:
        model = a.api_model or str(ROOT/'source'/'api-model.json.gz')
        cmd=[sys.executable, str(ROOT/'scripts'/'regenerate_api.py'), '--docs-root', a.docs_root or '/data/upstream/newton/docs', '--sphinx-build', a.sphinx_build, '--model', model]
        if a.api_modules: cmd += ['--modules', *a.api_modules]
        else: cmd += ['--full']
        cmd += ['--jobs', str(a.api_jobs)]
        r=subprocess.run(cmd, text=True, capture_output=True)
        if r.returncode!=0: sys.stderr.write(r.stdout+r.stderr); raise SystemExit(r.returncode)
    import prepare2
    prep=prepare2.prepare(a.docs_root,a.api_model,seed_dir=a.seed_dir,exec_python=a.exec_python,newton_repo=a.newton_repo,stages=a.stage,notebook_workers=a.notebook_workers,warp_preload_jobs=a.warp_preload_jobs)
    p=subprocess.run([a.nift,'build']+(['--all'] if a.all else []),cwd=ROOT,text=True,capture_output=True)
    if p.returncode!=0:
        sys.stderr.write(p.stdout+p.stderr); raise SystemExit(p.returncode)
    m=re.search(r'📦 (\d+) files? (?:re)?built',p.stdout)
    print(json.dumps({'ok':True,'prep':prep,'rebuilt':int(m.group(1)) if m else 0,'seconds':round(time.perf_counter()-t0,4)},default=str))
if __name__=='__main__': main()
