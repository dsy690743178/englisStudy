"""Build the built-in definition library from ECDICT.

    python tools/build/build_dict.py --report    # preview what would change
    python tools/build/build_dict.py --inject    # rewrite LOCAL_DICT_DSL in index.html and lookup.html

The app shows a definition card after a correct Study answer and offers a free
word lookup. The online path (https://api.dictionaryapi.dev) is unstable from
mainland China and its coverage has holes - a lookup of `look` comes back 404 -
so the words a learner is most likely to ask for are pre-extracted from ECDICT
at build time and frozen into the app: every word the bank can look up (emoji
words and single-word spelling answers) plus the most frequent English words. A
lookup hits the built-in library first and costs no request; the online path
stays behind it as a fallback for words the library does not know. The same
block is written into both pages that look words up - index.html and
lookup.html - so the two can never disagree.

ECDICT (https://github.com/skywind3000/ECDICT, MIT) is fetched with
    python tools/build/fetch.py --with-ecdict
into tools/build/cache/ecdict.csv. Nothing in tools/build/cache is committed.

The output is one entry per covered word:
    word|phonetic|pos|simple english definition|chinese translation|exam tags|collocations|example|example translation
Optional fields are omitted when unavailable. `~` never appears inside a field
because the build strips it (and `;`, `|`) from the text, so the runtime parser
can split safely. Collocations are human-curated; examples come from Tatoeba.
"""
from __future__ import annotations

import argparse
import csv
import pathlib
import re
import sys

import examples

# The phonetics carry IPA characters that a Windows console cannot print in its
# default code page; the build itself must never die on a print.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(errors="replace")

BUILD = pathlib.Path(__file__).resolve().parent
CACHE = BUILD / "cache"
INDEX = BUILD.parent.parent / "index.html"
LOOKUP = BUILD.parent.parent / "lookup.html"

