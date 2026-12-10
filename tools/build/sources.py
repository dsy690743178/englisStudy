"""Readers for the offline sources the word bank is built from.

Nothing in here runs in the app: the app only ever sees the DSL that these
readers produce, inlined into index.html at build time.
"""
from __future__ import annotations

import bz2
import collections
import csv
import gzip
import pathlib
import re

CACHE = pathlib.Path(__file__).resolve().parent / "cache"

# A usable English sentence: plain letters, digits and everyday punctuation.
ENGLISH_SENTENCE = re.compile(r"^[A-Z][A-Za-z0-9 ,.!?;:'()\-]*[.!?]$")
CHINESE_CHAR = re.compile(r"[一-鿿]")
LATIN_LETTER = re.compile(r"[A-Za-z]")

# Dictionary notes that are not words a learner would type.
GLOSS_NOISE = re.compile(
    r"(CL:|particle|prefix|suffix|classifier|abbr\.?|idiom|^see\b|etc\.|"
    r"surname|ethnic group|\bas in\b|\bfor\b.*\bexample)", re.I)

# A single English word, possibly hyphenated.
SINGLE_WORD = re.compile(r"^[a-z][a-z'\-]*[a-z]$")

# One word of an English phrase: lowercase letters only, so a name in a gloss
# (`the ten Heavenly Stems`) never becomes part of an answer.
PHRASE_WORD = re.compile(r"^[a-z][a-z'\-]*$")

# The words a dictionary uses for a person or a thing that is not written out.
# A gloss that holds one of them describes a situation instead of naming the
# word, so it is no answer: `to let sb do sth` answers `让` with `let`.
PLACEHOLDER = re.compile(r"\b(sb|sth|sb's|somebody|someone|one's|one is|one)\b")

# The words that hold a phrase together but never name anything.
GLUE_WORDS = {"and", "or", "but", "so", "then", "also", "too", "on", "of",
              "to", "for", "with", "by", "at", "from", "as", "that", "this",
              "these", "those", "it", "in", "out", "up", "down", "into",
              "onto", "than", "when", "while", "if", "not", "no", "only",
              "just", "even", "moreover", "furthermore", "besides",
              "otherwise", "anyway", "rather"}

# A translation does not start with a coordinator or a filler word: `and a
# half` and `only natural` are not answers to anything.
BAD_START = {"and", "or", "but", "so", "also", "then", "only", "just",
              "even", "too", "moreover", "furthermore", "besides",
              "otherwise", "anyway",
              # a pronoun or a negation names no word either
              "not", "no", "never", "it", "he", "she", "they", "we", "you",
              "i"}

# The dictionary writes a gloss in lower case, so a capital letter means the
# word is a name and the gloss is not an answer.
HAS_CAPITAL = re.compile(r"[A-Z]")

# A modifier that names a country or a language: the headword of the phrase is
# the word the learner writes, so `Chinese dragon` answers `龙`.
MODIFIER_WORDS = {
    "chinese", "english", "american", "british", "french", "german",
    "japanese", "korean", "russian", "spanish", "italian", "portuguese",
    "dutch", "swedish", "danish", "norwegian", "finnish", "polish",
    "greek", "latin", "arabic", "hebrew", "turkish", "thai", "vietnamese",
    "indian", "mexican", "brazilian", "australian", "canadian", "irish",
    "scottish", "welsh", "czech", "hungarian", "romanian", "ukrainian",
}

# The closed class words: the grammar of English, never the answer to a
# Chinese prompt. The open class words are left out on purpose - `only`,
# `all`, `most`, `much` and `same` are all words a learner meets early, and
# they are the answers to `只`, `所有`, `最`, `许多` and `同样`.
FUNCTION_WORDS = {
    # articles, pronouns and demonstratives
    "a", "an", "the", "i", "you", "he", "she", "it", "we", "they",
    "me", "him", "her", "us", "them", "my", "your", "his", "its",
    "our", "their", "this", "that", "these", "those", "who", "whom",
    "whose", "what", "which", "why", "how",
    # auxiliaries and the copula. A conjunction is left out on purpose: it
    # names a relation, so `因为` is `because` and `但是` is `but`. A
    # preposition is left out for the same reason: `在` is `at` and `由` is
    # `by`.
    "and", "or", "do", "does", "did", "done", "be", "is", "are", "was",
    "were", "been", "being", "have",
    "has", "had", "can", "will", "would", "should", "could", "may",
    "might", "must", "not", "no", "yes",
    # adverbs that carry no meaning of their own
    "here", "there", "now", "again", "too", "also", "even", "just",
    "still", "yet", "ever", "never", "always", "such", "own", "once",
    "twice", "else", "somewhere", "anywhere", "everywhere", "nowhere",
    "somebody", "anybody", "everybody", "nobody", "something",
    "anything", "everything", "nothing",
}

