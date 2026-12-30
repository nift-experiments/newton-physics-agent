#!/usr/bin/env python3
"""Normalise a pinned Sphinx HTML build for the Newton Physics Nift migration.

The Sphinx build (autodoc, autosummary, Warp introspection, notebooks, math and
cross references) is an explicit external compatibility stage. This script owns
page extraction, navigation metadata, static assets and Nift tracking.
"""
from __future__ import annotations
import argparse, hashlib, json, os, re, shutil, sys, time
from pathlib import Path
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse

ROOT = Path(__file__).resolve().parents[1]
MODE = (ROOT / 'migration.json').read_text().strip() if (ROOT / 'migration.json').exists() else 'faithful'
if (ROOT / 'mode.json').exists():
    MODE = json.loads((ROOT / 'mode.json').read_text()).get('mode', MODE)
CONTENT = ROOT / 'content'; PUBLIC = ROOT / 'public'; GEN = ROOT / 'generated'
SITE_TITLE = 'Newton Physics'

def write_if_changed(path: Path, data: bytes) -> bool:
    if path.exists():
        try:
            if path.read_bytes() == data: return False
        except OSError: pass
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f'.{path.name}.tmp{os.getpid()}')
    tmp.write_bytes(data); os.replace(tmp, path); return True

def write_text(path: Path, text: str) -> bool:
    return write_if_changed(path, text.encode('utf-8'))

def rel_root(name: str) -> str:
    depth = name.count('/')
    return '' if depth == 0 else '../' * depth

def html_file_to_name(rel: Path) -> str:
    s = rel.as_posix()
    if s == 'index.html': return 'index'
    return s[:-len('.html')]

def name_to_url(name: str) -> str:
    return '/' if name == 'index' else f'/{name}.html'

def clean_text(s: str) -> str:
    return re.sub(r'\s+', ' ', s or '').strip()

def extract_head_assets(soup, page_dir: str, page_url: str):
    out = []
    for el in soup.head.find_all(['link', 'script', 'style', 'noscript'], recursive=False):
        if el.name == 'link':
            rel = ' '.join(el.get('rel') or [])
            if not rel: continue
            if any(k in rel for k in ('stylesheet','icon','preload','modulepreload','manifest','alternate')):
                out.append(str(el))
        elif el.name == 'script':
            out.append(str(el))
        elif el.name == 'style':
            out.append(str(el))
    return '\n'.join(out)

def extract_body_scripts(soup):
    keep = []
    for sc in soup.body.find_all('script'):
        if sc.find_parent(['article', 'header', 'nav', 'footer']): continue
        src = sc.get('src') or ''
        # shared end-of-body scripts (theme, search, bootstrap) belong in faithful shell;
        # agent shell includes its own assets and targeted math/mermaid helpers.
        keep.append(str(sc))
    return '\n'.join(keep)

def extract_page(path: Path, rel: Path):
    raw = path.read_text(encoding='utf-8', errors='replace')
    soup = BeautifulSoup(raw, 'html.parser')
    name = html_file_to_name(rel)
    art = soup.select_one('article.bd-article')
    if art is None:
        art = soup.select_one('main') or soup.body or soup
    body_html = ''.join(str(x) for x in art.contents)
    # upstream Sphinx search page contains an inline jQuery call without jQuery
    body_html = body_html.replace("<script>$('#fallback').hide();</script>", "<script>document.addEventListener('DOMContentLoaded',function(){var f=document.getElementById('fallback');if(f)f.hidden=true;});</script>")
    h1 = art.find('h1')
    title_tag = soup.title.get_text(strip=True) if soup.title else SITE_TITLE
    page_title = clean_text(h1.get_text(' ', strip=True).replace('#', '')) if h1 else clean_text(title_tag.split('—')[0])
    if not page_title: page_title = clean_text(title_tag.split('—')[0]) or name
    desc = ''
    p = art.find('p')
    if p: desc = clean_text(p.get_text(' ', strip=True))[:240]
    header = soup.select_one('#pst-header')
    sidebar = soup.select_one('#pst-primary-sidebar')
    secondary = soup.select_one('.bd-sidebar-secondary')
    head_assets = extract_head_assets(soup, rel.parent.as_posix(), '/' + rel.as_posix())
    body_scripts = extract_body_scripts(soup)
    has_math = bool(soup.select('.math, script[src*="mathjax"]'))
    has_mermaid = bool(soup.select('.mermaid')) or 'mermaid-nbsphinx' in raw
    toc = []
    if secondary:
        seen = set()
        for a in secondary.select('a[href^="#"]'):
            href = a.get('href')
            if not href or href == '#' or href in seen: continue
            seen.add(href)
            text = clean_text(a.get_text(' ', strip=True))
            if text: toc.append({'id': href[1:], 'text': text})
    rec = {
        'name': name, 'url': name_to_url(name), 'root': rel_root(name),
        'title': page_title, 'site_title': SITE_TITLE, 'document_title': title_tag,
        'description': desc, 'canonical': 'https://newton-physics.github.io/newton/stable/' + (rel.as_posix().removesuffix('index.html')),
        'has_math': has_math, 'has_mermaid': has_mermaid,
        'header': str(header) if header else '', 'sidebar': str(sidebar) if sidebar else '',
        'secondary': str(secondary) if secondary else '',
        'toc': toc,
        'head_assets': head_assets, 'body_scripts': body_scripts, 'body': body_html,
    }
    return name, body_html, rec