# Display priority for the ECDICT exam tags; only the first few are kept.
TAG_ORDER = ["zk", "gk", "cet4", "cet6", "ky", "toefl", "ielts", "gre"]
TAG_MAX = 4
EN_MAX = 160
ZH_MAX = 64
# Curated Chinese glosses. ECDICT opens many common words with a rare or
# specialist noun sense (save -> "救球", give -> "弹性", old -> "往昔") or
# lists the word's POS in a different order than a learner meets it. When a
# gloss is rewritten here the English side comes from curated/simple_definitions.txt
# (every overridden word has a row there), so the two sides always match.
TRANSLATION_OVERRIDES = {
    "alternative": "可供选择的, 替代的; 两者择一, 替代选择",
    "automatic": "自动的, 机械的, 无意识的",
    "bear": "熊; 承受, 忍受, 生育",
    "beat": "打, 敲, 击败; 跳动; 节拍",
    "blueberries": "蓝莓",
    "calm": "平静的, 冷静的, 镇静的",
    "can": "能, 会, 可以; 罐头, 金属罐",
    "carry": "携带, 搬运, 拿, 提, 运送",
    "circumstances": "情况, 环境, 境况",
    "close": "关闭, 关上, 结束; 近的, 亲密的",
    "complex": "复杂的, 难懂的; 综合体, 情结",
    "concentrate": "集中, 专心, 浓缩",
    "cook": "烹饪, 做饭; 厨师",
    "cope": "应付, 处理",
    "copy": "抄写, 复制, 复印; 副本, 复制品",
    "cordial": "热忱的, 诚恳的, 友好的",
    "cross": "穿过, 越过, 横渡; 十字形, 十字架",
    "dare": "敢, 敢于",
    "day-to-day": "日常的, 每天的",
    "dear": "亲爱的, 心爱的, 珍贵的",
    "download": "下载",
    "draw": "画, 绘制; 拉, 拖, 吸引",
    "drink": "喝, 饮; 饮料, 酒",
    "eastern": "东方的, 向东的, 东部的",
    "elect": "选举, 推选, 推举; 当选的",
    "entire": "整个的, 全部的, 完全的",
    "equal": "相等的, 平等的, 胜任的; 等于, 比得上",
    "essential": "必要的, 本质的, 基本的; 要素, 要点",
    "express": "表达, 表示; 特快的, 快速的; 快车, 快递",
    "fair": "公平的, 公正的; 集市, 展览会",
    "fat": "胖的, 肥的; 脂肪",
    "fine": "好的, 美好的, 晴朗的; 细小的, 精细的; 罚款",
    "finish": "完成, 结束, 终结; 最后阶段",
    "firm": "坚固的, 坚定的; 公司, 商号",
    "full": "充满的, 完全的, 完整的, 满的",
    "give": "给, 授予, 供给, 提供",
    "good": "好的, 优良的, 善良的; 好处, 利益",
    "goods": "商品, 货物",
    "grapes": "葡萄",
    "grow": "生长, 成长, 种植, 增长",
    "guide": "引导, 带领, 指导; 导游, 指南",
    "handle": "处理, 办理, 操作; 把手, 柄",
    "haven't": "没有（have not）",
    "high": "高的, 高级的, 高度的; 在高处",
    "hold": "握住, 拿, 举行, 保持, 容纳; 控制",
    "implement": "实行, 实施, 执行; 工具, 器具",
    "independent": "独立的, 自主的, 无党派的",
    "infinite": "无限的, 无穷的, 极大的",
    "initial": "最初的, 开始的; 首字母",
    "just": "刚刚, 正好, 仅仅, 只是; 公正的, 正直的",
    "keep": "保持, 保存, 遵守, 保留, 继续; 生计",
    "kind": "种类, 类别; 友好的, 亲切的",
    "launch": "发射, 发起, 开展, 推出; 下水",
    "leading": "领导的, 主要的, 领先的",
    "lean": "瘦的, 贫乏的; 倾斜, 倚靠",
    "leave": "离开, 留下, 遗忘; 许可, 休假",
    "like": "喜欢, 喜爱; 像, 相似的",
    "live": "生活, 居住; 活的, 现场直播的",
    "low": "低的, 矮的, 低级的; 低地, 低点",
    "lower": "降低, 放低, 减弱; 较低的, 下级的",
    "manage": "管理, 设法做到, 处理",
    "many": "许多的, 大量的",
    "may": "可以, 可能, 也许; 五月",
    "medical": "医学的, 医疗的, 内科的",
    "meet": "遇见, 见面, 满足; 集会",
    "might": "可能, 也许; 力量, 权力",
    "minor": "较小的, 次要的, 轻微的, 未成年的",
    "more": "更多的, 更大的; 更, 更加",
    "multiple": "多个的, 多重的, 多种的; 倍数",
    "narrow": "狭窄的, 勉强的; 变窄, 缩小",
    "noble": "高尚的, 高贵的; 贵族",
    "objective": "客观的; 目标, 目的",
    "official": "官方的, 正式的, 公务的; 官员",
    "old": "老的, 旧的, 古老的, 年长的; 以前的",
    "online": "在线的, 联网的, 线上的",
    "open": "开着的, 开放的, 敞开的; 打开, 开放, 开始",
    "pale": "苍白的, 暗淡的, 无力的",
    "pass": "经过, 通过, 度过, 传递, 及格; 通行证",
    "patient": "有耐心的; 病人",
    "pay": "支付, 付款, 付钱; 工资, 薪水",
    "perfect": "完美的, 完好的, 理想的",
    "pour": "倒, 灌, 倾泻, 涌出",
    "provided": "倘若, 只要; 提供的",
    "raise": "举起, 抬高, 提高, 提出, 筹集, 抚养",
    "reach": "到达, 抵达, 达到, 伸出; 范围",
    "reject": "拒绝, 驳回, 抵制",
    "retire": "退休, 退役, 引退, 撤退",
    "right": "正确的, 对的; 右边, 右侧; 权利, 正义",
    "safe": "安全的, 平安的; 保险箱",
    "save": "救, 挽救, 储蓄, 保存, 节省",
    "separate": "分开, 分离, 区分; 单独的, 分开的",
    "set": "设置, 放置, 规定, 确定; 一套, 一组",
    "shine": "发光, 照耀, 闪耀",
    "slight": "轻微的, 微小的, 纤细的",
    "socks": "短袜, 袜子",
    "southern": "南方的, 南部的, 向南的",
    "specific": "具体的, 明确的, 特定的; 特效药",
    "stable": "稳定的, 稳固的; 马房",
    "start": "开始, 出发, 启动; 开端",
    "stick": "粘贴, 粘住, 刺入; 棍, 棒",
    "still": "仍然, 还, 依然; 静止的, 平静的",
    "stop": "停止, 停下, 阻止, 车站, 停留",
    "straight": "直的, 笔直的; 直接地, 直线",
    "substantial": "实质的, 大量的, 结实的, 重要的",
    "takeout": "外卖, 外带食物",
    "tap": "轻拍, 轻敲, 利用; 水龙头",
    "tough": "强硬的, 艰苦的, 坚韧的, 粗暴的",
    "tram": "有轨电车, 电车轨道",
    "urgh": "（表示烦躁、不快）",
    "value": "价值, 价格; 重视, 珍视, 估价",
    "very": "非常, 很; 正是的, 恰好的",
    "well": "好, 很好地, 妥善地; 井",
    "wet": "湿的, 潮湿的, 下雨的",
    "will": "将, 会, 愿意; 意志, 决心, 遗嘱",
    "yield": "出产, 产生, 屈服, 让步; 产量",
}

