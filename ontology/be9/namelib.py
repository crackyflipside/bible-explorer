"""BE-9: standalone copies of ref_build.norm()/full() (never import ref_build: it rebuilds reference.sqlite at import)."""
import re
def norm(s):
    s = s.lower().replace("'s ", ' ').replace('’', "'")
    s = re.sub(r'\([^)]*\)', ' ', s); s = re.sub(r'\b(the|a|an)\b', ' ', s); s = re.sub(r'[^a-z0-9 ]+', ' ', s)
    return re.sub(r'\s+', ' ', s).strip()
def full(s):
    s = re.sub(r'\s+\d+$', '', s.lower()); s = re.sub(r'[()]', ' ', s); s = re.sub(r'\b(the|a|an)\b', ' ', s); s = re.sub(r'[^a-z0-9 ]+', ' ', s)
    return re.sub(r'\s+', ' ', s).strip()