def nav_from_sidebar(soup, page_rel: Path):
    sb = soup.select_one('#pst-primary-sidebar')
    if not sb: return []
    start = sb.select_one('.sidebar-primary-items__start') or sb
    base_url = 'https://example.invalid/' + page_rel.as_posix()
    def fix(href):
        if not href or href == '#': return ''
        u = urljoin(base_url, href)
        p = urlparse(u)
        if p.hostname != 'example.invalid': return u
        path = p.path
        if path.endswith('/index.html'): path = path[:-len('index.html')]
        return path
    sections = []
    toc_root = start.select_one('.bd-toc-item') or start
    current_section = None
    def parse_item(li):
        a = li.find('a', recursive=False)
        title = clean_text(a.get_text(' ', strip=True)) if a else ''
        href = fix(a.get('href')) if a else ''
        children = []
        ul = li.find('ul', recursive=False)
        if ul:
            for child in ul.find_all('li', recursive=False):
                children.append(parse_item(child))
        return {'title': title, 'href': href, 'children': children}
    for child in toc_root.find_all(recursive=False):
        cls = child.get('class') or []
        if child.name == 'p' and 'caption' in cls:
            current_section = {'title': clean_text(child.get_text(' ', strip=True)), 'items': []}
            sections.append(current_section)
        elif child.name == 'ul':
            if current_section is None:
                current_section = {'title': '', 'items': []}; sections.append(current_section)
            for li in child.find_all('li', recursive=False):
                children = []
                sub = li.find('ul', recursive=False)
                if sub:
                    for c in sub.find_all('li', recursive=False):
                        children.append(parse_item(c))
                a = li.find('a', recursive=False)
                if a:
                    current_section['items'].append({
                        'title': clean_text(a.get_text(' ', strip=True)),
                        'href': fix(a.get('href')), 'children': children})
        elif child.name == 'div':
            # some Sphinx versions include nav container div
            pass
    return [s for s in sections if s['items']]

def extract(sphinx_html: Path, force=False):
    t0 = time.perf_counter()
    files = sorted(p for p in sphinx_html.rglob('*.html') if not any(part in ('_static','_sources','_images') for part in p.relative_to(sphinx_html).parts))
    tracked = []
    count = 0
    sample_soup = None
    for p in files:
        rel = p.relative_to(sphinx_html)
        if rel.as_posix() == '404.html': continue
        name, body, rec = extract_page(p, rel)
        if sample_soup is None or rel.as_posix() == 'guide/installation.html':
            sample_soup = BeautifulSoup(p.read_text(encoding='utf-8', errors='replace'), 'html.parser')
        write_text(GEN / 'routes' / (name + '.json'), json.dumps(rec, ensure_ascii=False, separators=(',', ':')))
        tracked.append({'name': name, 'title': rec['title'], 'template': 'templates/template.html'})
        count += 1
    if sample_soup is None and files:
        sample_soup = BeautifulSoup(files[0].read_text(encoding='utf-8', errors='replace'), 'html.parser')
    nav = nav_from_sidebar(sample_soup, Path('guide/installation.html')) if sample_soup else []
    if not nav and sample_soup:
        nav = nav_from_sidebar(sample_soup, files[0].relative_to(sphinx_html))
    nav_text = json.dumps(nav, ensure_ascii=False, indent=1)
    write_text(ROOT / 'data' / 'nav.json', nav_text)
    if MODE == 'agent': write_text(PUBLIC / 'data' / 'nav.json', nav_text)
    write_text(ROOT / '.nift' / 'tracked.json', json.dumps({'tracked': tracked}, indent=2))
    # A faithful Sphinx page normally includes genindex/search/py-modindex; keep them.
    write_text(GEN / 'site.json', json.dumps({'title': SITE_TITLE, 'routes': count, 'source': 'https://github.com/newton-physics/newton', 'version': '1.10.0.dev0'}, indent=1))
    return {'pages': count, 'nav_sections': len(nav), 'seconds': round(time.perf_counter() - t0, 3)}

def copy_asset(src: Path, dst: Path, stats: dict):
    if not src.is_file(): return
    data = src.read_bytes()
    if write_if_changed(dst, data):
        stats['copied'] += 1; stats['bytes'] += len(data)
    else:
        stats['unchanged'] += 1

