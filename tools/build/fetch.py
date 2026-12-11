"""Download the offline sources the word bank is built from.

    python tools/build/fetch.py

Everything lands in `tools/build/cache/` and is never committed. The app itself
never fetches any of this: the sources are build-time material only.

Sources
-------
CC-CEDICT  the English-Chinese dictionary, about 4 MB compressed. It supplies the
           English word for every Chinese prompt.
HSK 3.0    the HSK vocabulary list with the level, the part of speech and the
           frequency rank of every word. It is the difficulty ladder.
WordNet    the lemma files, about 11 MB compressed. They tell the build which
           English word is a noun and which two words are the same sense, so a
           wrong sense never becomes an accepted answer.
Tatoeba    the English and Mandarin sentence exports plus the link table between
           them. They supply the sentence pairs for the translation stages.

ECDICT (https://github.com/skywind3000/ECDICT, MIT) carries the same kind of data
plus exam tags. The release assets are stardict/sqlite/mobi blobs, so the plain
`ecdict.csv` from the repository root is fetched instead - raw.githubusercontent
answers byte ranges, which is what the chunked downloader needs.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import gzip
import pathlib
import re
import shutil
import sys
import urllib.request

CACHE = pathlib.Path(__file__).resolve().parent / "cache"

SOURCES = {
    # CC-CEDICT - simplified / traditional / pinyin / English definition.
    "cedict.txt.gz": "https://www.mdbg.net/chinese/export/cedict/cedict_1_0_ts_utf-8_mdbg.txt.gz",
    # HSK 3.0 - level, part of speech and frequency rank per word.
    "hsk30.csv": "https://cdn.jsdelivr.net/gh/ivankra/hsk30@master/hsk30.csv",
    # WordNet - the lemma files, for the part of speech and the synonyms.
    "data.noun": "https://cdn.jsdelivr.net/npm/wordnet-db@3.1.14/dict/data.noun",
    "data.verb": "https://cdn.jsdelivr.net/npm/wordnet-db@3.1.14/dict/data.verb",
    "data.adj": "https://cdn.jsdelivr.net/npm/wordnet-db@3.1.14/dict/data.adj",
    "data.adv": "https://cdn.jsdelivr.net/npm/wordnet-db@3.1.14/dict/data.adv",
    # Tatoeba - English sentences.
    "eng_sentences.tsv.bz2": "https://downloads.tatoeba.org/exports/per_language/eng/eng_sentences.tsv.bz2",
    # Tatoeba - Mandarin sentences.
    "cmn_sentences.tsv.bz2": "https://downloads.tatoeba.org/exports/per_language/cmn/cmn_sentences.tsv.bz2",
    # Tatoeba - the English <-> Mandarin link pairs.
    "eng-cmn_links.tsv.bz2": "https://downloads.tatoeba.org/exports/per_language/eng/eng-cmn_links.tsv.bz2",
}

ECDICT = {
    "ecdict.csv": "https://raw.githubusercontent.com/skywind3000/ECDICT/master/ecdict.csv",
}

CHUNK = 1 << 18
PARALLEL_CHUNK = 1 << 20


def remote_size(url: str) -> int:
    """The size of the file behind the url, or 0 when the server hides it.

    Some CDNs answer a HEAD request unreliably, so a one byte ranged GET is
    used as the fallback: its Content-Range header carries the total size.
    """
    for attempt in range(4):
        request = urllib.request.Request(url, method="HEAD",
                                         headers={"User-Agent": "els-build/1.0"})
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                size = int(response.headers.get("Content-Length") or 0)
            if size:
                return size
        except Exception:  # noqa: BLE001 - fall through to the ranged GET
            pass
        request = urllib.request.Request(url, headers={
            "User-Agent": "els-build/1.0", "Range": "bytes=0-0"})
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                span = response.headers.get("Content-Range") or ""
                match = re.search(r"/(\d+)$", span)
                if match:
                    return int(match.group(1))
        except Exception:  # noqa: BLE001 - the size is only an optimisation
            pass
    return 0


def fetch_range(url: str, start: int, end: int, target: pathlib.Path) -> None:
    """Download one byte range into `target`, retrying a few times."""
    for attempt in range(6):
        if target.is_file() and target.stat().st_size == end - start + 1:
            return
        headers = {"User-Agent": "els-build/1.0", "Range": "bytes=%d-%d" % (start, end)}
        try:
            request = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(request, timeout=120) as response:
                data = response.read()
            if len(data) != end - start + 1:
                raise IOError("short range %s of %s" % (len(data), end - start + 1))
            target.write_bytes(data)
            return
        except Exception as error:  # noqa: BLE001 - retry on any transport error
            print("\n  %s [%d-%d]: %s (retry %s)" % (
                url.rsplit("/", 1)[-1], start, end, error, attempt + 1), flush=True)
    raise SystemExit("could not download %s bytes %d-%d" % (url, start, end))


def download_chunked(name: str, url: str, jobs: int) -> pathlib.Path:
    """Fetch a large file as parallel byte ranges.

    The single-stream rate of the public CDNs is throttled hard on a
    connection, but a ranged request opens a fresh stream, so the file is cut
    into pieces that are fetched at the same time.
    """
    target = CACHE / name
    total = remote_size(url)
    if not total:
        return download(name, url)
    pieces = CACHE / (name + ".pieces")
    pieces.mkdir(parents=True, exist_ok=True)
    ranges = []
    start = 0
    while start < total:
        end = min(start + PARALLEL_CHUNK, total) - 1
        ranges.append((start, end))
        start = end + 1
    print("  %-24s %.1f MB in %s ranges" % (name, total / 1048576, len(ranges)), flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as pool:
        futures = [pool.submit(fetch_range, url, start, end,
                               pieces / ("%08d" % start)) for start, end in ranges]
        for future in concurrent.futures.as_completed(futures):
            future.result()
    with target.open("wb") as handle:
        for start, _end in ranges:
            handle.write((pieces / ("%08d" % start)).read_bytes())
    shutil.rmtree(pieces, ignore_errors=True)
    return target


def download(name: str, url: str) -> pathlib.Path:
    """Fetch one file, resuming a partial download when the server allows it."""
    target = CACHE / name
    if target.is_file() and target.stat().st_size > 0:
        print("cached  %-24s %.1f MB" % (name, target.stat().st_size / 1048576), flush=True)
        return target
    tmp = target.with_suffix(target.suffix + ".part")
    for attempt in range(6):
        have = tmp.stat().st_size if tmp.exists() else 0
        headers = {"User-Agent": "els-build/1.0"}
        if have:
            headers["Range"] = "bytes=%d-" % have
        try:
            request = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(request, timeout=90) as response:
                mode = "ab" if (have and response.status == 206) else "wb"
                if mode == "wb":
                    have = 0
                total = have
                with tmp.open(mode) as handle:
                    while True:
                        chunk = response.read(CHUNK)
                        if not chunk:
                            break
                        handle.write(chunk)
                        total += len(chunk)
                        print("\r  %-24s %.1f MB" % (name, total / 1048576), end="", flush=True)
            print("\r  %-24s %.1f MB" % (name, total / 1048576), flush=True)
            tmp.replace(target)
            return target
        except Exception as error:  # noqa: BLE001 - retry on any transport error
            print("\n  %s: %s (retry %s)" % (name, error, attempt + 1), flush=True)
    raise SystemExit("could not download %s" % name)


def unpack_cedict() -> pathlib.Path:
    """CC-CEDICT ships a gzip of a plain text file; keep both."""
    source = CACHE / "cedict.txt.gz"
    target = CACHE / "cedict.txt"
    if not target.is_file():
        with gzip.open(source, "rb") as compressed, target.open("wb") as plain:
            shutil.copyfileobj(compressed, plain)
    return target


def fetch_one(name: str, url: str, jobs: int) -> pathlib.Path:
    """Fetch one source, in parallel ranges when the file is big enough."""
    target = CACHE / name
    total = remote_size(url)
    if target.is_file() and target.stat().st_size > 0:
        if not total or target.stat().st_size == total:
            print("cached  %-24s %.1f MB" % (name, target.stat().st_size / 1048576),
                  flush=True)
            return target
        print("stale   %-24s %.1f MB of %.1f MB" % (
            name, target.stat().st_size / 1048576, total / 1048576), flush=True)
    if total > PARALLEL_CHUNK:
        return download_chunked(name, url, jobs)
    return download(name, url)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--with-ecdict", action="store_true",
                        help="also fetch the 67 MB ECDICT release (slow)")
    parser.add_argument("--jobs", type=int, default=8)
    args = parser.parse_args()

    CACHE.mkdir(parents=True, exist_ok=True)
    sources = dict(SOURCES)
    if args.with_ecdict:
        sources.update(ECDICT)

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures = [pool.submit(fetch_one, name, url, args.jobs)
                   for name, url in sources.items()]
        for future in concurrent.futures.as_completed(futures):
            future.result()

    unpack_cedict()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
