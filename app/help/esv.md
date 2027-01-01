# ESV (English Standard Version) and the ESV Study Bible

## Where the ESV comes from
The ESV text, study notes, articles, maps and charts come from your own purchased ESV Study Bible ePub (Crossway, 2016), imported once into a private database on this PC (data-private\esv.sqlite). Nothing is fetched from the internet and no ESV API key is needed. The ESV chip in the title bar says "ESV: local Study Bible".

## Personal use only
ESV text and the ESV Study Bible are © Crossway. They stay on this PC for your personal study: never put in anything public, shared, exported or sent to anyone. The text is shown unchanged with "(ESV)", the copyright notice and a link to www.esv.org.

## The AI and the ESV
The local AI on this PC may read the ESV text and Study Bible notes and articles to answer you; everything stays on this PC. Notes and articles are Crossway's interpretation, and answers must say so ("The ESV Study Bible note on ... says ...").

## Optional ESV API slot
If the private import is missing, an ESV column can come live from api.esv.org with your own free key in the ESV_API_KEY environment variable (never in a file or a message). Then Crossway's API limits apply: at most 500 verses (or half a book) per page, at most 500 verses kept on this PC, and 60 requests a minute. API text is never given to the AI.
