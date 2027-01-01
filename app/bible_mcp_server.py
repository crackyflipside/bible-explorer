#!/usr/bin/env python3
"""High-security stdio JSON-RPC 2.0 MCP server for Bible Explorer.

Security invariants:
- Stdio transport ONLY (stdin/stdout newline-delimited JSON-RPC 2.0). Zero network sockets.
- Strictly read-only SQLite access (SQLite URI mode=ro + PRAGMA query_only=ON).
- Strict allowlist of 8 read-only Bible Explorer tools. Zero shell, zero arbitrary filesystem,
  zero arbitrary URL fetch, zero SQL write, zero MCP federation.
- Fail-closed JSON-RPC 2.0 framing: strict method allowlist, max message size, schema validation
  with additionalProperties=False, bounded limits, and output byte cap.
- Personal-use ESV compliance: verse text stays in-memory for the active local session only
  and is never logged to disk or stderr.
"""
import json
import os
import re
import sqlite3
import sys
from pathlib import Path

APP = Path(__file__).resolve().parent
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

import refs as REFS

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "bible-explorer-mcp", "version": "1.0.0"}
MAX_LINE_BYTES = 64 * 1024
MAX_OUTPUT_BYTES = 24 * 1024

ALLOWED_METHODS = frozenset({
    "initialize",
    "notifications/initialized",
    "ping",
    "tools/list",
    "tools/call",
})

TRANSLATIONS = ("ESV", "KJV", "WEB", "ASV")
ENTITY_TYPES = ("Person", "Place", "Event", "Theme", "Covenant", "Group")
STRONG_RE = re.compile(r"^[HGhg]\d{1,5}[a-zA-Z]?$")


def _load_paths():
    cfg_path = Path(os.environ.get("BIBLE_CONFIG", APP / "config.json"))
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    out = {}
    for k in ("data_db", "private_dir"):
        v = os.environ.get("BIBLE_" + k.upper(), cfg[k])
        out[k] = str(v if os.path.isabs(v) else (APP / v).resolve())
    out["esv_db"] = os.environ.get("BIBLE_ESV_DB") or str(Path(out["private_dir"]) / "esv.sqlite")
    out["onto_db"] = os.environ.get("BIBLE_ONTOLOGY_DB") or str(Path(out["data_db"]).parent / "ontology.sqlite")
    return out


