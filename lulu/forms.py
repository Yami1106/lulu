"""See and operate any application form: the "hands and eyes" of applying (no decisions here).

  read(page)          every question on the page, through iframes and shadow DOM, as plain dicts:
                      id, kind, label, help, section, options, required, value, error, frame
  fill(page, f, v)    answer one, whatever it's built from, then read it back to be sure
  buttons(page)       what can be pressed, sorted by what it does (next, submit, sign_in, ...)
  problems(page)      the page's own error messages

Kinds: text, email, tel, url, number, date, month, textarea, select, combo (custom dropdowns,
search-as-you-type), radio, checks (tick several), check (one box), choice (Yes/No button pairs),
file, password.
"""
from __future__ import annotations

import re
import time

SCAN_JS = r"""
(prefix) => {
  const out = [], seen = new Set();
  const all = (root, sel, acc = []) => {                       // querySelectorAll that enters shadow DOM
    for (const el of root.querySelectorAll('*')) {
      if (el.matches(sel)) acc.push(el);
      if (el.shadowRoot) all(el.shadowRoot, sel, acc);
    }
    return acc;
  };
  const clean = s => (s || '').replace(/\s+/g, ' ').trim();
  const shown = el => { if (!el || !el.getClientRects().length) return false;
    const s = getComputedStyle(el); return s.visibility !== 'hidden' && s.display !== 'none'; };
  const byId = (el, ids) => (ids || '').split(/\s+/).map(i => i && el.getRootNode().getElementById?.(i))
    .filter(Boolean).map(e => clean(e.innerText || e.textContent)).join(' ');
  const CONTROL = 'input,select,textarea,button,[role=combobox],[role=radio],[role=checkbox],[role=switch],[role=listbox],[role=option]';
  const textOf = el => {                                       // the text a person sees: not controls, nor text hidden with display:none
    const seen = !el.checkVisibility || el.checkVisibility(), parts = []; let block = null;
    const w = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    for (let n = w.nextNode(); n; n = w.nextNode()) {
      const p = n.parentElement; if (!p) continue;
      const c = p.closest(CONTROL + ',script,style'); if (c && c !== el && el.contains(c)) continue;
      if (seen && p.checkVisibility && !p.checkVisibility()) continue;
      let k = p; while (k !== el && k.parentElement && /^(inline|contents)$/.test(getComputedStyle(k).display)) k = k.parentElement;
      parts.push((block && k !== block ? ' ' : '') + n.nodeValue); block = k;      // two paragraphs are two words, "Fir<b>st</b>" is one
    }
    return clean(parts.join(''));
  };
  const own = el => {                                          // the control's own label
    let t = byId(el, el.getAttribute('aria-labelledby')); if (t) return t;
    if (el.id) { const l = el.getRootNode().querySelector(`label[for="${CSS.escape(el.id)}"]`); if (l && textOf(l)) return textOf(l); }
    const w = el.closest('label'); if (w && textOf(w)) return textOf(w);
    return clean(el.getAttribute('aria-label'));
  };
  const around = (el, stop) => {                               // nearest text that isn't another control's
    for (let p = el.parentElement, k = 0; p && k < 6; p = p.parentElement, k++) {
      if (p.matches('form,body,main')) break;
      const others = [...p.querySelectorAll(CONTROL)].filter(x => x !== el && !(stop || []).includes(x) && x.type !== 'hidden' && !el.contains(x) && !x.contains(el) && shown(x) && x.tagName !== 'BUTTON');
      if (others.length) break;
      const t = textOf(p); if (t) return t.slice(0, 600);
    }
    return '';
  };
  const astray = el => {                                       // a label whose "for" names no box on the page (Waymo's School): it means the one box beside it
    for (let p = el.parentElement, k = 0; p && k < 6 && !p.matches('form,body,main'); p = p.parentElement, k++) {
      const l = [...p.querySelectorAll('label[for]')].filter(x => shown(x) && x.htmlFor && !x.getRootNode().getElementById(x.htmlFor));
      if (l.length > 1 || [...p.querySelectorAll('input,textarea,select')].filter(x => x !== el && shown(x) && !['hidden', 'submit', 'button'].includes(x.type) && !/ts-hidden-accessible|selectized/.test(x.className)).length) return '';
      if (l.length === 1) return textOf(l[0]);
    }
    return '';
  };
  const groupLabel = (els) => {                                // the question over several options
    const fs = els[0].closest('fieldset');                      // Ashby: <fieldset><label>Race</label> then a page of definitions, then the options
    if (fs && els.every(e => fs.contains(e)) && !fs.querySelector('legend')) {
      const own = [...fs.children].filter(c => c.tagName === 'LABEL' && !c.querySelector('input') && !els.some(e => e.id && c.htmlFor === e.id));
      const between = own.length === 1 ? [...fs.children].filter(c => c !== own[0] && !els.some(e => c.contains(e))).map(c => clean(c.innerText)).join(' ') : '';
      const defines = els.filter(e => { const o = clean(e.labels?.[0]?.innerText || '').split('(')[0].trim(); return o.length > 3 && between.includes(o); }).length;
      if (own.length === 1 && clean(own[0].innerText) && defines > 1) return clean(own[0].innerText);      // only what explains the options is left out, never a question or a declaration
    }
    const el = els[0];
    const g = el.closest('fieldset,[role=group],[role=radiogroup]');
    if (g && els.every(e => g.contains(e))) {
      const t = byId(g, g.getAttribute('aria-labelledby')) || clean(g.querySelector('legend')?.innerText) || clean(g.getAttribute('aria-label'));
      if (t) return t;
    }
    for (let p = el.parentElement, k = 0; p && k < 7; p = p.parentElement, k++) {
      if (!els.every(e => p.contains(e))) continue;
      const c = p.cloneNode(true); let t = clean(c.textContent);
      for (const e of [...els].reverse()) { const o = own(e) || clean(e.innerText) || (/^(checkbox|radio)$/.test(e.type) ? e.value : ''), k = o ? t.lastIndexOf(o) : -1; if (k >= 0) t = t.slice(0, k) + t.slice(k + o.length); }      // the last one is the option: "No" is also in "North Korea"
      t = clean(t); if (t.length > 2) return t.slice(0, 600);
    }
    return '';
  };
  const section = el => {
    for (let p = el; p; p = p.parentElement) {
      for (let s = p.previousElementSibling; s; s = s.previousElementSibling) {
        const h = s.matches('h1,h2,h3,h4,h5,[role=heading]') ? s : [...s.querySelectorAll('h1,h2,h3,h4,h5,[role=heading]')].pop();
        if (h && h !== s && s.querySelector('input:not([type=hidden]),select,textarea,[role=combobox]')) continue;   // that heading's section has its own boxes, and it ended before this one
        if (h && shown(h)) return clean(h.innerText).slice(0, 120);
      }
      const g = p.matches?.('fieldset,[role=group]') && (clean(p.querySelector('legend')?.innerText) || byId(p, p.getAttribute('aria-labelledby')) || clean(p.getAttribute('aria-label')));
      const part = /^\s*(from|to|start|end|start date|end date|from date|to date|dates?|date range|period|month|year|(start|end|from|to)\s*(month|year))\s*[*✱:]?\s*$/i;   // a date pair's own group: the job block is further up
      if (g && p !== el && !el.closest('label')?.contains(p) && !part.test(g)) return g.slice(0, 120);
    }
    return '';
  };
  const err = el => {
    const t = byId(el, el.getAttribute('aria-errormessage')) || (el.getAttribute('aria-invalid') === 'true' ? byId(el, el.getAttribute('aria-describedby')) || 'invalid' : '');
    return t.slice(0, 200);
  };
  const tag = (el, id) => el.setAttribute('data-lulu', id);
  // Which end of a date range a bare "Month"/"Year" box belongs to (Workday: formField-startDate / endDate,
  // or a "From"/"To" label over the pair). The rest are numbered by order further down.
  const range = el => {
    for (let p = el, k = 0; p && k < 8; p = p.parentElement, k++) {
      const a = p.getAttribute?.('data-automation-id') || '';
      if (/start.?date|from.?date|date.?from|first.?year/i.test(a)) return 'start';   // Workday education: firstYearAttended
      if (/end.?date|to.?date|date.?to|last.?year/i.test(a)) return 'end';
      const l = [...(p.children || [])].find(c => c.matches?.('label,legend,[id$=label],[class*=label]') && !c.contains(el));
      const t = l ? clean(l.innerText) : '';
      if (/^(from|start( date)?|begin|since)\b/i.test(t)) return 'start';
      if (/^(to|end( date)?|until|through)\b/i.test(t)) return 'end';
    }
    return '';
  };
  const req = (els, label) => els.some(e => e.required || e.getAttribute('aria-required') === 'true') ||
    !!els[0].closest('[aria-required=true]') || /[*✱]|\(required\)/i.test(label);
  const push = (els, kind, label, extra = {}) => {
    // An element keeps its id for as long as it lives, so fields that appear later don't renumber the rest
    const had = els[0].getAttribute('data-lulu'), multi = els.length > 1 || extra.multi;
    const id = had ? (multi ? had.replace(/-0$/, '') : had) : prefix + (window.__luluN = (window.__luluN || 0) + 1); els.length > 1 || extra.multi ? els.forEach((e, i) => tag(e, id + '-' + i)) : tag(els[0], id);
    const el = els[0]; els.forEach(e => seen.add(e));
    delete extra.multi;
    out.push({ id, kind, label: clean(label).slice(0, 600), name: el.name || el.id || '', auto: el.getAttribute('autocomplete') || '',
      placeholder: el.getAttribute('placeholder') || '', help: byId(el, el.getAttribute('aria-describedby')).slice(0, 300), section: section(el), options: [],
      required: req(els, label), value: '', error: els.map(err).find(Boolean) || '', max: el.maxLength > 0 ? el.maxLength : 0,
      range: /^(month|year|mm|yyyy|yy|day|dd|date)\b/i.test(clean(label)) ? range(el) : '', ...extra });
  };
  // Drawn where a person can see it: on the page, not transparent, not squeezed to nothing by a
  // clipping box. Only typed boxes are judged this way: uploads, radios and ticks are often an
  // invisible control behind a visible button, card or label, and a person uses those.
  const drawn = el => {
    const r = el.getBoundingClientRect(); if (r.width < 1 || r.height < 1) return false;
    const de = document.documentElement, x = r.left + scrollX, y = r.top + scrollY;
    if (x + r.width <= 0 || y + r.height <= 0 || x >= Math.max(de.scrollWidth, innerWidth)) return false;
    if (el.checkVisibility && !el.checkVisibility({opacityProperty: true, visibilityProperty: true})) return false;
    for (let p = el; p && p !== document.body; p = p.parentElement || p.getRootNode().host) {
      const s = getComputedStyle(p);
      if (parseFloat(s.opacity) < 0.05) return false;
      if (p !== el && (/hidden|clip/.test(s.overflow) && !/auto|scroll/.test(s.overflow) || /^rect\(0(px)?,? 0(px)?/.test(s.clip))) {   // a scroll box isn't hiding: a person scrolls
        const q = p.getBoundingClientRect();
        if (Math.min(r.right, q.right) - Math.max(r.left, q.left) < 2 || Math.min(r.bottom, q.bottom) - Math.max(r.top, q.top) < 2) return false;
      }
    }
    return true;
  };
  const labelShown = e => shown(e) || shown(e.closest('label')) || (e.id && shown(e.getRootNode().querySelector(`label[for="${CSS.escape(e.id)}"]`)));
  const usable = e => !e.disabled && !(e.getAttribute('aria-hidden') === 'true' && e.type !== 'file') && e.getAttribute('aria-disabled') !== 'true' && !e.closest('[data-lulu-skip],nav,header [role=search],[role=search]');

  // Yes/No drawn as a pair of buttons
  const pair = /^(yes|no)$/i;
  const press = 'button,[role=button],div[onclick],span[onclick]';                    // Paycor's Yes and No are plain boxes, each in a box of its own
  for (const b of all(document, press).filter(b => shown(b) && usable(b) && pair.test(clean(b.innerText)) && !b.matches('[role=radio]'))) {
    if (seen.has(b)) continue;
    let home = b.parentElement, mates = [];
    for (let k = 0; home && k < 3; home = home.parentElement, k++) { mates = [...home.querySelectorAll(press)].filter(x => pair.test(clean(x.innerText))); if (mates.length > 1 || b.matches('button,[role=button]')) break; }
    if (mates.length === 2 && !b.closest('[role=dialog][aria-modal=true]')) {
      const on = mates.find(m => m.getAttribute('aria-pressed') === 'true' || /(^|[\s_-])(is)?(active|selected|checked|chosen)(?=$|[\s_-])/i.test(m.className) && !/(^|[\s_-])(not|un|de)[_-]?(active|selected|checked|chosen)/i.test(m.className));
      push(mates, 'choice', groupLabel(mates), { options: mates.map(m => clean(m.innerText)), value: on ? clean(on.innerText) : '' });
    }
  }
  // Toggle buttons with other choices ("Male / Female / Decline"): a named group of buttons that can be pressed
  for (const g of all(document, '[role=group],[role=toolbar],fieldset')) {
    const mates = [...g.querySelectorAll('button[aria-pressed],[role=button][aria-pressed]')].filter(b => shown(b) && usable(b) && clean(b.innerText));
    if (mates.length < 2 || mates.length > 40 || mates.some(b => seen.has(b)) || g.querySelector('input:not([type=hidden]),select,textarea')) continue;
    const q = groupLabel(mates); if (!q) continue;
    const on = mates.find(m => m.getAttribute('aria-pressed') === 'true');
    push(mates, 'choice', q, { options: mates.map(m => clean(m.innerText)), value: on ? clean(on.innerText) : '' });
  }
  // Buttons that only change colour when chosen (no pressed state): a few short buttons side by side under a question
  const NAV = /^(next|continue|back|previous|submit|save|cancel|apply|upload|attach|browse|add|remove|delete|edit|sign|log ?in|close|done|finish|search|clear|reset|skip|proceed|review)\b/i;
  for (const p of new Set(all(document, 'button').map(b => b.parentElement))) {
    if (!p || p.hasAttribute('role') || p.hasAttribute('aria-label') || p.closest('[role=toolbar],[role=menubar],[role=tablist],nav,header,footer')) continue;   // a named toolbar is not a question
    const mates = [...p.children].filter(b => b.matches('button') && shown(b) && usable(b) && clean(b.innerText));
    if (mates.length < 2 || mates.length > 8 || p.querySelector('input:not([type=hidden]),select,textarea')) continue;
    if (mates.some(b => seen.has(b) || b.type === 'submit' || b.hasAttribute('aria-haspopup') || NAV.test(clean(b.innerText)) || clean(b.innerText).length > 40)) continue;
    const q = groupLabel(mates); if (!q) continue;
    const on = mates.find(m => /\b(active|selected|is-selected|checked|chosen)\b/i.test(m.className) || m.getAttribute('aria-selected') === 'true');
    push(mates, 'choice', q, { options: mates.map(m => clean(m.innerText)), value: on ? clean(on.innerText) : '' });
  }
  const radios = all(document, 'input[type=radio],[role=radio]').filter(e => usable(e) && labelShown(e));
  const groups = new Map();
  for (const r of radios) { const g = r.closest('[role=radiogroup]'); const k = r.name || g || r.closest('fieldset') || r.parentElement; groups.set(k, [...(groups.get(k) || []), r]); }
  for (const els of groups.values()) {
    const opts = els.map(e => own(e) || clean(e.innerText) || e.value), on = els.findIndex(e => e.checked || e.getAttribute('aria-checked') === 'true');
    push(els, 'radio', groupLabel(els), { options: opts, value: on < 0 ? '' : opts[on], multi: true });
  }
  const boxes = all(document, 'input[type=checkbox],[role=checkbox],[role=switch]').filter(e => usable(e) && labelShown(e)), sets = new Map();
  for (const c of boxes) {
    const g = c.closest('fieldset,[role=group]'); let k = c;
    if (g && boxes.filter(b => g.contains(b)).length > 1 && !g.querySelector('input:not([type=checkbox]):not([type=hidden]),select,textarea')) k = g;
    else if (c.name && boxes.filter(b => b.name === c.name).length > 1) k = c.name;
    sets.set(k, [...(sets.get(k) || []), c]);
  }
  for (const els of sets.values()) {
    const isOn = e => e.checked || e.getAttribute('aria-checked') === 'true';
    if (els.length > 1) { const opts = els.map(e => own(e) || e.value); push(els, 'checks', groupLabel(els), { options: opts, value: opts.filter((_, i) => isOn(els[i])).join(' | '), multi: true }); }
    else push(els, 'check', own(els[0]) || around(els[0]), { value: isOn(els[0]) ? 'yes' : '' });
  }
  for (const el of all(document, 'input,select,textarea,[role=combobox],button[aria-haspopup=listbox],[role=button][aria-haspopup=listbox],[contenteditable=true]')) {
    if (seen.has(el) || !usable(el)) continue;
    const type = el.tagName === 'INPUT' ? (el.type || 'text') : el.tagName.toLowerCase();
    if (['hidden', 'submit', 'button', 'image', 'reset', 'radio', 'checkbox', 'search'].includes(type) && !(type === 'button' && el.hasAttribute('aria-haspopup'))) continue;
    if (type === 'file') {
      const g = el.closest('[role=group],fieldset'), dull = t => !t || /^(attach|upload|browse|choose|select|drop)\b.{0,25}$/i.test(t);
      const gl = g ? byId(g, g.getAttribute('aria-labelledby')) || clean(g.querySelector('legend')?.innerText) : '';
      const fm = el.closest('form'), over = fm && fm.querySelectorAll('input[type=file]').length === 1 && !fm.querySelector('input:not([type=file]):not([type=hidden]),select,textarea') ? clean(fm.querySelector('dt,legend,h1,h2,h3,h4')?.innerText) : '';      // Paycor: the upload has a form of its own, named above it
      push([el], 'file', !dull(own(el)) ? own(el) : gl || (dull(around(el, [])) ? '' : around(el, [])) || over || own(el) || el.name,
        { value: [...(el.files || [])].map(f => f.name).join(', '), accept: el.accept || '' }); continue;
    }
    const inner = el.querySelector?.('input[role=combobox],input[aria-autocomplete]'); if (inner) continue;
    // TomSelect / Selectize (Waymo): the real <select> is squeezed to a dot and a search box stands in for it. One question, not two.
    if (el.tagName === 'SELECT' && /\b(tomselected|selectized|ts-hidden-accessible)\b/.test(el.className) && [...(el.parentElement?.querySelectorAll('.ts-wrapper input,.selectize-control input') || [])].some(shown)) continue;
    if (!shown(el) || el.readOnly && !el.hasAttribute('aria-haspopup') && el.getAttribute('role') !== 'combobox') continue;
    if (/^(g-|h-)?captcha|recaptcha/i.test(el.name || el.id)) continue;
    if (el.closest('header,nav,[role=banner],[role=navigation]')) continue;     // the site's menus (Workday's Settings), not the form
    const hint = el.tagName === 'SELECT' && el.options.length && /^\W*(month|year|day|mm|yyyy|dd)\W*$/i.test(clean(el.options[0].text)) ? clean(el.options[0].text).replace(/[^a-z]/gi, '') : '';
    let label = own(el) || astray(el) || around(el) || el.getAttribute('placeholder') || clean(el.getAttribute('title')) || hint || el.name || '';
    if (/^\s*(month|year|day|mm|yyyy|yy|dd)\s*\*?\s*$/i.test(label)) {         // "Month" alone: the question is the group's
      const g = el.closest('fieldset,[role=group]'), q = g && (clean(g.querySelector('legend')?.innerText) || byId(g, g.getAttribute('aria-labelledby')));
      if (q) label = q + ' - ' + label;
    }
    const part = clean(el.getAttribute('title'));
    if (label && part.startsWith(label + ' - ') && !own(el)) label = part;
    if (/^(amount|currency|frequency|pay period|period|per|rate type)$/i.test(part) && !own(el) && (!/[a-z]/i.test(label) || label === part)) {      // Paycor: "Desired Compensation" over a currency, an amount and a frequency
      for (let p = el.parentElement, k = 0; p && k < 6 && !p.matches('form,body'); p = p.parentElement, k++) { const q = clean([...p.querySelectorAll('label,legend')].find(l => !l.htmlFor && !l.control)?.innerText); if (q) { label = q + ' - ' + part; break; } }
    }
    if (/^\s*(select one|choose one|select|please select|choose)\b/i.test(label)) {     // "Select One Required": the question is the box's legend
      const lg = el.closest('fieldset')?.querySelector('legend'), q = clean(lg?.innerText || '');
      if (q) label = q + (/\brequired\b/i.test(label) && !/\*\s*$/.test(q) ? '*' : '');
    }
    const mmyy = /^\s*(mm|yyyy)\s*$/i.exec(el.getAttribute('placeholder') || '');      // a month box and a year box under one "Start date" (Waymo)
    if (mmyy && el.tagName === 'INPUT' && !/\b(month|year)\b/i.test(label)) {
      const end = /\b(start|from|begin)/i.test(label) ? 'Start date' : /\b(end|to|until|graduat)/i.test(label) ? 'End date' : { start: 'Start date', end: 'End date' }[range(el)];
      label = (end || label.replace(/[*✱\s]+$|\s*\(required\)\s*$/i, '')) + (/^mm$/i.test(mmyy[1]) ? ' month' : ' year') + (/[*✱]|\(required\)/i.test(label) ? '*' : '');
    }
    if (type === 'select') {
      push([el], 'select', label, { options: [...el.options].filter(o => o.value !== '' && !/^(select|choose|please select|--)/i.test(clean(o.text))).map(o => clean(o.text)).filter(Boolean).slice(0, 400),
        value: el.selectedIndex >= 0 && el.value !== '' && !/^(select|choose|please select|--)/i.test(clean(el.options[el.selectedIndex].text)) ? clean(el.options[el.selectedIndex].text) : '' }); continue;
    }
    const isCombo = el.getAttribute('role') === 'combobox' || el.getAttribute('aria-haspopup') === 'listbox' || el.getAttribute('aria-autocomplete') === 'list' || !!el.list
      || el.getAttribute('data-uxi-widget-type') === 'selectinput';     // Workday's "Search" pick lists (Field of Study, School)
    if (isCombo) {
      const shell = el.closest('[class*=control]') || el.parentElement;
      const wd = el.closest('[data-automation-id*=multiSelect],[data-uxi-widget-type=multiselect],[data-automation-id=formField]');
      const pill = wd && [...wd.querySelectorAll('[data-automation-id=selectedItem],[data-automation-id=selectedItemList] [title]')].map(e => clean(e.getAttribute('title') || e.innerText)).find(Boolean);
      // the choice shown as a chip beside the box, never in it; only when that box is the only one there
      const chip = () => { const home = el.parentElement?.querySelectorAll('input:not([type=hidden]),select,textarea').length === 1 ? el.parentElement : null;
        const c = home && [...home.querySelectorAll('[data-automation-id=selectedItemList],[class*=chip],[class*=token],[class*=selected-item],[class*=selectedItem]')].find(e => !e.contains(el) && !e.closest('[role=listbox],[role=option],label') && shown(e) && clean(e.innerText));
        return c ? clean(c.innerText).replace(/\s*[×✕✖]\s*$/, '') : ''; };
      let v = el.tagName === 'INPUT' ? el.value || clean(shell?.querySelector('[class*=single-value],[class*=singleValue],[class*=multi-value],[class*=multiValue]')?.innerText) || pill || chip() || clean(el.closest('.ts-wrapper,.selectize-control')?.querySelector('.item')?.innerText) || '' : clean(el.innerText);
      if (/^(select|choose|search|start typing|--|please)/i.test(v)) v = '';
      push([el], 'combo', label, { value: v, typing: el.tagName === 'INPUT' }); continue;
    }
    // No person can see it: marked, so it stays empty but a sign-in page's "robots only" box is still noticed (apply.PEOPLE_ONLY)
    const lb = el.id && el.getRootNode().querySelector(`label[for="${CSS.escape(el.id)}"]`);
    const unseen = type !== 'password' && !drawn(el) && !(lb && drawn(lb)) && !(el.closest('label') && drawn(el.closest('label')));
    const kind = { password: 'password', email: 'email', tel: 'tel', url: 'url', number: 'number', date: 'date', month: 'month', textarea: 'textarea' }[type] || (el.isContentEditable ? 'textarea' : 'text');
    push([el], kind, label, { ...(unseen ? { unseen } : {}), value: kind === 'password' ? (el.value ? '(set)' : '') : (el.value ?? clean(el.innerText)) || '' });
  }
  const order = new Map(all(document, '[data-lulu]').map((e, i) => [e.getAttribute('data-lulu').replace(/-\d+$/, m => /^.*-\d+-\d+$/.test(e.getAttribute('data-lulu')) ? '' : m), i]));
  const sorted = out.sort((a, b) => (order.get(a.id) ?? 0) - (order.get(b.id) ?? 0));
  // Bare Month/Year boxes with no From/To anywhere: in one block the first of each is the start, the next the end
  const count = {};
  for (const f of sorted) {
    if (f.range || !/^(month|year)$/i.test(f.label.replace(/[*✱\s]+$/, ''))) continue;
    const k = f.section + '|' + f.label.toLowerCase(); count[k] = (count[k] || 0) + 1;
    f.range = count[k] === 1 ? 'start' : count[k] === 2 ? 'end' : '';
  }
  return sorted;
}
"""

