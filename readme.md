# English Life Simulator

A single-file English learning game: start at age 1 with picture words, practise at your own pace, and grow one stage at a time by passing a Challenge with a perfect score. Eighteen stages run from "First Words" to "Graduate".

## Ways to play

- **Study words** - unlimited practice drawn from your current stage. Nothing here changes your age, and seeded practice lists still run after graduation (the certificate replaces the home screen). A wrong answer in Study still lands in your review list, exactly like a wrong answer in a Challenge.
- **Challenge** - the graded paper. Finish it without a single mistake to move up one age.

Themes and speech: Auto / Light / Dark, applied before the first paint so there is no flash. Words and answers are read aloud when the browser supports speech synthesis; the app works silently without it.

## Challenge rules

### Paper length

| Your stage | Questions | From your stage | Review |
|---|---|---|---|
| 1 | 20 | 20 | 0 |
| 2-5 | 20 | 16 | 4 |
| 6-12 | 15 | 12 | 3 |
| 13-18 | 10 | 8 | 2 |

- A paper never contains the same question twice. If a stage's pool is smaller than its draw count, the gap becomes extra review questions.
- Review slots are filled from your mistake list first: mistakes whose question belongs to your current stage or below come first, then any saved mistake that belongs to a later stage, each group ordered by miss count (heaviest first). Only if that is still not enough are the remaining slots topped up from the bank of younger stages.
- The Challenge has no schedule: it stays open until you graduate, and a failed paper can be retried immediately.

### Passing

A pass is a perfect run: your score must equal the number of questions on that paper (20/20, 15/15 or 10/10). Anything less leaves your age where it is - no partial credit and no "already attempted" marker, so you can retry straight away - but the questions you missed still update your review list. A perfect paper while you are at age 18 graduates you and unlocks the certificate, where you can type your name.

### Why papers get shorter

Because one mistake ends the run, a long paper at a hard stage turns the test into a test of endurance and luck. Shortening the paper as the material gets harder keeps the bar at "do you know all of this?" instead of "can you stay lucky for twenty questions?". A skilled learner faces a shorter but uncompromising check, and the perfect-run rule still applies to every question that was drawn.

### Answer checking

Typed answers go through one forgiving path: lowercase, unify curly apostrophes, expand common contractions (`it's` = `it is`, `I'm` = `I am`, `don't` = `do not`, `can't` = `cannot`, `won't` = `will not`, and similar), strip punctuation, drop standalone `a` / `an` / `the`, collapse spaces. The result is compared with the stored answer and with every accepted alternative (the variants after `~` in the word bank), so `Hi` and `Hello` both count.

## Results and the review list

The result screen shows the score over the paper's real length and every question with your answer, the correct answer and a `Hear answer` button. From there you can practise the missed questions ("Practise these N"), start a fresh paper ("Try again", which reads "Next stage" after a pass, while not graduated), or continue home.

Mistakes also feed the home-screen review list. The `Review N questions` button appears whenever the list is non-empty; entries are sorted by miss count, carry their stage, and can be practised as one seeded session. Each saved mistake holds a miss count plus a snapshot of the question itself, so the list keeps working even for a word the word bank no longer carries. The list is a view over your saved mistakes, not a separate document, so a refresh returns you to the home screen - or to the certificate, once you have graduated.

Counters behave like a small debt: a wrong answer adds one (capped at 5), a right answer removes one and deletes the entry at zero. The key is the question type plus its normalised answer, so case and punctuation variants share one counter.

## Word bank

| Ages | Question type | Items per stage | Total |
|---|---|---|---|
| 1-5 | Emoji match: read a word, pick the picture | 30 | 150 |
| 6-12 | Spelling: Chinese prompt, write the English | 160 | 1,120 |
| 13-18 | Translation: Chinese sentence, write it in English | 100 | 600 |
| | | | **1,870** |

Emoji questions always offer four pictures: the answer plus three distractors from the same stage, topped up from the global emoji pool when a stage is too small. Spelling and translation questions carry an answer and a list of accepted alternatives. A spelling answer may be a short phrase (`half of the day`), because that is what the dictionary gives for a Chinese word like `半天`, and the accepted alternatives cover the other ordinary ways of writing it.

The 150 picture words each have an illustration in the inlined sprite sheet, and the sheet order is fixed by `tools/build/curated/pictures.txt` - one entry per bank word. When the bank changes, the word list and the sheet change with it. A word that leaves the bank keeps its saved mistake count, but only a mistake that carries a full question snapshot can still be practised.

### Building the bank

The picture stages are hand-written, and so are twenty entries of every spelling and translation stage (they live in `tools/build/curated/`). The rest is generated offline, because a hand-written bank of a thousand good questions is not something anyone writes twice.

