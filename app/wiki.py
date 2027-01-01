"""On-demand Wikipedia reader backend (private, single user). Fetches ONE article at a time from the Wikipedia REST API (page/html) when the user opens it,
sanitizes it to a small safe HTML subset (no scripts, styles, images, forms; links stay inside the reader), caches it locally in data-private/wiki-cache.sqlite
with a size cap, and returns the CC BY-SA 4.0 attribution. Never bulk-downloads: no crawling, no prefetch; at most one network request per second.
Text from Wikipedia is licensed CC BY-SA 4.0 (https://creativecommons.org/licenses/by-sa/4.0/); authors are listed in each page's history."""
import json, re, sqlite3, threading, time, urllib.error, urllib.parse, urllib.request
from html.parser import HTMLParser
from pathlib import Path

UA = 'BibleExplorerPrivate/1.0 (private single-user Bible study app on the owner\'s PC; on-demand article reader; contact via the owner)'
HOST = 'en.wikipedia.org'
MAX_MB = 80; TTL_DAYS = 30; MIN_GAP = 1.0
VOID = {'br', 'img', 'meta', 'link', 'hr', 'input', 'wbr', 'source', 'base', 'col', 'track', 'area'}
DROP_ALL = {'script', 'style', 'head', 'title', 'figure', 'audio', 'video', 'form', 'button', 'input', 'select', 'textarea', 'iframe', 'object', 'embed', 'svg', 'math', 'noscript', 'template', 'link', 'meta', 'img', 'map', 'style'}
KEEP = {'p', 'h2', 'h3', 'h4', 'h5', 'ul', 'ol', 'li', 'b', 'i', 'em', 'strong', 'sup', 'sub', 'blockquote', 'table', 'tbody', 'thead', 'tfoot', 'tr', 'th', 'td', 'caption', 'dl', 'dt', 'dd', 'small', 'br', 'cite', 'abbr', 'u', 's'}
DROP_CLASS = re.compile(r'\b(navbox|vertical-navbox|navbar|sistersitebox|metadata|mbox-small|ambox|reflist|refbegin|mw-references-wrap|toc|mw-empty-elt|noprint|shortdescription|box-More_footnotes|portalbox|authority-control|mw-ref|reference|references|mw-editsection|thumb|gallery|infobox-image|mw-file-element|side-box|hatnote-skip|printfooter|catlinks|sidebar|mw-cite-backlink|error)\b')
DROP_H2 = {'references', 'notes', 'citations', 'external_links', 'further_reading', 'bibliography', 'footnotes', 'sources', 'works_cited', 'notes_and_references', 'footnotes_and_references', 'explanatory_notes'}