# The parts of speech a vocabulary word may answer as. A measure word, a
# conjunction, a pronoun or a preposition is grammar and makes a poor prompt.
POS_PARTS = {"N": "noun", "V": "verb", "Adj": "adj", "Adv": "adv", "Num": "noun"}

# Classifiers and affixes are grammar, not vocabulary.
GRAMMAR_PARTS = {"M", "Prefix", "Suffix"}

# The dictionary is parsed once: the readers below are called from more than
# one place and the file is large.
_GLOSSES = {}
_SIMPLIFIED = {}
_ENTRIES = {}


def open_maybe_compressed(path: pathlib.Path):
    if path.suffix == ".bz2":
        return bz2.open(path, "rt", encoding="utf-8", errors="replace")
    if path.suffix == ".gz":
        return gzip.open(path, "rt", encoding="utf-8", errors="replace")
    return path.open("r", encoding="utf-8", errors="replace")


def hsk_words():
    """Yield (level, rank, chinese, pos, pinyin) for the HSK vocabulary.

    The level and the rank come from the cleaned HSK 3.0 list, which is the
    difficulty ladder the spelling stages are built from. The reading comes
    with it, because a word can be read in more than one way and each reading
    has its own senses in the dictionary.
    """
    path = CACHE / "hsk30.csv"
    if not path.is_file():
        return
    rows = {}
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            chinese = (row.get("Simplified") or "").split("|")[0].strip()
            level = (row.get("Level") or "").strip()
            if not chinese or not level.isdigit() or not 1 <= int(level) <= 6:
                continue
            rank = int(row.get("WebNo") or 0)
            pos = row.get("POS") or ""
            pinyin = reading_of(row.get("CEDICT") or "", row.get("WebPinyin") or "")
            current = rows.get(chinese)
            if current is None or (int(level), rank) < (current[0], current[1]):
                rows[chinese] = (int(level), rank, pos, pinyin)
    for chinese, (level, rank, pos, pinyin) in rows.items():
        yield level, rank, chinese, pos, pinyin


def reading_of(cedict_field: str, fallback: str) -> str:
    """The reading of a word, taken from its dictionary headword.

    The HSK list carries the dictionary entry it was taken from, and the
    reading is written inside the brackets: `爱好[ai4 hao4]`.
    """
    match = re.search(r"\[([^\]]*)\]", cedict_field)
    if match:
        return match.group(1).strip().lower()
    return fallback.strip().lower()


def plain_reading(pinyin: str) -> str:
    """The reading without its tones, for a loose comparison."""
    return re.sub(r"[0-9]", "", pinyin).replace(" ", "").lower()