BUTTONS_JS = r"""
(prefix) => { const out = []; let n = 0;
  const all = (root, acc = []) => { for (const el of root.querySelectorAll('*')) { if (el.matches('button,a,[role=button],input[type=submit],input[type=button]') || el.matches('div[onclick],span[onclick]') && !el.closest('a,button,[role]') && !el.querySelector('a,button,input,select,textarea,[role],[onclick]')) acc.push(el); if (el.shadowRoot) all(el.shadowRoot, acc); } return acc; };
  const every = all(document); every.forEach(el => el.removeAttribute('data-lulu-btn'));   // a page that changed keeps no old tags
  for (const el of every) { if (!el.getClientRects().length || getComputedStyle(el).visibility === 'hidden') continue;
    const text = (el.innerText || el.value || el.getAttribute('aria-label') || '').replace(/\s+/g, ' ').trim(); if (!text || text.length > 60) continue;
    const id = prefix + (n++); el.setAttribute('data-lulu-btn', id);
    let sec = ''; for (let p = el; p && !sec; p = p.parentElement) for (let s = p.previousElementSibling; s && !sec; s = s.previousElementSibling) { const h = s.matches('h1,h2,h3,h4,[role=heading],legend') ? s : [...s.querySelectorAll('h1,h2,h3,h4,[role=heading]')].pop(); if (h) sec = h.innerText.trim().slice(0, 80); }
    out.push({ id, text, link: el.tagName === 'A', href: el.href || '', disabled: !!el.disabled || el.getAttribute('aria-disabled') === 'true' || el.matches('div.disabled,span.disabled'), section: sec, submit: el.type === 'submit', opened: el.matches('[aria-haspopup],[data-toggle=dropdown],[data-bs-toggle=dropdown],[aria-expanded]') && (el.getAttribute('aria-expanded') === 'true' || !!el.parentElement?.matches('.open,.show')), field: el.hasAttribute('data-lulu') });
  } return out; }
"""

