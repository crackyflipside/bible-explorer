# Adding licensed translations

This copy ships no licensed Bible text. The ESV (English Standard Version) is copyrighted by Crossway. The code that can use licensed data is still here:

- the ESV API client (`app/esv.py`), which reads `ESV_API_KEY` from the environment only;
- the private-layer loader, which reads `data-private/` (or `BIBLE_PRIVATE_DIR`);
- the Study notes, Articles, and Maps & media features, and their schemas.

The private-layer databases ship empty (schema only, 0 rows). Until licensed data is loaded, those tabs show "No licensed data loaded. See docs/adding-licensed-translations.md".

## Option 1: your own ESV API key

1. Get an API key from Crossway's ESV API site and read the current API terms and license before using it.
2. Put the key in your environment as `ESV_API_KEY`. Do not commit it. `.env` is gitignored.
3. Restart the app.

With no key, the client is disabled and makes no network call. Follow Crossway's limits on caching, verse counts, and sharing. Keep anything fetched for your own personal, non-public use.

## Option 2: your own ESV Study Bible ePub

If you own a DRM-free ESV Study Bible ePub, the existing importers can fill the private layer on your own computer:

    python3 importers/esvsb_epub.py ...
    python3 ontology/esv_parse.py ...
    python3 pipeline/merge_esv.py ...

See the script help for arguments. The result goes to `data-private/esv.sqlite`, which stays private. Do not commit, share, or publish it.

## Option 3: your own PDFs

Use the document ingest agent to add your own study PDFs to the Content Library. See `docs/ingesting-your-own-pdfs.md`.

## Rules

- Personal, non-public use only for licensed text.
- Never put licensed text in a repository, template, export, screenshot set, or anything public.
- Record the license of anything you add.
