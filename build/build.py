import json, os, html, email.utils, re, subprocess
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

SCR = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.dirname(SCR)
OUT = os.path.join(BASE, 'index.html')

items = json.load(open(os.path.join(SCR, 'items.json')))['items']
by_id = {i['id']: i for i in items}

TAGS = {
    'ai':       ('AI', 'בינה מלאכותית', '#dbeafe'),
    'devtools': ('DevTools', 'כלי פיתוח', '#e9d5ff'),
    'web':      ('Web', 'ווב', '#d1fae5'),
    'infra':    ('Infra', 'תשתיות', '#fef3c7'),
    'security': ('Security', 'אבטחה', '#fecaca'),
    'data':     ('Data', 'נתונים', '#cffafe'),
    'lang':     ('Languages', 'שפות', '#fbcfe8'),
    'hardware': ('Hardware', 'חומרה', '#e5e7eb'),
    'science':  ('Science', 'מדע', '#bbf7d0'),
    'business': ('Business', 'עסקים', '#fed7aa'),
    'other':    ('Other', 'אחר', '#f3f4f6'),
}

EMOJI = {'ai': '🤖', 'devtools': '🛠️', 'web': '🌐', 'infra': '☁️', 'security': '🔒', 'data': '🗄️',
         'lang': '🔤', 'hardware': '🔌', 'science': '🔬', 'business': '💼', 'other': '📦'}

def esc(s):
    return html.escape(str(s or ''), quote=True)

def fmt_email_date(raw):
    if not raw:
        return ''
    try:
        return email.utils.parsedate_to_datetime(raw).date().isoformat()
    except Exception:
        return str(raw)[:10]

def items_list(v):
    if not v:
        return []
    if isinstance(v, str):
        return [v]
    return [str(x) for x in v]

def to_webp(job):
    folder, key, size = job
    path = os.path.join(BASE, 'articles', folder, 'summary.json')
    s = json.load(open(path))
    name = s.get(key) or ''
    src = os.path.join(BASE, 'articles', folder, name)
    ext = os.path.splitext(name)[1].lower()
    if not name or ext == '.svg' or not os.path.isfile(src):
        return None
    if ext == '.webp':
        dims = subprocess.run(['magick', 'identify', '-format', '%w %h ', src], capture_output=True, text=True).stdout.split()
        if max(map(int, dims or ['0'])) <= size:
            return None
    out = key.split('_')[0] + '.webp'
    dst = os.path.join(BASE, 'articles', folder, out)
    frame = ''
    if ext == '.ico':  # an .ico holds several sizes: take the largest
        sizes = subprocess.run(['magick', 'identify', '-format', '%w\n', src], capture_output=True, text=True).stdout.split()
        frame = f'[{max(range(len(sizes)), key=lambda i: int(sizes[i]))}]' if sizes else ''
    p = subprocess.run(['magick', src + frame, '-auto-orient', '-coalesce', '-resize', f'{size}x{size}>', '-strip', '-quality', '75', dst],
                       capture_output=True, text=True)
    if p.returncode or not os.path.isfile(dst):
        return f'{folder}/{name}: {p.stderr.strip()[:120]}'
    s[key] = out
    json.dump(s, open(path, 'w'), ensure_ascii=False, indent=1)
    if src != dst:
        os.remove(src)

folders = sorted(d for d in os.listdir(os.path.join(BASE, 'articles'))
                 if d in by_id and os.path.isfile(os.path.join(BASE, 'articles', d, 'summary.json')))
with ThreadPoolExecutor(8) as ex:
    for key, size in (('hero_file', 1000), ('logo_file', 128)):
        for err in filter(None, ex.map(to_webp, [(f, key, size) for f in folders])):
            print('image not compressed', err)
cards, missing_imgs = [], []
for f in folders:
    fdir = os.path.join(BASE, 'articles', f)
    s = json.load(open(os.path.join(fdir, 'summary.json')))
    it = by_id.get(f, {})
    logo = s.get('logo_file') or ''
    hero = s.get('hero_file') or ''
    if logo and not os.path.isfile(os.path.join(fdir, logo)):
        missing_imgs.append(f + '/' + logo); logo = ''
    if hero and not os.path.isfile(os.path.join(fdir, hero)):
        missing_imgs.append(f + '/' + hero); hero = ''
    email_dates = sorted(fmt_email_date(e.get('date')) for e in (it.get('emails') or []) if e.get('date'))
    tags = [t if t in TAGS else 'other' for t in (s.get('tags') or [])] or ['other']
    cards.append({
        'id': f,
        'title': s.get('title') or it.get('title') or '',
        'source_url': s.get('source_url') or it.get('url') or '',
        'site': s.get('site') or '',
        'pub_date': s.get('pub_date') or '',
        'email_date': email_dates[0] if email_dates else '',
        'reading_time': s.get('reading_time') or '',
        'tags': tags,
        'tldr_he': s.get('tldr_he') or '',
        'tldr_en': s.get('tldr_en') or '',
        'bullets_he': items_list(s.get('bullets_he')),
        'bullets_en': items_list(s.get('bullets_en')),
        'logo': (f + '/' + logo) if logo else '',
        'hero': (f + '/' + hero) if hero else '',
        'hero_cap_he': s.get('hero_caption_he') or '',
        'hero_cap_en': s.get('hero_caption_en') or '',
        'status': s.get('status') or '',
    })