def trad_to_simp_map():
    """Map every traditional character to its simplified form.

    CC-CEDICT lists a headword in two columns, but it also lists variant
    spellings in the same shape: the row for the variant pair reads
    `么 幺 [Yao1] /surname Yao/`, which is two simplified forms of one word
    and not a traditional-to-simplified pair at all. Reading every row as a
    mapping turns `么` into `幺`, so the rows are sorted first:

    - a row whose first column also appears in the second column is a
      variant row, and the second column is the rarer spelling of a word
      that is already simplified;
    - a traditional headword is mapped to the second column spelling that
      the dictionary itself uses most often (`麼` becomes `么`, not `麽`).
    """
    if _SIMPLIFIED:
        return _SIMPLIFIED
    path = CACHE / "cedict.txt.gz"
    if not path.is_file():
        return {}
    pairs = collections.Counter()
    variant_pairs = set()
    pattern = re.compile(r"^(\S+)\s+(\S+)\s+\[[^\]]*\]\s*(/.*)$")
    with open_maybe_compressed(path) as handle:
        for line in handle:
            if line.startswith("#"):
                continue
            match = pattern.match(line.rstrip("\n"))
            if not match:
                continue
            traditional, simplified = match.group(1), match.group(2)
            if len(traditional) != 1 or len(simplified) != 1:
                continue
            if traditional == simplified:
                continue
            pairs[(traditional, simplified)] += 1
            if re.match(r"^/?(variant of|see also)", match.group(3)):
                variant_pairs.add((traditional, simplified))
    if not pairs:
        return {}
    simplified_count = collections.Counter()
    for (traditional, simplified), count in pairs.items():
        simplified_count[simplified] += count
    simplified_chars = set(simplified_count)
    traditional_keys = {item[0] for item in pairs} - simplified_chars

    mapping = {}
    for traditional in sorted(traditional_keys):
        options = [simplified for (head, simplified) in pairs if head == traditional]
        clean = [item for item in options if (traditional, item) not in variant_pairs]
        options = clean or options
        mapping[traditional] = max(options, key=lambda item: simplified_count[item])

    # A spelling the dictionary does not use is another spelling of the same
    # word: `么` and `幺` are one word, and `么` is the usual one.
    standard_chars = set(mapping.values())
    for (traditional, simplified) in pairs:
        if mapping.get(traditional) == simplified:
            continue
        if simplified in standard_chars or simplified in traditional_keys:
            continue
        mapping[simplified] = mapping.get(traditional, traditional)
    _SIMPLIFIED.update(mapping)
    return mapping


def simplify(text: str, mapping) -> str:
    """Rewrite the traditional characters of a sentence."""
    if not mapping:
        return text
    return "".join(mapping.get(char, char) for char in text)


def cedict_entries():
    """Map every simplified Chinese word to its entries, one per reading.

    A word can be read in more than one way and each reading has its own
    senses: `老朋友` is an old friend in one reading and something else
    entirely in the other. The entries are therefore kept apart, each with
    the reading it belongs to.
    """
    if _ENTRIES:
        return _ENTRIES
    path = CACHE / "cedict.txt.gz"
    if not path.is_file():
        return {}
    table = {}
    pattern = re.compile(r"^(\S+)\s+(\S+)\s+\[([^\]]*)\]\s*(/.*)$")
    with open_maybe_compressed(path) as handle:
        for line in handle:
            if line.startswith("#"):
                continue
            match = pattern.match(line.rstrip("\n"))
            if not match:
                continue
            simplified = match.group(2)
            pinyin = match.group(3).strip().lower()
            glosses = []
            for gloss in match.group(4).strip("/").split("/"):
                gloss = gloss.strip()
                if gloss:
                    glosses.append(gloss)
            if simplified and glosses:
                table.setdefault(simplified, []).append((pinyin, glosses))
    _ENTRIES.update(table)
    return table


def senses_for(chinese: str, pinyin: str, entries) -> "list[str]":
    """The glosses of the reading the vocabulary list means.

    The senses of the other readings are left out: they belong to a word
    that only sounds the same.
    """
    readings = entries.get(chinese) or []
    if not readings:
        return []
    for reading, glosses in readings:
        if reading == pinyin:
            return glosses
    plain = plain_reading(pinyin)
    for reading, glosses in readings:
        if plain_reading(reading) == plain:
            return glosses
    merged = []
    for _reading, glosses in readings:
        merged.extend(glosses)
    return merged


def cedict_glosses():
    """Map every simplified Chinese word to its CC-CEDICT gloss list.

    The gloss list is the dictionary sense order, so the first entry is the
    headword sense - the one a learner is expected to write.
    """
    if _GLOSSES:
        return _GLOSSES
    table = {}
    for chinese, readings in cedict_entries().items():
        merged = []
        for _pinyin, glosses in readings:
            merged.extend(glosses)
        table[chinese] = merged
    _GLOSSES.update(table)
    return table