DOES = [   # first match wins
    ("social", r"\b(google|linkedin|facebook|apple|microsoft|indeed|github|seek)\b"),
    ("back", r"^(back|previous|cancel|close|save (for|and finish) later|start over|exit|delete|remove|withdraw|discard)\b"),
    ("submit", r"^(submit|send)( my| your| the| this)?( job)?( application| now)?$|\bsubmit (my |your |the |this )?application|^(finish|complete)( (my|your|the))? application|^submit\b|^finish$|\b(and|&) (submit|send)( (my |your |the )?application)?$"),
    ("create", r"^(create|register|sign ?up)\b.*|\bcreate (an |your )?account\b|^join\b|^(start|open|set up|make) (an?|my|your) ((new|free|candidate|applicant) )*(account|profile)\b"),
    ("sign_in", r"^(sign|log) ?in\b"),
    ("apply", r"^(continue|resume|finish) (my |your |the )?(job )?application$"),   # Workday's draft: "Continue Application"
    ("next", r"^(next|continue|proceed|save (and|&) (continue|next)|save & continue|review( (my |your )?application)?|go to next.*|start( (my |your )?application)?|begin|confirm and continue|verify( (code|email))?)\b"),
    ("add", r"^(\+ ?)?add( another| new)?\b"),
    ("apply", r"^(apply|i'm interested|start applying|quick apply|easy apply)\b|^apply (now|manually|for|here|online|to)\b|^use my last application$"),
]


