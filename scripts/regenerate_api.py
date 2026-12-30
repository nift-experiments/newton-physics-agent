#!/usr/bin/env python3
"""Source-driven Newton API model regeneration using Sphinx autodoc against
the live pinned newton/Warp environment.

Full mode builds the pinned docs API surface; selective mode stages only the
requested docs/api module RSTs and regenerates only their module/generated
pages, then merges them into the retained model. No Sphinx output is used for
ordinary publication; this is an explicit API preparation workflow.
"""
from __future__ import annotations
import argparse, gzip, json, os, re, shutil, subprocess, sys, tempfile, time
from pathlib import Path
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
SITE = 'Newton Physics'

def clean(s): return re.sub(r'\s+', ' ', s or '').strip()

def extract_page(path: Path, route: str):
    raw = path.read_text(encoding='utf-8', errors='replace')
    soup = BeautifulSoup(raw, 'html.parser')
    art = soup.select_one('article.bd-article') or soup.select_one('main') or soup.body or soup
    body = ''.join(str(x) for x in art.contents)
    h1 = art.find('h1')
    title_tag = soup.title.get_text(strip=True) if soup.title else SITE
    title = clean(h1.get_text(' ', strip=True).replace('#', '')) if h1 else clean(title_tag.split('—')[0])
    if not title: title = clean(title_tag.split('—')[0]) or route
    p = art.find('p'); desc = clean(p.get_text(' ', strip=True))[:240] if p else ''
    secondary = soup.select_one('.bd-sidebar-secondary'); toc = []; seen = set()
    if secondary:
        for a in secondary.select('a[href^="#"]'):
            href = a.get('href')
            if not href or href == '#' or href in seen: continue
            seen.add(href); text = clean(a.get_text(' ', strip=True))
            if text: toc.append({'id': href[1:], 'text': text})
    canonical = 'https://newton-physics.github.io/newton/stable/' + (route + '.html')
    return {
        'title': title, 'document_title': title_tag,
        'description': desc, 'canonical': canonical, 'body': body, 'toc': toc,
        'has_math': False,
        'has_mermaid': False,
    }

def api_pages(html_root: Path):
    out = {}
    api = html_root / 'api'
    if not api.exists(): return out
    for p in sorted(api.rglob('*.html')):
        rel = p.relative_to(html_root).with_suffix('').as_posix()
        if rel == 'api/_toctree': continue
        out[rel] = extract_page(p, rel)
    return out

def module_pages(docs_root: Path, modules: list[str]):
    pages = set()
    for mod in modules:
        rst = docs_root / 'api' / (mod.replace('.', '_') + '.rst')
        if not rst.exists(): continue
        text = rst.read_text(encoding='utf-8', errors='replace')
        pages.add('api/' + mod.replace('.', '_'))
        for m in re.finditer(r'(?ms)^\s*\.\.\s+autosummary::[^\n]*\n(.*?)(?=^\S|\Z)', text):
            block = m.group(1)
            for line in block.splitlines():
                name = line.strip()
                if not name or name.startswith(':'): continue
                if re.match(r'^[A-Za-z_]\w*$', name):
                    pages.add('api/_generated/' + mod + '.' + name)
    return pages

def build(docs_root: Path, out_html: Path, sphinx: str, source_dir: Path, modules: list[str] | None = None, timeout=1800, jobs: int = 1):
    out_html.mkdir(parents=True, exist_ok=True)
    cmd = [sphinx, '-j', str(jobs), '-b', 'html', '-c', str(docs_root)]
    if modules:
        cmd += [str(source_dir), str(out_html)]
    else:
        cmd += ['-D', 'exclude_patterns=tutorials/**', str(source_dir), str(out_html)]
    p = subprocess.run(cmd, cwd=str(docs_root), capture_output=True, text=True, timeout=timeout)
    if p.returncode != 0:
        raise SystemExit('sphinx API regeneration failed:\n' + ((p.stdout or '') + (p.stderr or ''))[-3000:])