class ReadOnlyBibleStore:
    """Strictly read-only SQLite facade over Bible Explorer's data databases."""

    def __init__(self, paths=None):
        p = paths or _load_paths()
        self.paths = p
        self.db = self._open_ro(p["data_db"])
        self.esv_db = self._open_ro(p["esv_db"]) if os.path.isfile(p["esv_db"]) else None
        self.onto_db = self._open_ro(p["onto_db"]) if os.path.isfile(p["onto_db"]) else None
        self._books = [dict(r) for r in self.db.execute(
            "SELECT osis, name, testament, chapters, verses FROM book ORDER BY ord"
        ).fetchall()]
        self._book_by_osis = {b["osis"]: b for b in self._books}

    @staticmethod
    def _open_ro(path):
        uri = Path(path).resolve().as_uri() + "?mode=ro"
        con = sqlite3.connect(uri, uri=True, check_same_thread=False)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA query_only = ON")
        con.execute("PRAGMA busy_timeout = 3000")
        return con

    def close(self):
        for c in (self.db, self.esv_db, self.onto_db):
            if c is not None:
                try:
                    c.close()
                except Exception:
                    pass

    def _resolve_ref(self, ref_str, limit=30):
        spec = REFS.parse(ref_str)
        if not spec:
            return []
        bk, c1, v1, c2, v2 = spec
        if bk not in self._book_by_osis:
            return []
        rows = self.db.execute(
            "SELECT osis FROM verse WHERE book=? AND (chapter > ? OR (chapter = ? AND verse >= ?)) "
            "AND (chapter < ? OR (chapter = ? AND verse <= ?)) ORDER BY chapter, verse LIMIT ?",
            (bk, c1, c1, v1, c2, c2, v2, limit),
        ).fetchall()
        return [r["osis"] for r in rows]

    def _esv_texts(self, osis_ids):
        if not self.esv_db or not osis_ids:
            return {}
        ph = ",".join("?" * len(osis_ids))
        try:
            rows = self.esv_db.execute(
                f"SELECT osis, text FROM esv_verse WHERE osis IN ({ph})", osis_ids
            ).fetchall()
            return {r["osis"]: r["text"] for r in rows}
        except sqlite3.OperationalError:
            return {}

    def lookup_passage(self, ref, translation=None, limit=20):
        ids = self._resolve_ref(ref, limit=limit)
        if not ids:
            return {"ref": ref, "verses": [], "note": "No verses matched that reference."}
        tr = translation if translation in TRANSLATIONS else ("ESV" if self.esv_db else "KJV")
        if tr == "ESV" and not self.esv_db:
            tr = "KJV"
        esv_map = self._esv_texts(ids) if tr == "ESV" else {}
        ph = ",".join("?" * len(ids))
        out = []
        if tr == "ESV" and esv_map:
            for o in ids:
                if o in esv_map:
                    out.append({"osis": o, "ref": REFS.label(o), "translation": "ESV", "text": esv_map[o]})
        else:
            rows = self.db.execute(
                f"SELECT v.osis, t.text FROM verse v JOIN verse_text t ON t.osis=v.osis "
                f"WHERE v.osis IN ({ph}) AND t.translation=? ORDER BY v.ord",
                (*ids, tr),
            ).fetchall()
            for r in rows:
                out.append({"osis": r["osis"], "ref": REFS.label(r["osis"]), "translation": tr, "text": r["text"]})
        return {"ref": ref, "translation": tr, "count": len(out), "verses": out}

    def search_verses(self, query, translation=None, limit=12):
        tr = translation if translation in TRANSLATIONS else ("ESV" if self.esv_db else "KJV")
        if tr == "ESV" and not self.esv_db:
            tr = "KJV"
        terms = [t for t in re.findall(r"[A-Za-z0-9']+", query) if len(t) >= 2]
        if not terms:
            return {"query": query, "translation": tr, "hits": []}
        fts_q = " ".join(terms[:8])
        hits = []
        if tr == "ESV" and self.esv_db:
            try:
                rows = self.esv_db.execute(
                    "SELECT v.osis, v.text FROM esv_fts f JOIN esv_verse v ON v.osis=f.osis "
                    "WHERE esv_fts MATCH ? LIMIT ?",
                    (fts_q, limit),
                ).fetchall()
                hits = [{"osis": r["osis"], "ref": REFS.label(r["osis"]), "translation": "ESV", "text": r["text"]} for r in rows]
            except sqlite3.OperationalError:
                hits = []
        else:
            try:
                rows = self.db.execute(
                    "SELECT t.osis, t.text FROM verse_fts f JOIN verse_text t ON t.osis=f.osis AND t.translation=f.translation "
                    "WHERE verse_fts MATCH ? AND f.translation=? LIMIT ?",
                    (fts_q, tr, limit),
                ).fetchall()
                hits = [{"osis": r["osis"], "ref": REFS.label(r["osis"]), "translation": tr, "text": r["text"]} for r in rows]
            except sqlite3.OperationalError:
                hits = []
        return {"query": query, "translation": tr, "count": len(hits), "hits": hits}

    def get_cross_references(self, ref, min_votes=0, limit=15):
        ids = self._resolve_ref(ref, limit=1)
        if not ids:
            return {"ref": ref, "xrefs": [], "note": "Reference not found."}
        osis = ids[0]
        rows = self.db.execute(
            "SELECT to_start, to_end, votes FROM xref WHERE from_osis=? AND votes >= ? "
            "ORDER BY votes DESC LIMIT ?",
            (osis, min_votes, limit),
        ).fetchall()
        items = []
        for r in rows:
            target = REFS.span_label(r["to_start"], r["to_end"]) if r["to_end"] and r["to_end"] != r["to_start"] else REFS.label(r["to_start"])
            items.append({"from_osis": osis, "to_start": r["to_start"], "to_end": r["to_end"], "target_ref": target, "votes": r["votes"]})
        return {"osis": osis, "ref": REFS.label(osis), "count": len(items), "xrefs": items}

    def get_word_morphology(self, ref):
        ids = self._resolve_ref(ref, limit=1)
        if not ids:
            return {"ref": ref, "words": [], "note": "Reference not found."}
        osis = ids[0]
        rows = self.db.execute(
            "SELECT w.pos, w.lang, w.surface, l.lemma, w.strong, w.morph, w.gloss "
            "FROM word w LEFT JOIN lemma l ON l.strong = w.strong WHERE w.osis=? ORDER BY w.pos LIMIT 80",
            (osis,),
        ).fetchall()
        return {"osis": osis, "ref": REFS.label(osis), "count": len(rows), "words": [dict(r) for r in rows]}

    def concordance_strong(self, strong, limit=15):
        code = strong.strip().upper()
        if not STRONG_RE.match(code):
            raise ValueError("Strong's number must look like H430 or G26.")
        base = code[0] + code[1:].rstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZ").zfill(4)
        rows = self.db.execute(
            "SELECT DISTINCT w.osis, w.surface, w.gloss, l.lemma FROM word w "
            "LEFT JOIN lemma l ON l.strong = w.strong "
            "WHERE w.strong=? OR w.strong LIKE ? LIMIT ?",
            (base, base + "%", limit),
        ).fetchall()
        items = [{"osis": r["osis"], "ref": REFS.label(r["osis"]), "surface": r["surface"], "lemma": r["lemma"], "gloss": r["gloss"]} for r in rows]
        return {"strong": base, "count": len(items), "occurrences": items}

    def search_entities(self, query, entity_type=None, limit=15):
        if not self.onto_db:
            return {"available": False, "entities": []}
        q_like = f"%{query.strip()}%"
        if entity_type:
            rows = self.onto_db.execute(
                "SELECT id, type, label, summary FROM object WHERE type=? AND (label LIKE ? OR summary LIKE ?) "
                "ORDER BY length(label) LIMIT ?",
                (entity_type, q_like, q_like, limit),
            ).fetchall()
        else:
            rows = self.onto_db.execute(
                "SELECT id, type, label, summary FROM object WHERE label LIKE ? OR summary LIKE ? "
                "ORDER BY length(label) LIMIT ?",
                (q_like, q_like, limit),
            ).fetchall()
        items = [{"id": r["id"], "type": r["type"], "label": r["label"], "summary": (r["summary"] or "")[:300]} for r in rows]
        return {"available": True, "query": query, "count": len(items), "entities": items}

    def get_passage_entities(self, ref, limit=25):
        if not self.onto_db:
            return {"available": False, "entities": []}
        ids = self._resolve_ref(ref, limit=30)
        if not ids:
            return {"available": True, "ref": ref, "entities": []}
        ph = ",".join("?" * len(ids))
        try:
            rows = self.onto_db.execute(
                f"SELECT DISTINCT o.id, o.type, o.label FROM mention m JOIN object o ON o.id=m.object_id "
                f"WHERE m.osis IN ({ph}) ORDER BY o.type, o.label LIMIT ?",
                (*ids, limit),
            ).fetchall()
        except sqlite3.OperationalError:
            rows = []
        return {"available": True, "ref": ref, "count": len(rows), "entities": [dict(r) for r in rows]}

    def get_corpus_summary(self):
        trs = [r["translation"] for r in self.db.execute("SELECT DISTINCT translation FROM verse_text ORDER BY translation").fetchall()]
        esv_loaded = False
        if self.esv_db:
            for t in ("esv_verse", "esv_note", "study_note", "article", "esv_media", "media"):
                try:
                    if self.esv_db.execute('SELECT 1 FROM "%s" LIMIT 1' % t).fetchone():
                        esv_loaded = True
                        break
                except sqlite3.OperationalError:
                    continue
        if esv_loaded:
            trs = ["ESV"] + [t for t in trs if t != "ESV"]
        v_count = self.db.execute("SELECT COUNT(*) FROM verse").fetchone()[0]
        onto_count = 0
        if self.onto_db:
            try:
                onto_count = self.onto_db.execute("SELECT COUNT(*) FROM object").fetchone()[0]
            except sqlite3.OperationalError:
                onto_count = 0
        return {
            "books": len(self._books),
            "verses": v_count,
            "translations": trs,
            "esv_local_loaded": esv_loaded,
            "ontology_loaded": bool(self.onto_db),
            "ontology_objects": onto_count,
            "read_only": True,
        }