def does(text: str) -> str:
    t = re.sub(r"[→›»>←]+", "", text).strip().lower()
    return next((k for k, rx in DOES if re.search(rx, t)), "")


def _frames(page):
    for i, fr in enumerate(page.frames):
        if fr.is_detached() or re.search(r"recaptcha|hcaptcha|challenges\.cloudflare|doubleclick|googletagmanager", fr.url):
            continue
        yield i, fr


def read(page) -> list[dict]:
    out = []
    for i, fr in _frames(page):
        try:
            out += [{**f, "frame": i} for f in fr.evaluate(SCAN_JS, f"f{i}-")]
        except Exception:                                  # a frame that went away while reading
            continue
    return blocks([bare_options(picked(f)) for f in out])


def bare_options(f: dict) -> dict:
    """Workable names each choice "<the whole question> YES": only "YES" is the choice (Evolv, 2026-12-26)."""
    q = " ".join(re.sub(r"[*✱]", " ", f.get("label") or "").split())
    opts = f.get("options") or []
    cut = lambda o: o[len(q):].strip() if len(q) > 12 and o.startswith(q) else ""
    if len(opts) < 2 or not all(cut(" ".join(o.split())) for o in opts):
        return f
    new = {o: cut(" ".join(o.split())) for o in opts}
    if len(set(new.values())) < len(set(opts)):
        return f
    return {**f, "options": [new[o] for o in opts], "value": " | ".join(new.get(v, v) for v in f["value"].split(" | ")) if f.get("value") else ""}


