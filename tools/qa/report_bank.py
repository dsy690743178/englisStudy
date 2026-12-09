"""Print a coverage report of the word bank.

    python tools/qa/report_bank.py

The report is the human-readable twin of the test suite: the tests decide whether
the bank is sound, the report says what the bank currently contains.
"""
from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from els_harness import App  # noqa: E402


def main() -> int:
    app = App()
    try:
        bank = app.bank()
        levels = sorted(bank["levels"], key=lambda level: level["age"])
        total = sum(level["count"] for level in levels)

        print("%-5s %-9s %6s %7s %9s %s" % (
            "age", "type", "items", "accepts", "avg words", "duplicate prompts"))
        print("-" * 64)
        for level in levels:
            print("%-5s %-9s %6s %7s %9s %s" % (
                level["age"],
                level["type"],
                level["count"],
                level["acceptTotal"],
                level["avgAnswerWords"],
                ", ".join(level["duplicatePrompts"]) or "-"))
        print("-" * 64)
        print("levels: %s   questions: %s   indexed: %s" % (
            len(levels), total, bank["indexed"]))

        words = set()
        for age in range(1, 6):
            for entry in app.entries(age):
                words.add(entry["word"])
        print("picture words: %s" % len(words))
        return 0
    finally:
        app.close()


if __name__ == "__main__":
    raise SystemExit(main())