```
python tools/build/fetch.py          # download the sources into tools/build/cache/
python tools/build/build_bank.py --report   # preview: what the new bank would look like
python tools/build/build_bank.py --inject   # write the new bank into index.html
```

The four sources and what each one decides:

- **HSK 3.0** - the vocabulary list with the level, the part of speech and the reading of every word. It is the difficulty ladder: stage 6 holds the common words, stage 12 the rarer ones, and the reading tells the dictionary which senses belong to the word.
- **CC-CEDICT** - the English-Chinese dictionary. It supplies the English for every Chinese prompt and the order the senses are listed in, which is the order the dictionary prefers them.
- **WordNet** - the part of speech of every English word and which two words share a sense. A sense that is not the word's own sense never becomes an accepted answer.
- **Tatoeba** - the English and Mandarin sentence pairs, which supply the translation stages.

The English for a Chinese prompt is chosen by a score, not by the first hit: the frequency of the candidate, minus a step for every sense away from the dictionary's head sense, minus a penalty for a phrase and for a sense the dictionary marks as restricted (`(fig.)`, `(literary)`), plus a head start when the part of speech matches the vocabulary list and when the word is one WordNet knows. Two answers that are about as common are told apart by their length, because a learner writes `find`, not `try to find`. The accepted alternatives are the synonyms of the same sense plus the neighbouring senses that are ordinary words.

The result is written into `index.html` as the same compact DSL the app has always parsed, so the app still ships as one file, still fetches no word list at runtime, and still grades offline exactly the same way. The build is idempotent: it always starts from `tools/build/curated/`, so running it twice changes nothing.

The sources are not committed. `tools/build/cache/` is ignored and `fetch.py` puts it back.

## Word meanings