# The most frequent English words are frozen in as well, so the lookup page
# answers a common word offline instead of leaning on an upstream that has
# holes. This rank window adds about 12,000 entries (roughly 1.2 MB raw); bank
# words are always included even when ECDICT gives them no frequency rank.
HIGH_FREQ_COUNT = 12000

WORD_RE = re.compile(r"[a-z'-]+")

LOCAL_BLOCK = re.compile(r'  var LOCAL_DICT_DSL = ".*?";\n', re.S)

# ECDICT writes one line per sense: a translation opens with "vt. 放弃, 抛弃" or
# "pl. 议程" (sometimes with a "[domain]" tag), a WordNet definition with
# "n. ..." / "s. ..." or the dotless "n ..." / "s ...". Only the n / v / a /
# adv families both sides share can be matched, so a Chinese line and an
# English line are chosen for the same sense instead of whichever came first.
POS_FAMILY = {
    "n": "n", "pl": "n",
    "v": "v", "vt": "v", "vi": "v", "aux": "v",
    "a": "a", "adj": "a", "s": "a",
    "adv": "r", "r": "r",
}
POS_TAGS = {
    "n", "v", "vt", "vi", "a", "adj", "adv", "ad", "s", "r", "prep", "conj",
    "pron", "det", "num", "int", "interj", "art", "aux", "abbr", "pl", "pref",
    "suf", "imp", "obj", "dat",
}
TAG_HEAD = re.compile(r"^([a-z]{1,6})\.\s*", re.I)
DOTLESS_HEAD = re.compile(r"^([nvsra])\s+")
DOMAIN_HEAD = re.compile(r"^\[[^\]]+\]\s*")
# "越橘的一种( blueberry的复数形式 )" / "存在, 生物, be的现在分词"
INFLECT_PAREN = re.compile(r"[（(][^（）()]*的(?:复数|过去式|过去分词|现在分词|第三人称)[^（）()]*[）)]")
INFLECT_TAIL = re.compile(r"[\s,，;；]+[A-Za-z][A-Za-z'-]*的(?:复数|过去式|过去分词|现在分词|第三人称)[^,，;；]*$")
# WordNet's first definition line is often a person or place name sense, or a
# pointer to a variant spelling ("Alt. of Amongst"): skip it when another line
# describes the word itself. A pointer is detected on the raw line before the
# POS prefix is peeled, because `pl. of Myself` must not turn into `of Myself`.
EN_POINTER = re.compile(r"^(?:Alt\.|pl\.|imp\.)\s+of\b|^See\s")
INLINE_POS = re.compile(
    r"(^|[；;，,/]\s*)(?:n|v|vt|vi|a|adj|adv|prep|pron|conj|interj|int|aux|num|"
    r"abbr|art|pl|pref)\.\s*")
