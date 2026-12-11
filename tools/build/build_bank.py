"""Build the word bank from the offline sources and inline it into index.html.

    python tools/build/build_bank.py --report    # preview only, changes nothing
    python tools/build/build_bank.py --inject    # rewrite the word data in index.html

The pipeline is build-time only. The app never fetches a word list; it parses
the DSL that this script writes into index.html.

How the bank is put together
-----------------------------
- The hand written entries stay the anchor of every stage: they carry the theme
  (greetings, school, food, weather, places, adjectives, abstract nouns) and
  they are never dropped.
- The generated entries fill the rest of the stage. Spelling stages are ordered
  by HSK level and rank, so stage 6 holds the common words and stage 12 the rarer
  ones. Translation stages are ordered by how hard the English is to write:
  word count, subordinate clauses and commas.
- Every English answer may appear once in the whole bank: the mistake counter
  is keyed by the normalised answer, so a repeated answer would collapse two
  questions into one counter.
"""
from __future__ import annotations

import argparse
import collections
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import sources  # noqa: E402
import examples  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[2]
INDEX = ROOT / "index.html"
CACHE = sources.CACHE

SPELL_STAGES = [6, 7, 8, 9, 10, 11, 12]
SENT_STAGES = [13, 14, 15, 16, 17, 18]
SPELL_PER_STAGE = 280
SENT_PER_STAGE = 120

MAX_ACCEPTS = 2
SENT_ACCEPTS = 3

SUBORDINATORS = {
    "if", "when", "while", "because", "although", "though", "unless", "since",
    "after", "before", "whether", "whereas", "as", "once", "until", "so",
}
CONDITIONALS = {"would", "could", "should", "might", "had"}

DSL_SEPARATORS = re.compile(r"[|~;]")

# The app grades on the normalised answer, so the build has to see the same
# key: two answers that normalise the same would share one mistake counter.
CONTRACTIONS = [
    (re.compile(r"\bcan't\b"), "cannot"),
    (re.compile(r"\bwon't\b"), "will not"),
    (re.compile(r"\bshan't\b"), "shall not"),
    (re.compile(r"\b(\w+)n't\b"), r"\1 not"),
    (re.compile(r"\b(\w+)'re\b"), r"\1 are"),
    (re.compile(r"\b(\w+)'ve\b"), r"\1 have"),
    (re.compile(r"\b(\w+)'ll\b"), r"\1 will"),
    (re.compile(r"\b(\w+)'m\b"), r"\1 am"),
    (re.compile(r"\blet's\b"), "let us"),
    (re.compile(r"\b(i|it|he|she|that|what|there|here|who)'s\b"), r"\1 is"),
    (re.compile(r"\b(i|you|he|she|we|they|it)'d better\b"), r"\1 had better"),
    (re.compile(r"\b(i|you|he|she|we|they|it)'d rather\b"), r"\1 would rather"),
    (re.compile(r"\b(i|you|he|she|we|they|it)'d\b"), r"\1 would"),
]


def normalize_answer(value: str) -> str:
    """The normalisation the app applies before it compares an answer."""
    text = str(value or "").strip().lower()
    for char in "’‘`´":
        text = text.replace(char, "'")
    for pattern, replacement in CONTRACTIONS:
        text = pattern.sub(replacement, text)
    text = re.sub(r"[.,!?;:'\"“”。，！？；：]", "", text)
    text = re.sub(r"\b(a|an|the)\b", "", text)
    return re.sub(r"\s+", " ", text).strip()


# ---------------------------------------------------------------- frequency


class Frequency:
    """Word frequency, used to order the spelling stages."""

    def __init__(self):
        self.zipf = None
        self.counter = None
        try:
            from wordfreq import zipf_frequency
            self.zipf = zipf_frequency
        except ImportError:
            self.counter = sources.word_frequencies(
                sources.english_words(CACHE / "eng_sentences.tsv.bz2"))

    def score(self, word: str) -> float:
        if self.zipf is not None:
            return float(self.zipf(word, "en"))
        return float(self.counter.get(word, 0))

    def score_text(self, text: str) -> float:
        """The frequency of a phrase: its rarest word decides.

        A phrase is only as ordinary as the least ordinary word in it, so
        `half of the day` is as common as `half` is, not as common as `of`
        is, and `reach by stretching out` is as rare as `stretching` is.
        """
        words = content_words(text) or text.split()
        if not words:
            return 0.0
        return min(self.score(word) for word in words)


