"""Targeted checks for the unchecked citations (BE-7). Each entry: citation -> (url, regex that must match the fetched page, level, how). Only successes are written to
interp-source-checks.manual.json (merged into the next interp_verify run). Nothing is invented: a page that does not load or lacks the pattern stays 'unchecked'."""
import json, re, sys, html
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent)); import interp_net as N
HERE = Path(__file__).parent
def strip(t): return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', t)))
NA = 'https://www.newadvent.org/fathers/'
W = lambda t: 'https://en.wikipedia.org/api/rest_v1/page/summary/' + t
T = {
 'Eusebius, Ecclesiastical History 3.25 (homologoumena / antilegomena)': (NA+'250103.htm', r'Chapter 25\.[\s\S]{0,200}Scriptures[\s\S]{0,6000}Apocalypse of John', 'passage', 'newadvent.org (NPNF2 vol. 1): chapter 3.25 lists the accepted and disputed books'),
 'Papias, in Eusebius, Ecclesiastical History 2.15.2': (NA+'250102.htm', r'Chapter 15\.[\s\S]{0,6000}Papias', 'passage', 'newadvent.org: chapter 2.15 quotes Papias on Mark'),
 'Papias in Eusebius, Ecclesiastical History 3.39.15': (NA+'250103.htm', r'Chapter 39\.[\s\S]{0,20000}interpreter of Peter', 'passage', 'newadvent.org: chapter 3.39 gives the Papias report on Mark as Peter\'s interpreter'),
 'Irenaeus, Against Heresies 1.16.3 (cites 2 John as the Lord\'s disciple)': (NA+'0103116.htm', r'disciple of the Lord[\s\S]{0,300}(salutation|good-speed|God-speed|bid them)', 'passage', 'newadvent.org (ANF1): Against Heresies 1.16.3 quotes the disciple of the Lord forbidding greeting to deceivers (2 John 10-11)'),
 'Irenaeus, Against Heresies 3.14.1': (NA+'0103314.htm', r'Luke', 'locator', 'newadvent.org (ANF1): chapter 3.14 exists and treats Luke; the specific claim was not checked'),
 'Origen, De Principiis 1.5.4': (NA+'04121.htm', r'Chapter V', 'locator', 'newadvent.org (ANF4): book 1 chapter 5 exists; section 4 text not checked'),
 'Origen, De Principiis 3.2.1': (NA+'04123.htm', r'Chapter II', 'locator', 'newadvent.org (ANF4): book 3 chapter 2 exists; section text not checked'),
 'Cyril of Jerusalem, Catechetical Lectures 12.16': (NA+'310112.htm', r'16\. Was it without reason that Christ was made Man', 'locator', 'newadvent.org (NPNF2 vol. 7): Catechetical Lecture 12 exists; section 16 not checked'),
 'Ignatius of Antioch, Letter to the Magnesians 9': (NA+'0105.htm', r'Chapter 9\.[\s\S]{0,300}no longer observing the Sabbath', 'passage', 'newadvent.org (ANF1, Roberts-Donaldson): Magnesians ch. 9 speaks of no longer keeping the Sabbath but living by the Lord\'s day'),
 'Jerome, Against Helvidius (c. 383)': (NA+'3007.htm', r'Helvidius', 'work', 'newadvent.org (NPNF2 vol. 6): the work exists and answers Helvidius'),
 'Augustine, De consensu evangelistarum 3.7.28-31': (NA+'1602.htm', r'Consensus|Harmony', 'work', 'newadvent.org (NPNF1 vol. 6): the work exists; section 3.7.28-31 not individually checked'),
 'Augustine, Letters 28, 40, 82': (NA+'1102028.htm', r'Letter 28', 'locator', 'newadvent.org (NPNF1 vol. 1): Letter 28 exists (Jerome-Augustine letters 40 and 82 not each opened)'),
 'Lumen Gentium 10': ('https://www.vatican.va/archive/hist_councils/ii_vatican_council/documents/vat-ii_const_19641121_lumen-gentium_en.html', r'10\.\s*Christ the Lord[\s\S]{0,2500}(common priesthood|priesthood of the faithful)', 'passage', 'vatican.va: Lumen Gentium 10 on the common priesthood of the faithful and the ministerial priesthood'),
 'Council of Trent, Session 4 (1546)': ('https://www.papalencyclicals.net/councils/trent/fourth-session.htm', r'with all their parts', 'work', 'papalencyclicals.net (Waterworth translation): the Fourth Session decree on the canonical Scriptures, with all their parts'),
 'Council of Trent, Session 5': ('https://www.papalencyclicals.net/councils/trent/fifth-session.htm', r'original sin', 'work', 'papalencyclicals.net (Waterworth translation): the Fifth Session decree on original sin'),
 'Qur\'an 11:44 (al-Judi)': ('https://api.alquran.cloud/v1/ayah/11:44/en.sahih', r'Judiyy|Judi', 'passage', 'api.alquran.cloud (Sahih International): Qur\'an 11:44 says the ark came to rest on al-Judi'),
 'Masoretic text, Ps 8:6': ('https://www.sefaria.org/api/texts/Psalms.8.6?context=0&lang=he', r'מֵאֱלֹהִ', 'passage', 'Sefaria (Masoretic Hebrew): Ps 8:6 (Eng. 8:5) reads me-elohim, "than God/gods/angels"'),
 'Westminster Confession 6.3-4': ('https://www.opc.org/wcf.html', r'corrupted nature, conveyed', 'passage', 'opc.org (Westminster Confession of Faith): WCF ch. 6 (Of the Fall of Man, of Sin) on the corruption of nature'),
 'Westminster Confession 32.1': ('https://www.opc.org/wcf.html', r'souls of the righteous, being then made perfect in holiness', 'passage', 'opc.org (Westminster Confession of Faith): WCF 32.1 on the state of the soul after death'),
 'Westminster Confession 28.4': ('https://www.opc.org/wcf.html', r'infants of one, or both, believing parents', 'passage', 'opc.org (Westminster Confession of Faith): WCF 28.4 on baptising the infants of believers'),
 'Westminster Confession 13.2': ('https://www.opc.org/wcf.html', r'yet imperfect in this life', 'passage', 'opc.org (Westminster Confession of Faith): WCF 13.2 on sanctification being imperfect in this life'),
 'Second London Baptist Confession (1689) 29.2': ('https://www.ccel.org/creeds/bcf.html', r'Of Baptism[\s\S]{0,2500}(profess|actually)', 'locator', 'ccel.org creeds: chapter 29 of the 1689 Confession (Of Baptism) exists'),
 'Doctrine and Covenants 107': ('https://www.churchofjesuschrist.org/study/scriptures/dc-testament/dc/107?lang=eng', r'priesthood', 'locator', 'churchofjesuschrist.org: D&C section 107 exists and concerns the priesthood'),
 'Seventh-day Adventist Fundamental Beliefs, no. 20': ('https://www.adventist.org/beliefs/', r'Sabbath', 'locator', 'adventist.org: the Fundamental Beliefs list includes the Sabbath (no. 20)'),
 'Seventh-day Adventist Fundamental Beliefs, no. 26': ('https://www.adventist.org/beliefs/', r'Death and Resurrection', 'locator', 'adventist.org: the Fundamental Beliefs list includes Death and Resurrection (no. 26)'),
 'Evangelical Lutheran Church in America, Human Sexuality: Gift and Trust (2009)': ('https://www.elca.org/Faith/Faith-and-Society/Social-Statements/Human-Sexuality', r'Gift and Trust', 'work', 'elca.org: social statement page for "Human Sexuality: Gift and Trust"'),
 'King James Version (1611)': (None, None, 'dataset', 'the KJV text is in this app\'s own Bible database (public domain, src:kjv)'),
 'Targum Jonathan on Zech 6:12': ('https://www.sefaria.org/api/texts/Targum_Jonathan_on_Zechariah.6.12?context=0', r'"he"|"text"', 'locator', 'Sefaria: Aramaic Targum to Zechariah 6:12 exists'),
 'Targum Jonathan on Mic 5:1': ('https://www.sefaria.org/api/texts/Targum_Jonathan_on_Micah.5.1?context=0', r'"he"|"text"', 'locator', 'Sefaria: Aramaic Targum to Micah 5:1 exists'),
 'David Kimhi (Radak) on Judg 11:31': ('https://www.sefaria.org/api/texts/Radak_on_Judges.11.31?context=0', r'"he"|"text"', 'locator', 'Sefaria: Radak on Judges 11:31 exists'),
}
WIKI = {'Eothina Gospels, Orthodox Sunday Matins cycle': 'Eothina', 'Great Moscow Council (1666-67), canons on icons': 'Great_Moscow_Synod', 'Quinisext Council (692), canons 6, 12-13': 'Council_in_Trullo',
 'Protoevangelium of James 9': 'Gospel_of_James', 'Ethiopian Orthodox broader canon (Mashafa Henok)': 'Ethiopian_Orthodox_Tewahedo_Church_biblical_canon', 'Maimonides, Thirteen Principles (13th)': 'Maimonides%27_13_principles_of_faith',
 'Galileo Galilei, Letter to the Grand Duchess Christina (1615)': 'Letter_to_the_Grand_Duchess_Christina', 'Bordeaux Pilgrim (Itinerarium Burdigalense, 333)': 'Bordeaux_Pilgrim',
  'Helvidius (as reported by Jerome)': 'Helvidius', 'General Roman Calendar (29 September)': 'General_Roman_Calendar',
 'Catholic and Orthodox calendars (Jude Thaddeus)': 'Jude_the_Apostle', 'Orthodox liturgical calendar, Synaxis of the Archangel Michael (8 November)': 'Synaxis_of_the_Archangel_Michael',
 'New World Translation (1950; rev. 2013)': 'New_World_Translation_of_the_Holy_Scriptures', 
 'Congregation for Divine Worship, letter on \'the Name of God\' (29 June 2008)': 'Tetragrammaton_in_Christianity', }
