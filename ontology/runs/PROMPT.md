# Grok extraction prompt (fixed for the whole one-time build, extractor grok-1.0)

You are extracting structured facts for the owner's private Bible Explorer ontology.
Write ONE item per line, pipe-separated, using only these line types and the closed relation vocabulary in ontology/vocab.py.
Refs are OSIS in KJV versification: `Gen.12.1`, `Gen.12.1-3`, `Gen.12.1-13.4`, `Gen.12` (whole chapter). No ESV wording anywhere in the output.

| Line | Fields |
|---|---|
| G | G\|slug\|Label\|kind (nation, tribe, sect, office, community, people)\|anchor refs (;)\|members (names or ids, ,)\|part_of group |
| D | D\|slug\|Label\|original-language form (transliterated)\|Strong's prefixes (,)\|anchor ref\|gloss |
| T | T\|slug\|Label\|Strong's prefixes for rule tagging (, ; may be empty)\|key passages (;)\|one-line description |
| C | C\|slug\|Label\|anchor refs (;)\|parties (,)\|sign\|one-line description |
| E | E\|slug\|Title\|ref range\|participants (,)\|places (,)\|themes (theme slugs, ,) |
| P | P\|slug\|Label\|promise ref\|fulfilment refs (;)\|kind: explicit / applied / ot-internal / traditional\|ref where the text states the fulfilment |
| K | K\|theme slug\|ref range\|note (extra key passage for a theme) |
| Q | Q\|NT (or later) ref\|quoted ref\|introductory formula or note |
| A | A\|alluding ref\|alluded ref\|note |
| X | X\|ref A\|ref B\|label (synoptic or Kings–Chronicles parallel) |
| R | R\|subject\|relation\|object\|evidence ref\|note |

Rules
1. Only facts the text itself states or that a NT text explicitly makes; label anything else `traditional` (it is stored as an attributed interpretation, never as fact).
2. Names: KJV-style names resolve automatically; use explicit ids (`person:joseph-marys-husband`) whenever a name is ambiguous.
3. Every item must be checkable: the loader rejects items whose refs do not exist, whose promise/fulfilment or quote pairs share no OpenBible cross-reference and fewer than two content words in the KJV, whose participants are not found near the range, or whose anchor verse lacks the stated Strong's number ("no evidence, no item").
4. Breadth over depth: cover every book in the batch scope.