# Recommendations come from the Haiku agent's output; each id must be a real card.
REC_PATH = os.path.join(SCR, 'recs.json')
recs_groups = json.load(open(REC_PATH))['groups'] if os.path.isfile(REC_PATH) else []
titles = {c['id']: c['title'] for c in cards}
picks = {i['id'] for g in recs_groups for i in g.get('items', [])} & titles.keys()

def recs_html():
    out = []
    for g in recs_groups:
        lis = []
        for it in g.get('items', []):
            rid = it.get('id')
            if rid not in titles:
                print('skip unknown rec', rid); continue
            lis.append(f'<li><a href="#a{rid}">{esc(titles[rid])}</a>'
                       f'<div class="he">{esc(it.get("he"))}</div><div class="en">{esc(it.get("en"))}</div></li>')
        if not lis:
            continue
        head = (f'<span class="he">{esc(g.get("topic_he"))}</span>'
                f'<span class="en">{esc(g.get("topic_en"))}</span> ({len(lis)})')
        out.append(f'<details class="grp"><summary>{head}</summary><ul>{"".join(lis)}</ul></details>')
    if not out:
        return '<p><span class="he">אין המלצות עדיין</span><span class="en">No picks yet</span></p>'
    return ''.join(out)

def badge_for(status):
    st = status.lower()
    if st.startswith('ok') or st == '':
        return ''
    if st.startswith('not an article'):
        return '<span class="badge warn">לא מאמר / not an article</span>'
    if st.startswith('fetch failed'):
        return '<span class="badge fail">לא נקרא / not read</span>'
    return '<span class="badge warn">' + esc(status) + '</span>'

def tag_badges(tags):
    out = []
    for t in tags:
        en, he, color = TAGS[t]
        out.append(f'<span class="tag" style="background:{color}">'
                   f'{EMOJI[t]} <span class="he">{he}</span><span class="en">{en}</span></span>')
    return ''.join(out)

pick_star = '<span class="pickstar" title="המלצה / Pick" aria-label="המלצה / Pick">⭐</span>'

def card_html(c):
    tags_attr = ' '.join(c['tags'])
    letter = esc(urlparse(c['source_url']).netloc.removeprefix('www.')[:1].upper())
    lazy = 'loading="lazy" decoding="async" alt=""'
    img_logo = (f'<img class="logo" src="articles/{esc(c["logo"])}" data-letter="{letter}" {lazy}>'
                if c['logo'] else f'<b class="logo">{letter}</b>')
    img_hero = (f'<div class="media"><img src="articles/{esc(c["hero"])}" {lazy}></div>' if c['hero'] else '')
    cap = ''
    if c['hero'] and (c['hero_cap_he'] or c['hero_cap_en']):
        cap = (f'<div class="cap"><span class="he">{esc(c["hero_cap_he"])}</span>'
               f'<span class="en">{esc(c["hero_cap_en"])}</span></div>')
    bul_he = ''.join(f'<li>{esc(b)}</li>' for b in c['bullets_he'])
    bul_en = ''.join(f'<li>{esc(b)}</li>' for b in c['bullets_en'])
    dates = []
    if c['pub_date']:
        dates.append(f'<span class="he">פורסם: {esc(c["pub_date"])}</span><span class="en">Published: {esc(c["pub_date"])}</span>')
    else:
        dates.append('<span class="he">תאריך פרסום: לא ידוע</span><span class="en">Published: unknown</span>')
    if c['email_date']:
        dates.append(f'<span class="he">מייל: {esc(c["email_date"])}</span><span class="en">Email: {esc(c["email_date"])}</span>')
    rt = f' · {esc(c["reading_time"])}' if c['reading_time'] else ''
    read_btn = ('<button class="readbtn" aria-pressed="false" data-he="סמן כנקרא" data-en="Mark as read">'
                '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg></button>')
    return f'''
<article id="a{c['id']}" class="card" data-id="{c['id']}" data-tags="{tags_attr}" data-pub="{esc(c['pub_date'])}"{' data-pick' if c['id'] in picks else ''}>
  <div class="top">{img_logo}<div>
    <h2><a href="{esc(c['source_url'])}" target="_blank" rel="noopener">{esc(c['title'])}</a></h2>
    <div class="meta">{esc(c['site'])}{rt} {badge_for(c['status'])}</div>
    <div class="tags">{pick_star if c['id'] in picks else ''}{tag_badges(c['tags'])}</div>
    <div class="dates">{''.join(dates)}</div>
  </div></div>
  <div class="body">
    {img_hero}{cap}
    <p class="he tldr">{esc(c['tldr_he'])}</p>
    <p class="en tldr">{esc(c['tldr_en'])}</p>
    <ul class="he bl">{bul_he}</ul>
    <ul class="en bl">{bul_en}</ul>
  </div>
  <div class="foot">{read_btn}</div>
</article>'''