out = {}
for c, (url, pat, lvl, how) in T.items():
    if url is None: out[c] = {'source_verified': True, 'level': lvl, 'how': how, 'url': None, 'note': None}; continue
    b = N.get(url)
    if not b: print('  FETCH FAIL', c[:60]); continue
    txt = b if url.endswith('json') or 'api/' in url else strip(b)
    if re.search(pat, txt, re.I): out[c] = {'source_verified': True, 'level': lvl, 'how': how, 'url': url, 'note': None}; print('OK  ', c[:70])
    else: print('  NO MATCH', c[:70], len(txt))
import json as _j
for c, t in WIKI.items():
    b = N.get(W(t))
    try: d = _j.loads(b) if b else None
    except Exception: d = None
    if d and d.get('type') != 'https://mediawiki.org/wiki/HyperSwitch/errors/not_found' and d.get('title'):
        out[c] = {'source_verified': True, 'level': 'work', 'how': 'Wikipedia has an article on this work, council or topic ("%s"); the specific passage or locator was not checked' % d['title'], 'url': d.get('content_urls', {}).get('desktop', {}).get('page'), 'note': None}; print('OK wiki', c[:60])
    else: print('  NO WIKI', c[:60])
(HERE / 'interp-source-checks.manual.json').write_text(json.dumps(out, indent=0, ensure_ascii=False))
print(len(out), 'manual entries')