def build_registry(model):
    reg = {}
    for route, rec in model.items():
        body = rec.get('body', '')
        soup = BeautifulSoup(body, 'html.parser')
        for a in soup.select('a.reference.internal'):
            txt = clean(a.get_text(' ', strip=True)).replace('()', '')
            href = a.get('href', '')
            if not txt or not href or href.startswith('#'):
                continue
            # prefer links to generated symbol pages; keep first stable target
            reg.setdefault(txt, (href, a.get('title','')))
        for dt in soup.select('dt.sig[id]'):
            sid = dt.get('id', '')
            name = sid.split('.')[-1]
            if name and route.startswith('api/_generated/'):
                reg.setdefault(name, (route.split('/')[-1] + '.html#' + sid, ''))
    return reg


def restore_links(body, registry):
    soup = BeautifulSoup(body, 'html.parser')
    changed = False
    for em in list(soup.find_all('em')):
        if em.find_parent('a') is not None:
            continue
        txt = clean(em.get_text(' ', strip=True))
        key = txt.replace('()', '')
        val = registry.get(key) or registry.get(txt)
        if not val:
            continue
        href, title = val if isinstance(val, tuple) else (val, '')
        attrs = {'class': 'reference internal', 'href': href}
        if title: attrs['title'] = title
        a = soup.new_tag('a', attrs=attrs)
        em.wrap(a); changed = True
    return str(soup) if changed else body

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--docs-root', default='/data/upstream/newton/docs')
    ap.add_argument('--sphinx-build', default='/data/upstream/newton/.venv/bin/sphinx-build')
    ap.add_argument('--model', default=str(ROOT/'source'/'api-model.json.gz'))
    ap.add_argument('--modules', nargs='*', default=[])
    ap.add_argument('--full', action='store_true')
    ap.add_argument('--timeout', type=int, default=1800); ap.add_argument('--jobs', type=int, default=1)
    a = ap.parse_args()
    t0 = time.perf_counter(); docs = Path(a.docs_root); model_path = Path(a.model)
    tmp = Path(tempfile.mkdtemp(prefix='newton-api-regen-'))
    try:
        if a.full or not a.modules:
            build(docs, tmp/'html', a.sphinx_build, docs, None, a.timeout, a.jobs)
            pages = api_pages(tmp/'html')
            if not pages: raise SystemExit('no API pages produced')
            model = pages
            mode = 'full'
        else:
            src = tmp/'src'; (src/'api').mkdir(parents=True, exist_ok=True)
            for mod in a.modules:
                rst = docs/'api'/(mod.replace('.', '_')+'.rst')
                if not rst.exists(): raise SystemExit(f'missing module RST: {rst}')
                shutil.copyfile(rst, src/'api'/rst.name)
            (src/'index.rst').write_text('Newton API\n==========\n\n.. toctree::\n   :maxdepth: 1\n\n' + ''.join(f'   api/{m.replace(".", "_")}\n' for m in a.modules))
            build(docs, tmp/'html', a.sphinx_build, src, a.modules, a.timeout, a.jobs)
            all_pages = api_pages(tmp/'html')
            expected = module_pages(docs, a.modules)
            pages = {k:v for k,v in all_pages.items() if k in expected or any(k.startswith('api/_generated/'+m+'.') for m in a.modules)}
            if not pages: raise SystemExit('no selected API pages produced')
            old = json.loads(gzip.decompress(model_path.read_bytes())) if model_path.exists() else {}
            registry = build_registry(old)
            for rec in pages.values():
                if 'body' in rec:
                    rec['body'] = restore_links(rec['body'], registry)
            model = {k:v for k,v in old.items() if not (k in expected or any(k.startswith('api/_generated/'+m+'.') for m in a.modules))}
            model.update(pages); mode = 'selective'
        model_path.parent.mkdir(parents=True, exist_ok=True)
        data = gzip.compress(json.dumps(model, ensure_ascii=False, separators=(',',':')).encode('utf-8'), mtime=0)
        model_path.write_bytes(data)
        print(json.dumps({'ok': True, 'mode': mode, 'modules': a.modules, 'pages': len(pages), 'model_pages': len(model),
                          'seconds': round(time.perf_counter()-t0, 3), 'model': str(model_path), 'bytes': len(data)}))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

if __name__ == '__main__': main()
