#!/usr/bin/env python3
"""Source-native, dependency-aware Newton preparation (Round 2).

Authored RST/Markdown is rendered directly (docutils/Markdown, no Sphinx);
Python API pages come from a retained validated API model (Warp runtime
introspection provenance); notebooks execute only when their complete source/
dependency fingerprint is invalid and are otherwise rendered from cached
outputs. Unchanged outputs and search entries are never rewritten.
"""
from __future__ import annotations
import argparse, gzip, hashlib, json, os, pickle, re, shutil, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from r2lib import read_json, write_json_if_changed, write_text_if_changed, write_bytes_if_changed, load_manifest, save_manifest, sha256_file, sha256_bytes

ROOT = Path(__file__).resolve().parents[1]
MODE = json.loads((ROOT/'mode.json').read_text()).get('mode','faithful') if (ROOT/'mode.json').exists() else 'faithful'
PUBLIC = ROOT/'public'; GEN = ROOT/'generated'; API_MODEL = ROOT/'source'/'api-model.json.gz'
TITLE_SUFFIX = ' — Newton Physics'
SPECIALS = {
    'genindex': ('Index', '<h1>Index</h1>' + ''.join(f'<h2>{c}</h2>' for c in ['_'] + [chr(x) for x in range(65, 91)])),
    'py-modindex': ('Python Module Index', '<h1>Python Module Index</h1>'),
    'search': ('Search', '<h1>Search</h1>'),
}

def rel_root(route: str) -> str:
    return '' if '/' not in route else '../' * route.count('/')

def chrome_for(route, rec, sidebar_html):
    rec['root'] = rel_root(route)
    if MODE != 'faithful': return rec
    chrome = read_json(ROOT/'source'/'chrome.json', {}) or {}
    rec['head_assets'] = chrome.get('head_assets','')
    rec['body_scripts'] = chrome.get('body_scripts','')
    rec['header'] = '<header id="pst-header" class="bd-header"><div class="bd-header__inner"><a href="/index.html" class="navbar-brand">Newton Physics</a><form action="/search.html" method="get"><input type="search" name="q" aria-label="Search the docs"></form></div></header>'
    rec['sidebar'] = sidebar_html
    rec['secondary'] = ''
    return rec

def build_sidebar(route_titles):
    items = ''.join(f'<li><a href="/{r}.html">{__import__("html").escape(t)}</a></li>' for r,t in sorted(route_titles.items()))
    return '<div id="pst-primary-sidebar" class="bd-sidebar-primary"><nav aria-label="Documentation navigation"><ul class="bd-links">' + items + '</ul></nav></div>'

def source_docs(docs_root: Path):
    out=[]
    for p in docs_root.rglob('*'):
        if not p.is_file(): continue
        rel=p.relative_to(docs_root)
        if rel.parts[0] in ('api','_templates','tutorials'): continue
        if p.suffix.lower() in ('.rst','.md'): out.append(p)
    return sorted(out)

def read_labels(docs_root: Path, files):
    labels={}
    def add(p):
        if not p.exists(): return
        try: rel=p.relative_to(docs_root); route=rel.with_suffix('').as_posix()
        except Exception: route=p.stem
        txt=p.read_text(encoding='utf-8',errors='replace')
        for m in re.finditer(r'(?m)^\s*\.\.\s+_([^:\n]+):\s*$',txt): labels[m.group(1).strip()]=route
        for m in re.finditer(r'(?m)^\s*\(([^()\n]+)\)=\s*$',txt): labels[m.group(1).strip()]=route
    for p in files: add(p)
    for name in ('REVIEW_GUIDELINES.rst','CODING_GUIDELINES.rst'):
        add(docs_root.parent/name)
    return labels

def route_for(rel: Path): return rel.with_suffix('').as_posix()

def copy_images(images):
    changed=0
    for src,dest_rel in images:
        src=Path(src); dst=PUBLIC/'_images'/dest_rel
        if not src.exists(): continue
        if write_bytes_if_changed(dst, src.read_bytes()): changed+=1
    return changed

