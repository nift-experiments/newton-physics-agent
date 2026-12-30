#!/usr/bin/env python3
"""Render an executed Jupyter notebook to Nift route HTML (Round 2)."""
from __future__ import annotations
import html, re, sys
from pathlib import Path
import r2doc

ANSI = re.compile(r'\x1b\[[0-9;]*[A-Za-z]')

def strip_ansi(s): return ANSI.sub('', s or '')

def render_notebook(nb, original_path, source_root, route_for, labels, ctx_factory, icon='#'):
    md_parts = []; pre_parts = []
    images = []
    first_h1 = None; first_p = ''
    for cell in nb.get('cells', []):
        md = cell.get('metadata') or {}
        if md.get('nbsphinx') == 'hidden' or md.get('jupyter', {}).get('source_hidden') and md.get('nbsphinx') == 'hidden':
            continue
        ctype = cell.get('cell_type')
        source = ''.join(cell.get('source', [])) if isinstance(cell.get('source'), list) else (cell.get('source') or '')
        if ctype == 'markdown':
            ctx = ctx_factory()
            ctx.source_file = Path(original_path)
            pre = r2doc.preprocess_myst(source, ctx)
            # r2doc md_convert appends images to ctx; carry them out
            body = r2doc.md_convert(pre, ctx)
            images.extend(ctx.images)
            # collect h1 early
            if first_h1 is None:
                m = re.search(r'<h1[^>]*>(.*?)</h1>', body, flags=re.S)
                if m:
                    first_h1 = re.sub(r'<[^>]+>', '', m.group(1)).strip()
            if not first_p:
                m = re.search(r'<p[^>]*>(.*?)</p>', body, flags=re.S)
                if m: first_p = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', m.group(1))).strip()[:240]
            md_parts.append(f'<div class="nb-markdown">{body}</div>')
        elif ctype == 'code':
            num = cell.get('execution_count')
            prompt = f'[{num}]:' if num is not None else '[ ]:'
            code = html.escape(source)
            cell_html = [f'<div class="nbinput docutils container"><div class="prompt highlight-none notranslate"><div class="highlight"><pre>{prompt}</pre></div></div><div class="input_area highlight-ipython3 notranslate"><div class="highlight"><pre>{code}</pre></div></div></div>']
            outs = []
            for o in cell.get('outputs', []) or []:
                ot = o.get('output_type')
                if ot == 'stream':
                    txt = ''.join(o.get('text', [])) if isinstance(o.get('text'), list) else (o.get('text') or '')
                    txt = strip_ansi(txt)
                    if txt:
                        outs.append(f'<div class="output_area {html.escape(o.get("name","stdout"))} docutils container"><div class="highlight"><pre>{html.escape(txt)}</pre></div></div>')
                elif ot in ('display_data','execute_result'):
                    data = o.get('data', {}) or {}
                    if 'text/html' in data:
                        html_data = ''.join(data['text/html']) if isinstance(data['text/html'], list) else str(data['text/html'])
                        outs.append(f'<div class="output_area rendered_html docutils container">{html_data}</div>')
                    elif 'image/png' in data:
                        b64 = ''.join(data['image/png']) if isinstance(data['image/png'], list) else str(data['image/png'])
                        outs.append(f'<div class="output_area docutils container"><img src="data:image/png;base64,{b64}" alt="notebook output"></div>')
                    elif 'image/svg+xml' in data:
                        svg = ''.join(data['image/svg+xml']) if isinstance(data['image/svg+xml'], list) else str(data['image/svg+xml'])
                        outs.append(f'<div class="output_area docutils container">{svg}</div>')
                    elif 'text/plain' in data:
                        txt = ''.join(data['text/plain']) if isinstance(data['text/plain'], list) else str(data['text/plain'])
                        outs.append(f'<div class="output_area docutils container"><div class="highlight"><pre>{html.escape(strip_ansi(txt))}</pre></div></div>')
                elif ot == 'error':
                    trace = '\n'.join(o.get('traceback', []) or [])
                    outs.append(f'<div class="output_area stderr docutils container"><div class="highlight"><pre>{html.escape(strip_ansi(trace))}</pre></div></div>')
            cell_html.append(''.join(outs))
            pre_parts.append(''.join(cell_html))
        else:
            continue
    # Assemble markdown/code in original order
    body_parts = []; mi = 0; ci = 0
    # We lost cell order between md_parts/pre_parts; reconstruct by iterating cells again with stored indexes
    # Simpler: use markers during first pass is cleaner; rebuild by re-walk using lists above sequentially in order:
    # Since md_parts and pre_parts preserve relative order within their own kinds, re-render second pass combined.
    # We'll instead re-run a lightweight order map: build ordered list by re-looping with counters.
    md_iter = iter(md_parts); pre_iter = iter(pre_parts)
    for cell in nb.get('cells', []):
        md = cell.get('metadata') or {}
        if md.get('nbsphinx') == 'hidden' or (md.get('jupyter', {}).get('source_hidden') and md.get('nbsphinx') == 'hidden'):
            continue
        if cell.get('cell_type') == 'markdown': body_parts.append(next(md_iter))
        elif cell.get('cell_type') == 'code': body_parts.append(next(pre_iter))
    body = ''.join(body_parts)
    ctx = ctx_factory(); ctx.source_file = Path(original_path)
    body = r2doc._postprocess(body, ctx, icon)
    soup = r2doc.BeautifulSoup(body, 'lxml')
    h1 = soup.find('h1')
    h1_text = re.sub(r'\s+', ' ', h1.get_text(' ', strip=True)).strip() if h1 else ''
    headings = [re.sub(r'\s+', ' ', h.get_text(' ', strip=True)).strip() for h in soup.find_all(['h2','h3','h4'])][:80]
    title = (first_h1 or (h1.get_text(' ', strip=True).replace(icon,'').strip() if h1 else '')) or Path(original_path).stem
    return {'body': body, 'title': title, 'description': first_p, 'headings': headings, 'images': images}