_PICKED = re.compile(r"^\s*\d+ items? selected,?\s*(.+)$", re.I)


def picked(f: dict) -> dict:
    """Workday's pick lists keep the chosen item beside an empty search box and only say so to screen
    readers ("1 item selected, United States of America (+1)"): that is the field's value."""
    m = _PICKED.match(f.get("help") or "")
    if f["kind"] in ("combo", "text", "select") and m and not f.get("value"):
        f = {**f, "value": m.group(1).strip()[:200], "help": "", "error": "" if f.get("error") in ("", None) else f["error"]}
    if f["kind"] == "tel" and re.fullmatch(r"\+\d{1,3}", str(f.get("value") or "").strip()):      # ADP's phone box starts with "+1": still empty, and the number goes behind it
        f = {**f, "value": "", "dial": f["value"].strip()}
    return f


_JOB = re.compile(r"^(job|position) ?title|^title$", re.I)
_SCHOOL = re.compile(r"^(start typing your )?(school|university|college|institution)\b", re.I)


def blocks(fields: list[dict]) -> list[dict]:
    """Which job or school each field belongs to, from the Job Title / School box above it ("block":
    ["history", 0]). Workday's date boxes sit under a "From"/"To" label, not "Work Experience 2"."""
    cur, n = None, {"history": -1, "education": -1}
    for f in fields:
        lab = re.sub(r"[*✱\s]+$", "", f.get("label") or "")
        if _JOB.search(lab):
            n["history"] += 1; cur = ["history", n["history"]]
        elif _SCHOOL.search(lab):
            n["education"] += 1; cur = ["education", n["education"]]
        f["block"] = cur
    return fields


def buttons(page) -> list[dict]:
    out = []
    for i, fr in _frames(page):
        try:
            out += [{**b, "frame": i, "does": does(b["text"])} for b in fr.evaluate(BUTTONS_JS, f"b{i}-")]
        except Exception:
            continue
    return out


def shorten(text: str, most: int) -> str:
    """Fit a box's limit the way a person would: whole sentences or bullets, else whole words."""
    if len(text) <= most:
        return text
    cut = text[:most]
    ends = [m.end() for m in re.finditer(r"[.!?](?=\s)|\n", cut + " ")]
    if ends and ends[-1] > most * 0.5:
        return cut[:ends[-1]].rstrip()
    return cut[:cut.rstrip().rfind(" ")].rstrip(" ,;:-") if " " in cut else cut


COOKIES_JS = r"""() => {                                          // a cookie notice lying over the page: "no" to all but the necessary ones, never yes
  const no = /^(decline|reject|refuse|deny|disagree|i disagree|i decline|(no, )?i (do not|don't) (accept|agree|consent)|do not accept|(use |allow |accept )?(only )?(strictly )?(necessary|essential|required)( cookies)?( only)?)( all| all cookies| cookies| optional cookies| non-essential( cookies)?)?$/i;
  for (const b of document.querySelectorAll('button,[role=button]')) {
    if (!b.getClientRects().length || !no.test((b.innerText || '').replace(/\s+/g, ' ').trim())) continue;
    for (let p = b.parentElement, k = 0; p && p !== document.body && k < 7; p = p.parentElement, k++) {
      if (p.querySelector('input:not([type=checkbox]):not([type=hidden]),select,textarea')) break;      // part of a form: not a notice
      if (/\bcookies?\b/i.test(p.innerText || '')) { b.click(); return true; }
    }
  }
  return false; }"""


def no_cookies(page) -> bool:
    try:
        if page.main_frame.evaluate(COOKIES_JS):
            page.wait_for_timeout(600)
            return True
    except Exception:                                        # a page on its way out
        pass
    return False


NOTICE_JS = r"""() => {                                          // a privacy notice lying over the job page, with a yes and a no (ADP): its yes button, tagged, and its words
  const words = e => (e.innerText || '').replace(/\s+/g, ' ').trim(), up = e => e.parentElement || e.getRootNode().host;
  const yes = /^(i )?(consent|accept|agree|acknowledge)( (&|and) (continue|proceed))?$/i, no = /^(i )?(decline|cancel|close|disagree|do not (accept|agree|consent))( (&|and) (close|exit))?$/i;
  const btns = [...document.querySelectorAll('button,[role=button]')].filter(b => b.getClientRects().length && getComputedStyle(b).visibility !== 'hidden');
  for (const b of btns.filter(b => yes.test(words(b)))) {
    const r = b.getBoundingClientRect(), top = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
    if (!top || !b.contains(top)) continue;
    for (let p = up(b), k = 0; p && p !== document.body && k < 8; p = up(p), k++) {
      if (p.querySelector('input:not([type=hidden]),select,textarea')) break;
      const t = words(p); if (t.length > 1200) break;
      if (!btns.some(x => p.contains(x) && no.test(words(x))) || !/\bprivacy\b/i.test(t)) continue;
      if (/cookie|arbitrat|background check|text messag|\bsms\b|marketing|talent (community|network|pool)|artificial|\bai\b|waive|certif|perjury/i.test(t)) break;      // more than a privacy notice: the owner's
      b.setAttribute('data-lulu-notice', '1'); return t; }
  }
  return ''; }"""