After a correct answer in Study, the app looks the word up in the [Free Dictionary API](https://dictionaryapi.dev) and shows a short definition card: the word with its phonetic, at most two meanings (part of speech) with up to two English definitions each, an example when the API provides one, and a link to the Wiktionary source. The result screen has a `Show N word meanings` button that does the same for the missed single-word questions.

This is an extra, never a requirement:

- **Only single words are looked up.** Picture words and spelling answers qualify; sentences, multi-word phrases and anything with digits or symbols are skipped.
- **Nothing is fetched unless you earn it.** The result screen loads definitions only when you click the button, and never more than five at a time.
- **It never touches your progress.** Grading, ages and the review list do not depend on it, and a lookup cannot change the save.
- **Failures are silent.** Offline, blocked, rate-limited or missing entries show nothing more than a short note, and the app behaves exactly as before. A word the API does not know is remembered as "no entry" and is never requested again; so is any other unsuccessful answer, except a rate limit, which is left uncached so it can be tried later.
- **It is cached and rate-limited.** Results are kept in a separate `els_def_cache` key (up to 160 words), read back when the page starts so a cached word costs no request, and at most twelve real requests are made per page load. `Reset` leaves that cache alone, since definitions are not progress.

Definitions come from Wiktionary via the Free Dictionary API and are licensed CC BY-SA 3.0; the attribution is printed on every definition card.

## Pictures

Picture questions (ages 1-5) show a hand-drawn style illustration instead of the system emoji. Every picture is generated offline, cut into one sprite sheet and inlined into `index.html` as a base64 WebP, so there is no picture request at runtime and the app works identically online and offline. Each of the four options keeps its emoji underneath, so nothing is ever lost:

- **The picture is decoration only** - the emoji stays in the DOM as the button's accessible name, so screen readers still read the choice, and grading still compares the option's emoji with the answer. Scoring, ages and the review list behave identically with or without pictures.
- **One image for all 150 words** - the sprite sheet is a 12 x 13 grid of 96 px cells; each option shows its word's cell through a small square window with a percentage background offset.
- **A word not in the sheet** - the option simply keeps its system emoji.

The pictures are generated once by `tools/build/pictures.py` (sources in `tools/build/cache/pictures/`, one file per word) and injected into `index.html` by `tools/build/inject_sprite.py`. The word list that fixes the sheet order is `tools/build/curated/pictures.txt` - one line per picture word, the same words the emoji bank uses.

## Confirmations and keyboard

Three actions ask before they act, all in the same small dialog: `Reset` in the top toolbar (available in every view except while a Challenge is running), `Start Over` on the certificate, and leaving a Challenge mid-paper (the answers so far are discarded, but the mistakes you already made stay in your review list). The dialog opens with focus on Cancel, the page behind it is made inert, Tab and Shift+Tab stay inside it, and Escape or a click on the backdrop cancels - focus then returns to the button you came from.

Keyboard shortcuts are deliberately few: Enter submits a typed answer in Study and in the Challenge, Escape closes the dialog. Focus moves only when the screen or the question actually changes, so re-rendering never pulls you away from the field you are typing in.

## Cover

The home screen opens on an illustration: a child reading a picture book, framed by leaves, in the same cream / terracotta / teal / gold palette as the interface. It is an AI-generated image, inlined into `index.html` as a base64 WebP data URI (600x334, about 27 KB of base64), so it costs no extra file and no request. It is decoration only: it carries an empty `alt`, it is never asked for anything, and the app works exactly the same if it is missing.

## One file, no build

Everything lives in `index.html`: inline `<style>`, then markup, then one inline `<script>`. There is no framework, no dependencies, no build step and no network traffic at runtime except one optional feature described above (word meanings), which degrades to nothing. Pictures are inlined as a sprite sheet, so they cost no request. `netlify.toml` publishes the repository root, so deployment is just that static file.

The app is never built. The word bank inside it is generated offline by `tools/build/` and then frozen into the same compact DSL it has always used, so regenerating the bank rewrites one file and nothing else.

## Run it locally

Open `index.html` in a modern browser. No server, install or build needed.

## Quality checks

The word bank is mostly generated now, so the risk is not typos but a bad pick: an answer that is a strange sense of the word, or a variant that no learner would type. `tools/qa` covers that with pytest and hypothesis.

```
pip install -r tools/qa/requirements.txt
python -m pytest tools/qa -q      # the checks
python tools/qa/report_bank.py    # per-age table of the bank: items, variants, duplicate prompts
```

The tests do not re-implement the app. `tools/qa/harness.js` extracts the script straight out of `index.html`, cuts the boot block (that one needs a real DOM) and runs the rest in a Node sandbox with a small DOM stub, so a test can only pass against the code that actually ships. The suite pins:

- **grading** - normalisation is idempotent, case and punctuation do not change an answer, contractions expand before punctuation is stripped, standalone articles are dropped, and noise differences never split a mistake counter.
- **the bank** - every stage is populated, no stage repeats a prompt, every answer and every accepted variant grades as correct, and a wrong answer still grades as wrong.
- **the index** - the mistake-key index covers the whole bank, so two questions can never collapse into one counter.
- **papers** - the length matches the stage plan, the planned number of questions comes from the learner's own stage, no question appears twice, and a picture question still pairs each picture with its own word. The suite never seeds a mistake, so it pins that a paper pulls in no stage the learner has not reached; the app itself can still put a saved mistake from a later stage into a review slot, because that mistake is kept in the review list.
- **purity** - drawing a paper never changes the bank.

It is a development tool: the app itself stays a single file, and `netlify.toml` redirects `/tools/*` to `/`, so the suite never reaches the site published on Netlify. On GitHub Pages the repository is served as it is, so the suite is readable under `/tools/qa/` there - it is only test code, never part of the app.

## Save data and reset

Progress is stored in `localStorage` under a single key, `els_state`: `currentAge`, `certName`, `graduated`, `theme` and `mistakes`. Each mistake entry stores a miss count plus a snapshot of the question; a save from an older version that stored only the number still loads, and an older save whose mistake keys were not normalised yet is repaired once at start-up: the key is rewritten to the normalised form where the bank still knows the question, and the count is always kept - a word that has left the bank is still a word you got wrong. The loader validates every field and falls back to defaults for anything malformed: mistake counts are capped at 5, and a save that says `graduated` is always read as age 18, so the header and the certificate can never contradict each other. `Reset` removes that one key, returning you to age 1 with the default theme and no certificate; `Start Over` on the certificate does the same. The definition cache (`els_def_cache`) is a separate, disposable key that is read back at start-up and survives a reset. Clearing site data works too.

## Design notes

- **Why perfect runs.** A partial score would let a learner drift upward without knowing the stage. Requiring every answer makes the age a real statement about mastery, and unlimited retries keep the rule strict without making it punishing.
- **Why the word bank is inlined.** The compact DSL strings are parsed into `wordDatabase` when the page loads, so the same questions grade identically offline, there is no API that can fail mid-session, and the file stays reproducible.
- **Why the bank is built offline.** A thousand good questions is more than anyone writes by hand, and a dictionary is a better answerer than a tired human at 2am. The sources are downloaded once, the selection is decided by rules, and the result is frozen into the DSL - so the app never depends on the network or on a source that may change, and the same inputs always give the same bank.
- **Why there is no build step.** The single file is the product constraint. Editing `index.html` and reloading is the whole workflow, which keeps the app easy to audit, host and hand around. Rebuilding the bank is a separate, optional step that writes the DSL back into the same file.