def clean_candidate(text: str) -> str:
    """Turn one dictionary gloss into the English a learner would type.

    A gloss is not always one word: `全身` is `the whole body` and `半天` is
    `half of the day`, and a single word would be a wrong answer for both. A
    gloss is therefore kept as a short phrase, but only when every word of it
    is an ordinary English word - a gloss that names a person (`sb`), a
    situation (`one's strong point`) or a proper noun is no answer.
    """
    text = re.sub(r"\([^)]*\)", " ", text)
    text = re.sub(r"\[[^\]]*\]", " ", text)
    text = " ".join(text.split())
    if not text or GLOSS_NOISE.search(text):
        return ""
    if text.lower().startswith("to "):
        text = text[3:].strip()
    # `to let sb do sth` names the word in its first verb: `let`.
    match = re.match(r"^(\w+)\s+sb\b", text)
    if match:
        text = match.group(1)
    text = re.sub(r"^(a|an|the)\s+", "", text, flags=re.I).strip()
    if PLACEHOLDER.search(text) or HAS_CAPITAL.search(text):
        return ""
    words = text.lower().split()
    if not 1 <= len(words) <= 4:
        return ""
    for word in words:
        if not PHRASE_WORD.match(word):
            return ""
    if words[0] in BAD_START:
        return ""
    if len(words) == 2 and words[0] in MODIFIER_WORDS:
        return words[1]
    content = [word for word in words
               if word not in FUNCTION_WORDS and word not in GLUE_WORDS]
    if not content:
        return ""
    if len(words) == 1 and (words[0] in FUNCTION_WORDS
                            or (len(words[0]) < 3 and not words[0].isupper())):
        return ""
    return " ".join(words)


def marked_gloss(gloss: str) -> bool:
    """True when a gloss describes a restricted sense of the word.

    The dictionary marks the senses that are not the everyday ones - `(fig.)`,
    `(literary)`, `(bound form)`, `(of a contagious disease etc)` - by opening
    the gloss with a note. A learner is not going to write those, so they
    rank below the plain senses of the same word.
    """
    return gloss.strip().startswith("(")


def gloss_groups(glosses) -> "list[list[tuple]]":
    """The candidate words of every gloss, one list per gloss.

    The first gloss of an entry is the headword sense - the one a learner is
    expected to write - and the later ones are the rarer senses. Every
    candidate keeps the note its gloss opened with, if it had one. A gloss
    that offers no word keeps its place, so the number of a sense is the
    number the dictionary gave it.
    """
    groups = []
    for gloss in glosses:
        words = []
        for part in gloss.split(";"):
            word = clean_candidate(part)
            if word and word not in words:
                words.append(word)
        groups.append([(word, marked_gloss(gloss)) for word in words])
    return groups


def target_parts(pos: str) -> "list[str]":
    """The WordNet parts of speech a word may answer as.

    An empty list means the word is not tied to a part of speech - a
    conjunction or a pronoun - so no candidate gets a head start.
    """
    parts = [POS_PARTS[tag] for tag in ("N", "Num", "V", "Adj", "Adv") if tag in pos]
    # A noun is the better headword for a word that can be both.
    parts.sort(key=lambda part: 0 if part == "noun" else 1)
    return parts


def is_grammar(pos: str) -> bool:
    """True for a classifier or an affix: grammar, not a word to learn."""
    tags = [tag for tag in pos.split("/") if tag]
    return bool(tags) and all(tag in GRAMMAR_PARTS for tag in tags)


def tatoeba_sentences(path: pathlib.Path, keep):
    """Yield (id, text) for the sentences that pass `keep`."""
    with open_maybe_compressed(path) as handle:
        for line in handle:
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 3:
                continue
            text = parts[2].strip()
            if keep(text):
                yield parts[0], text


def tatoeba_links(path: pathlib.Path):
    """Yield the (id, id) pairs of the link table."""
    with open_maybe_compressed(path) as handle:
        for line in handle:
            parts = line.rstrip("\n").split("\t")
            if len(parts) >= 2:
                yield parts[0], parts[1]


def english_sentence_ok(text: str) -> bool:
    if not 25 <= len(text) <= 140:
        return False
    if not ENGLISH_SENTENCE.match(text):
        return False
    if "  " in text or " ," in text or " ." in text:
        return False
    words = text.split()
    if not 4 <= len(words) <= 18:
        return False
    if any(word.count("'") > 1 for word in words):
        return False
    return True