class Clean(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True); self.out = []; self.stack = []; self.skip = 0; self.title = None; self.in_title = False; self.rev = None
    def _top_skip(self): return self.skip > 0
    def handle_starttag(self, tag, attrs):
        a = dict(attrs); cls = a.get('class') or ''
        if tag == 'html' and a.get('about'):
            m = re.search(r'revision/(\d+)', a['about']); self.rev = m.group(1) if m else None
        if tag in VOID:
            if tag == 'br' and not self.skip: self.out.append('<br>')
            return
        drop = self.skip > 0 or tag in DROP_ALL or bool(DROP_CLASS.search(cls)) or a.get('typeof', '').startswith('mw:Extension') and 'references' in a.get('typeof', '') or a.get('typeof') in ('mw:Transclusion mw:Error',)
        if tag == 'section' and a.get('data-mw-section-id') is None: drop = drop
        if tag in ('h2', 'h3') and (a.get('id') or '').lower() in DROP_H2 and self.skip == 0:
            # drop the rest of this section (the enclosing <section> element)
            for i in range(len(self.stack) - 1, -1, -1):
                if self.stack[i][0] == 'section': self.stack[i] = ('section', True); self.skip += 1; break      # the rest of this section is skipped until its end tag
            self.skip += 1; self.stack.append((tag, 'h2drop')); return
        if tag == 'section':
            self.stack.append(('section', False)); return
        if drop:
            self.skip += 1; self.stack.append((tag, 'drop')); return
        if self.skip: self.stack.append((tag, 'skipchild')); return
        if tag in KEEP:
            at = ''
            if tag in ('td', 'th'):
                for k in ('colspan', 'rowspan'):
                    if (a.get(k) or '').isdigit() and int(a[k]) < 20: at += ' %s="%s"' % (k, a[k])
            if tag == 'table' and 'infobox' in cls: at += ' class="infobox"'
            self.out.append('<%s%s>' % (tag, at)); self.stack.append((tag, 'keep')); return
        if tag == 'a':
            href = a.get('href') or ''; rel = a.get('rel') or ''
            m = re.match(r'^\./([^#?]+)(?:#.*)?$', href)
            if m and 'mw:WikiLink' in rel and 'new' not in cls.split() and ':' not in urllib.parse.unquote(m.group(1)).split('(')[0]:
                t = urllib.parse.unquote(m.group(1)).replace('_', ' ')
                self.out.append('<a class="wlink" data-title="%s">' % t.replace('&', '&amp;').replace('"', '&quot;').replace('<', '&lt;')); self.stack.append(('a', 'keep')); return
            self.stack.append(('a', 'text')); return          # external, red, file or fragment links: keep the words only
        self.stack.append((tag, 'plain'))                     # div, span, section wrappers: keep children, no tag
    def handle_endtag(self, tag):
        if tag in VOID: return
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                kind = self.stack[i][1]; del self.stack[i:]
                if kind in ('drop', 'h2drop'): self.skip = max(0, self.skip - 1)
                elif kind == 'keep' and not self.skip: self.out.append('</%s>' % tag)
                break
        # a <section> flagged for dropping: everything after the heading is skipped until its end tag
    def handle_data(self, d):
        if self.in_title: self.title = (self.title or '') + d
        if not self.skip and d: self.out.append(d.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;'))

class WikiClean(Clean):
    # sections flagged by the h2 handler must skip their remaining content: implemented by counting a skip level for the section
    def handle_starttag(self, tag, attrs):
        super().handle_starttag(tag, attrs)
    def handle_endtag(self, tag):
        if tag == 'section':
            for i in range(len(self.stack) - 1, -1, -1):
                if self.stack[i][0] == 'section':
                    flagged = self.stack[i][1]; del self.stack[i:]
                    if flagged is True: self.skip = max(0, self.skip - 1)
                    return
            return
        super().handle_endtag(tag)

def sanitize(raw_html):
    p = WikiClean()
    p.feed(raw_html); p.close()
    html = ''.join(p.out)
    html = re.sub(r'<(p|li|td|th|sup|sub|b|i|em|strong|small|cite|abbr|u|s|caption|dd|dt|blockquote)>\s*</\1>', '', html)
    html = re.sub(r'<p>\s*</p>', '', html); html = re.sub(r'(<br>\s*){3,}', '<br><br>', html)
    html = re.sub(r'<sup>\s*\[?[a-z0-9 ]{0,4}\]?\s*</sup>', '', html)
    return html.strip(), p.rev

class WikiReader:
    def __init__(self, cache_dir):
        self.dir = Path(cache_dir); self.dir.mkdir(parents=True, exist_ok=True); self.path = self.dir / 'wiki-cache.sqlite'
        self.lock = threading.Lock(); self.last = 0.0; self.pause_until = 0.0
        db = sqlite3.connect(self.path); db.execute('create table if not exists article(key text primary key, title text, fetched real, accessed real, rev text, size int, html text)'); db.commit(); db.close()
    @staticmethod
    def norm(t): return re.sub(r'\s+', ' ', urllib.parse.unquote(str(t or '')).replace('_', ' ')).strip()
    @staticmethod
    def valid(t): return bool(t) and len(t) <= 200 and not re.search(r'[<>{}|\\^`\x00-\x1f\[\]#]', t) and not t.lower().startswith(('special:', 'file:', 'talk:', 'user:', 'template:'))
    def _db(self): return sqlite3.connect(self.path, timeout=10)
    def _prune(self, db):
        tot = db.execute('select coalesce(sum(size),0) from article').fetchone()[0]
        while tot > MAX_MB * 1024 * 1024:
            r = db.execute('select key,size from article order by accessed limit 1').fetchone()
            if not r: break
            db.execute('delete from article where key=?', (r[0],)); tot -= r[1]
        db.commit()
    def stats(self):
        db = self._db(); n, s = db.execute('select count(*), coalesce(sum(size),0) from article').fetchone(); db.close(); return {'articles': n, 'bytes': s, 'max_mb': MAX_MB}
    def article(self, title):
        t = self.norm(title)
        if not self.valid(t): return {'error': 'That is not a valid Wikipedia article title.'}, 400
        key = t.lower(); now = time.time(); db = self._db()
        try:
            row = db.execute('select title, fetched, rev, html from article where key=?', (key,)).fetchone()
            if row and now - row[1] < TTL_DAYS * 86400:
                db.execute('update article set accessed=? where key=?', (now, key)); db.commit()
                return self._pack(row[0], row[2], row[1], row[3], True), 200
            fetched = self._fetch(t)
            if isinstance(fetched, tuple) and fetched[0] == 'error':
                if row: return self._pack(row[0], row[2], row[1], row[3], True, note='Could not reach Wikipedia; showing the saved copy from %s.' % time.strftime('%Y-%m-%d', time.localtime(row[1]))), 200
                return {'error': fetched[1], 'offline': fetched[2], 'title': t, 'open_url': self.url(t)}, fetched[3]
            canon, rev, html = fetched
            for k in {key, canon.lower()}:
                db.execute('insert or replace into article values (?,?,?,?,?,?,?)', (k, canon, now, now, rev, len(html), html))
            db.commit(); self._prune(db)
            return self._pack(canon, rev, now, html, False), 200
        finally: db.close()
    @staticmethod
    def url(t): return 'https://%s/wiki/%s' % (HOST, urllib.parse.quote(t.replace(' ', '_'), safe="()_,'!*-.:"))
    def _pack(self, title, rev, fetched, html, cached, note=None):
        return {'title': title, 'html': html, 'revision': rev, 'retrieved': time.strftime('%Y-%m-%d', time.localtime(fetched)), 'cached': cached, 'note': note, 'url': self.url(title),
                'history_url': 'https://%s/w/index.php?title=%s&action=history' % (HOST, urllib.parse.quote(title.replace(' ', '_'))),
                'license': 'CC BY-SA 4.0', 'license_url': 'https://creativecommons.org/licenses/by-sa/4.0/',
                'attribution': 'Text from Wikipedia, "%s" (revision %s, retrieved %s), by Wikipedia contributors (see the page history), licensed CC BY-SA 4.0. Images and tables of other kinds are left out here.' % (title, rev or '?', time.strftime('%Y-%m-%d', time.localtime(fetched)))}
    def _fetch(self, title):
        with self.lock:                                     # one request at a time, at least MIN_GAP seconds apart; honour Retry-After pauses
            wait = max(self.last + MIN_GAP - time.time(), self.pause_until - time.time(), 0)
            if wait > 20: return ('error', 'Wikipedia asked us to slow down; try again in %d seconds.' % wait, False, 429)
            time.sleep(wait)
            url = 'https://%s/api/rest_v1/page/html/%s' % (HOST, urllib.parse.quote(title.replace(' ', '_'), safe="()_,'!*-.:"))
            req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'text/html; charset=utf-8; profile="https://www.mediawiki.org/wiki/Specs/HTML/2.8.0"', 'Api-User-Agent': UA})
            try:
                r = urllib.request.urlopen(req, timeout=20); self.last = time.time()
                if urllib.parse.urlparse(r.geturl()).hostname != HOST: return ('error', 'Unexpected redirect.', False, 502)
                raw = r.read(6 * 1024 * 1024).decode('utf-8', 'replace'); rev = r.headers.get('content-revision-id')
            except urllib.error.HTTPError as ex:
                self.last = time.time()
                if ex.code == 404: return ('error', 'Wikipedia has no article called "%s".' % title, False, 404)
                if ex.code in (429, 503):
                    try: self.pause_until = time.time() + min(int(ex.headers.get('Retry-After') or 30), 300)
                    except Exception: self.pause_until = time.time() + 30
                return ('error', 'Wikipedia answered %s.' % ex.code, False, 502)
            except Exception as ex:
                return ('error', 'Cannot reach Wikipedia (%s). The reader works offline only for articles you opened before.' % type(ex).__name__, True, 503)
        m = re.search(r'<title>(.*?)</title>', raw, re.S); canon = re.sub(r'<[^>]+>', '', m.group(1)).strip() if m else title
        import html as H
        canon = H.unescape(canon)
        body, rev2 = sanitize(raw)
        return canon, rev or rev2, body
    def search(self, q):
        q = str(q or '').strip()[:100]
        if len(q) < 2: return {'results': []}
        with self.lock:
            time.sleep(max(self.last + MIN_GAP - time.time(), 0))
            url = 'https://%s/w/api.php?%s' % (HOST, urllib.parse.urlencode({'action': 'opensearch', 'format': 'json', 'limit': 8, 'namespace': 0, 'search': q}))
            try:
                r = urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': UA}), timeout=15); self.last = time.time(); d = json.load(r)
            except Exception as ex: return {'results': [], 'error': 'Cannot reach Wikipedia (%s).' % type(ex).__name__}
        return {'results': [{'title': t, 'url': u} for t, u in zip(d[1], d[3])]}
