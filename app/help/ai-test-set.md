# AI answer test set

## What it is
A fixed set of 53 graded questions (plus 4 set-up turns for follow-up chats; revised after the accuracy reviewer's review) that measures how well the local AI answers: word studies, passages, topics, parallel accounts, timelines, Deep mode, map questions, dictionary questions, open-chapter and context-filter questions, follow-ups, and traps (false premises, questions the data cannot answer, contested interpretations). The questions are in app\tests\ai_eval\questions.jsonl. Each one lists the verses a good answer must cite, claims it must not make, behaviours it must show (for example "says it is interpretation" or "says the Sources do not answer") and a rubric in words.

## Run it on this PC (to test the 9b model)
The runner is tools\run_ai_eval.py. It uses only Python's standard library, so the same Python that starts Bible Explorer runs it. With Bible Explorer open, in a Command Prompt in the install folder (the Bible Explorer folder, for example <install drive>\Bible Explorer):
`python tools\run_ai_eval.py --label 9b-test` (use the full path to your Python 3.11 python.exe if python is not on PATH)
That asks the open app, so it tests whatever model the app uses. To test a specific model without touching the open app, add `--spawn --model qwen3.5:9b --planner-model qwen3.5:4b --ollama-url http://127.0.0.1:11434`; the runner then starts its own private copy of the app on another port and stops it when done. The full set takes roughly 20 to 60 minutes. Use `--only ws-agape,fp-apple` to try a few questions, `--category false_premise` for one category, and `--resume` to carry on after an interruption.

## What you get
Two reports in user\ai-eval: <label>.md (read this) and <label>.json. They hold scores only, no answer text. The full answers, which can quote the ESV, are saved only in data-private\ai-eval\<label>\answers.jsonl on this PC. Eval chats are deleted from your saved conversations when the run ends.

## How scoring works
- Citation validity: the share of cited sentences the app's checker (cite.py) kept, and a second check that nothing the app showed would now be dropped.
- Recall: how many of the required verses the answer cites. Each question says how many are needed as a count (`min_hits`, e.g. "at least 1 of 3"); for the shalom word study it counts cited verses that contain the Hebrew lemma instead of a fixed list. Short citations written as "(v. 28)" are counted when the chapter is clear: the whole question is about one chapter, or the line/paragraph names the book and chapter (for example a "**Matthew 28:1-20**" heading or a bold "**Matthew**:" label), and how many were at least in the evidence given to the model (this separates search problems from model problems).
- Forbidden claims: patterns for claims that must not appear (inventing a name, picking a side on a contested question, giving a weight in kilograms the app did not compute). Many of these patterns ignore a match when the sentence attributes it to someone ("some scholars say...") or negates it ("does not say..."). For Goliath's armor, a correct modern conversion (about 57 kg) is allowed if it is attributed and clearly marked as a calculation, not Scripture.
- Required behaviours, answer length and time.
A question passes only if every check passes. The checks are automatic and approximate, so read the answers too; compare runs with `--baseline <earlier .json>`.

## Review packet and test self-check
`python tools\run_ai_eval.py --make-packet FILE` writes the questions with expected verses, forbidden claims and rubrics as references only (no verse text), for a human or the accuracy reviewer to review. `python tools\run_ai_eval.py --selftest` checks the test set file and the scoring code without any model. `python tools\run_ai_eval.py --rescore <old label> --label <new label>` scores the saved answers of an earlier run again after the checks were changed, without asking the model again (the saved answers are in data-private\ai-eval\<label>\events.jsonl).