CJK = re.compile(r"[\u4e00-\u9fff]")
EN_YEARS = re.compile(r"\((?:1[0-9]{3}|20[0-9]{2})\s*[-–]\s*(?:1[0-9]{3}|20[0-9]{2})\)|\(born\s+(?:in\s+)?\d{4}\)|\(died\s+")
EN_PERSON = re.compile(
    r"\b(?:United States|American|British|English|Scottish|Irish|French|German|"
    r"Italian|Greek|Roman)\b.*\b(?:born|author|writer|novelist|poet|politician|"
    r"president|statesman|philosopher|physicist|scientist|general|soldier|"
    r"king|queen|actor|actress|composer|painter|playwright|patriot|leader|"
    r"singer|explorer|jurist|naturalist|anthropologist|aviator|comedian|"
    r"bishop|cleric)\b", re.I)
EN_PLACE = re.compile(
    r"^(?:a (?:town|city|village) (?:in|on|near|of)\b|"
    r"a river (?:in|on|of)\b|"
    r"a port (?:city )?(?:in|on|of)\b|"
    r"a (?:state|country|republic|kingdom|county|island) in\b(?!\s+which)|"
    r"a (?:country|republic|kingdom|county|island) (?:on|of)\b|"
    r"capital of\b)")


def parse_lookup_words(html: str) -> "dict[str, str]":
    """The words the app would look up online, with the question type that owns them.

    This mirrors definitionWord() in the app: emoji questions look up their word,
    spelling and meaning questions their answer; only single words of [a-z'-]
    qualify, so phrases like "the whole body" and anything with digits are left out.
    """
    def dsl_values(name: str) -> "list[str]":
        match = re.search(r"  var %s = \{(.*?)\n  \};" % name, html, re.S)
        if not match:
            raise SystemExit("could not find %s in index.html" % name)
        return [re.search(r'"(.*)"', line).group(1)
                for line in match.group(1).splitlines()
                if re.search(r'"(.*)"', line)]

    words: "dict[str, str]" = {}
    for stage in dsl_values("EMOJI_DSL"):
        for entry in stage.split(";"):
            entry = entry.strip()
            bar = entry.find("|")
            if bar < 1:
                continue
            words.setdefault(entry[:bar].strip().lower(), "emoji")
    for stage in dsl_values("SPELL_DSL"):
        for entry in stage.split(";"):
            parts = entry.strip().split("|")
            if len(parts) < 2:
                continue
            answer = parts[1].split("~")[0].strip().lower()
            words.setdefault(answer, "spell")
    for stage in dsl_values("EXAM_DSL"):
        for entry in stage.split(";"):
            word = entry.split("|")[0].strip().lower()
            if word:
                words.setdefault(word, "meaning")
    return {word: kind for word, kind in words.items() if re.fullmatch(r"[a-z'-]+", word)}


def best_rank(row: dict) -> int:
    """ECDICT carries two frequency orders (frq, bnc); the better rank wins."""
    best = 0
    for key in ("frq", "bnc"):
        try:
            value = int(str(row.get(key) or "0").strip() or 0)
        except ValueError:
            value = 0
        if value > 0 and (best == 0 or value < best):
            best = value
    return best


def load_ecdict_rows(words: "dict[str, str]",
                     high_freq_count: int) -> "tuple[dict[str, dict], list[str]]":
    """Scan the ECDICT csv once: the bank's rows plus the most frequent words.

    A frequent word is kept only while its rank is inside the wanted window, so
    the scan retains at most the requested number of frequent rows plus the bank.
    """
    source = CACHE / "ecdict.csv"
    if not source.is_file():
        raise SystemExit("cache/ecdict.csv is missing - run: python tools/build/fetch.py --with-ecdict")
    wanted = set(words)
    rows: "dict[str, dict]" = {}
    ranks: "dict[str, int]" = {}
    with source.open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            word = (row.get("word") or "").strip().lower()
            if not WORD_RE.fullmatch(word):
                continue
            if word in wanted and word not in rows:
                rows[word] = row
            rank = best_rank(row)
            if 0 < rank <= high_freq_count:
                if word not in ranks or rank < ranks[word]:
                    ranks[word] = rank
                if word not in rows:
                    rows[word] = row
    ordered = sorted(ranks.items(), key=lambda item: (item[1], item[0]))
    return rows, [word for word, _rank in ordered[:high_freq_count]]