def privacy_notice(page) -> str:
    """The words of a plain privacy notice over the page, its yes button tagged [data-lulu-notice]; "" when there is none. Presses nothing."""
    return page.evaluate(NOTICE_JS)


def press(page, button: dict) -> None:
    no_cookies(page)                                         # Workable's covers the whole page (Evolv, 2026-12-26)
    loc = page.frames[button["frame"]].locator(f'[data-lulu-btn="{button["id"]}"]')
    if button.get("does") != "add":                          # anything that moves on or sends gets one plain click, nothing cleverer
        loc.click(timeout=8000)
        return
    try:
        loc.click(timeout=3000)
    except Exception:                                        # "Add another education" under a list left open (Waymo)
        _click(page, loc)


def picture(page, f: dict | None = None) -> bytes:
    """What the page looks like now, as a JPEG, with the field just filled scrolled to and outlined.
    The outline is only in the picture, not on the site."""
    style = ""
    if f:
        fr = page.frames[f["frame"]]
        for sel in (f'[data-lulu="{f["id"]}"]', f'[data-lulu="{f["id"]}-0"]'):
            loc = fr.locator(sel)
            if loc.count():
                loc.first.evaluate("e => (e.offsetParent ? e : e.parentElement || e).scrollIntoView({block: 'center', behavior: 'instant'})")
                break
        style = f'[data-lulu="{f["id"]}"],[data-lulu^="{f["id"]}-"]{{outline:3px solid #e0379b !important;outline-offset:3px !important}}'
    return page.screenshot(type="jpeg", quality=55, style=style, scale="css", timeout=5000)


def problems(page) -> list[str]:
    js = r"""() => [...document.querySelectorAll('[role=alert],[aria-live=assertive],[class*=error i],[data-automation-id*=error i]')]
        .filter(e => e.getClientRects().length).map(e => e.innerText.replace(/\s+/g, ' ').trim()).filter(t => t && t.length < 300)"""
    out = [f"{f['label'][:80]}: {f['error']}" for f in read(page) if f["error"]]
    for _, fr in _frames(page):
        try:
            out += fr.evaluate(js)
        except Exception:
            pass
    return list(dict.fromkeys(out))[:12]


# ---------------------------------------------------------------- answering one question
# Lulu's hand, drawn in her own browser for the app's live view (never seen by the site's server: it
# is page decoration only, pointer-events none, its words in CSS so page text and forms ignore it).
POINT_JS = r"""([sel, label, click]) => {
  const el = document.querySelector(sel); if (!el) return false;
  const box = (el.offsetParent || el.getClientRects().length ? el : el.parentElement) || el;
  box.scrollIntoView({block: 'center', inline: 'nearest', behavior: 'instant'});
  let st = document.getElementById('lulu-hand-style');
  if (!st) {
    st = document.createElement('style'); st.id = 'lulu-hand-style';
    st.textContent = `#lulu-hand{position:fixed;left:0;top:0;width:26px;height:26px;z-index:2147483647;pointer-events:none;
        transition:transform .45s cubic-bezier(.2,.8,.2,1);filter:drop-shadow(0 2px 3px rgba(0,0,0,.45))}
      #lulu-hand svg{width:26px;height:26px}
      #lulu-hand[data-say]::after{content:attr(data-say);position:absolute;left:24px;top:22px;white-space:nowrap;max-width:320px;overflow:hidden;
        text-overflow:ellipsis;font:600 12px/1.2 system-ui,sans-serif;color:#fff;background:#e0379b;padding:4px 8px;border-radius:6px}
      #lulu-ring{position:fixed;width:34px;height:34px;margin:-17px 0 0 -17px;border:3px solid #e0379b;border-radius:50%;z-index:2147483646;
        pointer-events:none;animation:lulu-ring .6s ease-out forwards}
      @keyframes lulu-ring{from{transform:scale(.3);opacity:1}to{transform:scale(1.6);opacity:0}}
      [data-lulu-now]{outline:3px solid #e0379b !important;outline-offset:3px !important;transition:outline-color .2s}`;
    document.documentElement.appendChild(st);
  }
  let hand = document.getElementById('lulu-hand');
  if (!hand) {
    hand = document.createElement('div'); hand.id = 'lulu-hand'; hand.setAttribute('aria-hidden', 'true');
    hand.innerHTML = '<svg viewBox="0 0 24 24"><path d="M4 2l15 9-6.5 1.5L16 20l-3 1.5-3.5-7.5L4 18z" fill="#fff" stroke="#111" stroke-width="1.3" stroke-linejoin="round"/></svg>';
    hand.style.transform = `translate(${innerWidth / 2}px, ${innerHeight / 2}px)`;
    document.documentElement.appendChild(hand);
  }
  document.querySelectorAll('[data-lulu-now]').forEach(e => e.removeAttribute('data-lulu-now'));
  box.setAttribute('data-lulu-now', '');
  const r = box.getBoundingClientRect(), x = r.left + Math.min(r.width / 2, 60), y = r.top + r.height / 2;
  hand.style.transform = `translate(${x - 4}px, ${y - 2}px)`;
  label ? hand.setAttribute('data-say', label) : hand.removeAttribute('data-say');
  if (click) setTimeout(() => {
    const ring = document.createElement('div'); ring.id = 'lulu-ring'; ring.style.left = x + 'px'; ring.style.top = y + 'px';
    document.getElementById('lulu-ring')?.remove(); document.documentElement.appendChild(ring); setTimeout(() => ring.remove(), 700);
  }, 380);
  return true;
}"""


def point(page, frame: int, selector: str, label: str = "", click: bool = False) -> bool:
    """Move Lulu's drawn cursor to an element, outline it and say what she's doing there."""
    try:
        fr = page.frames[frame] if frame < len(page.frames) else page.main_frame
        return bool(fr.evaluate(POINT_JS, [selector, label[:60], click]))
    except Exception:
        return False


def _loc(page, f: dict, k: int | None = None):
    return page.frames[f["frame"]].locator(f'[data-lulu="{f["id"]}{"" if k is None else f"-{k}"}"]')


def _options_open(page, f: dict) -> list[tuple[str, object]]:
    """Options of the dropdown that is open now: (text, locator)."""
    fr = page.frames[f["frame"]]
    ctl = _loc(page, f)
    for sel in filter(None, [f'[id="{c}"] [role=option]' if (c := ctl.get_attribute("aria-controls") or ctl.get_attribute("aria-owns")) else "",
                             "[role=option]", "[role=listbox] li", ".pac-item"]):
        loc = fr.locator(sel)
        seen = loc.evaluate_all("els => els.map((e, i) => e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden'"
                                " && !e.closest('[data-automation-id=selectedItemList],[data-automation-id=selectedItem]')"   # chosen chips, not a list
                                " ? [i, e.innerText] : null).filter(Boolean)")
        texts = [(" ".join((t or "").split()), loc.nth(i)) for i, t in seen]        # a page can hold other lists, hidden
        texts = [(t, l) for t, l in texts if t and not re.match(r"(no (results|options|matches)|loading)", t, re.I)]
        if texts:
            return texts[:400]
    return []