def assets(sphinx_html: Path):
    t0 = time.perf_counter(); stats = {'copied': 0, 'unchanged': 0, 'bytes': 0}
    if MODE == 'faithful':
        for d in ('_static','_images','_sources'):
            s = sphinx_html / d
            if not s.exists(): continue
            for p in s.rglob('*'):
                if p.is_file():
                    rel = p.relative_to(sphinx_html)
                    copy_asset(p, PUBLIC / rel, stats)
        for f in ('searchindex.js','objects.inv','py-modindex.html'):
            p = sphinx_html / f
            if p.is_file() and f != 'py-modindex.html':
                copy_asset(p, PUBLIC / f, stats)
    else:
        # Agent: copy only assets actually referenced by extracted pages plus images/notebook media.
        referenced = set()
        for p in (GEN/'routes').rglob('*.json'):
            try: rec = json.loads(p.read_text(encoding='utf-8'))
            except Exception: continue
            text = rec.get('body',''); name = rec.get('name','index')
            base = 'https://example.invalid/' + name_to_url(name)
            for m in re.finditer(r'(?:src|href|data-src)="([^"]+)"', text):
                u = m.group(1)
                if not u or u.startswith(('http:','https:','data:','#','mailto:')): continue
                path = urlparse(urljoin(base, u)).path
                if path.startswith('/_static/') or path.startswith('/_images/'):
                    referenced.add(path.lstrip('/'))
        for p in (sphinx_html / '_images').rglob('*'):
            if p.is_file(): referenced.add(p.relative_to(sphinx_html).as_posix())
        # Always include styling required by generated Sphinx/Pygments/nbsphinx markup.
        for extra in ('_static/pygments.css','_static/nbsphinx-code-cells.css','_static/nbsphinx-gallery.css','_static/mermaid-nbsphinx.js'):
            if (sphinx_html / extra).is_file(): referenced.add(extra)
        for rel in sorted(referenced):
            if '..' in Path(rel).parts: continue
            p = sphinx_html / rel
            if p.is_file():
                copy_asset(p, PUBLIC / rel, stats)
                if rel.endswith('.css'):
                    css = p.read_text(encoding='utf-8', errors='replace')
                    # Copy url() assets next to CSS if present
                    for m in re.finditer(r'url\(([^)]+)\)', css):
                        u = m.group(1).strip('\'"')
                        if u.startswith(('data:','http')): continue
                        cp = (p.parent / u).resolve()
                        try: cr = cp.relative_to(sphinx_html.resolve())
                        except ValueError: continue
                        if cp.is_file(): copy_asset(cp, PUBLIC / cr, stats)
    return {'copied': stats['copied'], 'unchanged': stats['unchanged'], 'bytes': stats['bytes'], 'seconds': round(time.perf_counter()-t0,3)}

def search(sphinx_html: Path):
    if MODE == 'faithful':
        # Sphinx searchindex.js is already extracted by the Sphinx stage.
        return {'mode': 'sphinx', 'index_bytes': (sphinx_html / 'searchindex.js').stat().st_size if (sphinx_html/'searchindex.js').exists() else 0, 'seconds': 0.0}
    t0 = time.perf_counter()
    docs = []
    for p in sorted((GEN/'routes').rglob('*.json')):
        rec = json.loads(p.read_text(encoding='utf-8'))
        name = rec.get('name', '')
        soup = BeautifulSoup(rec.get('body',''), 'html.parser')
        art = soup
        h1 = art.find('h1')
        title = rec.get('title') or (clean_text(h1.get_text(' ', strip=True).replace('#','')) if h1 else name)
        heads = [clean_text(x.get_text(' ', strip=True).replace('#','')) for x in art.find_all(['h2','h3'])]
        text = clean_text(art.get_text(' ', strip=True))
        docs.append({'u': rec.get('url', name_to_url(name)), 't': title, 'h': heads[:40], 'x': text[:12000]})
    docs.sort(key=lambda d: d['u'])
    data = json.dumps({'version': 1, 'docs': docs}, ensure_ascii=False, separators=(',', ':'))
    write_text(PUBLIC / 'search-index.json', data)
    return {'mode': 'agent', 'docs': len(docs), 'index_bytes': len(data.encode()), 'seconds': round(time.perf_counter()-t0,3)}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--sphinx-html', required=True)
    ap.add_argument('--stage', default='all', choices=['all','extract','assets','search'])
    args = ap.parse_args()
    sh = Path(args.sphinx_html)
    out = {}
    if args.stage in ('all','extract'): out['extract'] = extract(sh)
    if args.stage in ('all','assets'): out['assets'] = assets(sh)
    if args.stage in ('all','search'): out['search'] = search(sh)
    print(json.dumps({'mode': MODE, **out}, indent=2))

if __name__ == '__main__': main()