def chinese_sentence_ok(text: str) -> bool:
    if not 5 <= len(text) <= 30:
        return False
    if not CHINESE_CHAR.search(text):
        return False
    if LATIN_LETTER.search(text):
        return False
    if len(CHINESE_CHAR.findall(text)) < 4:
        return False
    if re.search(r"[0-9%]", text):
        return False
    return True


# The punctuation a Chinese prompt may carry, and the form it is written in.
CHINESE_PUNCTUATION = {
    ",": "，", ";": "；", ":": "：", "?": "？", "!": "！",
    "(": "（", ")": "）",
}
PUNCTUATION_CHARS = set("。？！，；：、（）《》「」…—· ")


def normalize_chinese(text: str) -> str:
    """Tidy a Chinese prompt: full width punctuation, no trailing stop.

    The sentences come from a crowd written corpus, so the punctuation is a
    mixture of half width and full width, and the sentence stops are often
    missing. The prompt is written the same way for every question.
    """
    text = text.replace("​", "").replace("­", "")
    for char, replacement in CHINESE_PUNCTUATION.items():
        text = text.replace(char, replacement)
    text = text.replace("...", "…").replace("─", "—").replace("﹣", "-")
    text = re.sub(r"\s+", "", text)
    return text.strip("。？！，；：、 ")


def known_chinese_characters() -> set:
    """Every character the dictionary knows, to spot a stray glyph.

    The corpus is written by many hands, so a prompt can carry a Japanese
    kanji or a stray symbol. Such a prompt is dropped instead of shown.
    """
    characters = set()
    for word in cedict_glosses():
        characters.update(word)
    return characters


def english_words(path: pathlib.Path):
    """Yield the words of the English corpus, for a rough frequency ranking."""
    with open_maybe_compressed(path) as handle:
        for line in handle:
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 3:
                continue
            for word in re.findall(r"[a-z']+", parts[2].lower()):
                yield word


def word_frequencies(words) -> "collections.Counter":
    counter = collections.Counter()
    for word in words:
        counter[word] += 1
    return counter


# ------------------------------------------------------------------- wordnet

WORDNET_DIR = CACHE / "nltk_data" / "corpora" / "wordnet"
WORDNET_FILES = {"noun": "data.noun", "verb": "data.verb",
                 "adj": "data.adj", "adv": "data.adv"}


class WordNet:
    """A small reader for the WordNet lemma files.

    Only two questions are asked of it: is a word a noun (or a verb), and do
    two words share a synset, i.e. are they the same sense of the same word.
    Both keep a dictionary gloss list from turning into a wrong answer.
    """

    def __init__(self):
        self.parts = {}      # part of speech -> set of lemmas
        self.synsets = {}    # lemma -> set of synset keys
        for part, filename in WORDNET_FILES.items():
            path = self._find(filename)
            if path is None:
                continue
            self.parts[part] = set()
            for key, lemmas in self._read(path):
                for lemma in lemmas:
                    self.parts[part].add(lemma)
                    self.synsets.setdefault(lemma, set()).add(key)

    @staticmethod
    def _find(filename: str):
        for folder in (CACHE, WORDNET_DIR):
            path = folder / filename
            if path.is_file():
                return path
        return None

    @staticmethod
    def _read(path: pathlib.Path):
        """Read one lemma file.

        A synset is a single line: the offset, the file number, the part of
        speech, the number of words, then that many word pairs, then the
        pointers, then the definition after the bar.
        """
        with path.open(encoding="latin-1") as handle:
            for line in handle:
                fields = line.split()
                if len(fields) < 5 or not fields[0].isdigit():
                    continue
                if fields[2] not in ("n", "v", "a", "r"):
                    continue
                try:
                    count = int(fields[3])
                except ValueError:
                    continue
                lemmas = [fields[4 + 2 * index].lower()
                          for index in range(count) if 4 + 2 * index < len(fields)]
                yield fields[0] + ":" + fields[2], lemmas

    def has(self, word: str, part: str) -> bool:
        return word.lower() in self.parts.get(part, ())

    def any_part(self, word: str) -> bool:
        return word.lower() in self.synsets

    def same_sense(self, first: str, second: str) -> bool:
        left = self.synsets.get(first.lower())
        right = self.synsets.get(second.lower())
        if not left or not right:
            return False
        return bool(left & right)
