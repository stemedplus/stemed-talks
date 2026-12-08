/* STEMEd+ Talks: the calendar, the lists, and the talk details, from talks.json. */
(function () {
  'use strict';
  var PAGE = 30, HELPER = 'https://stemedplus.github.io/stemed-start-here/add-a-work/';
  var JOIN = 'https://stemedplus.org/join-stemed/';
  var st = { d: null, view: 'upcoming', shown: PAGE, month: null, topics: {}, series: {} };
  var TZ = Intl.DateTimeFormat().resolvedOptions().timeZone || 'your time zone';
  function el(id) { return document.getElementById(id); }
  function node(tag, cls, text) { var n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; }
  function ext(a) { a.target = '_blank'; a.rel = 'noopener noreferrer'; a.appendChild(node('span', 'vh', ' (opens in a new tab)')); return a; }
  function link(href, text, cls) { var a = node('a', cls, text); a.href = href; return ext(a); }
  function fill(sel, values, labels) { values.forEach(function (v, i) { var o = node('option', '', labels ? labels[i] : v); o.value = v; sel.appendChild(o); }); }
  function uniq(a) { return a.filter(function (x, i) { return x && a.indexOf(x) === i; }); }
  function cap(s) { return s ? s.charAt(0).toUpperCase() + s.slice(1) : s; }
  var fDay = new Intl.DateTimeFormat(undefined, { weekday: 'short', month: 'short', day: 'numeric', year: 'numeric' });
  var fTime = new Intl.DateTimeFormat(undefined, { hour: 'numeric', minute: '2-digit', timeZoneName: 'short' });
  var fMonth = new Intl.DateTimeFormat(undefined, { month: 'long', year: 'numeric' });
  var fShortTime = new Intl.DateTimeFormat(undefined, { hour: 'numeric', minute: '2-digit' });
  function when(i) {
    var d = new Date(i.start);
    return i.date_is_upload ? 'Posted ' + fDay.format(d) : fDay.format(d) + ' · ' + fTime.format(d);
  }
  function localKey(d) { return d.getFullYear() + '-' + (d.getMonth() + 1) + '-' + d.getDate(); }

  /* ---------- one talk ---------- */
  function who(i, box) {
    if (!i.speakers.length) return;
    var p = node('p', 'who meta');
    i.speakers.forEach(function (s, n) {
      if (n) p.appendChild(document.createTextNode('; '));
      if (s.profile) p.appendChild(link(s.profile, s.name, 'mem-link')); else p.appendChild(document.createTextNode(s.name));
      if (s.affiliation) p.appendChild(document.createTextNode(' (' + s.affiliation + ')'));
      if (s.member) p.appendChild(node('span', 'member', 'STEMEd+ member'));
      if (s.talk) p.appendChild(document.createTextNode(': “' + s.talk + '”'));
    });
    box.appendChild(p);
  }
  function icsFor(i) {
    function stamp(t) { return new Date(t).toISOString().replace(/[-:]/g, '').replace(/\.\d{3}/, ''); }
    function esc(t) { return (t || '').replace(/\\/g, '\\\\').replace(/[;,]/g, function (c) { return '\\' + c; }).replace(/\n/g, '\\n'); }
    var end = i.end || new Date(new Date(i.start).getTime() + 3600000).toISOString();
    var names = i.speakers.map(function (s) { return s.name; }).join(', ');
    return ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//STEMEd+ Commons//STEMEd+ Talks//EN', 'BEGIN:VEVENT',
      'UID:' + i.id + '@stemedplus-talks', 'DTSTAMP:' + stamp(new Date()), 'DTSTART:' + stamp(i.start), 'DTEND:' + stamp(end),
      'SUMMARY:' + esc(i.title + (names ? ' (' + names + ')' : '')),
      'DESCRIPTION:' + esc([names, i.series_name, i.registration === 'required' ? 'Registration required: see the talk page.' : '', i.page].filter(Boolean).join('\n')),
      i.page ? 'URL:' + i.page : '', 'END:VEVENT', 'END:VCALENDAR'].filter(Boolean).join('\r\n');
  }
  function doiHelper(i) {
    var q = { type: 'talk', title: i.title, url: i.recording, date: i.start.slice(0, 10),
      speakers: i.speakers.map(function (s) { return s.name; }).join('; '), event: i.series_name || i.host || '' };
    return HELPER + '?' + Object.keys(q).filter(function (k) { return q[k]; }).map(function (k) { return k + '=' + encodeURIComponent(q[k]); }).join('&');
  }
  function talkBody(i, box, headingTag) {
    box.appendChild(node('p', 'when', when(i)));
    var h = node(headingTag || 'h3', 't');
    if (i.page) h.appendChild(link(i.page, i.title)); else h.textContent = i.title;
    box.appendChild(h);
    who(i, box);
    var meta = uniq([i.series_name, i.host !== i.series_name ? i.host : '']).join(' · ');
    if (meta) box.appendChild(node('p', 'meta', meta));
    if (i.summary) box.appendChild(node('p', 'sum', i.summary));
    var tags = node('div', 'tags');
    tags.appendChild(node('span', 'tag k', cap(i.kind)));
    if (i.registration === 'required') tags.appendChild(node('span', 'tag req', 'Registration required'));
    if (i.registration === 'open') tags.appendChild(node('span', 'tag open', 'Open to all'));
    if (i.recording) tags.appendChild(node('span', 'tag', 'Recorded'));
    i.disciplines.forEach(function (x) { tags.appendChild(node('span', 'tag', x)); });
    i.topics.forEach(function (x) { if (st.topics[x]) tags.appendChild(node('span', 'tag k', st.topics[x])); });
    box.appendChild(tags);
    var acts = node('div', 'acts');
    if (i.status === 'upcoming') {
      if (i.registration_url) acts.appendChild(link(i.registration_url, 'Register'));
      if (i.page) acts.appendChild(link(i.page, i.registration === 'required' && !i.registration_url ? 'Talk page and registration' : 'Talk page'));
      var add = node('a', '', 'Add to my calendar');
      add.href = URL.createObjectURL(new Blob([icsFor(i)], { type: 'text/calendar' }));
      add.download = 'stemedplus-talk.ics';
      acts.appendChild(add);
    } else {
      if (i.recording) acts.appendChild(link(i.recording, 'Watch the recording'));
      else if (i.page) acts.appendChild(link(i.page, 'Talk page'));
      if (i.doi) acts.appendChild(link('https://doi.org/' + i.doi.replace(/^https?:\/\/doi\.org\//, ''), 'Cite: DOI ' + i.doi.replace(/^https?:\/\/doi\.org\//, '')));
      else if (i.recording) acts.appendChild(link(doiHelper(i), 'Speaker? Get a DOI for this talk'));
    }
    box.appendChild(acts);
    if (!i.member && i.speakers.length) {
      var n = node('p', 'nudge');
      n.appendChild(document.createTextNode('Speaking here? '));
      n.appendChild(link(JOIN, 'Create your free STEMEd+ profile'));
      n.appendChild(document.createTextNode(' and your name will link to it.'));
      box.appendChild(n);
    }
  }

  /* ---------- details dialog (from the calendar) ---------- */
  var lastFocus = null;
  function openDetail(i) {
    var d = el('detail');
    d.innerHTML = '';
    var close = node('button', 'close', '×');
    close.type = 'button'; close.setAttribute('aria-label', 'Close');
    close.addEventListener('click', closeDetail);
    d.appendChild(close);
    talkBody(i, d, 'h2');
    d.querySelector('h2').id = 'd-title';
    lastFocus = document.activeElement;
    d.hidden = false;
    close.focus();
  }
  function closeDetail() { el('detail').hidden = true; if (lastFocus) lastFocus.focus(); }
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && !el('detail').hidden) closeDetail(); });

  /* ---------- calendar ---------- */
  function drawCalendar() {
    var cal = el('cal'), m = st.month, first = new Date(m.getFullYear(), m.getMonth(), 1);
    cal.innerHTML = '';
    el('month').textContent = fMonth.format(first);
    var days = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
    days.forEach(function (x) { var c = node('div', 'dow', x); c.setAttribute('role', 'columnheader'); cal.appendChild(c); });
    var byDay = {};
    st.d.items.filter(function (i) { return !i.date_is_upload && matches(i, true); }).forEach(function (i) {
      var k = localKey(new Date(i.start)); (byDay[k] = byDay[k] || []).push(i);
    });
    var start = new Date(first); start.setDate(1 - first.getDay());
    var today = localKey(new Date());
    for (var n = 0; n < 42; n++) {
      var day = new Date(start); day.setDate(start.getDate() + n);
      if (n === 35 && day.getMonth() !== m.getMonth()) break;
      var cell = node('div', 'day' + (day.getMonth() !== m.getMonth() ? ' out' : '') + (localKey(day) === today ? ' today' : ''));
      cell.setAttribute('role', 'gridcell');
      cell.appendChild(node('span', 'dn', String(day.getDate())));
      var evs = (byDay[localKey(day)] || []).sort(function (a, b) { return a.start < b.start ? -1 : 1; });
      evs.slice(0, 3).forEach(function (i) {
        var b = node('button', 'ev' + (i.member ? ' mem' : ''), fShortTime.format(new Date(i.start)) + ' ' + i.title);
        b.type = 'button'; b.title = i.title;
        b.addEventListener('click', function () { openDetail(i); });
        cell.appendChild(b);
      });
      if (evs.length > 3) {
        var more = node('button', 'ev', '+' + (evs.length - 3) + ' more');
        more.type = 'button';
        (function (list) { more.addEventListener('click', function () { openDetail(list[3]); }); })(evs);
        cell.appendChild(more);
      }
      cal.appendChild(cell);
    }
  }

  /* ---------- lists ---------- */
  function matches(i, forCalendar) {
    var q = el('q').value.trim().toLowerCase();
    if (!forCalendar && st.view !== 'series' && i.status !== st.view) return false;
    var v = function (id) { return el(id).value; };
    if (v('discipline') && i.disciplines.indexOf(v('discipline')) === -1) return false;
    if (v('topic') && i.topics.indexOf(v('topic')) === -1) return false;
    if (v('kind') && i.kind !== v('kind')) return false;
    if (v('series') && i.series !== v('series')) return false;
    if (v('reg') && i.registration !== v('reg')) return false;
    if (v('who') === 'member' && !i.member) return false;
    if (!forCalendar && st.view === 'past') {
      if (v('rec') === 'yes' && !i.recording) return false;
      if (v('rec') === 'doi' && !i.doi) return false;
    }
    if (q && [i.title, i.summary, i.series_name, i.host, i.kind, i.disciplines.join(' '),
      i.speakers.map(function (s) { return s.name + ' ' + (s.affiliation || '') + ' ' + (s.talk || ''); }).join(' ')]
      .join(' ').toLowerCase().indexOf(q) === -1) return false;
    return true;
  }
  function renderList() {
    var list = el('list'), sl = el('serieslist');
    list.innerHTML = '';
    el('controls').hidden = st.view === 'series';
    el('rec-wrap').hidden = st.view !== 'past';
    list.hidden = st.view === 'series'; sl.hidden = st.view !== 'series';
    if (st.view === 'series') { el('count').textContent = st.d.series.length + ' series'; el('more').hidden = true; return; }
    var items = st.d.items.filter(function (i) { return matches(i, false); });
    if (st.view === 'past') items = items.slice().reverse();
    el('count').textContent = items.length + (st.view === 'upcoming' ? ' upcoming' : ' past') + (items.length === 1 ? ' talk' : ' talks');
    if (!items.length) {
      var li = node('li', 'empty', st.view === 'upcoming' ? 'No upcoming talks match. Try clearing a filter, or share a talk.' : 'Nothing matches. Try clearing a filter.');
      list.appendChild(li); el('more').hidden = true; return;
    }
    items.slice(0, st.shown).forEach(function (i) { var li = document.createElement('li'); talkBody(i, li); list.appendChild(li); });
    el('more').hidden = items.length <= st.shown;
  }
  function renderSeries() {
    var sl = el('serieslist');
    st.d.series.forEach(function (s) {
      var li = document.createElement('li');
      li.appendChild(link(s.url, s.name, 't'));
      li.appendChild(node('div', 'meta', uniq([s.host, cap(s.kind), s.count ? s.count + (s.count === 1 ? ' talk listed' : ' talks listed') : 'talks shared one at a time']).join(' · ')));
      if (s.about) li.appendChild(node('p', 'sum', s.about));
      sl.appendChild(li);
    });
  }
  function render() { drawCalendar(); renderList(); }

  /* ---------- view state in the address ---------- */
  var IDS = ['q', 'discipline', 'topic', 'kind', 'series', 'reg', 'who', 'rec'];
  function hash() {
    var parts = IDS.filter(function (id) { return el(id).value; }).map(function (id) { return id + '=' + encodeURIComponent(el(id).value); });
    if (st.view !== 'upcoming') parts.unshift('view=' + st.view);
    return parts.join('&');
  }
  function readHash() {
    location.hash.replace(/^#/, '').split('&').forEach(function (p) {
      var kv = p.split('=');
      if (kv[0] === 'view' && ['upcoming', 'past', 'series'].indexOf(kv[1]) !== -1) st.view = kv[1];
      else if (IDS.indexOf(kv[0]) !== -1 && kv.length === 2) el(kv[0]).value = decodeURIComponent(kv[1]);
    });
  }
  function changed() { st.shown = PAGE; var h = hash(); history.replaceState(null, '', h ? '#' + h : location.pathname + location.search); render(); }
  function setView(v) {
    st.view = v;
    Array.prototype.forEach.call(document.querySelectorAll('.tabs button'), function (b) {
      var on = b.dataset.view === v; b.setAttribute('aria-selected', on ? 'true' : 'false'); if (on) el('panel').setAttribute('aria-labelledby', b.id);
    });
    changed();
  }

  /* ---------- subscribe ---------- */
  function subscribe(site) {
    var url = (site.site_url || location.href.replace(/[#?].*$/, '').replace(/index\.html$/, '')) + 'talks.ics';
    var webcal = url.replace(/^https?:/, 'webcal:');
    el('sub-url').textContent = url;
    el('sub-webcal').href = webcal;
    el('sub-google').href = 'https://calendar.google.com/calendar/render?cid=' + encodeURIComponent(webcal);
    ext(el('sub-google'));
    el('copy-sub').addEventListener('click', function () { if (navigator.clipboard) navigator.clipboard.writeText(url); el('copy-sub').textContent = 'Copied'; });
    Array.prototype.forEach.call(document.querySelectorAll('.sub-open'), function (b) {
      b.addEventListener('click', function () {
        var open = !el('subbox').classList.contains('open');
        el('subbox').classList.toggle('open', open);
        Array.prototype.forEach.call(document.querySelectorAll('.sub-open'), function (x) { x.setAttribute('aria-expanded', open ? 'true' : 'false'); });
        if (open) el('subbox').scrollIntoView({ block: 'nearest' });
      });
    });
    var fields = st.d.disciplines.filter(function (f) { return st.d.items.some(function (i) { return i.disciplines.indexOf(f) !== -1 && !i.date_is_upload; }); });
    if (!fields.length) { el('field-feeds-li').hidden = true; return; }
    fill(el('field-feed'), fields);
    el('field-feed').addEventListener('change', function () {
      var f = el('field-feed').value, a = el('field-feed-link');
      if (!f) { a.hidden = true; return; }
      var u = url.replace(/talks\.ics$/, 'feeds/' + f.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') + '.ics');
      a.href = u.replace(/^https?:/, 'webcal:'); a.textContent = 'Subscribe to ' + f + ' talks'; a.hidden = false;
    });
  }

  function init(d) {
    st.d = d;
    var site = d.site;
    d.topics.forEach(function (t) { st.topics[t.id] = t.label; });
    el('tagline').textContent = site.tagline;
    el('tz').textContent = TZ;
    if (site.group_url) el('grouplink').href = site.group_url;
    fill(el('discipline'), d.disciplines.filter(function (x) { return d.items.some(function (i) { return i.disciplines.indexOf(x) !== -1; }); }));
    fill(el('topic'), d.topics.map(function (t) { return t.id; }), d.topics.map(function (t) { return t.label; }));
    var kinds = uniq(d.items.map(function (i) { return i.kind; })).sort();
    fill(el('kind'), kinds, kinds.map(cap));
    fill(el('series'), d.series.map(function (s) { return s.id; }), d.series.map(function (s) { return s.name; }));
    readHash();
    var next = d.items.filter(function (i) { return i.status === 'upcoming' && !i.date_is_upload; })[0];
    var now = new Date();
    st.month = new Date(now.getFullYear(), now.getMonth(), 1);
    if (next && new Date(next.start) > new Date(now.getFullYear(), now.getMonth() + 1, 0)) st.month = new Date(new Date(next.start).getFullYear(), new Date(next.start).getMonth(), 1);
    el('prev').addEventListener('click', function () { st.month = new Date(st.month.getFullYear(), st.month.getMonth() - 1, 1); drawCalendar(); });
    el('next').addEventListener('click', function () { st.month = new Date(st.month.getFullYear(), st.month.getMonth() + 1, 1); drawCalendar(); });
    el('thismonth').addEventListener('click', function () { st.month = new Date(now.getFullYear(), now.getMonth(), 1); drawCalendar(); });
    Array.prototype.forEach.call(document.querySelectorAll('.tabs button'), function (b) { b.addEventListener('click', function () { setView(b.dataset.view); }); });
    IDS.forEach(function (id) { el(id).addEventListener('input', changed); });
    el('more').addEventListener('click', function () { st.shown += PAGE; renderList(); });
    el('share').addEventListener('click', function () { if (navigator.clipboard) navigator.clipboard.writeText(location.href); el('share').textContent = 'Link copied'; });
    subscribe(site);
    renderSeries();
    el('repo').href = site.repo_url; ext(el('repo'));
    el('morehead').href = site.commons_home; ext(el('morehead'));
    site.related.forEach(function (r) { var li = document.createElement('li'); li.appendChild(link(r.url, r.name)); li.appendChild(document.createTextNode(': ' + r.about)); el('related').appendChild(li); });
    if (d.review.length) {
      el('reviewbox').hidden = false; el('reviewsum').textContent = 'For maintainers: ' + d.review.length + ' note(s)';
      d.review.forEach(function (r) { el('reviewlist').appendChild(node('li', '', r)); });
    }
    el('updated').textContent = 'Updated ' + fDay.format(new Date(d.generated)) + '.';
    setView(st.view);
  }

  fetch('talks.json', { cache: 'no-cache' }).then(function (r) { return r.json(); }).then(init).catch(function () {
    el('list').appendChild(node('li', 'empty', 'The talks could not be loaded. Please try again later.'));
  });
})();
