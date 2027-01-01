# Ingesting your own PDFs

The document ingest agent imports a PDF that you own or are allowed to use, and adds it to your Content Library.

## Copyright and personal use

Only import documents you have the right to use. Imported text stays on your computer in `data-private/`, which is gitignored and never committed. If you do not declare a license, the document is recorded as "personal use". Do not share or publish imported copyrighted text.

## What it does

1. Extracts text page by page with Poppler `pdftotext`.
2. Splits each page into paragraph chunks.
3. Anchors chunks to verse references found in the text (OSIS ids such as `John.3.16`). A chunk with no reference may carry the previous reference on the same page. A chunk that still has no verse anchor is marked **unanchored**.
4. Optionally classifies chunks with local AI (Ollama, the default) into the existing schema kinds, and resolves named people, places, and events against the ontology. The Grok CLI is used only if you have selected it as the AI backend.
5. Writes the document, chunks, anchors, and provenance (file, page, license) into `data-private/library.sqlite`. A copy of the PDF is kept in `data-private/library-files/`.

It reuses the existing ontology pattern. It does not create a separate schema.

## Command line

    python3 tools/ingest_pdf.py ingest path/to/file.pdf --title "My notes" --type commentary --license "personal use"
    python3 tools/ingest_pdf.py list
    python3 tools/ingest_pdf.py show <document id>
    python3 tools/ingest_pdf.py remove <document id> --yes

`--type` is one of: study Bible, commentary, article, book, other. `--classifier` is `none` (references only), `ollama`, or `grok_cli`.

## In the app

Open **Content Library** in the title bar, then the **Import PDF** tab. Choose the file, title, type, license, and classifier. You can also put PDFs in `data-private/library-inbox/` and import them from that tab.

## Where the data lands

- `data-private/library.sqlite`: documents, chunks, anchors, collections, tags, your relationship types and links.
- `data-private/library-files/`: copies of imported PDFs.

Both are gitignored.

## How to remove a document

In the Content Library, open the document and choose **Remove**. Confirm the removal. This deletes the document, its chunks, its library links, and the entities and edges created for it. From the command line, use `remove --yes`.