def clean_field(text: str, limit: int) -> str:
    """One field of the DSL: no separator characters, no runaway length."""
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    # ECDICT writes the schwa with the Cyrillic homoglyph; show real IPA.
    text = text.replace("\u04d9", "\u0259")
    text = text.replace("|", "/").replace("~", "-").replace(";", ",").replace('"', "")
    text = re.sub(r"\\[rn]", " ", text)
    return re.sub(r"\s+", " ", text)[:limit].strip()


def first_sense(block: str, limit: int) -> str:
    """ECDICT separates senses with a literal backslash-n inside one csv field;
    the card shows the first one."""
    senses = re.split(r"\\n|\n", str(block or ""))
    for line in senses:
        line = line.strip()
        if line:
            return clean_field(line, limit)
    return ""


def split_line(text: str) -> "tuple[str, str]":
    """Peel leading domain and POS markers off a dictionary line.

    Returns the POS family shared with WordNet ('' when none) and the text:
    'vt. 放弃, 抛弃' -> ('v', '放弃, 抛弃'); 's. on the move' -> ('a', 'on the move');
    'n a young person' -> ('n', 'a young person'); '[计] 卸载' -> ('', '卸载').
    """
    rest = str(text or "").strip()
    families = []
    while True:
        if rest.startswith("["):
            rest = DOMAIN_HEAD.sub("", rest, count=1)
        match = TAG_HEAD.match(rest)
        if not match or match.group(1).lower() not in POS_TAGS:
            break
        families.append(match.group(1).lower())
        rest = rest[match.end():].lstrip()
        if rest.startswith("&"):
            rest = rest[1:].lstrip()
    if not families:
        match = DOTLESS_HEAD.match(rest)
        if match:
            families.append(match.group(1))
            rest = rest[match.end():]
    family = ""
    for tag in families:
        family = POS_FAMILY.get(tag, family)
    return family, rest.strip()


def tidy_gloss(text: str) -> str:
    """Drop inflection notes, inline tags and stray punctuation from a gloss."""
    text = INFLECT_PAREN.sub("", text)
    text = INFLECT_TAIL.sub("", text).strip(" ,，;；")
    text = re.sub(r"\[[^\]]{1,30}\]\s*", "", text)
    text = re.sub(r"(?:<[^<>]{1,16}>|〈[^〈〉]{1,16}〉)\s*", "", text)
    text = INLINE_POS.sub(r"\1", text)
    text = re.sub(r"^[+*·]+\s*", "", text)
    text = re.sub(r"\s+([,，;；])", r"\1", text)
    return re.sub(r"\s+", " ", text).strip()


def simple_sense(text: str, pos: str) -> str:
    """Keep the first dictionary sense readable without inventing a new meaning."""
    text = re.sub(r"\((?:sb|sth|one's|oneself|sb's|sth's)(?:[^)]*)\)", "", text, flags=re.I)
    text = re.split(r"\s+[—–]\s+|\s+-\s+", text, maxsplit=1)[0]
    if pos == "v" and text.startswith("to "):
        text = text[3:]
    if len(text) > 110:
        shortened = text[:110].rsplit(" ", 1)[0]
        text = shortened if len(shortened) >= 70 else text[:110]
    return clean_field(text, EN_MAX)


def clean_gloss(text: str) -> str:
    _family, rest = split_line(text)
    return clean_field(tidy_gloss(rest), ZH_MAX)


