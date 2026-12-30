(() => {
  'use strict';
document.querySelectorAll('pre').forEach(function(p){p.tabIndex=0;});

  const root = document.documentElement;
  const body = document.body;
  const base = body.dataset.root || '';
  const abs = (p) => base + p.replace(/^\/+/, '');
  const themeBtn = document.querySelector('.theme-toggle');
  const setTheme = (t) => {
    root.dataset.theme = t;
    try { localStorage.setItem('nift-theme', t); } catch {}
  };
  if (themeBtn) themeBtn.addEventListener('click', () => setTheme(root.dataset.theme === 'dark' ? 'light' : 'dark'));
  const sidebar = document.getElementById('sidebar');
  const navToggle = document.querySelector('.nav-toggle');
  if (navToggle && sidebar) navToggle.addEventListener('click', () => {
    const open = sidebar.classList.toggle('open');
    navToggle.setAttribute('aria-expanded', String(open));
  });
  const normalize = (p) => p.replace(/\/index\.html$/, '/').replace(/\.html$/, '');
  let current = normalize(location.pathname);
  if (current.endsWith('/') && current !== '/') current = current.slice(0, -1);

  const navRoot = document.getElementById('site-nav');
  let navPromise = null;
  function loadNav() {
    if (!navPromise) navPromise = fetch(navRoot.dataset.navUrl || abs('data/nav.json')).then((r) => r.json());
    return navPromise;
  }
  function esc(s) { return String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c])); }
  function renderItems(items, depth) {
    return items.map((it) => {
      const href = it.href || '';
      const active = href && normalize(href) === current;
      let out = `<li class="nav-item"><a class="nav-link" href="${esc(href || '#')}"${active ? ' aria-current="page"' : ''}>${esc(it.title)}</a>`;
      if (it.children && it.children.length) out += `<ul class="nav-children">${renderItems(it.children, depth + 1)}</ul>`;
      return out + '</li>';
    }).join('');
  }
  if (navRoot) loadNav().then((sections) => {
    navRoot.innerHTML = `<ul class="sidebar-sections">${sections.map((s) => `<li>${s.title ? `<p class="nav-caption">${esc(s.title)}</p>` : ''}<ul class="nav-children">${renderItems(s.items, 0)}</ul></li>`).join('')}</ul>`;
    const active = navRoot.querySelector('[aria-current="page"]');
    if (active) active.scrollIntoView({ block: 'nearest' });
  }).catch(() => {});

  const pre = document.querySelectorAll('article.prose div.highlight, article.prose pre');
  document.querySelectorAll('article.prose div.highlight').forEach((block) => {
    const code = block.querySelector('pre');
    if (!code) return;
    const btn = document.createElement('button');
    btn.type = 'button'; btn.className = 'copy-btn'; btn.textContent = 'Copy';
    btn.addEventListener('click', async () => {
      try { await navigator.clipboard.writeText(code.innerText); btn.textContent = 'Copied'; setTimeout(() => { btn.textContent = 'Copy'; }, 1200); } catch { btn.textContent = 'Failed'; }
    });
    block.appendChild(btn);
  });

  const dialog = document.getElementById('search-dialog');
  const input = document.getElementById('search-input');
  const results = document.getElementById('search-results');
  const status = document.getElementById('search-status');
  let indexPromise = null;
  function loadIndex() {
    if (!indexPromise) indexPromise = fetch(abs('search-index.json')).then((r) => r.json()).then((d) => d.docs || []);
    return indexPromise;
  }
  function highlight(text, terms) {
    let out = esc(text);
    for (const t of terms) {
      const re = new RegExp(`(${t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')})`, 'ig');
      out = out.replace(re, '<mark>$1</mark>');
    }
    return out;
  }
  function search(q) {
    const terms = q.trim().toLowerCase().split(/\s+/).filter(Boolean);
    if (!terms.length) { results.innerHTML = ''; status.textContent = ''; return; }
    loadIndex().then((docs) => {
      const hits = [];
      for (const d of docs) {
        const hay = `${d.t} ${d.h.join(' ')} ${d.x}`.toLowerCase();
        let score = 0;
        for (const t of terms) {
          if (!hay.includes(t)) { score = -1; break; }
          if (d.t.toLowerCase().includes(t)) score += 8;
          if (d.h.some((h) => h.toLowerCase().includes(t))) score += 3;
          score += Math.min(5, hay.split(t).length - 1);
        }
        if (score >= 0) hits.push({ d, score });
      }
      hits.sort((a, b) => b.score - a.score || a.d.t.localeCompare(b.d.t));
      const top = hits.slice(0, 25);
      results.innerHTML = top.map(({ d }) => {
        const idx = d.x.toLowerCase().indexOf(terms[0]);
        const snippet = idx >= 0 ? d.x.slice(Math.max(0, idx - 60), idx + 160) : (d.h[0] || '');
        return `<a class="search-result" href="${esc(d.u)}"><strong>${highlight(d.t, terms)}</strong><small>${highlight(snippet, terms)}</small></a>`;
      }).join('');
      status.textContent = hits.length ? `${hits.length} page${hits.length === 1 ? '' : 's'}` : 'No matches';
    }).catch(() => { status.textContent = 'Search index unavailable'; });
  }
  let st = 0;
  function openSearch() {
    if (!dialog) return;
    if (typeof dialog.showModal === 'function') dialog.showModal(); else dialog.setAttribute('open', '');
    input.focus(); input.select(); loadIndex();
  }
  function closeSearch() {
    if (!dialog) return;
    if (typeof dialog.close === 'function') dialog.close(); else dialog.removeAttribute('open');
  }
  document.querySelectorAll('.search-open').forEach((b) => b.addEventListener('click', openSearch));
  const closeBtn = document.querySelector('.search-close');
  if (closeBtn) closeBtn.addEventListener('click', closeSearch);
  if (dialog) dialog.addEventListener('click', (e) => { if (e.target === dialog) closeSearch(); });
  if (input) input.addEventListener('input', () => { clearTimeout(st); st = setTimeout(() => search(input.value), 80); });
  if (input) input.addEventListener('keydown', (e) => { if (e.key === 'Enter') { const a = results.querySelector('a'); if (a) location.href = a.href; } });
  document.addEventListener('keydown', (e) => {
    if ((e.key === 'k' && (e.metaKey || e.ctrlKey)) || (e.key === '/' && !/input|textarea|select/i.test(document.activeElement.tagName))) {
      e.preventDefault(); openSearch();
    } else if (e.key === 'Escape') closeSearch();
  });
})();
