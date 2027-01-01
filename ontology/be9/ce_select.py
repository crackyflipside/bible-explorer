"""BE-9: choose the Bible-relevant subset of the Catholic Encyclopedia (1913). Keeps an article when its title matches an ontology entity
(people, places, groups, themes, events, books, with Catholic title forms such as "King David", "St. Paul", "Epistle to the Romans")
or when it cites scripture often (Roman-numeral chapter citations). Writes ce_selection.json (title -> reason)."""
import re, json, sqlite3, collections, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import parse_ce as C
from namelib import norm
ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / 'ce_selection.json'
CATH_BOOKS = {   # Catholic Encyclopedia title -> OSIS book (ontology book objects)
 'Genesis': 'Gen', 'Exodus': 'Exod', 'Leviticus': 'Lev', 'Numbers': 'Num', 'Deuteronomy': 'Deut', 'Josue': 'Josh', 'Joshua': 'Josh', 'Judges': 'Judg', 'Ruth': 'Ruth',
 'Books of Kings': '1Sam', 'Books of Paralipomenon': '1Chr', 'Esdras': 'Ezra', 'Nehemias': 'Neh', 'Esther': 'Esth', 'Job': 'Job', 'Psalms': 'Ps', 'Proverbs': 'Prov',
 'Ecclesiastes': 'Eccl', 'Canticle of Canticles': 'Song', 'Isaias': 'Isa', 'Jeremias': 'Jer', 'Lamentations': 'Lam', 'Ezechiel': 'Ezek', 'Daniel': 'Dan', 'Osee': 'Hos',
 'Joel': 'Joel', 'Amos': 'Amos', 'Abdias': 'Obad', 'Jonas': 'Jonah', 'Micheas': 'Mic', 'Nahum': 'Nah', 'Habacuc': 'Hab', 'Sophonias': 'Zeph', 'Aggeus': 'Hag',
 'Zacharias': 'Zech', 'Malachias': 'Mal', 'Gospel of St. Matthew': 'Matt', 'Gospel of Saint Matthew': 'Matt', 'Gospel of Saint Mark': 'Mark', 'Gospel of St. Mark': 'Mark',
 'Gospel of Saint Luke': 'Luke', 'Gospel of St. Luke': 'Luke', 'Gospel of St. John': 'John', 'Gospel of Saint John': 'John', 'Acts of the Apostles': 'Acts',
 'Epistle to the Romans': 'Rom', 'Epistles to the Corinthians': '1Cor', 'Epistle to the Galatians': 'Gal', 'Epistles to the Galatians': 'Gal', 'Epistle to the Ephesians': 'Eph',
 'Epistle to the Philippians': 'Phil', 'Epistle to the Colossians': 'Col', 'Epistles to the Thessalonians': '1Thess', 'Epistles to Timothy and Titus': '1Tim',
 'Epistle to Philemon': 'Phlm', 'Epistle to the Hebrews': 'Heb', 'Epistle of St. James': 'Jas', 'Epistles of St. Peter': '1Pet', 'Epistles of Saint John': '1John',
 'Epistle of St. Jude': 'Jude', 'Apocalypse': 'Rev'}
