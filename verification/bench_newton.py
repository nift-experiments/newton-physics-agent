#!/usr/bin/env python3
import json, os, re, shutil, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from bench_common import run_timed, summarize, tree_stats, write_json
EV=Path('/data/evidence/newton/bench'); EV.mkdir(parents=True,exist_ok=True)
SPHINX=Path('/data/upstream/newton/docs/_build/html'); NF=Path('/data/work/newton-faithful'); NA=Path('/data/work/newton-agent')
res={'project':'newton','host':'g6-dedicated-4 4vCPU/8GiB us-sea','date':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())}
def elapsed_from_log(path):
    txt=Path(path).read_text(errors='replace')
    m=re.search(r'Elapsed \(wall clock\) time \(h:mm:ss or m:ss\): (\d+):(\d+)\.(\d+)',txt) or re.search(r'Elapsed \(wall clock\) time \(h:mm:ss or m:ss\): (\d+):([\d.]+)',txt)
    if not m: return None
    if len(m.groups())==3: mm,ss,frac=m.groups(); return int(mm)*60+int(ss)+int(frac)/(10**len(frac))
    mm,ss=m.groups(); return int(mm)*60+float(ss)
def rss_from_log(path):
    txt=Path(path).read_text(errors='replace'); m=re.search(r'Maximum resident set size \(kbytes\): (\d+)',txt)
    return round(int(m.group(1))/1024,2) if m else None
res['upstream']={'sphinx_cold_seconds':elapsed_from_log('/data/evidence/newton/baseline/sphinx-build.log'),'sphinx_cold_peak_rss_mib':rss_from_log('/data/evidence/newton/baseline/sphinx-build.log'),'output':tree_stats(SPHINX)}
if (Path('/data/evidence/newton/baseline/sphinx-warm.log')).exists():
    res['upstream']['sphinx_warm_nochange_seconds']=elapsed_from_log('/data/evidence/newton/baseline/sphinx-warm.log')
def clean(root):
    for p in [root/'generated',root/'content']:
        if p.exists(): shutil.rmtree(p); p.mkdir(exist_ok=True)
    for x in (root/'.nift').glob('*'):
        if x.name not in ('config.json','tracked.json'):
            if x.is_dir(): shutil.rmtree(x)
            else: x.unlink()
    pub=root/'public'
    for p in pub.glob('*.html'): p.unlink()
    for d in ['guide','api','concepts','solvers','tutorials','integrations','lab','_static','_images','_sources','data']:
        shutil.rmtree(pub/d,ignore_errors=True)
    for f in ['search-index.json','searchindex.js','objects.inv','py-modindex.html']:
        if (pub/f).exists(): (pub/f).unlink()
    # preserve repo-owned assets/agent.css/js or none for faithful
def prep(root,stage='all'): return run_timed(f'/data/venvs/usd/bin/python scripts/prepare.py --sphinx-html {SPHINX} --stage {stage}',root)
def build(root,target='--all'): return run_timed(f'/root/bin/nift build {target}',root)
sc=res['upstream']['sphinx_cold_seconds'] or 0
for label,root in [('faithful',NF),('agent',NA)]:
    cold=[]; warm=[]; br=[]; nift_no=[]
    for i in range(3):
        clean(root); p=prep(root); b=build(root); cold.append(p['seconds']+b['seconds']); br.append({'prep_all':p['seconds'],'prep_extract':None,'nift':b['seconds'],'prep_rss':p['max_rss_mib'],'nift_rss':b['max_rss_mib']})
        p2=prep(root); b2=build(root); warm.append(p2['seconds']+b2['seconds'])
    for i in range(5): nift_no.append(run_timed('/root/bin/nift build --all',root)['seconds'])
    cp=summarize(cold); wp=summarize(warm)
    res[label]={'cold_nift_stages_only':cp,'warm_nochange_nift_stages_only':wp,'cold_breakdown':br,'nift_nochange':summarize(nift_no),
                'complete_cold_with_sphinx':round(sc+cp['median'],2),'complete_warm_with_sphinx_if_full':(round(res['upstream'].get('sphinx_warm_nochange_seconds',sc)+wp['median'],2)),
                'output':tree_stats(root/'public')}
    tpl=root/'templates/template.html'; origt=tpl.read_text(); te=[]
    for i in range(5):
        tpl.write_text(origt+'\n<!-- benchmark -->'); te.append(run_timed('/root/bin/nift build --all',root)['seconds'])
    tpl.write_text(origt); res[label]['template_edit_nift']=summarize(te)
    # guide/content edit: simulate changing one extracted page metadata body directly? complete stage requires Sphinx; measure prepare extract+assets? clean copy and edit upstream Sphinx HTML copy? We shouldn't mutate baseline; measure prep extract stage only + targeted Nift by editing generated route json of one page temporarily
    mp=root/'generated/routes/guide/installation.json'; orig=mp.read_text()
    ed=[]; edb=[]
    for i in range(3):
        d=json.loads(orig); d['body']=d['body']+f'<!-- bench edit {i} -->'; mp.write_text(json.dumps(d)); b=build(root); ed.append(b['seconds']); edb.append({'nift_targeted_rebuild_of_changed_page':b['seconds']})
    mp.write_text(orig); build(root)
    res[label]['content_edit_nift_only']=summarize(ed)
    # search stage
    if label=='agent':
        ss=[]
        for i in range(2): ss.append(prep(root,'search')['seconds'])
        res[label]['search_index_stage']=summarize(ss)
    # targeted pages
    tg=[]; ta=[]
    for i in range(5):
        tg.append(run_timed('/root/bin/nift build guide/installation',root)['seconds'])
        ta.append(run_timed('/root/bin/nift build api/newton',root)['seconds'])
    res[label]['targeted_guide']=summarize(tg); res[label]['targeted_api']=summarize(ta)
    # initial js
    if label=='agent':
        p=root/'public/index.html'; s=p.read_text(); srcs=re.findall(r'<script[^>]+src="([^"]+)"',s); tot=0; det=[]
        for src in srcs:
            if src.startswith(('http','https')): continue
            q=root/'public'/src.lstrip('/')
            if q.exists(): tot+=q.stat().st_size; det.append([src,q.stat().st_size])
        res[label]['initial_js']={'initial_js_bytes':tot,'scripts':det}
# restore clean outputs
for root in [NF,NA]:
    prep(root); build(root)
write_json(EV/'results.json',res)
print(json.dumps({k:{kk:vv for kk,vv in v.items() if kk not in ('output','cold_breakdown')} for k,v in res.items() if isinstance(v,dict) and k not in ('date','host')},indent=1))