TOOLS = [
    {
        "name": "lookup_passage",
        "description": "Read-only lookup of Bible verses by reference (e.g. 'John 3:16-18', 'Psalm 23:1-6'). Returns up to 30 verses with OSIS IDs and text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ref": {"type": "string", "minLength": 1, "maxLength": 80, "description": "Bible reference, e.g. 'John 3:16-18'"},
                "translation": {"type": "string", "enum": list(TRANSLATIONS), "description": "Optional translation (ESV, KJV, WEB, ASV)"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 30},
            },
            "required": ["ref"],
            "additionalProperties": False,
        },
    },
    {
        "name": "search_verses",
        "description": "Read-only full-text keyword search across Bible verses. Returns matching verse references and texts (max 20).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "minLength": 1, "maxLength": 120},
                "translation": {"type": "string", "enum": list(TRANSLATIONS)},
                "limit": {"type": "integer", "minimum": 1, "maximum": 20},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_cross_references",
        "description": "Read-only lookup of OpenBible.info cross-references for a single verse reference.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ref": {"type": "string", "minLength": 1, "maxLength": 60},
                "min_votes": {"type": "integer", "minimum": 0, "maximum": 1000},
                "limit": {"type": "integer", "minimum": 1, "maximum": 25},
            },
            "required": ["ref"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_word_morphology",
        "description": "Read-only lookup of original Hebrew/Greek words, lemmas, Strong's numbers, morphology codes, and glosses for a verse.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ref": {"type": "string", "minLength": 1, "maxLength": 60},
            },
            "required": ["ref"],
            "additionalProperties": False,
        },
    },
    {
        "name": "concordance_strong",
        "description": "Read-only Strong's concordance lookup (e.g. 'H430', 'G26'). Returns up to 25 verse occurrences with lemma and gloss.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "strong": {"type": "string", "minLength": 2, "maxLength": 12},
                "limit": {"type": "integer", "minimum": 1, "maximum": 25},
            },
            "required": ["strong"],
            "additionalProperties": False,
        },
    },
    {
        "name": "search_entities",
        "description": "Read-only search over Bible Explorer's ontology (Person, Place, Event, Theme, Covenant, Group).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "minLength": 1, "maxLength": 80},
                "type": {"type": "string", "enum": list(ENTITY_TYPES)},
                "limit": {"type": "integer", "minimum": 1, "maximum": 20},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_passage_entities",
        "description": "Read-only lookup of ontology entities (people, places, events, themes) mentioned in a Bible passage.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ref": {"type": "string", "minLength": 1, "maxLength": 80},
                "limit": {"type": "integer", "minimum": 1, "maximum": 30},
            },
            "required": ["ref"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_corpus_summary",
        "description": "Read-only summary of available Bible translations, book/verse counts, and ontology status.",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
]

