#!/usr/bin/env python3
"""Document ingest agent CLI (GitHub copy). Local only.

  python3 tools/ingest_pdf.py ingest FILE.pdf [--title T] [--type "study Bible|commentary|article|book|other"]
                                  [--license "personal use"] [--classifier none|ollama|grok_cli] [--private-dir DIR]
  python3 tools/ingest_pdf.py list
  python3 tools/ingest_pdf.py show DOC_ID
  python3 tools/ingest_pdf.py remove DOC_ID --yes

Writes only to the private layer (default <project>/data-private/library.sqlite), which is gitignored.
Import only documents you own or are licensed to use, for personal use."""
import argparse, json, os, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'app'))
import doc_ingest as ING          # noqa: E402
import library as LIBMOD          # noqa: E402


def verse_order(db):
    import sqlite3
    try:
        d = sqlite3.connect('file:%s?mode=ro' % Path(db).as_posix(), uri=True)
        o = {r[0]: r[1] for r in d.execute('select osis, rowid from verse order by rowid')}
        d.close(); return o
    except Exception:
        return {}


def main():
    ap = argparse.ArgumentParser(description='Document ingest agent (local only)')
    ap.add_argument('cmd', choices=['ingest', 'list', 'show', 'remove'])
    ap.add_argument('target', nargs='?')
    ap.add_argument('--title'); ap.add_argument('--type', default='other', choices=list(LIBMOD.DOC_TYPES))
    ap.add_argument('--license', default='personal use')
    ap.add_argument('--classifier', default='none', choices=['none', 'ollama', 'grok_cli'])
    ap.add_argument('--private-dir', default=os.environ.get('BIBLE_PRIVATE_DIR') or str(ROOT / 'data-private'))
    ap.add_argument('--yes', action='store_true')
    a = ap.parse_args()
    onto = str(ROOT / 'data' / 'ontology.sqlite')
    lib = LIBMOD.Library(a.private_dir, onto, verse_order(ROOT / 'data' / 'bible.sqlite'))
    try:
        if a.cmd == 'ingest':
            if not a.target: ap.error('ingest needs a PDF path')
            caller, model = None, None
            if a.classifier == 'ollama':
                model = os.environ.get('BIBLE_AI_MODEL') or 'qwen3.5:4b'
                caller = ING.ollama_caller(os.environ.get('BIBLE_OLLAMA_HOST') or 'http://127.0.0.1:11434', model)
            elif a.classifier == 'grok_cli':
                import grok_cli as CLI
                cli = CLI.GrokCliBackend(a.private_dir)
                if cli.backend() != 'grok_cli':
                    sys.exit('The Grok CLI is only used when xAI Grok is selected in AI backend settings.')
                caller = lambda prompt: cli.run(prompt); model = 'grok-cli'
            doc = ING.ingest_pdf(lib, a.target, title=a.title, doc_type=a.type, license_=a.license, call_model=caller,
                                 backend=a.classifier, model=model, onto_path=onto)
            print(json.dumps(doc, indent=1, ensure_ascii=False))
        elif a.cmd == 'list':
            print(json.dumps(lib.documents(), indent=1, ensure_ascii=False))
        elif a.cmd == 'show':
            print(json.dumps({'document': lib.document(a.target), **lib.chunks(a.target), 'coverage': lib.coverage(a.target)}, indent=1, ensure_ascii=False))
        elif a.cmd == 'remove':
            print(json.dumps(lib.delete_document(a.target, a.yes)))
    except LIBMOD.LibraryError as ex:
        sys.exit('error: ' + str(ex))


if __name__ == '__main__':
    main()
