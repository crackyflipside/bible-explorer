"""Canonical 66-book table. Ids are OSIS book names (https://wiki.crosswire.org/OSIS_Book_Abbreviations).
Columns: osis, name, testament, eBible VPL code, STEPBible code. Order = Protestant canon order (ord 1..66)."""
BOOKS = [
 ('Gen','Genesis','OT','GEN','Gen'),('Exod','Exodus','OT','EXO','Exo'),('Lev','Leviticus','OT','LEV','Lev'),('Num','Numbers','OT','NUM','Num'),
 ('Deut','Deuteronomy','OT','DEU','Deu'),('Josh','Joshua','OT','JOS','Jos'),('Judg','Judges','OT','JDG','Jdg'),('Ruth','Ruth','OT','RUT','Rut'),
 ('1Sam','1 Samuel','OT','1SA','1Sa'),('2Sam','2 Samuel','OT','2SA','2Sa'),('1Kgs','1 Kings','OT','1KI','1Ki'),('2Kgs','2 Kings','OT','2KI','2Ki'),
 ('1Chr','1 Chronicles','OT','1CH','1Ch'),('2Chr','2 Chronicles','OT','2CH','2Ch'),('Ezra','Ezra','OT','EZR','Ezr'),('Neh','Nehemiah','OT','NEH','Neh'),
 ('Esth','Esther','OT','EST','Est'),('Job','Job','OT','JOB','Job'),('Ps','Psalms','OT','PSA','Psa'),('Prov','Proverbs','OT','PRO','Pro'),
 ('Eccl','Ecclesiastes','OT','ECC','Ecc'),('Song','Song of Solomon','OT','SOL','Sng'),('Isa','Isaiah','OT','ISA','Isa'),('Jer','Jeremiah','OT','JER','Jer'),
 ('Lam','Lamentations','OT','LAM','Lam'),('Ezek','Ezekiel','OT','EZE','Ezk'),('Dan','Daniel','OT','DAN','Dan'),('Hos','Hosea','OT','HOS','Hos'),
 ('Joel','Joel','OT','JOE','Jol'),('Amos','Amos','OT','AMO','Amo'),('Obad','Obadiah','OT','OBA','Oba'),('Jonah','Jonah','OT','JON','Jon'),
 ('Mic','Micah','OT','MIC','Mic'),('Nah','Nahum','OT','NAH','Nam'),('Hab','Habakkuk','OT','HAB','Hab'),('Zeph','Zephaniah','OT','ZEP','Zep'),
 ('Hag','Haggai','OT','HAG','Hag'),('Zech','Zechariah','OT','ZEC','Zec'),('Mal','Malachi','OT','MAL','Mal'),
 ('Matt','Matthew','NT','MAT','Mat'),('Mark','Mark','NT','MAR','Mrk'),('Luke','Luke','NT','LUK','Luk'),('John','John','NT','JOH','Jhn'),
 ('Acts','Acts','NT','ACT','Act'),('Rom','Romans','NT','ROM','Rom'),('1Cor','1 Corinthians','NT','1CO','1Co'),('2Cor','2 Corinthians','NT','2CO','2Co'),
 ('Gal','Galatians','NT','GAL','Gal'),('Eph','Ephesians','NT','EPH','Eph'),('Phil','Philippians','NT','PHI','Php'),('Col','Colossians','NT','COL','Col'),
 ('1Thess','1 Thessalonians','NT','1TH','1Th'),('2Thess','2 Thessalonians','NT','2TH','2Th'),('1Tim','1 Timothy','NT','1TI','1Ti'),('2Tim','2 Timothy','NT','2TI','2Ti'),
 ('Titus','Titus','NT','TIT','Tit'),('Phlm','Philemon','NT','PHM','Phm'),('Heb','Hebrews','NT','HEB','Heb'),('Jas','James','NT','JAM','Jas'),
 ('1Pet','1 Peter','NT','1PE','1Pe'),('2Pet','2 Peter','NT','2PE','2Pe'),('1John','1 John','NT','1JO','1Jn'),('2John','2 John','NT','2JO','2Jn'),
 ('3John','3 John','NT','3JO','3Jn'),('Jude','Jude','NT','JUD','Jud'),('Rev','Revelation','NT','REV','Rev'),
]
BY_OSIS = {b[0]: (i + 1,) + b for i, b in enumerate(BOOKS)}
EBIBLE = {b[3]: b[0] for b in BOOKS}
STEP = {b[4]: b[0] for b in BOOKS}
# Names and common abbreviations users type -> OSIS (lower-case keys, spaces removed)
ALIASES = {}
for o, n, *_ in BOOKS:
    for k in {o, n, n.replace(' ', ''), o[:3]}: ALIASES[k.lower().replace(' ', '')] = o
ALIASES.update({'psalm': 'Ps', 'psa': 'Ps', 'pss': 'Ps', 'song': 'Song', 'songofsongs': 'Song', 'canticles': 'Song', 'jn': 'John', 'jhn': 'John', 'mk': 'Mark',
    'mrk': 'Mark', 'mt': 'Matt', 'lk': 'Luke', 'rm': 'Rom', 'jud': 'Judg', 'jdg': 'Judg', 'phil': 'Phil', 'php': 'Phil', 'phm': 'Phlm', 'philem': 'Phlm',
    'ezk': 'Ezek', 'eze': 'Ezek', 'jas': 'Jas', 'jam': 'Jas', 'rev': 'Rev', 'revelations': 'Rev', 'deu': 'Deut', 'dt': 'Deut', 'ex': 'Exod', 'exo': 'Exod',
    'gn': 'Gen', 'lv': 'Lev', 'nm': 'Num', 'jos': 'Josh', 'jsh': 'Josh', 'prv': 'Prov', 'pro': 'Prov', 'ecc': 'Eccl', 'qoh': 'Eccl', 'isa': 'Isa', 'is': 'Isa',
    'jer': 'Jer', 'dn': 'Dan', 'hos': 'Hos', 'jl': 'Joel', 'am': 'Amos', 'ob': 'Obad', 'jon': 'Jonah', 'mic': 'Mic', 'na': 'Nah', 'hb': 'Hab', 'zep': 'Zeph',
    'hg': 'Hag', 'zec': 'Zech', 'zc': 'Zech', 'ml': 'Mal', 'ac': 'Acts', 'act': 'Acts', 'ga': 'Gal', 'ep': 'Eph', 'col': 'Col', 'tit': 'Titus', 'hb': 'Hab',
    'heb': 'Heb', 'jude': 'Jude'})
for n in '123':
    for base, o in (('sam', 'Sam'), ('sa', 'Sam'), ('kgs', 'Kgs'), ('ki', 'Kgs'), ('kings', 'Kgs'), ('chr', 'Chr'), ('ch', 'Chr'), ('chron', 'Chr'), ('cor', 'Cor'), ('co', 'Cor'),
                    ('thess', 'Thess'), ('th', 'Thess'), ('tim', 'Tim'), ('ti', 'Tim'), ('pet', 'Pet'), ('pe', 'Pet'), ('pt', 'Pet'), ('jn', 'John'), ('jo', 'John'), ('john', 'John'), ('jhn', 'John')):
        if n + o in BY_OSIS: ALIASES[n + base] = n + o