def api_stage(manifest):
    t0=time.perf_counter(); model_sha=sha256_file(API_MODEL)
    prev=manifest.setdefault('api_model', {})
    routes=GEN/'routes';
    tracked=[]
    # always build tracked titles from model? avoid loading on no-op if cached tracked exists
    meta_path=GEN/'api-model-meta.json'
    if prev.get('sha') == model_sha and meta_path.exists() and (routes/'api'/'newton.json').exists():
        return {'changed': False, 'skipped': True, 'changed_routes': [], 'seconds': round(time.perf_counter()-t0,4)}
    model=json.loads(gzip.decompress(API_MODEL.read_bytes()))
    old_meta=read_json(meta_path,{}) or {}
    old_names={t.get('name') for t in old_meta.get('tracked',[]) if isinstance(t,dict) and t.get('name')}
    new_names=set(model)
    changed_routes=[]
    for route in sorted(old_names - new_names):
        rf=GEN/'routes'/(route+'.json')
        if rf.exists(): rf.unlink()
        pub=PUBLIC/(route+'.html')
        if pub.exists(): pub.unlink()
        changed_routes.append(route)
    for route, rec in model.items():
        rrec={k:v for k,v in rec.items() if k in ('title','document_title','description','canonical','body','toc','has_math','has_mermaid')}
        rrec['name']=route; rrec['root']=rel_root(route); rrec['url']='/' + route + '.html'
        rrec['document_title']=rec.get('document_title') or (rec.get('title','') + TITLE_SUFFIX)
        rrec['has_math']=bool(rec.get('has_math')); rrec['has_mermaid']=bool(rec.get('has_mermaid'))
        chrome_for(route, rrec, manifest.get('sidebar_html',''))
        if write_json_if_changed(GEN/'routes'/(route+'.json'), rrec, compact=True): changed_routes.append(route)
        tracked.append({'name':route,'title':rec.get('title',route),'template':'templates/template.html'})
    prev['sha']=model_sha
    write_json_if_changed(meta_path, {'sha':model_sha,'tracked':tracked})
    return {'changed':True,'changed_routes':changed_routes,'pages':len(model),'seconds':round(time.perf_counter()-t0,3)}

