"""ESV via Crossway's ESV API (https://api.esv.org/), under its published conditions (checked 2026-12-08, copy in notes/):
- key only from env ESV_API_KEY (never config, logs, URLs or the browser);
- non-commercial, personal use; text unchanged (headings/footnotes may be omitted);
- at most 500 verses or half of any one book (whichever is less) per query and per page displayed;
- locally stored (cached) ESV text: at most 500 verses in total and never more than half of any one book -> LRU eviction;
- 5,000 queries/day, 1,000/hour, 60/minute -> enforced client-side below;
- each display carries "(ESV)", the copyright notice and a link to www.esv.org.
The cache is a separate private file (data-private/esv-cache.sqlite), never part of data/, exports, templates or skills."""
import json, os, re, sqlite3, threading, time, urllib.request, urllib.parse, collections
from refs import BY_OSIS, label
API = 'https://api.esv.org/v3/passage/text/'
CAP_TOTAL = 500
NOTICE = ('Scripture quotations marked "ESV" are from the ESV® Bible (The Holy Bible, English Standard Version®), © 2001 by Crossway, a publishing ministry of '
          'Good News Publishers. Used by permission. All rights reserved. The ESV text may not be quoted in any publication made available to the public by a '
          'Creative Commons license. The ESV may not be translated into any other language. Users may not copy or download more than 500 verses of the ESV Bible '
          'or more than one half of any book of the ESV Bible.')
LINK = 'https://www.esv.org'
LIMITS = ((60, 60), (3600, 1000), (86400, 5000))

class ESV:
    def __init__(self, cache_path, book_verses):
        self.key = os.environ.get('ESV_API_KEY') or ''; self.path = str(cache_path); self.book_verses = book_verses
        self.lock = threading.Lock(); self.calls = collections.deque()
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with self._db() as d: d.execute('create table if not exists esv_verse(osis text primary key, book text, text text, fetched_at real, last_used real)')
    def _db(self): return sqlite3.connect(self.path)
    def enabled(self): return bool(self.key)
    def max_display(self, book): return min(CAP_TOTAL, self.book_verses.get(book, 0) // 2)
    def status(self):
        with self._db() as d: n = d.execute('select count(*) from esv_verse').fetchone()[0]
        return {'enabled': self.enabled(), 'cached_verses': n, 'cache_cap': CAP_TOTAL, 'notice': NOTICE, 'link': LINK,
                'why_off': None if self.key else 'ESV is off: set the ESV_API_KEY environment variable (free key from api.esv.org, non-commercial use) and restart.'}
    def _rate_ok(self):
        now = time.time()
        while self.calls and now - self.calls[0] > 86400: self.calls.popleft()
        return all(sum(1 for t in self.calls if now - t <= win) < cap for win, cap in LIMITS)
    def _evict(self, d):
        """Keep <= 500 verses in total and <= half of each book, dropping least recently used first."""
        for (book,) in d.execute('select distinct book from esv_verse').fetchall():
            cap = self.book_verses.get(book, 0) // 2
            extra = d.execute('select count(*) from esv_verse where book=?', (book,)).fetchone()[0] - cap
            if extra > 0: d.execute('delete from esv_verse where osis in (select osis from esv_verse where book=? order by last_used limit ?)', (book, extra))
        extra = d.execute('select count(*) from esv_verse').fetchone()[0] - CAP_TOTAL
        if extra > 0: d.execute('delete from esv_verse where osis in (select osis from esv_verse order by last_used limit ?)', (extra,))
    def get(self, osis_ids):
        """ESV text for these verses (one passage, one book). Returns {osis: text} or raises ValueError with a plain reason."""
        if not osis_ids: return {}
        book = osis_ids[0].split('.')[0]
        if any(o.split('.')[0] != book for o in osis_ids): raise ValueError('ESV: one book at a time.')
        if len(osis_ids) > self.max_display(book):
            raise ValueError('ESV terms allow at most %d verses of %s on one page (500 verses or half the book, whichever is less). Showing KJV/WEB only for this range.' % (self.max_display(book), BY_OSIS[book][2]))
        if not self.key: raise ValueError('ESV is off: set ESV_API_KEY.')
        now = time.time(); out = {}
        with self.lock, self._db() as d:
            ph = ','.join('?' * len(osis_ids))
            for o, t in d.execute('select osis, text from esv_verse where osis in (%s)' % ph, osis_ids): out[o] = t
            missing = [o for o in osis_ids if o not in out]
            if missing:
                if not self._rate_ok(): raise ValueError('ESV API rate limit reached (60/min, 1,000/hour, 5,000/day). Try later.')
                self.calls.append(now)
                q = '%s-%s' % (label(missing[0]), label(missing[-1]).split(' ')[-1] if missing[-1].split('.')[1] == missing[0].split('.')[1] else label(missing[-1]))
                params = {'q': q, 'include-passage-references': 'false', 'include-verse-numbers': 'true', 'include-first-verse-numbers': 'true',
                          'include-footnotes': 'false', 'include-headings': 'false', 'include-short-copyright': 'false', 'include-copyright': 'false', 'indent-paragraphs': '0', 'indent-poetry': 'false'}
                req = urllib.request.Request(API + '?' + urllib.parse.urlencode(params), headers={'Authorization': 'Token ' + self.key, 'User-Agent': 'bible-explorer (personal, non-commercial)'})
                try:
                    with urllib.request.urlopen(req, timeout=20) as r: data = json.loads(r.read())
                except Exception as ex: raise ValueError('ESV API request failed (%s).' % type(ex).__name__)   # never echo headers/key
                got = self._split(data, missing)
                for o, t in got.items(): d.execute('insert or replace into esv_verse values(?,?,?,?,?)', (o, book, t, now, now)); out[o] = t
            d.execute('update esv_verse set last_used=? where osis in (%s)' % ph, (now, *osis_ids)); self._evict(d)
        return out
    @staticmethod
    def _split(data, wanted):
        """Split the passage text on [n] verse markers. ESV versification can differ from KJV in a few places; unmatched verses stay empty."""
        text = ' '.join(data.get('passages') or []); out = {}
        parts = re.split(r'\[(\d+)\]', text); chapters = sorted({o.split('.')[1] for o in wanted}, key=int)
        ch_i = 0; book = wanted[0].split('.')[0]; prev = 0
        for i in range(1, len(parts) - 1, 2):
            v = int(parts[i]); t = re.sub(r'\s+', ' ', parts[i + 1]).strip()
            if v < prev and ch_i + 1 < len(chapters): ch_i += 1
            prev = v; o = '%s.%s.%d' % (book, chapters[ch_i], v)
            if o in wanted: out[o] = t
        return out