filter_btns = [f'<button class="tb chip all" aria-pressed="true" data-he="הכול ({len(cards)})" data-en="All ({len(cards)})">🗂️</button>']
for k, (en, he, color) in TAGS.items():
    n = sum(1 for c in cards if k in c['tags'])
    if n:
        filter_btns.append(f'<button class="tb chip" data-t="{k}" style="--c:{color}" aria-pressed="false" '
                           f'data-he="{he} ({n})" data-en="{en} ({n})">{EMOJI[k]}</button>')

filter_btns.append(f'<button class="tb chip picks" id="picksBtn" aria-pressed="false" style="--c:#fde68a" '
                   f'data-he="המלצות ({len(picks)})" data-en="Picks ({len(picks)})">⭐</button>')

dup_urls = {}
for c in cards:
    dup_urls.setdefault(c['source_url'], []).append(c['id'])
dups = {u: ids for u, ids in dup_urls.items() if len(ids) > 1}

TEMPLATE = '''<!doctype html><meta charset="utf-8">
<html lang="he" dir="rtl">
<head>
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex">
<title>TLDR · תקצירים / Summaries</title>
<link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><text y='.9em' font-size='90'>📰</text></svg>">
<style>
:root { --bg:#fbfbfd; --card:#fff; --ink:#1f2937; --muted:#6b7280; --line:#e5e7eb; --chip:#fff; --hi:#111827; }
html.dark { --bg:#0f1115; --card:#181b22; --ink:#e5e7eb; --muted:#9ca3af; --line:#2a2f3a; --chip:#1d2129; --hi:#f9fafb; }
* { box-sizing: border-box; }
body { margin:0; font-family: system-ui, -apple-system, "Segoe UI", Heebo, Arial, sans-serif; color:var(--ink); background:var(--bg); line-height:1.6; }
.bar { position:sticky; top:0; z-index:10; display:flex; align-items:center; gap:clamp(2px,.8vw,10px); padding:8px clamp(6px,1.5vw,16px); background:var(--bg); border-bottom:1px solid var(--line); box-shadow:0 4px 16px rgba(0,0,0,.07); }
.brand { font-weight:800; font-size:16px; white-space:nowrap; margin-inline-end:auto; }
.group { display:flex; align-items:center; justify-content:center; gap:clamp(1px,.4vw,4px); min-width:0; padding:3px; border-radius:999px; background:var(--card); border:1px solid var(--line); }
.chips { flex:11 1 0; max-width:440px; }
.ctrl { flex:10 1 0; max-width:370px; }
.tb.sel { flex:1.5 1 0; max-width:52px; appearance:none; -webkit-appearance:none; text-align:center; text-align-last:center; font:700 clamp(10px,2.8vw,13px)/1 inherit; font-family:inherit; }
.tb.sel option { font-size:14px; }
.pager { display:flex; flex-wrap:wrap; align-items:center; justify-content:center; gap:6px; margin:24px 0 0; }
.pager[hidden] { display:none; }
.pager button { min-width:34px; height:34px; padding:0 8px; border:1px solid var(--line); border-radius:999px; background:var(--card); color:var(--ink); font:600 14px system-ui; cursor:pointer; }
.pager button:hover:not(:disabled) { background:var(--line); }
.pager button[aria-current="page"] { background:var(--hi); color:var(--bg); border-color:var(--hi); }
.pager button:disabled { opacity:.35; cursor:default; }
.pager .gap, .pager .range { color:var(--muted); font-size:13px; }
.pager .range { flex-basis:100%; text-align:center; }
.tb { flex:1 1 0; min-width:0; max-width:34px; height:clamp(24px,7vw,34px); display:grid; place-items:center; border:0; border-radius:999px; padding:0; background:transparent; color:var(--ink); font-size:clamp(11px,3.4vw,18px); line-height:1; cursor:pointer; transition:background .15s, transform .15s; }
.top-pager { display:none; }
@media (min-width:1100px) { .top-pager:not([hidden]) { display:flex; flex-wrap:nowrap; gap:3px; margin:0; } .top-pager button { min-width:28px; height:28px; padding:0 6px; font-size:13px; } }
.user-form { display:flex; gap:8px; margin:8px 0; }
.user-form input { flex:1; min-width:0; padding:8px 10px; border:1px solid var(--line); border-radius:10px; background:var(--bg); color:var(--ink); font:16px system-ui; }
.user-form button { padding:8px 14px; border:0; border-radius:10px; background:var(--hi); color:var(--bg); font:600 14px system-ui; cursor:pointer; }
.panel .note { font-size:13px; color:var(--muted); margin:6px 0; }
.link { border:0; background:none; padding:0; color:var(--muted); text-decoration:underline; font:13px system-ui; cursor:pointer; }
.tb:hover { transform:translateY(-2px); background:var(--line); }
.tb[aria-pressed="true"] { background:var(--c,#c7d2fe); box-shadow:inset 0 0 0 2px var(--hi); }
@media (max-width:760px) { .brand { display:none; } }
@media (max-width:600px) { /* phones: controls move to their own bar at the bottom, so buttons stay tappable */
  .chips { flex:1; max-width:none; }
  .ctrl { position:fixed; inset-inline:8px; bottom:calc(8px + env(safe-area-inset-bottom)); max-width:none; padding:6px; z-index:10; box-shadow:0 4px 16px rgba(0,0,0,.2); }
  .bar .tb { max-width:none; height:36px; font-size:19px; }
  .bar .tb.sel { font-size:14px; }
  .tb:hover { transform:none; }
}
.panel { position:fixed; inset-inline-end:12px; width:min(560px, calc(100vw - 24px)); max-height:70vh; overflow:auto; z-index:20; background:var(--card); color:var(--ink); border:1px solid var(--line); border-radius:14px; padding:12px 16px; box-shadow:0 10px 30px rgba(0,0,0,.15); }
.panel[hidden] { display:none; }
.panel h3 { margin:4px 0 8px; font-size:16px; }
.grp { margin:6px 0; }
.grp summary { cursor:pointer; font-weight:600; padding:4px 0; }
.grp ul { margin:4px 0 8px; padding-inline-start:20px; }
.grp li { margin:8px 0; }
.grp li div { font-size:13px; color:var(--muted); }
.wrap { max-width: 920px; margin: 0 auto; padding: 16px 16px 80px; }
.card { background:var(--card); border:1px solid var(--line); border-radius:14px; padding:16px 18px; margin:14px 0; scroll-margin-top:70px; }
.card.hidden, .card.paged { display:none; }
.card.read { opacity:.6; }
.top { display:flex; gap:12px; align-items:flex-start; }
body.collapsed .card { cursor:pointer; }
body.collapsed .card:not(.open) .body { display:none; }
.logo { width:48px; height:48px; object-fit:contain; border-radius:8px; flex:0 0 48px; }
h2 { margin:0 0 4px; font-size:19px; }
h2 a { color:var(--ink); text-decoration:none; }
h2 a:hover { text-decoration:underline; }
.meta { color:var(--muted); font-size:13px; }
.badge { display:inline-block; font-size:12px; color:#111827; border-radius:6px; padding:0 6px; margin-inline-start:6px; }
.badge.warn { background:#fef3c7; }
.badge.fail { background:#fecaca; }
.tags { margin:6px 0; display:flex; flex-wrap:wrap; gap:6px; }
.tag { font-size:12px; color:#111827; border-radius:999px; padding:1px 9px; }
.pickstar { font-size:14px; line-height:1; align-self:center; }
.dates { font-size:12px; color:var(--muted); display:flex; gap:12px; flex-wrap:wrap; }
.media { height:clamp(150px,32vw,300px); margin-top:12px; border-radius:10px; overflow:hidden; background:var(--line); }
.media img { width:100%; height:100%; object-fit:cover; display:block; }
b.logo { display:grid; place-items:center; background:#c7d2fe; color:#111827; font-size:22px; }
.tip { position:fixed; z-index:30; max-width:220px; padding:7px 11px; border-radius:10px; background:#111827; color:#fff; font-size:12px; line-height:1.45; text-align:center; white-space:pre-line; pointer-events:none; box-shadow:0 6px 20px rgba(0,0,0,.25); }
.tip[hidden] { display:none; }
html.dark .tip { background:#f9fafb; color:#111827; }
.cap { font-size:12px; color:var(--muted); margin-top:4px; }
.tldr { margin:12px 0 6px; }
.bl { margin:0; padding-inline-start:20px; color:var(--ink); opacity:.9; }
.foot { display:flex; justify-content:flex-end; margin-top:8px; }
.readbtn { width:40px; height:40px; display:grid; place-items:center; border-radius:50%; border:2px solid var(--line); background:var(--chip); cursor:pointer; padding:0; transition:background .25s, border-color .25s, transform .15s; }
.readbtn svg { width:22px; height:22px; fill:none; stroke:var(--muted); stroke-width:3; stroke-linecap:round; stroke-linejoin:round; }
.readbtn:hover { border-color:#10b981; transform:scale(1.08); }
.readbtn[aria-pressed="true"] { background:#10b981; border-color:#10b981; }
.readbtn[aria-pressed="true"] svg { stroke:#fff; }
.readbtn.pop { animation:pop .45s ease; }
.readbtn.pop path { stroke-dasharray:24; animation:draw .35s ease both; }
@keyframes pop { 45% { transform:scale(1.35); box-shadow:0 0 0 10px rgba(16,185,129,.22); } }
@keyframes draw { from { stroke-dashoffset:24; } to { stroke-dashoffset:0; } }
@media (prefers-reduced-motion:reduce) { .readbtn.pop, .readbtn.pop path { animation:none; } }
body.en .he { display:none; }
body:not(.en) .en { display:none; }
</style>
</head>
<body>
<div class="bar" id="bar">
  <span class="brand">📰 TLDR</span>
  <div class="group chips" id="filters">__FILTERS__</div>
  <div class="group ctrl">
    <button class="tb" id="unreadBtn" aria-pressed="false" data-he="רק לא נקראו" data-en="Unread only">📬</button>
    <button class="tb" id="collapseBtn" aria-pressed="false" data-he="כיווץ כרטיסים" data-en="Collapse cards">↕️</button>
    <button class="tb" id="sortBtn" data-he="מיון: חדש קודם" data-en="Sort: newest first">🔽</button>
    <select class="tb sel" id="sizeSel" data-he="פריטים בעמוד" data-en="Per page"><option>10</option><option selected>20</option><option>50</option><option>100</option></select>
    <button class="tb" id="recsBtn" aria-expanded="false" aria-controls="recsPanel" data-he="המלצות" data-en="Picks">⭐</button>
    <button class="tb" id="userBtn" aria-expanded="false" aria-controls="userPanel" data-he="סנכרון בין מכשירים" data-en="Sync devices">👤</button>
    <button class="tb" id="langBtn" data-he="English" data-en="עברית">🇺🇸</button>
    <button class="tb" id="darkBtn" data-he="מצב כהה" data-en="Dark mode">🌙</button>
  </div>
  <nav class="pager top-pager" aria-label="pages, top" hidden></nav>
</div>
<div class="tip" id="tip" role="tooltip" hidden></div>
<div class="panel" id="recsPanel" hidden>
  <h3><span class="he">המלצות שלי</span><span class="en">My picks</span></h3>
  __RECS__
</div>
<div class="panel" id="userPanel" hidden>
  <h3><span class="he">סנכרון מה שנקרא</span><span class="en">Sync read status</span></h3>
  <p class="note"><span class="he">אותו שם משתמש בכל מכשיר = אותו מצב קריאה. בלי סיסמה: מי שמקליד את השם רואה ומשנה אותו.</span><span class="en">Same username on every device = same read status. No password: anyone who types the name can see and change it.</span></p>
  <form class="user-form" id="userForm"><input id="userInput" aria-label="username" dir="ltr" autocapitalize="none" autocomplete="off" spellcheck="false" required minlength="3" maxlength="32" pattern="[A-Za-z0-9_\\-]{3,32}" placeholder="a-z 0-9 _ -"><button><span class="he">חיבור</span><span class="en">Connect</span></button></form>
  <p class="note" id="userState" role="status"></p>
  <button class="link" id="userOff" hidden><span class="he">ניתוק המכשיר</span><span class="en">Disconnect this device</span></button>
</div>
<div class="wrap">
<main id="list">__CARDS__</main>
<nav class="pager" aria-label="pages" hidden></nav>
</div>
<script>
const store = {
  get(k, d) { try { const v = localStorage.getItem('tldr.' + k); return v === null ? d : JSON.parse(v); } catch (e) { return d; } },
  set(k, v) { try { localStorage.setItem('tldr.' + k, JSON.stringify(v)); } catch (e) {} }
};
const body = document.body, root = document.documentElement;

function setLang(en) {
  body.classList.toggle('en', en);
  root.lang = en ? 'en' : 'he';
  root.dir = en ? 'ltr' : 'rtl';
  store.set('lang', en);
  document.getElementById('langBtn').textContent = en ? '🇮🇱' : '🇺🇸';
  document.querySelectorAll('[data-he]').forEach(b => {
    const t = en ? b.dataset.en : b.dataset.he;
    b.dataset.tip = t; b.setAttribute('aria-label', t);
  });
}
document.getElementById('langBtn').onclick = () => setLang(!body.classList.contains('en'));

function setDark(on) {
  root.classList.toggle('dark', on);
  document.getElementById('darkBtn').textContent = on ? '☀️' : '🌙';
  store.set('dark', on);
}
document.getElementById('darkBtn').onclick = () => setDark(!root.classList.contains('dark'));

const collapseBtn = document.getElementById('collapseBtn');
function setCollapse(on) {
  body.classList.toggle('collapsed', on);
  collapseBtn.setAttribute('aria-pressed', on ? 'true' : 'false');
  store.set('collapse', on);
}
collapseBtn.onclick = () => setCollapse(!body.classList.contains('collapsed'));

// id -> timestamp: positive = read, negative = unread; on sync the later one wins
let marks = store.get('marks', null) || Object.fromEntries(store.get('read', []).map(id => [id, 1]));
const read = { has: id => marks[id] > 0 };
const active = new Set(store.get('tags', []).filter(t => document.querySelector('.chip[data-t="' + t + '"]')));
let unreadOnly = store.get('unread', false), picksOnly = store.get('picks', false);
const cards = [...document.querySelectorAll('.card')];
const list = document.getElementById('list'), pagers = document.querySelectorAll('.pager');
let sortDesc = store.get('sortDesc', true), pageSize = store.get('pageSize', 20), page = 1;
const allBtn = document.querySelector('.chip.all');
const unreadBtn = document.getElementById('unreadBtn'), picksBtn = document.getElementById('picksBtn');

function paintRead() {
  cards.forEach(c => {
    const r = read.has(c.dataset.id);
    c.classList.toggle('read', r);
    c.querySelector('.readbtn').setAttribute('aria-pressed', r ? 'true' : 'false');
  });
}
function sortCards() {
  const dir = sortDesc ? -1 : 1;
  cards.sort((a, b) => {
    const x = a.dataset.pub, y = b.dataset.pub;
    if (!x !== !y) return x ? -1 : 1; // unknown dates stay last either way
    return ((x > y) - (x < y)) * dir || ((a.dataset.id > b.dataset.id) - (a.dataset.id < b.dataset.id)) * dir;
  });
  list.append(...cards);
}
function renderPager(total) {
  const pages = Math.ceil(total / pageSize);
  pagers.forEach(p => p.hidden = pages <= 1);
  if (pages <= 1) return;
  const nums = [...new Set([1, page - 1, page, page + 1, pages].filter(n => n >= 1 && n <= pages))].sort((a, b) => a - b);
  let h = '<button data-p="' + (page - 1) + '"' + (page === 1 ? ' disabled' : '') + ' aria-label="prev">' + '‹' + '</button>', last = 0;
  nums.forEach(n => {
    if (n - last > 1) h += '<span class="gap">…</span>';
    h += '<button data-p="' + n + '"' + (n === page ? ' aria-current="page"' : '') + '>' + n + '</button>';
    last = n;
  });
  h += '<button data-p="' + (page + 1) + '"' + (page === pages ? ' disabled' : '') + ' aria-label="next">' + '›' + '</button>';
  const from = (page - 1) * pageSize + 1;
  const range = '<span class="range" dir="ltr">' + from + '–' + Math.min(total, from + pageSize - 1) + ' / ' + total + '</span>';
  pagers.forEach(p => p.innerHTML = p.classList.contains('top-pager') ? h : h + range);
}
pagers.forEach(p => p.onclick = e => {
  const b = e.target.closest('button[data-p]');
  if (!b || b.disabled) return;
  page = +b.dataset.p; applyFilters(); scrollTo({ top: 0 });
});
function applyFilters() {
  store.set('tags', [...active]);
  store.set('unread', unreadOnly);
  store.set('picks', picksOnly);
  cards.forEach(c => {
    const tagOk = active.size === 0 || c.dataset.tags.split(' ').some(t => active.has(t));
    const readOk = !unreadOnly || !read.has(c.dataset.id);
    c.classList.toggle('hidden', !(tagOk && readOk && (!picksOnly || 'pick' in c.dataset)));
  });
  const vis = cards.filter(c => !c.classList.contains('hidden'));
  page = Math.min(page, Math.max(1, Math.ceil(vis.length / pageSize)));
  vis.forEach((c, i) => c.classList.toggle('paged', Math.floor(i / pageSize) + 1 !== page));
  renderPager(vis.length);
  allBtn.setAttribute('aria-pressed', active.size === 0 ? 'true' : 'false');
  document.querySelectorAll('.chip[data-t]').forEach(b => b.setAttribute('aria-pressed', active.has(b.dataset.t) ? 'true' : 'false'));
  unreadBtn.setAttribute('aria-pressed', unreadOnly ? 'true' : 'false');
  picksBtn.setAttribute('aria-pressed', picksOnly ? 'true' : 'false');
}
document.querySelectorAll('.chip[data-t]').forEach(b => b.onclick = () => {
  const t = b.dataset.t;
  active.has(t) ? active.delete(t) : active.add(t);
  page = 1; applyFilters();
});
allBtn.onclick = () => { active.clear(); page = 1; applyFilters(); };
unreadBtn.onclick = () => { unreadOnly = !unreadOnly; page = 1; applyFilters(); };
picksBtn.onclick = () => { picksOnly = !picksOnly; page = 1; applyFilters(); };
const sortBtn = document.getElementById('sortBtn'), sizeSel = document.getElementById('sizeSel');
function paintSort() {
  sortBtn.textContent = sortDesc ? '🔽' : '🔼';
  sortBtn.dataset.he = sortDesc ? 'מיון: חדש קודם' : 'מיון: ישן קודם';
  sortBtn.dataset.en = sortDesc ? 'Sort: newest first' : 'Sort: oldest first';
  sortBtn.dataset.tip = body.classList.contains('en') ? sortBtn.dataset.en : sortBtn.dataset.he;
  sortBtn.setAttribute('aria-label', sortBtn.dataset.tip);
}
sortBtn.onclick = () => { sortDesc = !sortDesc; store.set('sortDesc', sortDesc); paintSort(); sortCards(); page = 1; applyFilters(); showTip(sortBtn); };
sizeSel.value = pageSize;
if (+sizeSel.value !== pageSize) { pageSize = 20; sizeSel.value = 20; }
sizeSel.onchange = () => { pageSize = +sizeSel.value; store.set('pageSize', pageSize); page = 1; applyFilters(); };

function leave(card, done) {
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) return done();
  card.style.overflow = 'hidden';
  const slide = 'translateX(' + (root.dir === 'rtl' ? '-60px' : '60px') + ')';
  const anim = card.animate([
    { height: card.offsetHeight + 'px', opacity: .6, transform: 'none' },
    { opacity: 0, transform: slide, offset: .5 },
    { height: 0, opacity: 0, paddingTop: 0, paddingBottom: 0, marginTop: 0, marginBottom: 0, borderWidth: 0, transform: slide }
  ], { duration: 550, delay: 350, easing: 'ease-in-out', fill: 'forwards' });
  anim.onfinish = () => { done(); anim.cancel(); card.style.overflow = ''; };
}
document.querySelectorAll('.readbtn').forEach(b => b.onclick = () => {
  const card = b.closest('.card'), id = card.dataset.id;
  const marking = !read.has(id);
  marks[id] = marking ? Date.now() : -Date.now();
  store.set('marks', marks);
  push([id]);
  b.classList.toggle('pop', marking);
  paintRead();
  marking && unreadOnly ? leave(card, applyFilters) : applyFilters();
});

document.getElementById('list').addEventListener('click', e => {
  const card = e.target.closest('.card');
  if (!card || !e.target.closest('.top') || e.target.closest('a')) return;
  if (body.classList.contains('collapsed')) card.classList.toggle('open');
});

const panel = document.getElementById('recsPanel');
const menus = [['recsBtn', 'recsPanel'], ['userBtn', 'userPanel']].map(ids => ids.map(i => document.getElementById(i)));
function closePanels() { menus.forEach(([b, p]) => { p.hidden = true; b.setAttribute('aria-expanded', 'false'); }); }
menus.forEach(([b, p]) => b.onclick = () => {
  const open = p.hidden;
  closePanels();
  if (!open) return;
  p.style.top = (document.getElementById('bar').getBoundingClientRect().bottom + 6) + 'px';
  p.hidden = false;
  b.setAttribute('aria-expanded', 'true');
});
document.addEventListener('click', e => { if (!menus.some(m => m.some(el => el.contains(e.target)))) closePanels(); });
document.addEventListener('keydown', e => { if (e.key === 'Escape') closePanels(); });

// Read-state sync: Firebase Realtime Database over plain REST + EventSource, no SDK, no auth
const DB = 'https://liorsol-github-default-rtdb.europe-west1.firebasedatabase.app/tldr/users/';
const userBtn = document.getElementById('userBtn'), userInput = document.getElementById('userInput');
let user = store.get('user', ''), stream = null;
function syncState(he, en) {
  document.getElementById('userState').innerHTML = '<span class="he">' + he + '</span><span class="en">' + en + '</span>';
  document.getElementById('userOff').hidden = !user;
  userBtn.setAttribute('aria-pressed', user ? 'true' : 'false');
}
const readUrl = () => DB + user + '/read.json';
function push(ids) {
  if (!user || !ids.length) return;
  // a failed write is sent again by the full merge on the next connect
  fetch(readUrl(), { method: 'PATCH', keepalive: ids.length < 500, body: JSON.stringify(Object.fromEntries(ids.map(id => ['a' + id, marks[id]]))) })
    .then(r => { if (!r.ok) throw r.status; })
    .catch(() => syncState('⚠️ השמירה בענן נכשלה, תישלח שוב בחיבור הבא', '⚠️ Cloud save failed, will retry on next connect'));
}
function merge(remote, full) {
  remote = remote || {};
  let changed = false;
  for (const [k, v] of Object.entries(remote)) {
    const id = k.slice(1);
    if (!/^a\\d{3,5}$/.test(k) || typeof v !== 'number' || Math.abs(v) <= Math.abs(marks[id] || 0)) continue;
    marks[id] = v; changed = true;
  }
  if (changed) { store.set('marks', marks); paintRead(); applyFilters(); }
  if (full) push(Object.keys(marks).filter(id => Math.abs(marks[id]) > Math.abs(remote['a' + id] || 0)));
}
function connect() {
  if (stream) stream.close();
  stream = null;
  if (!user) return syncState('לא מחובר: מצב הקריאה נשמר רק במכשיר הזה', 'Not connected: read status stays on this device');
  syncState('מתחבר…', 'Connecting…');
  stream = new EventSource(readUrl());
  const on = e => {
    const { path, data } = JSON.parse(e.data);
    syncState('✅ מסונכרן בתור ' + user, '✅ Synced as ' + user);
    path === '/' ? merge(data, e.type === 'put') : merge({ [path.slice(1)]: data });
  };
  stream.addEventListener('put', on);
  stream.addEventListener('patch', on);
  stream.onerror = () => syncState('⚠️ אין חיבור לענן, מנסה שוב', '⚠️ Cloud unreachable, retrying');
}
document.getElementById('userForm').onsubmit = e => {
  e.preventDefault();
  const name = userInput.value.trim().toLowerCase();
  if (!/^[a-z0-9_-]{3,32}$/.test(name)) return;
  // a different user starts clean; the first user on a device keeps what was read here
  const last = store.get('lastUser', '');
  if (last && last !== name) { marks = {}; store.set('marks', marks); paintRead(); applyFilters(); }
  user = userInput.value = name;
  store.set('user', user); store.set('lastUser', user);
  connect();
};
document.getElementById('userOff').onclick = () => { user = userInput.value = ''; store.set('user', ''); connect(); };
// phones drop the stream in the background without telling the page
document.addEventListener('visibilitychange', () => { if (!document.hidden && user) connect(); });

function reveal(card) {
  active.clear(); unreadOnly = picksOnly = false;
  page = Math.floor(cards.indexOf(card) / pageSize) + 1;
  applyFilters();
}
panel.querySelectorAll('a[href^="#"]').forEach(a => a.addEventListener('click', () => {
  const card = document.getElementById(a.getAttribute('href').slice(1));
  if (card) reveal(card);
  closePanels();
}));

// a failed picture leaves no hole: the hero box goes, the logo becomes a letter
function fail(img) {
  if (img.classList.contains('hero') || img.closest('.media')) return img.closest('.media').remove();
  const b = document.createElement('b'); b.className = 'logo'; b.textContent = img.dataset.letter; img.replaceWith(b);
}
document.addEventListener('error', e => { if (e.target.tagName === 'IMG') fail(e.target); }, true);
document.querySelectorAll('#list img').forEach(i => { if (i.complete && i.getAttribute('src') && !i.naturalWidth && i.loading !== 'lazy') fail(i); });

const tip = document.getElementById('tip');
let tipTimer;
function hideTip() { clearTimeout(tipTimer); tip.hidden = true; }
function showTip(b) {
  clearTimeout(tipTimer);
  tip.textContent = b.dataset.tip;
  tip.hidden = false;
  const r = b.getBoundingClientRect(), w = tip.offsetWidth;
  tip.style.left = Math.max(6, Math.min(r.left + r.width / 2 - w / 2, root.clientWidth - w - 6)) + 'px';
  tip.style.top = (r.bottom + 50 > innerHeight ? r.top - tip.offsetHeight - 10 : r.bottom + 10) + 'px';
}
document.querySelectorAll('.bar .tb').forEach(b => {
  b.addEventListener('pointerenter', e => { if (e.pointerType === 'mouse') showTip(b); });
  b.addEventListener('pointerleave', e => { if (e.pointerType === 'mouse') hideTip(); });
  b.addEventListener('pointerup', e => { if (e.pointerType !== 'mouse') { showTip(b); tipTimer = setTimeout(hideTip, 1600); } });
  b.addEventListener('focus', () => { if (b.matches(':focus-visible')) showTip(b); });
  b.addEventListener('blur', hideTip);
  b.addEventListener('click', () => { if (b.id === 'recsBtn' || b.id === 'userBtn') hideTip(); else if (!tip.hidden) showTip(b); });
});
addEventListener('scroll', hideTip, { passive: true });

setLang(store.get('lang', false));
setDark(store.get('dark', matchMedia('(prefers-color-scheme: dark)').matches));
setCollapse(store.get('collapse', false));
paintRead();
paintSort();
sortCards();
applyFilters();
userInput.value = user;
connect();
const hashCard = location.hash && document.getElementById(location.hash.slice(1));
if (hashCard && hashCard.classList.contains('card')) { reveal(hashCard); hashCard.scrollIntoView(); }
</script>
</body>
</html>
'''

page = (TEMPLATE.replace('__FILTERS__', ''.join(filter_btns))
                .replace('__RECS__', recs_html())
                .replace('__CARDS__', ''.join(card_html(c) for c in cards)))
open(OUT, 'w').write(page)
print('cards', len(cards))
print('recs groups', len(recs_groups))
print('missing images', missing_imgs)
print('duplicate urls', dups)
print('not ok status', sum(1 for c in cards if not c['status'].startswith('ok')))