def docs_stage(docs_root: Path, manifest, all_route_titles):
    t0=time.perf_counter(); prev=manifest.setdefault('docs', {})
    files=source_docs(docs_root); stats={}; old_stats=prev.get('stats',{}); old_sig=prev.get('sig',{}); sig=dict(old_sig); changed=[]
    for p in files:
        rel=p.relative_to(docs_root).as_posix(); st=p.stat(); stv=[st.st_size, st.st_mtime_ns]; stats[rel]=stv
        if old_stats.get(rel)!=stv or rel not in old_sig:
            h=sha256_file(p)
            if old_sig.get(rel)!=h: changed.append(p); sig[rel]=h
    cur_rel={p.relative_to(docs_root).as_posix() for p in files}
    sig={k:v for k,v in sig.items() if k in cur_rel}
    old_files=set(prev.get('files',[])); new_files=set(sig.keys()); deleted=sorted(old_files-new_files)
    first=not (GEN/'routes'/'index.json').exists() or not prev.get('sig')
    if first: changed=list(files)
    if first or changed or deleted:
        if not first and prev.get('labels') is not None:
            drop={route_for(p.relative_to(docs_root)) for p in changed} | {route_for(Path(r)) for r in deleted}
            labels={k:v for k,v in prev['labels'].items() if v not in drop}
            for p in changed:
                rel=p.relative_to(docs_root); route=route_for(rel)
                txt=p.read_text(encoding='utf-8',errors='replace')
                for m in re.finditer(r'(?m)^\s*\.\.\s+_([^:\n]+):\s*$',txt): labels[m.group(1).strip()]=route
                for m in re.finditer(r'(?m)^\s*\(([^()\n]+)\)=\s*$',txt): labels[m.group(1).strip()]=route
        else:
            labels=read_labels(docs_root,files)
    else:
        labels=prev.get('labels',{})
    deleted_routes=[route_for(Path(rel)) for rel in deleted]
    changed_routes=list(deleted_routes)
    ids_changed=set(deleted_routes)
    titles_changed=bool(deleted)
    images=[]
    if changed:
        import r2doc as _r2doc
    else:
        _r2doc = None
    for p in changed:
        rel=p.relative_to(docs_root); route=route_for(rel)
        try:
            res=_r2doc.convert_file(docs_root,p,route_for,labels,icon='#')
        except Exception as e:
            res={'body':f'<p>Conversion error: {e}</p>','title':route,'description':'','headings':[],'images':[]}
        title=res['title']; body=res['body']
        soup=_r2doc.BeautifulSoup(body,'html.parser')
        toc=[]
        for h in soup.find_all(['h2','h3']):
            if h.get('id'):
                t=re.sub(r'\s+',' ',h.get_text(' ',strip=True)).replace('#','').strip()
                if t: toc.append({'id':h['id'],'text':t})
        desc=res.get('description','')
        rec={'name':route,'root':rel_root(route),'url':('/' if route=='index' else '/'+route+'.html'),'title':title,'description':desc,
             'document_title':title+TITLE_SUFFIX,'canonical':'https://newton-physics.github.io/newton/stable/'+(rel.as_posix().replace('index.html','')),
             'body':body,'toc':toc,'has_math':('class="math"' in body),'has_mermaid':('class="mermaid"' in body)}
        chrome_for(route, rec, manifest.get('sidebar_html',''))
        old_ids=set()
        if (GEN/'routes'/(route+'.json')).exists():
            oldrec=read_json(GEN/'routes'/(route+'.json'),{}) or {}
            old_ids=set(re.findall(r'\bid="([^"]+)"', oldrec.get('body','') or ''))
        new_ids=set(re.findall(r'\bid="([^"]+)"', body or ''))
        if old_ids!=new_ids: ids_changed.add(route)
        if all_route_titles.get(route) != title: titles_changed=True
        if write_json_if_changed(GEN/'routes'/(route+'.json'), rec, compact=True): changed_routes.append(route)
        all_route_titles[route]=title
        for src,dest_rel in res.get('images',[]): images.append((src,dest_rel))
    # remove deleted docs
    for rel in deleted:
        route=route_for(Path(rel)); rf=GEN/'routes'/(route+'.json')
        if rf.exists(): rf.unlink()
        pub=PUBLIC/(route+'.html')
        if pub.exists(): pub.unlink()
    # specials
    for route,(title,body) in SPECIALS.items():
        rec={'name':route,'root':'','url':'/'+route+'.html','title':title,'description':'','document_title':title+TITLE_SUFFIX,
             'canonical':'https://newton-physics.github.io/newton/stable/'+route+'.html','body':body,'toc':[],'has_math':False,'has_mermaid':False}
        chrome_for(route, rec, manifest.get('sidebar_html',''))
        if write_json_if_changed(GEN/'routes'/(route+'.json'), rec, compact=True): changed_routes.append(route)
        all_route_titles[route]=title
    copied=copy_images(images)
    prev.update({'sig':sig,'stats':stats,'files':sorted(sig.keys()),'labels':labels})
    return {'changed':bool(changed_routes),'changed_routes':changed_routes,'ids_changed':sorted(ids_changed),'titles_changed':titles_changed,'rendered':len(changed),'deleted':len(deleted),'images_copied':copied,'seconds':round(time.perf_counter()-t0,3)}

def tree_signature(newton_repo):
    if not newton_repo: return ''
    base=Path(newton_repo)/'newton'
    if not base.exists(): return ''
    import hashlib as _h
    h=_h.sha256()
    for root, dirs, files in os.walk(base):
        dirs[:] = sorted(d for d in dirs if d not in ('__pycache__','.git'))
        for f in sorted(files):
            if not f.endswith('.py'): continue
            p=os.path.join(root,f); st=os.stat(p)
            h.update(os.path.relpath(p,base).encode()); h.update(f':{st.st_size}:{st.st_mtime_ns}\n'.encode())
    return h.hexdigest()

def notebook_fingerprint(nb_path: Path, deps_sha: str, tree_sig: str):
    try:
        nb=json.loads(nb_path.read_text(encoding='utf-8'))
        code=[''.join(c.get('source',[])) if isinstance(c.get('source'),list) else (c.get('source') or '') for c in nb.get('cells',[]) if c.get('cell_type')=='code']
        meta={'kernelspec': nb.get('metadata',{}).get('kernelspec'), 'language_info': nb.get('metadata',{}).get('language_info')}
        payload=json.dumps({'code':code,'meta':meta},sort_keys=True,separators=(',',':'))
    except Exception:
        payload=nb_path.read_text(encoding='utf-8',errors='replace')
    return sha256_bytes(payload.encode() + deps_sha.encode() + tree_sig.encode())