TOOLS_BY_NAME = {t["name"]: t for t in TOOLS}


def validate_tool_args(tool_name, args):
    tool = TOOLS_BY_NAME.get(tool_name)
    if not tool:
        return False, f"Unknown or disallowed tool: {tool_name!r}"
    if args is None:
        args = {}
    if not isinstance(args, dict):
        return False, "Tool arguments must be a JSON object"
    schema = tool["inputSchema"]
    props = schema.get("properties") or {}
    req = schema.get("required") or []
    for r in req:
        if r not in args:
            return False, f"Missing required argument '{r}'"
    if schema.get("additionalProperties") is False:
        for k in args:
            if k not in props:
                return False, f"Unexpected argument '{k}'"
    for k, v in args.items():
        spec = props[k]
        t = spec.get("type")
        if t == "string":
            if not isinstance(v, str):
                return False, f"Argument '{k}' must be a string"
            if "minLength" in spec and len(v) < spec["minLength"]:
                return False, f"Argument '{k}' is too short"
            if "maxLength" in spec and len(v) > spec["maxLength"]:
                return False, f"Argument '{k}' exceeds maxLength ({spec['maxLength']})"
            if "enum" in spec and v not in spec["enum"]:
                return False, f"Argument '{k}' must be one of {spec['enum']}"
        elif t == "integer":
            if isinstance(v, bool) or not isinstance(v, int):
                return False, f"Argument '{k}' must be an integer"
            if "minimum" in spec and v < spec["minimum"]:
                return False, f"Argument '{k}' must be >= {spec['minimum']}"
            if "maximum" in spec and v > spec["maximum"]:
                return False, f"Argument '{k}' must be <= {spec['maximum']}"
    return True, None