ALIASES = {'King David': 'David', 'St. Paul': 'Paul', 'St. Peter': 'Peter', 'St. John the Apostle': 'John', 'St. James the Greater': 'James', 'St. James the Less': 'James'}
DROP_Q = re.compile(r'\((?:in Canon Law|in Liturgy|in (?:the )?(?:Greek|Russian)[^)]*|supplement|Biblical Commission|in Christian Art|in Caricature[^)]*)\)\s*$', re.I)
CITE_BK = (r'(?:Gen(?:esis)?|Ex(?:od(?:us)?)?|Lev(?:iticus)?|Num(?:bers)?|Deut(?:eronomy)?|Jos(?:ue|hua)?|Judg(?:es)?|Ruth|[IVX]+\s*(?:Kings|K\.|Par(?:alipomenon|alip)?\.?)|Esdras|Nehemias|Esther|Job|'
           r'Ps(?:alms?)?|Prov(?:erbs)?|Eccl(?:esiastes)?|Cant(?:icle)?(?:\s+of\s+Canticles)?|Isaias|Is(?:aiah)?|Jeremias|Jeremiah|Lam(?:entations)?|Baruch|Ezechiel|Ezekiel|Daniel|Osee|Hosea|Joel|Amos|Abdias|Jonas|'
           r'Micheas|Nahum|Habacuc|Sophonias|Aggeus|Zacharias|Malachias|Matt(?:hew)?|Mark|Luke|John|Acts|Rom(?:ans)?|[IVX]+\s*Cor(?:inthians|\.)?|Gal(?:atians)?|Eph(?:esians)?|Phil(?:ippians)?|Col(?:ossians)?|'
           r'[IVX]+\s*Thess(?:alonians|\.)?|[IVX]+\s*Tim(?:othy|\.)?|Titus|Philemon|Heb(?:rews)?|James|[IVX]+\s*Peter|[IVX]+\s*John|Jude|Apoc(?:alypse)?)')
CITE = re.compile(r'\b' + CITE_BK + r'\.?,?\s+(?:[ivxlcdm]+|\d+)\b', re.I)
MIN_CITES = 6
NONBIBLE_TITLE = re.compile(r'^(?:Diocese|Archdiocese|Pope|Patriarchate|Abbey|Holyrood Abbey|Council of|List of the Popes|Volume \d+)|Abbeys$', re.I)
# citation-only titles checked by hand and found to be church history, liturgy or non-biblical topics
EXCLUDE = set('''Utraquism Stipend Epact Holyrood Abbey Meissen Utah Nevada Mississippi Ohio Communion under Both Kinds Council of Constance Dietrich von Nieheim
Ecclesiastical Embroidery Fraticelli Gerardus Odonis Francesco Zabarella Epiphanius of Constantinople John the Faster Hus Hesychasm John XXIII Catechumen Collect Dominus Vobiscum
Gradual Kyrie Eleison Lauds Litany of the Holy Name Litany of the Saints Liturgy None Octave Pax in the Liturgy Preface Prime Sanctus Terce Vespers Lessons in the Liturgy Gospel in the Liturgy
Miserere Sanctity (Mark of the Church) Unity (as a Mark of the Church) Filioque Immaculate Conception Episcopal Conferences Genuflexion Nimbus Christian Names Veneration of Images
Coptic Literature Ascetical Theology Contemplative Life Christian and Religious Perfection Heroic Virtue Supernatural Gift Supernatural Order Grace at Meals
Thanksgiving before and after Meals Litany Appropriation Attrition Contrition Merit Apostolicity Infallibility Apostolic Canons Holy Orders Confirmation Ecclesiastical and Religious Vocation
Moral Aspect of Divine Law Moral and Canonical Aspect of Marriage Rule of Faith Sacrifice of the Mass Eucharist The Real Presence of Christ in the Eucharist Intercession (Mediation)
Utraquism Heresy Schism Church Hierarchy of the Early Church Power of the Keys Holy Name of Jesus The Communion of Saints Limbo Purgatory Blessed Trinity Grace'''.replace('\n', ' ').split('  '))
# keep space-separated list parsing simple:
EXCLUDE = set(x.strip() for x in '''Utraquism|Stipend|Epact|Holyrood Abbey|Meissen|Utah|Nevada|Mississippi|Ohio|Communion under Both Kinds|Council of Constance|Dietrich von Nieheim|Ecclesiastical Embroidery|Fraticelli|Gerardus Odonis|Francesco Zabarella|Epiphanius of Constantinople|John the Faster|Hus|Hesychasm|John XXIII|Catechumen|Collect|Dominus Vobiscum|Gradual|Kyrie Eleison|Lauds|Litany of the Holy Name|Litany of the Saints|Liturgy|None|Octave|Pax in the Liturgy|Preface|Prime|Sanctus|Terce|Vespers|Lessons in the Liturgy|Gospel in the Liturgy|Miserere|Sanctity (Mark of the Church)|Unity (as a Mark of the Church)|Filioque|Genuflexion|Nimbus|Christian Names|Veneration of Images|Coptic Literature|Ascetical Theology|Contemplative Life|Christian and Religious Perfection|Heroic Virtue|Supernatural Gift|Supernatural Order|Grace at Meals|Thanksgiving before and after Meals|Appropriation|Attrition|Contrition|Merit|Apostolicity|Infallibility|Apostolic Canons|Holy Orders|Confirmation|Ecclesiastical and Religious Vocation|Moral Aspect of Divine Law|Moral and Canonical Aspect of Marriage|Rule of Faith'''.split('|'))