# ------------------------------------------------------------------ curated


CURATED = pathlib.Path(__file__).resolve().parent / "curated"


def read_curated(name: str) -> "dict[int, list[tuple]]":
    """Read the hand written entries of one question type.

    They live in their own files, not in `index.html`, so a build always
    starts from the same material: the generated block in `index.html` is
    output, and reading it back as input would make every build grow.
    """
    path = CURATED / ("%s.txt" % name)
    stages: "dict[int, list[tuple]]" = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        stage, _, value = line.partition(":")
        entries = []
        for item in value.split(";"):
            item = item.strip()
            if not item:
                continue
            zh, _, answers = item.partition("|")
            parts = answers.split("~")
            entries.append((zh.strip(), parts[0].strip(), [p.strip() for p in parts[1:] if p.strip()]))
        stages[int(stage)] = entries
    return stages


def clean(text: str) -> str:
    """Remove the characters the DSL would read as structure."""
    return DSL_SEPARATORS.sub(" ", text).replace("\\", " ").strip()


# ----------------------------------------------------------------- spelling


POS_BONUS = 0.4
SENSE_STEP = 0.6
MAX_SENSES = 8
# A word the dictionary knows is a better answer than a word it does not
# know: `schoolbag` is in no dictionary of English, but it is the word a
# learner writes for `书包`.
KNOWN_BONUS = 0.15
# A phrase is a weaker answer than a word: a learner writes `find`, not
# `try to find`.
PHRASE_PENALTY = 0.4
# A sense the dictionary marks is a restricted one - `(fig.)`, `(literary)`,
# `(bound form)` - and a learner is not going to write it.
MARKED_PENALTY = 0.5
# Two answers that are about as common are told apart by their length: the
# learner writes `find`, not `try to find`.
TIE = 0.35
# A neighbour sense is only accepted as another spelling of the answer when
# the word is a common one: `奶` is `milk` as well as `breast`, but `吃` is
# not `destroy`.
ACCEPT_ZIPF = 4.3
ACCEPT_DISTANCE = 3
# An accepted phrase names the answer in two words at most, and every word
# of it is an ordinary one.
ACCEPT_WORDS = 2
ACCEPT_MIN = 4.0


def content_words(text: str) -> "list[str]":
    """The words of an answer that carry its meaning."""
    return [word for word in text.split()
            if word not in sources.FUNCTION_WORDS and word not in sources.GLUE_WORDS]


def same_sense(wordnet, first: str, second: str) -> bool:
    """True when two answers name the same thing.

    Two words that share a WordNet sense are the same word; two phrases are
    the same when one of their content words is: `make clear` and `make known`
    are the same answer, `whole body` and `whole day` are not.
    """
    left = content_words(first)
    right = content_words(second)
    for one in left:
        for two in right:
            if one != two and wordnet.same_sense(one, two):
                return True
    return False


def choose_answer(groups, pos: str, wordnet, frequency: Frequency):
    """Pick the word a learner is expected to write for a Chinese prompt.

    The dictionary lists the senses of a word in the order it prefers them,
    so the first sense is the headword one - `龙` is `dragon`, not the
    emperor. But a headword sense can also be the dated one - `打印` used to
    mean stamping a seal, not printing a page - so every later sense costs a
    little, and what is left is the commonest word among the senses that
    are still close enough to the headword.

    The part of speech the vocabulary list gives is a head start, not a
    filter: `所有` is tagged as an adjective but its word is `all`, which the
    lexicon does not know as an adjective either.
    """
    parts = sources.target_parts(pos)
    scored = []
    for index, group in enumerate(groups[:MAX_SENSES]):
        for candidate, marked in group:
            words = candidate.split()
            score = frequency.score_text(candidate) - SENSE_STEP * index
            if len(words) > 1:
                score -= PHRASE_PENALTY
            if marked:
                score -= MARKED_PENALTY
            if parts and any(wordnet.has(word, part) for word in words for part in parts):
                score += POS_BONUS
            if any(wordnet.any_part(word) for word in words):
                score += KNOWN_BONUS
            scored.append((score, len(words), candidate, index))
    if not scored:
        return None, None
    best = max(item[0] for item in scored)
    close = [item for item in scored if item[0] >= best - TIE]
    # Between two answers that are about as common the shorter one wins, but
    # only when it is not a later sense: the dictionary lists the senses in
    # the order it prefers them.
    shortest = min(item[1] for item in close)
    candidates = [item for item in close if item[1] == shortest]
    pick = min(candidates, key=lambda item: (item[3], -item[0]))
    return pick[2], pick[3]