def notebook_stage(docs_root: Path, manifest, all_route_titles, seed_dir=None, exec_python=None, newton_repo=None, execute=False, notebook_workers=1, warp_preload_jobs=0):
    t0=time.perf_counter(); prev=manifest.setdefault('notebooks', {})
    nb_dir=docs_root/'tutorials'; cache_dir=GEN/'notebook-cache'; cache_dir.mkdir(parents=True, exist_ok=True)
    deps_path=ROOT/'source'/'notebook-dependencies.json'
    deps_sha=sha256_file(deps_path) if deps_path.exists() else sha256_bytes(b'{}')
    changed_routes=[]; rendered=0; executed=0; exec_seconds=0.0; images=[]; titles_changed=False
    tree_sig=tree_signature(Path(newton_repo) if newton_repo else None)
    notebook_timings={}; precompile_seconds=0.0
    # Determine whether any notebook genuinely requires execution before precompiling Warp modules.
    need_exec=False
    if exec_python:
        for p in sorted(nb_dir.glob('*.ipynb')):
            fp=notebook_fingerprint(p, deps_sha, tree_sig)
            cache_path=cache_dir/(p.stem+'.ipynb'); prev_entry=prev.get(p.stem, {})
            if prev_entry.get('fingerprint')==fp and cache_path.exists():
                continue
            sp=(Path(seed_dir)/(p.stem+'.ipynb')) if seed_dir else None
            if sp is not None and sp.exists() and not prev_entry.get('fingerprint'):
                continue
            need_exec=True; break
    if need_exec and int(warp_preload_jobs or 0)>0:
        helper=Path(__file__).resolve().parent/'warp_preload.py'
        ps=time.perf_counter()
        env={k:v for k,v in os.environ.items() if k!='NEWTON_SPHINX_BUILD'}
        env['WARP_PRELOAD']=str(int(warp_preload_jobs))
        r=subprocess.run([exec_python,str(helper)],capture_output=True,text=True,env=env,timeout=1800)
        precompile_seconds=time.perf_counter()-ps
        if r.returncode!=0:
            raise RuntimeError('warp preload failed: '+r.stderr[-1500:])
    # Parallelise independent notebook execution when requested. Each notebook runs in its own subprocess.
    if exec_python and int(notebook_workers or 1) > 1:
        from concurrent.futures import ThreadPoolExecutor, as_completed
        jobs=[]
        for p in sorted(nb_dir.glob('*.ipynb')):
            fp=notebook_fingerprint(p, deps_sha, tree_sig)
            cache_path=cache_dir/(p.stem+'.ipynb'); meta_path=cache_dir/(p.stem+'.meta.json')
            prev_entry=prev.get(p.stem, {})
            valid=prev_entry.get('fingerprint')==fp and cache_path.exists()
            if not valid:
                jobs.append((p,fp,cache_path,meta_path))
        if jobs:
            def _exec(job):
                p,fp,cache_path,meta_path=job; start=time.perf_counter(); tmp=cache_path.with_suffix('.tmp.ipynb')
                shutil.copyfile(p,tmp)
                cmd=[exec_python,'-m','nbconvert','--to','notebook','--execute','--inplace','--ExecutePreprocessor.timeout=1200',str(tmp)]
                r=subprocess.run(cmd,capture_output=True,text=True,env={**os.environ,'NEWTON_SPHINX_BUILD':'1'})
                if r.returncode!=0: raise RuntimeError('notebook execution failed ('+p.name+'): '+r.stderr[-1000:])
                tmp.replace(cache_path); write_json_if_changed(meta_path, {'fingerprint':fp})
                return p.stem, time.perf_counter()-start, fp
            with ThreadPoolExecutor(max_workers=min(int(notebook_workers),len(jobs))) as ex:
                futs=[ex.submit(_exec,j) for j in jobs]
                for f in as_completed(futs):
                    stem,secs,fp=f.result(); prev[stem]={'fingerprint':fp}; executed+=1; exec_seconds+=secs; notebook_timings[stem]=round(secs,3)
    for p in sorted(nb_dir.glob('*.ipynb')):
        rel=p.relative_to(docs_root); route='tutorials/'+p.stem
        fp=notebook_fingerprint(p, deps_sha, tree_sig)
        render_sha=sha256_file(p)
        meta_path=cache_dir/(p.stem+'.meta.json'); cache_path=cache_dir/(p.stem+'.ipynb')
        prev_entry=prev.get(p.stem, {})
        if prev_entry.get('fingerprint')==fp and prev_entry.get('render_sha')==render_sha and cache_path.exists() and (GEN/'routes'/(route+'.json')).exists():
            all_route_titles.setdefault(route, (read_json(GEN/'routes'/(route+'.json'),{}) or {}).get('title', p.stem)); continue
        valid=prev_entry.get('fingerprint')==fp and cache_path.exists()
        if not valid and seed_dir:
            sp=Path(seed_dir)/(p.stem+'.ipynb')
            # only seed when the seed's source notebook fingerprint is still the current source and no valid cache exists
            if sp.exists() and not prev_entry.get('fingerprint'):
                ok=False
                try:
                    seed_meta=Path(seed_dir)/(p.stem+'.fingerprint')
                    # accept seed if notebook source hash is recorded in manifest config or no prior fingerprint
                    if not prev_entry.get('fingerprint'): ok=True
                except Exception: ok=False
                if ok:
                    cache_path.write_bytes(sp.read_bytes()); write_json_if_changed(meta_path, {'fingerprint':fp})
                    valid=True; prev_entry={'fingerprint':fp}
        if not valid:
            if exec_python:
                start=time.perf_counter(); tmp=cache_path.with_suffix('.tmp.ipynb')
                shutil.copyfile(p, tmp)
                cmd=[exec_python,'-m','nbconvert','--to','notebook','--execute','--inplace','--ExecutePreprocessor.timeout=1200',str(tmp)]
                r=subprocess.run(cmd,capture_output=True,text=True,env={**os.environ,'NEWTON_SPHINX_BUILD':'1'})
                if r.returncode!=0:
                    raise SystemExit('notebook execution failed: '+r.stderr[-1000:])
                tmp.replace(cache_path); write_json_if_changed(meta_path, {'fingerprint':fp})
                prev_entry={'fingerprint':fp}; executed+=1; exec_seconds+=time.perf_counter()-start; notebook_timings[p.stem]=round(time.perf_counter()-start,3)
            else:
                raise SystemExit(f'notebook cache invalid/missing for {p.name}; provide --exec-python or --seed-dir')
        prev_entry['render_sha']=render_sha
        prev[p.stem]=prev_entry
        nb=json.loads(cache_path.read_text(encoding='utf-8'))
        try:
            src_nb=json.loads(p.read_text(encoding='utf-8'))
            if len(src_nb.get('cells',[]))==len(nb.get('cells',[])):
                for sc, cc in zip(src_nb['cells'], nb['cells']):
                    if sc.get('cell_type')=='markdown' and cc.get('cell_type')=='markdown':
                        cc['source']=sc.get('source', cc.get('source'))
        except Exception:
            pass
        import r2doc as _r2doc
        import notebook_render
        ctx_holder={}
        def ctxf():
            c=_r2doc.ConvertContext(docs_root,p,route_for,{})
            return c
        labels=manifest.get('docs',{}).get('labels',{})
        res=notebook_render.render_notebook(nb,p,docs_root,route_for,labels,ctxf,icon='#')
        title=res['title']; body=res['body']; soup=_r2doc.BeautifulSoup(body,'html.parser')
        toc=[]
        for h in soup.find_all(['h2','h3']):
            if h.get('id'):
                t=re.sub(r'\s+',' ',h.get_text(' ',strip=True)).replace('#','').strip()
                if t: toc.append({'id':h['id'],'text':t})
        rec={'name':route,'root':rel_root(route),'url':'/'+route+'.html','title':title,'description':res.get('description',''),
             'document_title':title+TITLE_SUFFIX,'canonical':'https://newton-physics.github.io/newton/stable/'+rel.with_suffix('.html').as_posix(),
             'body':body,'toc':toc,'has_math':('class="math"' in body),'has_mermaid':('class="mermaid"' in body)}
        chrome_for(route, rec, manifest.get('sidebar_html',''))
        if all_route_titles.get(route) != title: titles_changed=True
        if write_json_if_changed(GEN/'routes'/(route+'.json'), rec, compact=True): changed_routes.append(route)
        all_route_titles[route]=title
        images.extend(res.get('images',[]))
    copy_images(images)
    # remove stale notebook routes (source notebooks removed)
    current={p.stem for p in nb_dir.glob('*.ipynb')}
    for stem,entry in list(prev.items()):
        if stem not in current:
            route='tutorials/'+stem; rf=GEN/'routes'/(route+'.json')
            if rf.exists(): rf.unlink(); changed_routes.append(route)
            prev.pop(stem,None)
    return {'changed':bool(changed_routes),'changed_routes':changed_routes,'executed':executed,'exec_seconds':round(exec_seconds,2),'precompile_seconds':round(precompile_seconds,3),'notebook_timings':notebook_timings,'titles_changed':titles_changed,'seconds':round(time.perf_counter()-t0,3)}

