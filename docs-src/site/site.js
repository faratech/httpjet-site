/* httpjet.net marketing pages: copy buttons, tabs, menu close. No dependencies; external file
   (no inline script) so the CSP can later drop 'unsafe-inline'. */
(() => {
  /* The old landing/docs scripts (index.min.js, docs.min.js) carry a soft router that swaps
     <body> between the old landing and the old docs shell. It would mangle these pages, so claim
     its slot first: both scripts skip their router when window.__hjRouter is already set. */
  if (!window.__hjRouter) window.__hjRouter = { navigate: u => { location.href = u; }, prefetch: () => {} };
  document.documentElement.classList.add('js');
  /* A section that moved to another page (the long pages were split): follow old deep links. */
  {
    const map = (window.__hjAnchors || {})[location.pathname.replace(/\.html$/, '')];
    const id = decodeURIComponent(location.hash.slice(1));
    const here = id && document.getElementById(id);
    if (map && id && map[id] && (!here || here.hidden)) { location.replace(map[id] + '#' + id); return; }
  }
  /* Long tables start folded to their first rows. Filterable tables and .keep tables are left alone. */
  document.querySelectorAll('body.docs .content table:not(.flagtable):not(.keep)').forEach(t => {
    const rows = [...t.querySelectorAll('tbody > tr')];
    const keep = document.querySelector('.pagefilter') ? 5 : 6;   /* a page with its own filter box folds tighter */
    if (rows.length <= keep + 2) return;
    const hash = location.hash.slice(1);
    if (hash && t.querySelector('#' + CSS.escape(hash))) return;
    rows.slice(keep).forEach(r => r.classList.add('xrow'));
    const b = document.createElement('button');
    b.type = 'button'; b.className = 'showrows'; b.textContent = 'Show all ' + rows.length + ' rows';
    b.addEventListener('click', () => { rows.forEach(r => r.classList.remove('xrow')); b.remove(); });
    (t.closest('.tablewrap') || t).after(b);
  });
  /* A filterable table with no groups (the capability matrix) opens on its first rows as well. */
  document.querySelectorAll('body.docs .content table.flagtable').forEach(t => {
    const rows = [...t.querySelectorAll('tbody > tr')];
    if (rows.length < 15 || t.querySelector('tr.grouphead')) return;
    const hash = location.hash.slice(1);
    if (hash && t.querySelector('#' + CSS.escape(hash))) return;
    rows.slice(10).forEach(r => r.classList.add('xrow'));
    const b = document.createElement('button');
    b.type = 'button'; b.className = 'showrows'; b.textContent = 'Show all ' + rows.length + ' rows';
    const all = () => { rows.forEach(r => r.classList.remove('xrow')); b.remove(); };
    b.addEventListener('click', all);
    (t.closest('.tablewrap') || t).after(b);
    const bar = document.querySelector('[data-filter="' + t.id + '"]');
    if (bar) { bar.addEventListener('input', all, { once: true }); bar.addEventListener('click', e => { if (e.target.closest('button')) all(); }); }
  });
  /* Long code examples start clipped; the button opens them (a deep link into one opens it too). */
  document.querySelectorAll('body.docs .content pre').forEach(pre => {
    if (pre.scrollHeight < 440 || pre.closest('.widget')) return;
    const lines = pre.textContent.replace(/\n$/, '').split('\n').length;
    pre.classList.add('clip');
    const b = document.createElement('button');
    b.type = 'button'; b.className = 'showrows'; b.textContent = 'Show full example (' + lines + ' lines)';
    b.addEventListener('click', () => { pre.classList.remove('clip'); b.remove(); });
    (pre.closest('.codeframe') || pre).after(b);
  });
  /* Tall diagrams and charts start clipped too. Charts are drawn by a later script, so measure after load. */
  const clipTall = () => document.querySelectorAll('body.docs .content figure.diagram:not(.clip), body.docs .content .chart:not(.clip)').forEach(fig => {
    const hash = location.hash.slice(1);
    if (fig.dataset.seen || fig.offsetHeight < (fig.matches('.chart') ? 640 : 480) || (hash && (fig.id === hash || fig.querySelector('#' + CSS.escape(hash))))) return;
    fig.dataset.seen = '1';
    fig.classList.add('clip');
    const b = document.createElement('button');
    b.type = 'button'; b.className = 'showrows'; b.textContent = fig.matches('.chart') ? 'Show full chart' : 'Show full diagram';
    b.addEventListener('click', () => { fig.classList.remove('clip'); b.remove(); });
    fig.after(b);
  });
  clipTall();
  addEventListener('load', () => setTimeout(clipTall, 60), { once: true });
  /* A long page opens on its first two sections; the rest show their heading until asked for.
     Deep links, in-page links, the browser's find-in-page and the filter boxes open what they need.
     A page that is one section (a release's results) folds at its h3 headings instead. */
  {
    const content = document.querySelector('body.docs .content');
    let units = content ? [...content.querySelectorAll(':scope > section')].filter(s => s.querySelector(':scope > h2')).map(s => [s, s.querySelector(':scope > h2')]) : [];
    let byH3 = false;
    if (content && units.length < 2) {
      const host = content.querySelector(':scope > section') || content;
      const heads = [...host.querySelectorAll(':scope > h3')];
      byH3 = heads.length >= 2;
      units = !byH3 ? [] : heads.map(h => {
        const g = document.createElement('div');
        g.className = 'h3grp';
        h.before(g);
        let n = h;
        while (n && (n === h || !(n.nodeType === 1 && n.matches('h3')))) { const next = n.nextSibling; g.appendChild(n); n = next; }
        return [g, h];
      });
    }
    if (content && byH3 && content.offsetHeight > 2700) {
      /* a release's results: one group of tables and charts at a time, picked from a row of buttons */
      const bar = document.createElement('div');
      bar.className = 'grptabs';
      const show = i => units.forEach(([g], k) => {
        if (k === i) { g.removeAttribute('hidden'); clipTall(); } else g.setAttribute('hidden', 'until-found');
        bar.children[k].setAttribute('aria-pressed', k === i ? 'true' : 'false');
      });
      units.forEach(([g, h], i) => {
        const b = document.createElement('button');
        b.type = 'button';
        b.textContent = h.textContent.split(' (')[0].trim().slice(0, 56);
        b.addEventListener('click', () => show(i));
        bar.appendChild(b);
        g.addEventListener('beforematch', () => show(i));
      });
      units[0][0].before(bar);
      const at = id => { const el = id && document.getElementById(id); return el ? units.findIndex(([g]) => g.contains(el)) : -1; };
      const first = at(decodeURIComponent(location.hash.slice(1)));
      show(first < 0 ? 0 : first);
      const jump = id => { const i = at(id); if (i >= 0) show(i); return i >= 0; };
      addEventListener('hashchange', () => { const id = decodeURIComponent(location.hash.slice(1)); if (jump(id)) document.getElementById(id).scrollIntoView(); });
      document.addEventListener('click', e => {
        const a = e.target.closest && e.target.closest('a[href*="#"]');
        if (a && a.pathname === location.pathname) jump(decodeURIComponent(a.hash.slice(1)));
      }, true);
      addEventListener('beforeprint', () => units.forEach(([g]) => g.removeAttribute('hidden')));
    } else if (content && units.length >= 2 && content.offsetHeight > 3600) {
      const shut = [];
      let all = null;
      const open = s => {
        const i = shut.indexOf(s);
        if (i < 0) return;
        shut.splice(i, 1);
        s.classList.remove('shut');
        s.querySelector(':scope > .secbody').removeAttribute('hidden');
        s.querySelector(':scope > .sec-toggle').setAttribute('aria-expanded', 'true');
        clipTall();
        if (!shut.length && all) all.remove();
      };
      const openFor = id => { const el = id && document.getElementById(id); const s = el && el.closest('.shut'); if (s) open(s); return el; };
      const hash = decodeURIComponent(location.hash.slice(1));
      const fold = ([s, h]) => {
        if (s.matches('.solo') || s.querySelector('.tabs, [role=tablist]') || (hash && (h.id === hash || s.querySelector('#' + CSS.escape(hash))))) return;
        const body = document.createElement('div');
        body.className = 'secbody';
        while (h.nextSibling) body.appendChild(h.nextSibling);
        s.appendChild(body);
        body.setAttribute('hidden', 'until-found');
        body.addEventListener('beforematch', () => open(s));
        s.classList.add('shut');
        h.classList.add('sec-toggle'); h.tabIndex = 0; h.setAttribute('role', 'button'); h.setAttribute('aria-expanded', 'false');
        const flip = () => open(s);
        h.addEventListener('click', flip);
        h.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); flip(); } });
        shut.push(s);
      };
      units.slice(units.length >= 4 && !byH3 ? 2 : 1).forEach(fold);
      /* still long (a first section full of diagrams)? fold the second one as well */
      if (units.length >= 4 && !byH3 && content.offsetHeight > 3500 && !shut.includes(units[1][0])) fold(units[1]);
      if (shut.length) {
        all = document.createElement('button');
        all.type = 'button'; all.className = 'showrows openall'; all.textContent = 'Open all ' + units.length + ' sections';
        all.addEventListener('click', () => [...shut].forEach(open));
        units.map(u => u[0]).find(u => shut.includes(u)).before(all);
        addEventListener('hashchange', () => { const el = openFor(decodeURIComponent(location.hash.slice(1))); if (el) el.scrollIntoView(); });
        document.addEventListener('click', e => {
          const a = e.target.closest && e.target.closest('a[href*="#"]');
          if (a && a.pathname === location.pathname) openFor(decodeURIComponent(a.hash.slice(1)));
        }, true);
        document.querySelectorAll('.filterbar input').forEach(i => i.addEventListener('input', () => [...shut].forEach(open), { once: true }));
        addEventListener('beforeprint', () => [...shut].forEach(open));
      }
    }
  }
  /* One filter box for every table on a reference page (configuration directives). */
  document.querySelectorAll('.pagefilter').forEach(bar => {
    const input = bar.querySelector('input'), count = bar.querySelector('.count');
    const rows = [...document.querySelectorAll('body.docs .content tbody > tr')];
    input.addEventListener('input', () => {
      const q = input.value.trim().toLowerCase();
      document.body.classList.toggle('filtering', !!q);
      let n = 0;
      rows.forEach(r => { const ok = !q || r.textContent.toLowerCase().includes(q); r.hidden = !ok; if (ok) n++; });
      document.querySelectorAll('body.docs .content section').forEach(sec => {
        const rs = [...sec.querySelectorAll('tbody > tr')];
        sec.hidden = !!q && rs.length > 0 && rs.every(r => r.hidden);
      });
      count.textContent = q ? n + ' of ' + rows.length : '';
    });
  });
  /* Long grouped flag tables (serve flags): groups start closed; searching or picking a group chip opens everything. */
  document.querySelectorAll('body.docs table.flagtable').forEach(t => {
    const heads = [...t.querySelectorAll('tr.grouphead')];
    if (heads.length < 2 || t.querySelectorAll('tbody tr').length < 12) return;
    const bar = document.querySelector('[data-filter="' + t.id + '"]');
    const rowsOf = g => [...t.querySelectorAll('tbody tr[data-group="' + g + '"]:not(.grouphead)')];
    t.classList.add('foldable', 'folded');
    heads.forEach(h => {
      const rows = rowsOf(h.dataset.group), n = document.createElement('span');
      n.className = 'n'; n.textContent = rows.length; h.firstElementChild.append(n);
      h.tabIndex = 0; h.setAttribute('role', 'button'); h.setAttribute('aria-expanded', 'false');
      const toggle = () => { const on = !h.classList.contains('open'); [h, ...rows].forEach(r => r.classList.toggle('open', on)); h.setAttribute('aria-expanded', on); };
      h.addEventListener('click', toggle);
      h.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); toggle(); } });
    });
    if (bar) {
      const sync = () => setTimeout(() => t.classList.toggle('folded', !bar.querySelector('input').value.trim() && !bar.querySelector('.fchip[aria-pressed=true]')), 0);
      bar.addEventListener('input', sync); bar.addEventListener('click', sync);
    }
  });
  document.addEventListener('click', e => {
    const btn = e.target.closest && e.target.closest('button.copy');
    if (!btn) return;
    const pre = btn.closest('.codebox').querySelector('pre');
    const text = [...pre.childNodes].filter(n => !(n.classList && n.classList.contains('p'))).map(n => n.textContent).join('').replace(/^\s+/gm, '').trim();
    const done = ok => { btn.textContent = ok ? 'Copied ✓' : 'Press Ctrl+C'; setTimeout(() => { btn.textContent = 'Copy'; }, 1600); };
    if (navigator.clipboard) navigator.clipboard.writeText(text).then(() => done(true), () => done(false));
    else done(false);
  });
  document.querySelectorAll('[role=tablist]').forEach(list => {
    const tabs = [...list.querySelectorAll('[role=tab]')];
    const select = (t, focus) => {
      tabs.forEach(x => {
        const on = x === t;
        x.setAttribute('aria-selected', on);
        x.tabIndex = on ? 0 : -1;
        document.getElementById(x.getAttribute('aria-controls')).hidden = !on;
      });
      if (focus) t.focus();
      if (history.replaceState) history.replaceState(null, '', '#' + t.id.replace(/^tab-/, ''));
    };
    tabs.forEach((t, i) => {
      t.addEventListener('click', () => select(t));
      t.addEventListener('keydown', e => {
        const d = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0;
        if (d) { e.preventDefault(); select(tabs[(i + d + tabs.length) % tabs.length], true); }
      });
    });
    const want = location.hash && document.getElementById('tab-' + location.hash.slice(1));
    if (want && tabs.includes(want)) select(want);
  });
  /* Charts and widgets render after load and push headings down, so a deep link like
     /performance/#release-0-3-4 can land in the wrong place. Re-align once they have drawn. */
  if (location.hash.length > 1) {
    const go = () => { const t = document.getElementById(decodeURIComponent(location.hash.slice(1))); if (t) t.scrollIntoView(); };
    let touched = false;
    ['wheel', 'touchstart', 'keydown', 'mousedown'].forEach(ev => addEventListener(ev, () => { touched = true; }, { once: true, passive: true }));
    addEventListener('load', () => { go(); setTimeout(go, 400); setTimeout(() => { if (!touched) go(); }, 1300); }, { once: true });
  }
  /* [data-rowfilter]: show only the table rows that contain every typed word (raw benchmark table). */
  document.querySelectorAll('input[data-rowfilter]').forEach(input => {
    const rows = [...document.querySelectorAll('main tbody > tr')], count = input.parentNode.querySelector('.count');
    let text = null, timer;
    const run = () => {
      text = text || rows.map(r => r.textContent.toLowerCase());
      const words = input.value.toLowerCase().split(/\s+/).filter(Boolean);
      let n = 0;
      rows.forEach((r, i) => { const ok = words.every(w => text[i].includes(w)); r.hidden = !ok; n += ok; });
      if (count) count.textContent = words.length ? n.toLocaleString() + ' of ' + rows.length.toLocaleString() + ' rows' : rows.length.toLocaleString() + ' rows';
    };
    input.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(run, 120); });
    if (count) count.textContent = rows.length.toLocaleString() + ' rows';
    /* a long table opens on its first rows; typing or the button shows the rest */
    if (rows.length > 80) {
      rows.slice(60).forEach(r => { r.hidden = true; });
      const more = document.createElement('button');
      more.type = 'button'; more.className = 'more-rows';
      more.textContent = 'Show all ' + rows.length.toLocaleString() + ' rows';
      rows[0].closest('table').after(more);
      const all = () => { more.remove(); };
      more.addEventListener('click', () => { rows.forEach(r => { r.hidden = false; }); all(); });
      input.addEventListener('input', all, { once: true });
    }
  });
  /* a link to something inside an unselected tab selects that tab first (the tabs are bound by the docs script, so wait for load) */
  {
    const pick = () => {
      const el = location.hash.length > 1 && document.getElementById(decodeURIComponent(location.hash.slice(1)));
      const panel = el && el.closest('.tabs__panel:not(.on)');
      if (!panel) return;
      const tabs = panel.closest('.tabs'), i = [...tabs.querySelectorAll('.tabs__panel')].indexOf(panel);
      const btn = tabs.querySelectorAll('.tabs__bar button')[i];
      if (btn) { btn.click(); el.scrollIntoView(); }
    };
    addEventListener('load', () => setTimeout(pick, 80), { once: true });
    addEventListener('hashchange', pick);
  }
  /* a link to a folded section (#s3 on the original benchmark report) opens it */
  {
    const openTarget = () => { const d = location.hash.length > 1 && document.getElementById(decodeURIComponent(location.hash.slice(1))); if (d && d.matches('details')) { d.open = true; d.scrollIntoView(); } };
    openTarget();
    addEventListener('hashchange', openTarget);
  }
  document.addEventListener('click', e => {
    const m = document.querySelector('details.menu[open]');
    if (m && !m.contains(e.target)) m.open = false;
  });
})();