def _wait_options(page, f: dict, seconds: float, unlike: list[str] | None = None) -> list[tuple[str, object]]:
    """The open list's options; with `unlike`, only once the list has changed from that (search results
    replacing the full A-Z list a click opened)."""
    end = time.time() + seconds
    while time.time() < end:
        if (o := _options_open(page, f)) and (not unlike or [t for t, _ in o] != unlike):
            return o
        page.wait_for_timeout(120)
    return []


def options_of(page, f: dict) -> list[str]:
    """What a custom dropdown offers (opens it, reads it, closes it)."""
    if f["options"] or f["kind"] != "combo":
        return f["options"]
    try:
        _click(page, _loc(page, f))
        got = [t for t, _ in _wait_options(page, f, 1.5)]
        page.keyboard.press("Escape")
        return got
    except Exception:
        return []


def _pick(page, f: dict, i: int) -> None:
    """Tick option i of a radio/checkbox group; many are hidden behind a styled label."""
    loc = _loc(page, f, i)
    try:
        loc.check(timeout=1500) if loc.evaluate("e => e.tagName") == "INPUT" else loc.click(timeout=1500)
    except Exception:
        loc.evaluate("e => (e.closest('label') || (e.id && e.getRootNode().querySelector(`label[for=\"${CSS.escape(e.id)}\"]`)) || e).click()")


SECRET_JS = r"""(e, v) => {                                    // straight into this box, whatever has the cursor
  if (!e || e.type !== 'password') return false;
  Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(e, v);
  for (const t of ['input', 'keyup', 'change', 'blur']) e.dispatchEvent(new Event(t, { bubbles: true }));
  return e.value === v; }"""
SPILT_JS = r"""v => { let n = 0; for (const e of document.querySelectorAll('input:not([type=password]),textarea')) if (v && (e.value || '').includes(v)) { e.value = ''; n++; } return n; }"""


def secret(page, loc, val: str) -> str:
    """A password goes only into a password box, never through the keyboard: a sign-in window that popped up while she typed took the
    keys, and it stood readable in its email box (CRH, 2026-12-26). Whatever box holds it in plain sight is emptied."""
    try:
        return "" if loc.evaluate(SECRET_JS, val) else "the page kept it empty"
    finally:
        for fr in page.frames:
            try:
                fr.evaluate(SPILT_JS, val)
            except Exception:                                    # a frame that is going away
                pass


def fill(page, f: dict, value, choose) -> str:
    """Answer one field. choose(value, options) -> index or None. Returns "" when the page shows the
    answer afterwards, else what went wrong."""
    kind, val = f["kind"], value if isinstance(value, str) else ""
    if f.get("dial") == "+1" and len(re.sub(r"\D", "", val)) == 10:
        val = "+1" + re.sub(r"\D", "", val)
    try:
        if kind == "file":
            _loc(page, f).set_input_files([str(v) for v in (value if isinstance(value, list) else [value])], timeout=8000)
            return ""
        if kind == "check":
            loc, want = _loc(page, f), val.lower() in ("yes", "true", "agree")
            if want != bool(f["value"]):
                try:
                    loc.click(timeout=1500)
                except Exception:
                    loc.evaluate("e => (e.closest('label') || e).click()")
            return ""
        if kind in ("radio", "choice", "checks"):
            want = value if isinstance(value, list) else [v for v in val.split(" | ")] if kind == "checks" else [val]
            for w in want:
                i = choose(w, f["options"])
                if i is None:
                    return f"no option matches '{w}'"
                if f["options"][i] in f["value"].split(" | "):
                    continue
                _loc(page, f, i).click(timeout=3000) if kind == "choice" else _pick(page, f, i)
            return ""
        if kind == "select":
            i = choose(val, f["options"])
            if i is None:
                return f"no option matches '{val}'"
            _loc(page, f).select_option(label=f["options"][i], timeout=4000)
            return ""
        if kind == "combo":
            return _fill_combo(page, f, val, choose)
        loc = _loc(page, f)
        if kind == "password":
            return secret(page, loc, val)
        if kind in ("date", "month"):
            loc.fill(val[:7] if kind == "month" else val, timeout=4000)
        else:
            text = shorten(val, f["max"]) if f.get("max") else val
            loc.fill(text, timeout=4000)
            got = loc.evaluate("e => e.value ?? e.innerText")
            if kind != "password" and _bare(got) != _bare(text):       # input masks (phones, dates) want real keys
                loc.fill("", timeout=2000)
                loc.press_sequentially(text, delay=15)
                got = loc.evaluate("e => e.value ?? e.innerText")
                same_number = got.strip().isdigit() and text.strip().isdigit() and int(got) == int(text)   # Month 06 shown as 6
                if _bare(got) != _bare(text) and not same_number and not (kind == "tel" and _bare(got)[-10:] == _bare(text)[-10:]):
                    return f"the page kept '{got[:40]}'"
        loc.blur()
        if kind == "text":
            page.wait_for_timeout(150)
            if val.strip() and not loc.evaluate("e => e.value ?? e.innerText").strip():      # it wants one of its own suggestions
                return _suggested(page, f, val, choose)
        return ""
    except Exception as e:
        return f"{type(e).__name__}"


SUGGESTED_JS = r"""([sel, q]) => {
  const el = document.querySelector(sel); if (!el) return [];
  document.querySelectorAll('[data-lulu-opt]').forEach(e => e.removeAttribute('data-lulu-opt'));
  const top = el.getBoundingClientRect().bottom - 2; let box = el; for (let i = 0; i < 4 && box.parentElement; i++) box = box.parentElement;
  return [...box.querySelectorAll('*')].filter(e => !e.children.length && e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden'
      && !/^(input|textarea|label|option|script|style)$/i.test(e.tagName) && e.getBoundingClientRect().top >= top
      && (e.textContent || '').trim().toLowerCase().startsWith(q)).slice(0, 40).map((e, i) => (e.setAttribute('data-lulu-opt', i), e.textContent.trim()));
}"""


def _suggested(page, f: dict, val: str, choose) -> str:
    """A plain box that only keeps what is picked from the suggestions under it (Lever's location), though
    nothing in the page says it is a list. Picks only the suggestion that means the same."""
    from .answers import same_place
    fr, loc = page.frames[f["frame"]], _loc(page, f)
    for q in dict.fromkeys([val, val.split(",")[0].strip()]):
        loc.click(timeout=2000)
        loc.fill("", timeout=2000)
        loc.press_sequentially(q, delay=20)
        was, end = None, time.time() + 4
        while time.time() < end:
            page.wait_for_timeout(300)
            opts = fr.evaluate(SUGGESTED_JS, [f'[data-lulu="{f["id"]}"]', q.split(",")[0].strip().lower()])
            if opts and opts == was:                          # the list has settled
                break
            was = opts
        i = choose(val, opts) if opts else None
        i = same_place(val, opts) if i is None and opts else i
        if i is not None:
            fr.locator(f'[data-lulu-opt="{i}"]').click(timeout=2000)
            page.wait_for_timeout(400)
            loc.blur()
            page.wait_for_timeout(150)
            return "" if loc.input_value().strip() else f"the page didn't keep '{opts[i]}'"
    loc.fill("", timeout=2000)
    return f"nothing in the list matches '{val}'"