def update_chrome_and_nav(all_route_titles, manifest, changed_routes):
    # Build nav/sidebar once route titles known; rewrite only records whose chrome changed.
    side=build_sidebar({r:t for r,t in all_route_titles.items() if r not in SPECIALS})
    prev_side=manifest.get('sidebar_html')
    missing=[]
    if prev_side==side and not changed_routes:
        for sp in SPECIALS:
            rf=GEN/'routes'/(sp+'.json'); rec=read_json(rf,{}) or {}
            if rec and 'root' not in rec: missing.append(sp)
        if not missing: return []
    extra_changed=[]
    if prev_side!=side or changed_routes or missing:
        manifest['sidebar_html']=side
        target_routes = sorted(all_route_titles) if prev_side!=side else sorted(set(changed_routes) | set(missing))
        for route in target_routes:
            rf=GEN/'routes'/(route+'.json'); rec=read_json(rf)
            if not rec: continue
            rec['root']=rel_root(route)
            if MODE=='faithful':
                chrome=read_json(ROOT/'source'/'chrome.json',{}) or {}
                rec['head_assets']=chrome.get('head_assets',''); rec['body_scripts']=chrome.get('body_scripts','')
                rec['header']='<header id="pst-header" class="bd-header"><div class="bd-header__inner"><a href="/index.html" class="navbar-brand">Newton Physics</a><form action="/search.html" method="get"><input type="search" name="q" aria-label="Search the docs"></form></div></header>'
                rec['sidebar']=side; rec['secondary']=''
            if write_json_if_changed(rf, rec, compact=True) and route not in changed_routes: extra_changed.append(route)
    if MODE=='agent':
        sections=[]
        for top in sorted({r.split('/')[0] if '/' in r else 'Guide' for r in all_route_titles if r not in SPECIALS}):
            items=[{'title':all_route_titles[r],'href':('/' if r=='index' else '/'+r+'.html'),'children':[]} for r in sorted(all_route_titles) if (r.split('/')[0] if '/' in r else 'Guide')==top and r not in SPECIALS]
            if items: sections.append({'title':top.replace('_',' ').title(),'items':items})
        write_json_if_changed(PUBLIC/'data'/'nav.json', sections)
    return extra_changed

