"""Deterministic steps of the daily update; the agents only read mail and articles.

known    print the subjects of newsletters already on the page (one per line)
prepare  run/emails/*.json -> run/new_items.json (deduplicated, ids assigned); prints the ids
finish   valid summaries -> items.json; prints ids still missing. Run again after a retry.
picks    run/picks.json [{id, topic_en, he, en}] -> recs.json, newest first in each topic
"""
import json, os, re, shutil, sys
from urllib.parse import urlsplit, parse_qsl, urlencode

SCR = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.dirname(SCR)
RUN = os.path.join(BASE, 'run')
TAGS = {'ai', 'devtools', 'web', 'infra', 'security', 'data', 'lang', 'hardware', 'science', 'business', 'other'}
TEXT = ('title', 'source_url', 'tldr_he', 'tldr_en', 'status')


def load(path, default=None):
    if default is not None and not os.path.isfile(path):
        return default
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def save(path, data):
    with open(path + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(path + '.tmp', path)


def clean(url):
    p = urlsplit(url.strip())
    q = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True) if not k.lower().startswith('utm_')]
    return p._replace(query=urlencode(q), fragment='').geturl()


def key(url):
    p = urlsplit(clean(url))
    return p.netloc.lower().removeprefix('www.') + p.path.rstrip('/') + '?' + p.query


def prepare(db, emails):
    seen = {key(i['url']): i for i in db['items']}
    top = max((int(i['id']) for i in db['items']), default=0)
    new = []
    for e in emails:
        mail = {k: e['email'].get(k, '') for k in ('date', 'from', 'subject')}
        for a in e['articles']:
            if not re.match(r'https?://', a.get('url') or ''):
                continue
            it = seen.get(key(a['url']))
            if it is None:
                top += 1
                it = {'id': f'{top:03d}', 'url': clean(a['url']), 'title': a.get('title', ''), 'emails': [],
                      'minutes': str(a.get('minutes', '')), 'blurb': a.get('blurb', '')}
                seen[key(a['url'])] = it
                new.append(it)
            if mail['subject'] not in [m.get('subject') for m in it['emails']]:
                it['emails'].append(mail)
    return new


def problem(s, folder):
    if any(not isinstance(s.get(k), str) or not s[k].strip() for k in TEXT):
        return 'missing text'
    if not re.search('[א-ת]', s['tldr_he']):
        return 'no Hebrew'
    if not re.match(r'https?://', s['source_url']):
        return 'bad url'
    if not (isinstance(s.get('bullets_he'), list) and isinstance(s.get('bullets_en'), list)):
        return 'bullets'
    for k in ('hero_file', 'logo_file'):
        if s.get(k) and (os.path.basename(s[k]) != s[k] or not os.path.isfile(os.path.join(folder, s[k]))):
            s[k] = ''
    s['tags'] = [t for t in s.get('tags') or [] if t in TAGS] or ['other']


def main(cmd):
    items_path = os.path.join(SCR, 'items.json')
    db = load(items_path)
    if cmd == 'known':
        print('\n'.join(e['subject'] for e in db['emails']))
    elif cmd == 'prepare':
        d = os.path.join(RUN, 'emails')
        emails = [load(os.path.join(d, f)) for f in sorted(os.listdir(d)) if f.endswith('.json')]
        new = prepare(db, emails)
        for i in new:  # ids above the last published one: anything there is left over from a failed run
            folder = os.path.join(BASE, 'articles', i['id'])
            shutil.rmtree(folder, ignore_errors=True)
            os.makedirs(folder)
        save(os.path.join(RUN, 'new_items.json'), new)
        save(os.path.join(RUN, 'db.json'), db)  # carries the extra email dates of repeated articles
        print(' '.join(i['id'] for i in new) or 'none')
    elif cmd == 'finish':
        db = load(os.path.join(RUN, 'db.json'))
        missing = []
        for i in load(os.path.join(RUN, 'new_items.json')):
            folder = os.path.join(BASE, 'articles', i['id'])
            path = os.path.join(folder, 'summary.json')
            try:
                s = load(path)
                why = problem(s, folder)
            except (OSError, ValueError, AttributeError) as e:
                why = type(e).__name__
            if why:
                missing.append(i['id'])
                print('missing', i['id'], why)
                continue
            s['id'] = i['id']
            save(path, s)
            keep = {'summary.json', s.get('hero_file'), s.get('logo_file')}
            for f in os.listdir(folder):  # agents leave downloaded pages and spare images behind
                if f not in keep and os.path.isfile(os.path.join(folder, f)):
                    os.remove(os.path.join(folder, f))
            db['items'].append({k: v for k, v in i.items() if k != 'blurb'})  # the repo is public: no newsletter text
        # a newsletter counts as done only when all its articles are in, so tomorrow retries the rest
        open_subjects = {m['subject'] for i in load(os.path.join(RUN, 'new_items.json')) if i['id'] in missing for m in i['emails']}
        d = os.path.join(RUN, 'emails')
        known = {e['subject'] for e in db['emails']}
        for f in sorted(os.listdir(d)):
            e = {k: load(os.path.join(d, f))['email'].get(k, '') for k in ('date', 'from', 'subject')}
            if e['subject'] not in open_subjects | known:
                db['emails'].append(e)
        save(items_path, db)
        print('added', len(load(os.path.join(RUN, 'new_items.json'))) - len(missing), 'missing', len(missing))
    elif cmd == 'picks':
        path = os.path.join(SCR, 'recs.json')
        recs = load(path)
        ids = {i['id'] for i in db['items']}
        used = {i['id'] for g in recs['groups'] for i in g['items']}
        groups = {g['topic_en']: g for g in recs['groups']}
        n = 0
        for p in load(os.path.join(RUN, 'picks.json')):
            if p.get('id') not in ids or p['id'] in used or p.get('topic_en') not in groups or not p.get('he') or not p.get('en'):
                print('skipped pick', p.get('id'), p.get('topic_en'))
                continue
            groups[p['topic_en']]['items'].insert(0, {k: p[k] for k in ('id', 'he', 'en')})
            used.add(p['id'])
            n += 1
        save(path, recs)
        print('picks added', n)
    elif cmd == 'test':
        db = {'emails': [], 'items': [{'id': '007', 'url': 'https://a.com/x/', 'emails': [{'subject': 'old'}]}]}
        mail = lambda s, *u: {'email': {'date': 'd', 'from': 'f', 'subject': s}, 'articles': [{'url': x} for x in u]}
        new = prepare(db, [mail('s1', 'https://www.a.com/x?utm_source=t', 'https://b.com/?p=1', 'javascript:x'), mail('s2', 'https://b.com/?p=1&utm_medium=e', 'https://b.com/?p=2')])
        assert [i['id'] for i in new] == ['008', '009'], new
        assert [m['subject'] for m in new[0]['emails']] == ['s1', 's2']
        assert [m['subject'] for m in db['items'][0]['emails']] == ['old', 's1']
        good = {'title': 't', 'source_url': 'https://a', 'tldr_he': 'שלום', 'tldr_en': 'e', 'status': 'ok', 'bullets_he': [], 'bullets_en': [], 'tags': ['policy'], 'hero_file': '../x'}
        assert problem(good, '/tmp') is None and good['tags'] == ['other'] and good['hero_file'] == ''
        assert problem({**good, 'tldr_he': 'english'}, '/tmp') == 'no Hebrew'
        print('ok')
    else:
        sys.exit(__doc__)


main(sys.argv[1] if len(sys.argv) > 1 else '')