def build_spelling(frequency: Frequency, wordnet, used_answers: set, used_prompts: set):
    """Return {stage: [(zh, answer, accepts)]} for the spelling stages.

    The source is the HSK 3.0 vocabulary - the words a learner meets first,
    ordered by level - and CC-CEDICT supplies the English. The ladder comes
    from the vocabulary list, the wording from the dictionary.
    """
    entries = sources.cedict_entries()
    rows = {}
    for level, rank, chinese, pos, pinyin in sources.hsk_words():
        rows[chinese] = (level, rank, pos, pinyin)

    pool = []
    seen_answers = set()
    for chinese, (level, rank, pos, pinyin) in sorted(rows.items(), key=lambda item: (item[1][0], item[1][1], item[0])):
        if chinese in used_prompts:
            continue
        if sources.is_grammar(pos):
            continue
        glosses = sources.senses_for(chinese, pinyin, entries)
        if not glosses:
            continue
        groups = sources.gloss_groups(glosses)
        candidates = [word for group in groups for word in group]
        if not candidates:
            continue
        answer, sense = choose_answer(groups, pos, wordnet, frequency)
        if not answer:
            continue
        key = normalize_answer(answer)
        if key in used_answers or key in seen_answers:
            continue
        accepts = []
        taken = {key}
        for index, group in enumerate(groups):
            for candidate, marked in group:
                variant = normalize_answer(candidate)
                if variant in taken:
                    continue
                if marked:
                    continue
                if same_sense(wordnet, candidate, answer):
                    taken.add(variant)
                    accepts.append(candidate)
                    continue
                near = abs(index - sense) <= ACCEPT_DISTANCE
                if not near or frequency.score_text(candidate) < ACCEPT_ZIPF:
                    continue
                words = content_words(candidate)
                if len(words) > ACCEPT_WORDS:
                    continue
                if any(frequency.score(word) < ACCEPT_MIN for word in words):
                    continue
                taken.add(variant)
                accepts.append(candidate)
        seen_answers.add(key)
        pool.append((level, rank, chinese, answer, accepts[:MAX_ACCEPTS]))

    per_stage = min(SPELL_PER_STAGE, len(pool) // len(SPELL_STAGES))
    stages = {}
    for index, stage in enumerate(SPELL_STAGES):
        chunk = pool[index * per_stage:(index + 1) * per_stage]
        stages[stage] = [(zh, answer, accepts) for _, _, zh, answer, accepts in chunk]
        for _, _, _, answer, _ in chunk:
            used_answers.add(normalize_answer(answer))
        for _, _, zh, _, _ in chunk:
            used_prompts.add(zh)
    return stages, len(pool), per_stage


# ---------------------------------------------------------------- sentences


def complexity(text: str) -> int:
    words = [word.strip(",.!?;:'()").lower() for word in text.split()]
    score = len(words)
    score += 3 * sum(1 for word in words if word in SUBORDINATORS)
    score += 2 * text.count(",")
    score += 2 * sum(1 for word in words if word in CONDITIONALS)
    if re.search(r"\b(was|were|been|being)\b", text.lower()):
        score += 2
    return score


def naturalness(text: str, frequency: Frequency) -> float:
    """How ordinary the wording is: common words make a better fixed answer."""
    words = [word.strip(",.!?;:'()").lower() for word in text.split()]
    if not words:
        return 0.0
    return sum(frequency.score(word) for word in words) / len(words)


def plain_sentence(text: str, frequency: Frequency) -> bool:
    """True when the sentence names nobody.

    A learner cannot guess a name, so a sentence with a proper noun in it is
    not a fair question to answer from a Chinese prompt.
    """
    for index, word in enumerate(text.split()):
        stripped = word.strip(",.!?;:\"'")
        if not stripped:
            continue
        if not stripped[0].isupper():
            continue
        if index > 0:
            return False
        if stripped != "I" and frequency.score(stripped) == 0:
            return False
    return True


def build_sentences(frequency: Frequency, used_answers: set, used_prompts: set):
    """Return {stage: [(zh, answer, accepts)]} for the translation stages."""
    english = dict(sources.tatoeba_sentences(
        CACHE / "eng_sentences.tsv.bz2", sources.english_sentence_ok))
    chinese = dict(sources.tatoeba_sentences(
        CACHE / "cmn_sentences.tsv.bz2", sources.chinese_sentence_ok))
    mapping = sources.trad_to_simp_map()
    known = sources.known_chinese_characters()

    groups: "dict[str, list[str]]" = collections.defaultdict(list)
    for left, right in sources.tatoeba_links(CACHE / "eng-cmn_links.tsv.bz2"):
        if left in english and right in chinese:
            prompt = sources.simplify(chinese[right], mapping)
        elif left in chinese and right in english:
            prompt = sources.simplify(chinese[left], mapping)
        else:
            continue
        prompt = sources.normalize_chinese(prompt)
        if not sources.chinese_sentence_ok(prompt):
            continue
        if any(char not in known and char not in sources.PUNCTUATION_CHARS
               for char in prompt):
            continue
        groups[prompt].append(english[left])

    candidates = []
    seen_answers = set()
    for zh, translations in groups.items():
        if zh in used_prompts:
            continue
        unique = []
        for text in translations:
            if text not in unique:
                unique.append(text)
        if not unique:
            continue
        ranked = sorted(unique, key=lambda text: (-naturalness(text, frequency), text))
        answer = ranked[0]
        if not plain_sentence(answer, frequency):
            continue
        key = normalize_answer(answer)
        if not key or key in used_answers or key in seen_answers:
            continue
        accepts = [text for text in ranked[1:]
                   if normalize_answer(text) != key and normalize_answer(text) not in used_answers
                   and plain_sentence(text, frequency)]
        seen_answers.add(key)
        candidates.append((complexity(answer), zh, answer, accepts[:SENT_ACCEPTS]))

    # Every stage takes its own slice of the difficulty range, so the paper
    # gets harder from one stage to the next instead of only inside a stage.
    candidates.sort(key=lambda item: (item[0], item[1]))
    stages = {}
    band = len(candidates) // len(SENT_STAGES)
    for index, stage in enumerate(SENT_STAGES):
        chunk = candidates[index * band:(index + 1) * band]
        chunk.sort(key=lambda item: (-naturalness(item[2], frequency), item[1]))
        chunk = chunk[:SENT_PER_STAGE]
        stages[stage] = [(zh, answer, accepts) for _, zh, answer, accepts in chunk]
        for _, _, answer, _ in chunk:
            used_answers.add(normalize_answer(answer))
        for _, zh, _, _ in chunk:
            used_prompts.add(zh)
    return stages


# ------------------------------------------------------------------ output


def attach_examples(stages: "dict[int, list]", frequency: Frequency):
    """Give every spelling question a sentence that uses its answer."""
    answers = []
    for stage in sorted(stages):
        for entry in stages[stage]:
            answers.append(entry[1])
    finder = examples.Examples(CACHE, answers, frequency)
    found = 0
    for stage in sorted(stages):
        entries = []
        for entry in stages[stage]:
            sentence, translation = finder.find(entry[1])
            if sentence:
                found += 1
            entries.append((entry[0], entry[1], entry[2], sentence, translation))
        stages[stage] = entries
    print("example sentences: %d of %d" % (found, len(answers)))
    return stages


def render_stage(entries) -> str:
    parts = []
    for entry in entries:
        zh, answer, accepts = entry[0], entry[1], entry[2]
        example = entry[3] if len(entry) > 3 else ""
        example_zh = entry[4] if len(entry) > 4 else ""
        zh = clean(zh)
        answer = clean(answer)
        alternatives = [clean(item) for item in accepts]
        alternatives = [item for item in alternatives if item and item.lower() != answer.lower()]
        text = zh + "|" + "~".join([answer] + alternatives)
        if example or example_zh:
            text += "|" + clean(example) + "|" + clean(example_zh)
        parts.append(text)
    return ";".join(parts)


def render_block(name: str, stages: "dict[int, list]") -> str:
    lines = ["  var %s = {" % name]
    ordered = sorted(stages)
    for position, stage in enumerate(ordered):
        tail = "" if position == len(ordered) - 1 else ","
        lines.append("    %d: \"%s\"%s" % (
            stage, render_stage(stages[stage]).replace('"', '\\"'), tail))
    lines.append("  };")
    return "\n".join(lines) + "\n"


def inject(html: str, spell: "dict[int, list]", sentences: "dict[int, list]") -> str:
    for name, stages in (("SPELL_DSL", spell), ("SENTENCE_DSL", sentences)):
        pattern = re.compile(r"  var %s = \{.*?\n  \};\n" % name, re.S)
        if not pattern.search(html):
            raise SystemExit("could not find %s in index.html" % name)
        html = pattern.sub(lambda _match: render_block(name, stages), html, count=1)
    return html


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", action="store_true", help="print what would change")
    parser.add_argument("--inject", action="store_true", help="write the new bank into index.html")
    parser.add_argument("--sample", type=int, default=0, help="print N entries per stage")
    args = parser.parse_args()
    if not args.report and not args.inject:
        parser.error("choose --report or --inject")

    html = INDEX.read_text(encoding="utf-8")
    curated_spell = read_curated("spell")
    curated_sentences = read_curated("sentences")

    used_answers = set()
    used_prompts = set()
    for entries in list(curated_spell.values()) + list(curated_sentences.values()):
        for zh, answer, accepts in entries:
            used_answers.add(normalize_answer(answer))
            used_prompts.add(zh)
            for variant in accepts:
                used_answers.add(normalize_answer(variant))

    frequency = Frequency()
    print("frequency source: %s" % ("wordfreq" if frequency.zipf else "tatoeba corpus"))
    wordnet = sources.WordNet()
    print("wordnet lemmas: %s" % (sum(len(part) for part in wordnet.parts.values()) or "not available"))

    spell, pool_size, per_stage = build_spelling(frequency, wordnet, used_answers, used_prompts)
    print("spelling pool: %s entries, %s per stage" % (pool_size, per_stage))

    hsk_levels = {chinese: level for level, _rank, chinese, _pos, _pinyin in sources.hsk_words()}
    previous_band = None
    bands = []
    for stage in SPELL_STAGES:
        levels = [hsk_levels[zh] for zh, _answer, _accepts in spell[stage] if zh in hsk_levels]
        if not levels:
            raise SystemExit("spelling stage %d has no HSK-graded entries" % stage)
        band = (min(levels), max(levels))
        if previous_band and (band[0] < previous_band[0] or band[1] < previous_band[1]):
            raise SystemExit("spelling difficulty moves backwards at stage %d" % stage)
        previous_band = band
        bands.append("%d:HSK%d-%d" % (stage, band[0], band[1]))
    print("spelling HSK bands: %s" % ", ".join(bands))

    sentences = build_sentences(frequency, used_answers, used_prompts)

    for stage in SPELL_STAGES:
        spell[stage] = curated_spell.get(stage, []) + spell[stage]
    for stage in SENT_STAGES:
        sentences[stage] = curated_sentences.get(stage, []) + sentences[stage]

    spell = attach_examples(spell, frequency)

    for name, stages in (("spelling", spell), ("sentences", sentences)):
        for stage in sorted(stages):
            print("%-9s stage %-3d %4d entries" % (name, stage, len(stages[stage])))

    if args.sample:
        for name, stages in (("spelling", spell), ("sentences", sentences)):
            for stage in sorted(stages):
                print("--- %s stage %d" % (name, stage))
                for zh, answer, accepts in stages[stage][:args.sample]:
                    print("    %s -> %s%s" % (zh, answer, (" ~ " + " ~ ".join(accepts)) if accepts else ""))

    if args.inject:
        updated = inject(html, spell, sentences)
        INDEX.write_text(updated, encoding="utf-8")
        print("index.html updated (%d bytes)" % len(updated.encode("utf-8")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