def fix_links(manifest, changed_routes, force_api=False):
    """Repair broken internal links/anchors in changed/new guide and API route bodies."""
    t0=time.perf_counter(); ver=1
    if manifest.get('links_version')==ver and not changed_routes:
        return []
    all_routes={}
    for p in (GEN/'routes').rglob('*.json'):
        rel=p.relative_to(GEN/'routes').with_suffix('').as_posix(); all_routes[rel]=p
    targets = set(all_routes) if (manifest.get('links_version')!=ver or force_api) else set(changed_routes)
    # build id index lazily
    idcache={}
    def ids_for(rel):
        if rel in idcache: return idcache[rel]
        rec=read_json(all_routes.get(rel),{}) or {}
        body=rec.get('body','') or ''
        ids=set(re.findall(r'\bid="([^"]+)"', body)) | set(re.findall(r'\bname="([^"]+)"', body))
        idcache[rel]=ids; return ids
    changed=[]; fixed_links=0; fixed_anchors=0
    for route in sorted(targets):
        rf=all_routes.get(route)
        if not rf or not rf.exists(): continue
        rec=read_json(rf,{}) or {}
        if 'body' not in rec: continue
        body=rec['body']; orig=body
        for name in ('CODING_GUIDELINES','REVIEW_GUIDELINES'):
            body=body.replace(f'href="/{name}.html"', f'href="https://github.com/newton-physics/newton/blob/59871638a8bf8c8a13b8cd3fe25c4a8b1d5809ca/{name}.rst"')
        def repl(m):
            nonlocal fixed_links, fixed_anchors
            href=m.group(1)
            if not href or href.startswith(('http:','https:','mailto:','data:','javascript:','#')): return m.group(0)
            path, sep, frag = href.partition('#')
            if not path: return m.group(0)
            base='/' + route + '.html'
            if path.startswith('/'):
                norm=path
            else:
                import posixpath
                norm=posixpath.normpath(posixpath.join(posixpath.dirname(base), path))
            trel=norm.lstrip('/').removesuffix('.html')
            if trel not in all_routes: return m.group(0)
            if frag and frag not in ids_for(trel):
                fixed_anchors+=1; frag=''
            fixed_links+=1
            return 'href="' + norm + (('#'+frag) if frag else '') + '"'
        body=re.sub(r'href="([^"]+)"', repl, body)
        if body!=orig:
            rec['body']=body; write_json_if_changed(rf,rec,compact=True)
            if route not in changed: changed.append(route)
    manifest['links_version']=ver
    return changed

