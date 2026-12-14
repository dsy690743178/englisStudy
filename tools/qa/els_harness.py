"""Python side of the QA harness.

The app is plain JavaScript, so the tests drive the real implementation: a Node
process loads index.html, extracts the app script and answers commands over
stdin/stdout. Nothing here re-implements app logic, so a test can never pass
against a copy that has drifted away from the shipped file.
"""
from __future__ import annotations

import json
import os
import pathlib
import subprocess
from typing import Any, Dict, Iterable, List, Optional

QA_DIR = pathlib.Path(__file__).resolve().parent
PROJECT_ROOT = QA_DIR.parents[1]
APP_PATH = pathlib.Path(os.environ.get("ELS_APP_PATH") or (PROJECT_ROOT / "index.html"))
HARNESS_PATH = QA_DIR / "harness.js"


class HarnessError(RuntimeError):
    """The harness process failed or answered with an error."""


class App:
    """A live handle on the app's JavaScript."""

    def __init__(self, app_path: Optional[pathlib.Path] = None, node: Optional[str] = None):
        self.app_path = pathlib.Path(app_path or APP_PATH)
        if not self.app_path.is_file():
            raise HarnessError("app not found: %s" % self.app_path)
        node_bin = node or os.environ.get("NODE", "node")
        self._proc = subprocess.Popen(
            [node_bin, str(HARNESS_PATH), str(self.app_path)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=str(QA_DIR),
            text=True,
            encoding="utf-8",
            bufsize=1,
        )

    # -- plumbing ---------------------------------------------------------

    def call(self, cmd: str, **args: Any) -> Dict[str, Any]:
        payload = dict(args)
        payload["cmd"] = cmd
        assert self._proc.stdin and self._proc.stdout
        self._proc.stdin.write(json.dumps(payload) + "\n")
        self._proc.stdin.flush()
        line = self._proc.stdout.readline()
        if not line:
            stderr = self._proc.stderr.read() if self._proc.stderr else ""
            raise HarnessError("harness closed unexpectedly: %s" % stderr.strip())
        reply = json.loads(line)
        if "error" in reply:
            raise HarnessError(reply["error"])
        return reply

    def close(self) -> None:
        if self._proc.poll() is None:
            try:
                if self._proc.stdin:
                    self._proc.stdin.close()
                self._proc.wait(timeout=5)
            except Exception:
                self._proc.kill()

    # -- convenience ------------------------------------------------------

    def normalize(self, items: Iterable[str]) -> List[str]:
        return self.call("normalize", items=list(items))["ok"]

    def normalize_one(self, text: str) -> str:
        return self.normalize([text])[0]

    def expand(self, items: Iterable[str]) -> List[str]:
        return self.call("expand", items=list(items))["ok"]

    def grade(self, cases: Iterable[Dict[str, Any]]) -> List[bool]:
        return self.call("grade", cases=list(cases))["ok"]

    def mistake_keys(self, items: Iterable[Dict[str, str]]) -> List[str]:
        return self.call("keys", items=list(items))["ok"]

    def plan(self, age: int) -> Dict[str, int]:
        return self.call("plan", age=age)["ok"]

    def papers(self, age: int, count: int = 1, mistakes: Optional[Dict[str, Any]] = None) -> List[List[Dict[str, Any]]]:
        return self.call("papers", age=age, count=count, mistakes=mistakes or {})["papers"]

    def bank(self) -> Dict[str, Any]:
        return self.call("bank")

    def entries(self, age: int) -> List[Dict[str, Any]]:
        return self.call("entries", age=age)["ok"]

    def clean_entry(self, raw: Any) -> Optional[Dict[str, Any]]:
        return self.call("cleanEntry", raw=raw)["ok"]

    def record(self, question: Dict[str, Any], correct: bool, age: int = 6,
               mistakes: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
        """Answer one question in the mistake book and return the saved entry."""
        return self.call("record", question=question, correct=correct, age=age,
                         mistakes=mistakes or {})["ok"]

    def review_order(self, mistakes: Optional[Dict[str, Any]] = None, age: int = 6) -> List[Dict[str, Any]]:
        return self.call("reviewOrder", age=age, mistakes=mistakes or {})["ok"]

    def due_picks(self, mistakes: Optional[Dict[str, Any]] = None, age: int = 6,
                  limit: int = 4) -> List[Dict[str, str]]:
        return self.call("duePicks", age=age, mistakes=mistakes or {}, limit=limit)["ok"]

    def study(self, age: int = 6, mistakes: Optional[Dict[str, Any]] = None,
              seed: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
        """Open the study room and return what the screen shows."""
        return self.call("study", age=age, mistakes=mistakes or {}, seed=seed or [])["ok"]

    def study_answer(self, answer: str) -> Dict[str, Any]:
        """Type an answer into the study room and return what it shows."""
        return self.call("studyAnswer", input=answer)["ok"]

    def study_next(self) -> Dict[str, Any]:
        """Advance the study room, preferring its in-session review queue."""
        return self.call("studyNext")["ok"]

    def study_emoji(self, value: str) -> Dict[str, Any]:
        """Pick one picture option in the study room."""
        return self.call("studyEmoji", value=value)["ok"]

    def study_meaning(self, value: str) -> Dict[str, Any]:
        """Pick one Chinese label in the study room."""
        return self.call("studyMeaning", value=value)["ok"]

    def quiz(self, age: int = 6, question_type: Optional[str] = None,
             mistakes: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Open a Challenge paper and return the first question of a type, as rendered."""
        return self.call("quiz", age=age, type=question_type, mistakes=mistakes or {})["ok"]

    def quiz_answer(self, age: int = 6, pick: str = "correct",
                    mistakes: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Answer the first meaning question of a fresh paper."""
        return self.call("quizAnswer", age=age, pick=pick, mistakes=mistakes or {})["ok"]

    def play_paper(self, age: int = 6,
                   mistakes: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Play a whole paper perfectly and return the finished result."""
        return self.call("playPaper", age=age, mistakes=mistakes or {})["ok"]

    def example_html(self, answer: str, example: str, example_zh: str = "") -> str:
        return self.call("exampleHtml", answer=answer, example=example, exampleZh=example_zh)["ok"]

    def thumb_name(self, word: str) -> str:
        return self.call("thumbName", word=word)["ok"]

    def local_dict_ready(self) -> bool:
        return bool(self.call("localDictReady")["ok"])

    def local_dict_size(self) -> int:
        return int(self.call("localDictSize")["ok"])

    def local_dict_words(self) -> List[str]:
        return self.call("localDictWords")["ok"]

    def local_known(self, word: str) -> bool:
        return self.call("localKnown", word=word)["ok"]

    def local_entry(self, word: str) -> Optional[Dict[str, Any]]:
        return self.call("localEntry", word=word)["ok"]

    def definition_html(self, entry: Dict[str, Any], hide_example: bool = False) -> str:
        return self.call("definitionHtml", entry=entry, hideExample=hide_example)["ok"]

    def normalize_dict_entry(self, data: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        return self.call("normalizeDictEntry", data=data)["ok"]

    def classify_result_item(self, item: Dict[str, Any]) -> str:
        return self.call("classifyResultItem", item=item)["ok"]

    def summarize_result_items(self, items: List[Dict[str, Any]]) -> Dict[str, Any]:
        return self.call("summarizeResultItems", items=items)["ok"]

    def answer_diff_html(self, given: str, answer: str, side: str = "given") -> str:
        return self.call("answerDiffHtml", given=given, answer=answer, side=side)["ok"]

    def clean_state(self, raw: Any) -> Dict[str, Any]:
        return self.call("cleanState", raw=raw)["ok"]

    def make_backup(self, state: Dict[str, Any]) -> Dict[str, Any]:
        return self.call("makeBackup", state=state)["ok"]

    def parse_backup(self, text: str) -> Optional[Dict[str, Any]]:
        return self.call("parseBackup", text=text)["ok"]

    def certificate_text(self, state: Dict[str, Any]) -> str:
        return self.call("certificateText", state=state)["ok"]

    def lookup(self, word: str) -> Optional[Dict[str, Any]]:
        """One definition lookup exactly as the app runs it (local library first)."""
        return self.call("localLookup", word=word)["ok"]
