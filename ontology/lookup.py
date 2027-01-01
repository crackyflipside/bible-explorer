"""Dev helper: python3 lookup.py Name [Name...] -> candidate ids with mention counts and first refs."""
import sys, sqlite3
from common import ONTO_DB
o = sqlite3.connect(ONTO_DB)
for n in sys.argv[1:]:
    rows = o.execute("select distinct id, label from object where (label=? or label like ?||' (%' or id in (select object_id from alias where name=?)) and type in ('Person','Place','Group')", (n, n, n)).fetchall()
    out = []
    for i, l in rows:
        c, a = o.execute("select count(*), min(ref_start) from edge where src=? and rel='occurs_in'", (i,)).fetchone()
        refs = [r[0] for r in o.execute("select ref_start from edge where src=? and rel='occurs_in' limit 3", (i,))]
        out.append('%s[%s %d %s]' % (i, l, c, ','.join(refs)))
    print(n, '=>', ' ; '.join(out) or '-')