def pick_translation(block: str) -> "tuple[str, str]":
    """The Chinese gloss to show and the POS family of the line it came from.

    A [domain]-tagged line ("[计] ...") is skipped when the word has a plain
    line; when it is all there is, the tag is dropped and the text kept.
    """
    lines = [line.strip() for line in re.split(r"\\n|\n", block or "") if line.strip()]
    ordered = [line for line in lines if not line.startswith("[")] + \
              [line for line in lines if line.startswith("[")]
    for line in ordered:
        family, rest = split_line(line)
        gloss = clean_field(tidy_gloss(rest), ZH_MAX)
        # `n. <主英>=modernization` would lose every Chinese character with the
        # usage tag; keep the original line rather than an English-only gloss.
        if gloss and not CJK.search(gloss) and CJK.search(rest):
            gloss = clean_field(rest, ZH_MAX)
        if gloss:
            return gloss, family
    return "", ""


def pick_definition(block: str, family: str) -> "tuple[str, str]":
    """The English definition line to show and its POS family.

    Person/place-name senses and variant pointers are skipped when the word
    has another line; a line whose POS family matches the Chinese gloss wins,
    otherwise the first surviving line is used. When every line is rejected
    the first one is kept rather than leaving the card without English.
    """
    lines = [line.strip() for line in re.split(r"\\n|\n", block or "") if line.strip()]
    parsed = [(fam, text) for fam, text in (split_line(line) for line in lines) if text]
    candidates = []
    for line, (fam, text) in zip(lines, parsed):
        if EN_POINTER.match(line):
            continue
        if EN_POINTER.match(text) or EN_YEARS.search(text) \
                or EN_PERSON.search(text) or EN_PLACE.match(text):
            continue
        candidates.append((fam, text))
    if family:
        for fam, text in candidates:
            if fam == family:
                return text, fam
    if candidates:
        return candidates[0][1], candidates[0][0]
    if parsed:
        return parsed[0][1], parsed[0][0]
    return "", ""


def load_collocations() -> "dict[str, list[str]]":
    """Human-reviewed phrases; an absent word simply has no collocation row."""
    path = BUILD / "curated" / "collocations.txt"
    table: "dict[str, list[str]]" = {}
    if not path.is_file():
        return table
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        word, separator, phrases = line.partition("|")
        word = word.strip().lower()
        if not separator or not WORD_RE.fullmatch(word):
            raise SystemExit("invalid collocation row: %s" % line)
        cleaned = []
        for phrase in phrases.split("~"):
            phrase = clean_field(phrase, 48)
            if phrase and phrase not in cleaned:
                cleaned.append(phrase)
        if cleaned:
            table[word] = cleaned[:3]
    return table


def load_simple_definitions() -> "dict[str, str]":
    path = BUILD / "curated" / "simple_definitions.txt"
    table: "dict[str, str]" = {}
    if not path.is_file():
        return table
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        word, separator, definition = line.partition("|")
        word = word.strip().lower()
        if not separator or not WORD_RE.fullmatch(word) or not definition.strip():
            raise SystemExit("invalid simple-definition row: %s" % line)
        table[word] = clean_field(definition, EN_MAX)
    return table


def entry_pos(row: dict) -> str:
    """The pos column holds slash-separated tags like `n/v` - keep their order."""
    return clean_field(row.get("pos") or "", 24)


def build_entries(words: "dict[str, str]", rows: "dict[str, dict]",
                  collocations: "dict[str, list[str]]",
                  simple_definitions: "dict[str, str]") -> "list[str]":
    entries = []
    missing = []
    for word in sorted(words):
        row = rows.get(word)
        if not row:
            missing.append(word)
            continue
        pos = entry_pos(row)
        override = TRANSLATION_OVERRIDES.get(word)
        if override:
            translation, family = clean_gloss(override), ""
        else:
            translation, family = pick_translation(row.get("translation"))
        if word in simple_definitions:
            definition = simple_definitions[word]
        else:
            text, line_family = pick_definition(row.get("definition"), family)
            definition = simple_sense(text, line_family)
        if not definition and not translation:
            missing.append(word)
            continue
        tags = [tag for tag in TAG_ORDER
                if tag in re.split(r"\s+", str(row.get("tag") or "").strip())][:TAG_MAX]
        fields = [
            word,
            clean_field(row.get("phonetic"), 40),
            pos,
            definition,
            translation,
            " ".join(tags),
            ",".join(collocations.get(word, [])),
        ]
        while len(fields) > 2 and not fields[-1]:
            fields.pop()
        entries.append("|".join(fields))
    return entries