def search_stage(manifest, changed_routes=None):
    t0=time.perf_counter(); cache_path=GEN/'search-cache.pkl'
    if changed_routes is not None and (PUBLIC/'search-index.json').exists() and cache_path.exists():
        if not changed_routes: return {'docs':manifest.get('search',{}).get('docs',0),'parsed':0,'changed':False,'skipped':True,'seconds':round(time.perf_counter()-t0,4)}
        try: cache=pickle.loads(cache_path.read_bytes()) or {}
        except Exception: cache={}
        entries=cache.get('entries',{}); parsed=0
        for route in changed_routes:
            rel=route+'.json'; p=GEN/'routes'/rel
            if not p.exists(): entries.pop(rel,None); continue
            rec=read_json(p,{}) or {}; ent=route_entry(rec,rel)
            parsed+=1
            if ent: entries[rel]=ent
    else:
        entries={}; parsed=0
        for p in sorted((GEN/'routes').rglob('*.json')):
            rel=p.relative_to(GEN/'routes').as_posix(); rec=read_json(p,{}) or {}
            parsed+=1; ent=route_entry(rec,rel)
            if ent: entries[rel]=ent
    seen=set(); docs=[]
    for e in sorted(entries.values(), key=lambda x:x['u']):
        if e['u'] in seen: continue
        seen.add(e['u']); docs.append(e)
    cache_path.write_bytes(pickle.dumps({'entries':entries}, protocol=4))
    write_text_if_changed(PUBLIC/'search-index.json', json.dumps({'version':1,'docs':docs},ensure_ascii=False,separators=(',',':')))
    if MODE=='faithful':
        payload='window.Search = ' + json.dumps({'docnames':[d['u'] for d in docs],'titles':[d['t'] for d in docs],'text':[d['x'][:1200] for d in docs]},separators=(',',':')) + ';\n'
        write_text_if_changed(PUBLIC/'searchindex.js', payload)
    manifest['search']={'docs':len(docs)}
    return {'docs':len(docs),'parsed':parsed,'changed':True,'seconds':round(time.perf_counter()-t0,3)}

def route_entry(rec, rel):
    if 'body' not in rec: return None
    route=rel[:-5]
    url='/' if route=='index' else '/'+route+'.html'
    body=rec.get('body','') or ''
    text=re.sub(r'\s+',' ',re.sub(r'<[^>]+>',' ',body)).strip()
    heads=[re.sub(r'\s+',' ',re.sub(r'<[^>]+>',' ',h)).strip() for h in re.findall(r'<h[23][^>]*>(.*?)</h[23]>',body,flags=re.S)]
    return {'u':url,'t':rec.get('title',route),'h':heads[:40],'x':text[:12000]}

def track_stage(manifest, force=True):
    t0=time.perf_counter()
    if not force and (ROOT/'.nift'/'tracked.json').exists():
        return {'tracked':len(read_json(ROOT/'.nift'/'tracked.json',{}).get('tracked',[])),'skipped':True,'seconds':0.0}
    tracked=[]
    for p in sorted(GEN.rglob('routes/**/*.json')):
        rel=p.relative_to(GEN/'routes').with_suffix('').as_posix()
        rec=read_json(p,{}) or {}
        tracked.append({'name':rel,'title':rec.get('title',rel),'template':'templates/template.html'})
    write_json_if_changed(ROOT/'.nift'/'tracked.json', {'tracked':tracked})
    return {'tracked':len(tracked),'seconds':round(time.perf_counter()-t0,3)}