def _bare(s: str) -> str:
    return re.sub(r"\W+", "", str(s or "")).lower()


def _short(val: str) -> list[str]:
    """Other ways a list may spell it, for searching: MA for Massachusetts, MS for Master's."""
    from .answers import STATES, _SAME, _n
    out = [k for k, v in STATES.items() if v.lower() == val.lower()]
    for g in _SAME:
        if _n(val) in {_n(x) for x in g}:
            out += [x for x in g if _n(x) != _n(val)][:4]
    return out[:5]


NO_SEND_JS = r"""e => { const w = e.ownerDocument.defaultView, last = x => x.composedPath()[0]?.closest?.('button,input');
  const stop = x => { const b = last(x); if (x.type === 'submit' || b && b.form && (b.type === 'submit' || b.type === 'image')) { x.preventDefault(); x.stopImmediatePropagation(); } };
  for (const t of ['click', 'submit']) w.addEventListener(t, stop, true);
  w.__luluFree = () => { for (const t of ['click', 'submit']) w.removeEventListener(t, stop, true); }; }"""


def _enter(loc) -> None:
    """Enter, to search or choose in a list. In a plain form Enter also presses Submit (a school list that was slow to
    load did, on a half-filled form): while the key is down, nothing here can send. Only apply.py's own Submit does that."""
    loc.evaluate(NO_SEND_JS)
    try:
        loc.press("Enter", timeout=1500)
    finally:
        try:
            loc.evaluate("e => e.ownerDocument.defaultView.__luluFree?.()")
        except Exception:                                    # the box went away: the guard stays on that page, on the safe side
            pass


def _click(page, loc) -> None:
    """Click it, also when something lies on top: a list left open, or an invisible box over a real one."""
    try:
        loc.click(timeout=2000)
    except Exception:
        page.keyboard.press("Escape")
        try:
            loc.click(timeout=1500)
        except Exception:
            loc.focus(timeout=1500)
            loc.dispatch_event("click")


def _by_keys(page, f: dict, loc, text: str) -> bool:
    """The click didn't take (a long list that redraws as it scrolls): search for its first words and choose it with
    the arrow keys. True only when the page then shows it; otherwise the box is left empty again."""
    try:
        loc.click(timeout=1500)
        loc.fill("", timeout=1500)
        loc.press_sequentially(text.split(",")[0], delay=30)
        page.wait_for_timeout(900)
        opts = [t for t, _ in _wait_options(page, f, 3)]
        if text not in opts or opts.count(text) > 1 or opts.index(text) > 30:
            loc.fill("", timeout=1500)
            return False
        for n in range(opts.index(text) + 1):
            loc.press("ArrowDown", timeout=1500)
        _enter(loc)
        page.wait_for_timeout(700)
        now = next((x["value"] for x in read(page) if x["id"] == f["id"]), "")
        if now and _bare(now) != _bare(text.split(",")[0]) and (_bare(now)[:12] in _bare(text) or _bare(text)[:12] in _bare(now)):
            return True
        if now and not _options_open(page, f) and _bare(now) in _bare(text) and "," in text:      # the list closed and the box keeps the first part (a ZIP code)
            loc.blur()
            page.wait_for_timeout(400)
            return bool(next((x["value"] for x in read(page) if x["id"] == f["id"]), ""))
        loc.fill("", timeout=1500)
    except Exception:
        pass
    return False


def _fill_combo(page, f: dict, val: str, choose) -> str:
    loc = _loc(page, f)
    stale = [t for t, _ in _options_open(page, f)]          # another field's list left open: not this one's
    _click(page, loc)
    opts = _wait_options(page, f, 1.0, unlike=stale or None)
    i = choose(val, [t for t, _ in opts]) if opts else None
    offered = bool(opts)                                    # it has a list of its own: free text won't stick
    if i is None and f.get("typing"):                       # search as you type: full, then shorter
        for q in dict.fromkeys([val, *f.get("also", []), val.replace("&", "and"), val.split(",")[0], *_short(val), val.split(" (")[0].split()[0] if val.split() else val]):
            loc.fill("", timeout=2000)
            before = [t for t, _ in opts]                       # the list that was open before typing
            loc.press_sequentially(q, delay=20)
            page.wait_for_timeout(250)
            opts = _wait_options(page, f, 1.2, unlike=before)
            if not opts:                                        # Workday searches when Enter is pressed
                _enter(loc)
                opts = _wait_options(page, f, 5.0 if not offered else 3.0 if q == val else 0.6, unlike=before)      # a list that searches on the server is slow the first time (First Solar)
                now = next((x for x in read(page) if x["id"] == f["id"]), None) if not opts else None
                if now and now["value"] and choose(val, [now["value"]]) is not None and _bare(loc.input_value()) != _bare(q):
                    return ""                                   # one result: Workday chose it on Enter (not just our own typing still in the box)
            i = choose(val, [t for t, _ in opts]) if opts else None
            if i is None and opts and len(opts) == 1 and _bare(q) in _bare(opts[0][0]):
                i = 0
            if i is None and opts and q != val:                 # typed "Springfield" for "Springfield, MA, US": the option that is exactly that
                same = [n for n, (t, _) in enumerate(opts) if _bare(t) == _bare(q)]
                i = same[0] if len(same) == 1 else None
            if i is not None:
                break
    if i is None:
        page.keyboard.press("Escape")
        if f.get("typing") and not opts and offered and not f.get("free"):
            loc.fill("", timeout=2000)
        elif f.get("typing") and (not opts or f.get("free")):                    # free text allowed (a school not in the list)
            loc.fill(val, timeout=2000)
            loc.blur()
            page.wait_for_timeout(300)                          # some lists wipe what isn't theirs a moment later
            return "" if loc.input_value() == val else f"nothing in the list matches '{val}'"
        return f"nothing in the list matches '{val}'"
    text, target = opts[i]
    try:
        target.click(timeout=2500)
    except Exception:                                        # covered: no Escape here, that would close the list
        for ev in ("mousedown", "mouseup", "click"):
            if target.count():
                target.dispatch_event(ev, timeout=1500)
    page.wait_for_timeout(120)
    if f.get("typing"):                                      # Workday's pick-several lists stay open after a pick
        try:
            loc.press("Escape", timeout=1500)
        except Exception:
            pass
    end = time.time() + 2                                    # Oracle shows the choice a moment after the list closes
    while True:
        now = next((x for x in read(page) if x["id"] == f["id"]), None)
        if not now or now["value"] and _bare(now["value"])[:12] in _bare(text) or _bare(text)[:12] in _bare(now["value"]):
            return ""
        if time.time() > end:
            return "" if f.get("typing") and _by_keys(page, f, loc, text) else f"the list closed without choosing '{text}'"
        page.wait_for_timeout(150)
# Cups_Y1106