def attach_examples(entries: "list[str]", finder: examples.Examples) -> "list[str]":
    """Append one short bilingual example when the corpus has a usable one."""
    enriched = []
    found = 0
    for entry in entries:
        fields = entry.split("|")
        while len(fields) < 7:
            fields.append("")
        sentence, translation = finder.find(fields[0])
        if sentence:
            fields.extend([clean_field(sentence, 140), clean_field(translation, 140)])
            found += 1
        enriched.append("|".join(fields))
    print("dictionary examples: %d / %d" % (found, len(entries)))
    return enriched


def render_block(entries: "list[str]") -> str:
    payload = ";".join(entries).replace('"', '\\"')
    return '  var LOCAL_DICT_DSL = "%s";\n' % payload


def inject(html: str, entries: "list[str]") -> str:
    if not LOCAL_BLOCK.search(html):
        raise SystemExit("could not find LOCAL_DICT_DSL in index.html")
    return LOCAL_BLOCK.sub(lambda _match: render_block(entries), html, count=1)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", action="store_true", help="print what would change")
    parser.add_argument("--inject", action="store_true", help="write the library into index.html")
    args = parser.parse_args()
    if not args.report and not args.inject:
        parser.error("choose --report or --inject")

    html = INDEX.read_text(encoding="utf-8")
    words = parse_lookup_words(html)
    print("bank lookup words: %d (emoji %d, spell %d)" % (
        len(words), sum(1 for k in words.values() if k == "emoji"),
        sum(1 for k in words.values() if k == "spell")))

    rows, high_freq = load_ecdict_rows(words, HIGH_FREQ_COUNT)
    print("frequent words: %d (%d new)" % (
        len(high_freq), sum(1 for word in high_freq if word not in words)))

    library = dict(words)
    for word in high_freq:
        library.setdefault(word, "frequent")

    collocations = load_collocations()
    simple_definitions = load_simple_definitions()
    entries = build_entries(library, rows, collocations, simple_definitions)
    covered = len(entries)
    print("library entries: %d / %d (%.0f%% coverage)" % (
        covered, len(library), covered * 100.0 / len(library)))
    covered_words = {entry.split("|", 1)[0] for entry in entries}
    print("curated collocations: %d / %d" % (
        sum(1 for word in collocations if word in covered_words), len(collocations)))
    print("simple definitions: %d / %d" % (
        sum(1 for word in simple_definitions if word in covered_words), len(simple_definitions)))
    finder = examples.Examples(CACHE, covered_words)
    entries = attach_examples(entries, finder)
    with_chinese = sum(1 for entry in entries
                       if len(entry.split("|")) > 4
                       and re.search(r"[\u4e00-\u9fff]", entry.split("|")[4]))
    print("with Chinese gloss: %d / %d (%.0f%%)" % (
        with_chinese, covered, with_chinese * 100.0 / covered))
    not_covered = sorted(set(library) - covered_words)
    if not_covered:
        print("no ECDICT row for %d words: %s%s" % (
            len(not_covered), ", ".join(not_covered[:20]),
            " ..." if len(not_covered) > 20 else ""))
    for probe in ("look", "the", "serendipity"):
        print("  probe %-12s %s" % (probe, "in library" if probe in covered_words else "NOT in library"))

    payload = render_block(entries)
    print("library size: %.1f KB raw" % (len(payload) / 1024))
    for entry in entries[:5]:
        print("  sample: %s" % entry[:150])

    if args.inject:
        INDEX.write_text(inject(html, entries), encoding="utf-8")
        print("index.html updated")
        lookup_html = LOOKUP.read_text(encoding="utf-8")
        LOOKUP.write_text(inject(lookup_html, entries), encoding="utf-8")
        print("lookup.html updated")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
