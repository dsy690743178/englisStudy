"""Find an example sentence for every spelling answer.

A word is much easier to remember when it is seen in a sentence, so every
spelling question can carry one: a short English sentence that uses the word,
with the Chinese translation when the corpus has one.

The sentences come from the Tatoeba corpus that is downloaded with the other
sources. Nothing is asked for at runtime: the sentence is written into the
word bank, so the app reads it like everything else in the DSL.

The sentence is picked by how ordinary it is, not by being the first one that
matches: a learner meets `hat` in "The boy has a hat", not in a sentence full
of words they have never seen.
"""
from __future__ import annotations

import collections
import pathlib
import re

import sources

# A sentence that can sit under an answer without shouting at the learner.
EXAMPLE_TEXT = re.compile(r"^[A-Z][A-Za-z',.!?\- ]*[.!?]$")
EXAMPLE_WORDS = re.compile(r"^[A-Za-z][A-Za-z'\-]*$")

# The corpus is written by people, not by a teacher. These words do not belong
# under a question in a school app.
BLOCKED = {
    "fuck", "fucking", "shit", "shitty", "bitch", "bastard", "asshole",
    "cunt", "dick", "cock", "piss", "pissed", "porn", "sex", "sexy", "nude",
    "naked", "kill", "killing", "killer", "murder", "die", "died", "dead",
    "death", "weapon", "gun", "guns", "drug", "drugs", "war", "terrorist",
    "racist", "sexist", "stupid", "idiot", "hate", "hated", "crazy",
    "insane", "freak", "ugly", "fat", "nonsense", "damn", "hell",
}

MIN_WORDS = 3
MAX_WORDS = 12


def example_sentence_ok(text: str) -> bool:
    """True when a sentence is short, plain and polite enough to show."""
    text = text.strip()
    if not 15 <= len(text) <= 110:
        return False
    if not EXAMPLE_TEXT.match(text):
        return False
    if "  " in text or " ," in text or " ." in text or " '" in text:
        return False
    words = text.split()
    if not MIN_WORDS <= len(words) <= MAX_WORDS:
        return False
    for word in words:
        stripped = word.strip(",.!?")
        if not stripped:
            continue
        if not EXAMPLE_WORDS.match(stripped):
            return False
        if stripped.lower() in BLOCKED:
            return False
        if stripped.lower().startswith("http"):
            return False
    return True


def tokenize(text: str) -> "list[str]":
    """The words of a sentence, without the punctuation."""
    return [word.strip(",.!?'").lower() for word in text.split()]


class Examples:
    """A lookup from an answer to a sentence that uses it."""

    def __init__(self, cache: pathlib.Path, answers, frequency=None):
        self.frequency = frequency
        self.buckets = collections.defaultdict(list)
        self.translations = {}
        self.used = set()
        self._load(cache, answers)

    # ------------------------------------------------------------- loading

    def _load(self, cache: pathlib.Path, answers):
        """Read the corpus once, keeping only what the answers can use."""
        wanted = set()
        for answer in answers:
            for word in tokenize(answer):
                if word:
                    wanted.add(word)
        english = {}
        for sentence_id, text in sources.tatoeba_sentences(
                cache / "eng_sentences.tsv.bz2", example_sentence_ok):
            english[sentence_id] = text
        chinese = {}
        for sentence_id, text in sources.tatoeba_sentences(
                cache / "cmn_sentences.tsv.bz2", sources.chinese_sentence_ok):
            chinese[sentence_id] = text
        mapping = sources.trad_to_simp_map()
        known = sources.known_chinese_characters()
        for left, right in sources.tatoeba_links(cache / "eng-cmn_links.tsv.bz2"):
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
            self.translations.setdefault(
                left if left in english else right, prompt)
        for sentence_id, text in english.items():
            for word in set(tokenize(text)):
                if word in wanted:
                    self.buckets[word].append((sentence_id, text))

    # ------------------------------------------------------------- looking

    def find(self, answer: str) -> "tuple[str, str]":
        """The best sentence for an answer, with its Chinese translation."""
        phrase = answer.strip().lower()
        if not phrase:
            return "", ""
        words = tokenize(phrase)
        if not words:
            return "", ""
        # The rarest word of the phrase is the one that narrows the search
        # down, and a phrase has to be looked for as a whole.
        seed = min(words, key=lambda word: len(self.buckets.get(word, ())))
        best = None
        best_score = None
        for sentence_id, text in self.buckets.get(seed, ()):
            if text in self.used:
                continue
            if not re.search(r"\b" + re.escape(phrase) + r"\b", text.lower()):
                continue
            score = self._score(sentence_id, text, words)
            if best_score is None or score > best_score:
                best_score = score
                best = (sentence_id, text)
        if best is None:
            return "", ""
        self.used.add(best[1])
        return best[1], self.translations.get(best[0], "")

    def _score(self, sentence_id: str, text: str, answer_words) -> float:
        """How good a sentence is as an example."""
        words = tokenize(text)
        score = 0.0
        if self.frequency is not None:
            others = [word for word in words
                      if word not in answer_words and word.isalpha()]
            if others:
                score += sum(self.frequency.score(word) for word in others) / len(others)
        # A short sentence is a better example than a long one.
        score -= 0.35 * len(words)
        if sentence_id in self.translations:
            score += 1.0
        if text.endswith("!"):
            score -= 0.2
        if text.endswith("?"):
            score -= 1.0
        return score