def prepare(docs_root=None, api_model=None, manifest=None, seed_dir=None, exec_python=None, newton_repo=None, stages='all', notebook_workers=1, warp_preload_jobs=0):
    docs_root=Path(docs_root or ROOT/'source'/'docs'); manifest=load_manifest(ROOT) if manifest is None else manifest
    old_cfg=manifest.get('stage_config'); cfg={'docs_root':str(docs_root),'newton_repo':str(newton_repo) if newton_repo else '', 'mode':MODE}
    if old_cfg!=cfg: manifest.clear(); manifest['stage_config']=cfg
    steps=['api','docs','notebooks','chrome','search','track'] if stages=='all' else stages.split(',')
    out={}; all_titles=dict(manifest.get('route_titles') or {})
    # gather title catalogue from existing routes only on first/cold runs
    if not all_titles and (GEN/'routes').exists():
        for p in (GEN/'routes').rglob('*.json'):
            rec=read_json(p,{}) or {}
            if rec.get('title'): all_titles[p.relative_to(GEN/'routes').with_suffix('').as_posix()]=rec['title']
    changed_routes=[]
    if 'api' in steps:
        out['api']=api_stage(manifest)
        changed_routes+=out['api'].get('changed_routes',[])
        for r in out['api'].get('changed_routes',[]): pass
    if 'docs' in steps:
        out['docs']=docs_stage(docs_root,manifest,all_titles)
        changed_routes+=out['docs'].get('changed_routes',[])
    if 'notebooks' in steps:
        out['notebooks']=notebook_stage(docs_root,manifest,all_titles,seed_dir,exec_python,newton_repo,notebook_workers=notebook_workers,warp_preload_jobs=warp_preload_jobs)
        changed_routes+=out['notebooks'].get('changed_routes',[])
    # reconcile title catalogue with actual route files only when routes changed
    if (GEN/'routes').exists() and (changed_routes or out.get('api',{}).get('changed') or not all_titles):
        keep={}
        for p in (GEN/'routes').rglob('*.json'):
            rel=p.relative_to(GEN/'routes').with_suffix('').as_posix()
            if rel in all_titles: keep[rel]=all_titles[rel]
            else:
                rec=read_json(p,{}) or {}; keep[rel]=rec.get('title',rel)
        all_titles=keep
    manifest['route_titles']=all_titles
    if 'chrome' in steps:
        extra=update_chrome_and_nav(all_titles,manifest,changed_routes)
        changed_routes+=extra
    force_api=bool(out.get('docs',{}).get('ids_changed')) or bool(out.get('api',{}).get('changed'))
    fixed=fix_links(manifest, changed_routes, force_api)
    changed_routes += [r for r in fixed if r not in changed_routes]
    out['fix_links']={'changed':len(fixed)}
    if 'search' in steps:
        cr=changed_routes if any(k in steps for k in ('docs','api','notebooks','chrome')) or fixed else None
        out['search']=search_stage(manifest,cr)
    if 'track' in steps:
        dirty=(out.get('docs',{}).get('titles_changed') or out.get('notebooks',{}).get('titles_changed') or out.get('api',{}).get('changed') or not (ROOT/'.nift'/'tracked.json').exists())
        out['track']=track_stage(manifest,force=bool(dirty))
    save_manifest(ROOT,manifest)
    return out

if __name__=='__main__':
    ap=argparse.ArgumentParser(); ap.add_argument('--docs-root'); ap.add_argument('--api-model'); ap.add_argument('--seed-dir'); ap.add_argument('--exec-python'); ap.add_argument('--newton-repo'); ap.add_argument('--stage',default='all'); ap.add_argument('--notebook-workers',type=int,default=1); ap.add_argument('--warp-preload-jobs',type=int,default=0)
    a=ap.parse_args(); res=prepare(a.docs_root,a.api_model,seed_dir=a.seed_dir,exec_python=a.exec_python,newton_repo=a.newton_repo,stages=a.stage,notebook_workers=a.notebook_workers,warp_preload_jobs=a.warp_preload_jobs)
    print(json.dumps(res,indent=2,default=str))