def onto_index():
    o = sqlite3.connect(f'file:{ROOT}/data/ontology.sqlite?mode=ro', uri=True)
    objs = {r[0]: (r[1], r[2]) for r in o.execute("select id,type,label from object where type in ('Person','Place','Group','Theme','Event','Covenant','Prophecy','Book')")}
    by = collections.defaultdict(set)
    for i, (t, l) in objs.items():
        by[norm(re.sub(r'\s+\d+$', '', l))].add(i)
    for a, i in o.execute("select name,object_id from alias"):
        if i in objs and norm(a): by[norm(a)].add(i)
    return objs, by

def title_variants(t):
    v = {t}
    t0 = re.sub(r'\s*\(\d+\)\s*$', '', t); v.add(t0)
    v.add(t0.split(',')[0])
    for pat in (r'^(?:Sts?\.|Saint|King|Queen|Prophet)\s+(.*)',):
        m = re.match(pat, t0)
        if m: v.add(m.group(1)); v.add(m.group(1).split(',')[0])
    if ',' in t0:
        a, b = t0.split(',', 1); v.add(b.strip() + ' ' + a.strip())
    if t in ALIASES: v.add(ALIASES[t])
    return {norm(x) for x in v if norm(x)}

def main():
    D, redir = C.pages()
    objs, by = onto_index()
    books = {r[0] for r in objs if r.startswith('book:')}
    sel = {}
    for t, x in D.items():
        if DROP_Q.search(t): continue
        ents = set()
        for v in title_variants(t):
            ents |= by.get(v, set())
        if t in CATH_BOOKS and 'book:' + CATH_BOOKS[t] in books: ents.add('book:' + CATH_BOOKS[t])
        n = len(CITE.findall(x)); dens = n / max(1, len(x) / 10000)
        if ents: sel[t] = {'reason': 'title matches ontology entity', 'entities': sorted(ents), 'cites': n}
        elif n >= MIN_CITES and dens >= 3 and len(x) >= 1500 and not NONBIBLE_TITLE.search(t) and t not in EXCLUDE:
            sel[t] = {'reason': 'cites scripture often (%d citations)' % n, 'entities': [], 'cites': n}
    # hub pages whose subarticles are selected (e.g. Jerusalem -> Jerusalem (Before A.D. 71)): keep hub if it has text
    json.dump(sel, open(OUT, 'w'), indent=1, ensure_ascii=False)
    tm = sum(1 for v in sel.values() if v['reason'].startswith('title')); print('selected', len(sel), 'title-matched', tm, 'citation-only', len(sel) - tm,
          'entities', len({e for v in sel.values() for e in v['entities']}), 'chars %.1fM' % (sum(len(D[t]) for t in sel) / 1e6))
    import random; random.seed(3)
    co = [t for t, v in sel.items() if not v['reason'].startswith('title')]
    print('citation-only sample:', random.sample(co, 40))
if __name__ == '__main__':
    main()