def execute_tool(store, name, args):
    ok, err = validate_tool_args(name, args)
    if not ok:
        raise ValueError(err)
    a = args or {}
    if name == "lookup_passage":
        res = store.lookup_passage(a["ref"], a.get("translation"), a.get("limit", 20))
    elif name == "search_verses":
        res = store.search_verses(a["query"], a.get("translation"), a.get("limit", 12))
    elif name == "get_cross_references":
        res = store.get_cross_references(a["ref"], a.get("min_votes", 0), a.get("limit", 15))
    elif name == "get_word_morphology":
        res = store.get_word_morphology(a["ref"])
    elif name == "concordance_strong":
        res = store.concordance_strong(a["strong"], a.get("limit", 15))
    elif name == "search_entities":
        res = store.search_entities(a["query"], a.get("type"), a.get("limit", 15))
    elif name == "get_passage_entities":
        res = store.get_passage_entities(a["ref"], a.get("limit", 25))
    elif name == "get_corpus_summary":
        res = store.get_corpus_summary()
    else:
        raise ValueError(f"Unknown tool: {name}")
    raw = json.dumps(res, ensure_ascii=False)
    if len(raw.encode("utf-8")) > MAX_OUTPUT_BYTES:
        res = {"truncated": True, "preview": raw[: MAX_OUTPUT_BYTES - 256]}
    return res


def handle_rpc(store, msg):
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request"}}
    req_id = msg.get("id")
    method = msg.get("method")
    params = msg.get("params") or {}
    if not isinstance(method, str) or method not in ALLOWED_METHODS:
        if req_id is None:
            return None
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}
    if method == "notifications/initialized":
        return None
    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}
    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": SERVER_INFO,
            },
        }
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        if not isinstance(params, dict) or not isinstance(params.get("name"), str):
            return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": "Invalid params: tool name required"}}
        tname = params["name"]
        targs = params.get("arguments") or {}
        if tname not in TOOLS_BY_NAME:
            return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": f"Tool not allowlisted: {tname}"}}
        try:
            data = execute_tool(store, tname, targs)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}],
                    "isError": False,
                },
            }
        except ValueError as ex:
            return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": str(ex)}}
        except Exception as ex:
            return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32603, "message": f"Internal error ({type(ex).__name__})"}}
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": "Method not found"}}


def main():
    store = ReadOnlyBibleStore()
    try:
        for raw_line in sys.stdin.buffer:
            if not raw_line.strip():
                continue
            if len(raw_line) > MAX_LINE_BYTES:
                resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Message exceeds max size"}}
                sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
                sys.stdout.flush()
                continue
            try:
                msg = json.loads(raw_line.decode("utf-8"))
            except Exception:
                resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
                sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
                sys.stdout.flush()
                continue
            resp = handle_rpc(store, msg)
            if resp is not None:
                sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
                sys.stdout.flush()
    finally:
        store.close()


if __name__ == "__main__":
    main()
