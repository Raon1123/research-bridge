"""Withheld-content filter: hard fallback patterns plus optional file patterns (stdlib only)."""
from __future__ import annotations

import html
import json
import re
import shutil
import subprocess
import unicodedata
from pathlib import Path
from typing import List, Optional, Tuple

FALLBACK_PATTERNS = [
    r"EXP-013.*seeds?[\s_=:\-]*([2-9]|\d{2,})",
    r"H108N",
    r"pp_seedext",
    r"cleanr1_",
    r"pp_ltf_",
]

# .svg is XML text (labels live in <text> elements), so it is scanned, not name-checked only.
_TEXT_EXT = {".tex", ".md", ".txt", ".csv", ".json", ".svg"}
_ASCII_CTRL = re.compile(r"[\x00-\x09\x0b-\x1f\x7f]")  # ASCII C0 controls and DEL, not newline
_NAME_ONLY_EXT = {".png", ".jpg", ".jpeg"}


_JSON_UNICODE = re.compile(r"\\u([0-9a-fA-F]{4})")
_TEX_SPACING = re.compile(r"\\[-,;:!/ ]|\{\}")
_LOOKALIKE = str.maketrans("АВЕКМНОРСТХаеорсху", "ABEKMHOPCTXaeopcxy")
_NORMALIZE_TRIGGER = re.compile(r"[\\&{]")


def _normalize(text: str) -> str:
    if text.isascii() and not _NORMALIZE_TRIGGER.search(text):
        return text
    text = _JSON_UNICODE.sub(lambda m: chr(int(m.group(1), 16)), text)
    text = html.unescape(text)
    text = _TEX_SPACING.sub("", text).replace("\\", "")
    text = unicodedata.normalize("NFKC", text).translate(_LOOKALIKE)
    return "".join(ch for ch in unicodedata.normalize("NFD", text)
                   if ch == "\n" or not (unicodedata.category(ch)[0] in "CM"
                                         or unicodedata.category(ch) in ("Zl", "Zp")))


def _compile_report(patterns: List[str], flags: int = 0) -> Tuple[list, List[int]]:
    """Compiled patterns and the indexes (into `patterns`) of those that failed to compile."""
    out = []
    failed = []  # type: List[int]
    for i, p in enumerate(patterns):
        try:
            out.append(re.compile(p, flags))
        except re.error:
            failed.append(i)
    return out, failed


def _compile(patterns: List[str]) -> list:
    return _compile_report(patterns)[0]


def _as_list(v: object) -> list:
    return v if isinstance(v, list) else []


class Withheld:
    def __init__(self, patterns: List[str]) -> None:
        # The fallback is always included, so an empty or broken source cannot disable it.
        self.patterns = list(FALLBACK_PATTERNS) + [p for p in patterns if p not in FALLBACK_PATTERNS]
        self._re = _compile(self.patterns)
        self._re_folded = _compile_report(self.patterns, re.IGNORECASE)[0]
        # Indexes into `patterns` (the source list) that failed to compile; fallbacks never appear.
        self.rejected_indexes = [i for i, p in enumerate(patterns)
                                 if p not in FALLBACK_PATTERNS and not _compile([p])]  # type: List[int]
        self.rejected_count = len(self.rejected_indexes)
        self.source_set = False
        # Set by load(): None, "unreadable" or "unparseable" when a source was given but unusable.
        self.source_error = None  # type: Optional[str]
        # Compiled patterns from the source, without duplicates of the fallback patterns.
        self.extra_count = len(self.patterns) - len(FALLBACK_PATTERNS) - self.rejected_count

    @classmethod
    def load(cls, source: Optional[Path]) -> "Withheld":
        extra: List[str] = []
        error = None  # type: Optional[str]
        if source is not None:
            try:
                raw = Path(source).read_text(encoding="utf-8")
            except OSError:
                raw = None
                error = "unreadable"
            except ValueError:  # not UTF-8
                raw = None
                error = "unparseable"
            try:
                if raw is None:
                    raise ValueError
                data = json.loads(raw)
                found: list = []
                if isinstance(data, dict):
                    found.extend(_as_list(data.get("patterns")))
                    fams = data.get("families")
                    if isinstance(fams, list):
                        for fam in fams:
                            if isinstance(fam, dict):
                                found.extend(_as_list(fam.get("patterns")))
                else:
                    found.extend(_as_list(data))
                extra = [p for p in found if isinstance(p, str) and p]
            except ValueError:
                extra = []
                error = error or "unparseable"
        w = cls(extra)
        w.source_error = error
        w.source_set = source is not None
        return w

    def problem(self) -> Optional[str]:
        """Why a loaded pattern file is unusable, in a fixed order, or None when it is usable:
        "unreadable", "unparseable" (not UTF-8 or not JSON), "rejected" (a pattern does not
        compile) or "empty" (no pattern). One rule for every check of a pattern file; callers
        word the message. Never carries pattern text."""
        if self.source_error:
            return self.source_error
        if self.rejected_count:
            return "rejected"
        if self.extra_count == 0:
            return "empty"
        return None

    def _hit(self, text: str) -> bool:
        if self._raw_hit(text):
            return True
        folded = _normalize(text)
        return any(r.search(folded) for r in self._re_folded)

    def _raw_hit(self, text: str) -> bool:
        if any(r.search(text) for r in self._re):
            return True
        if text.isascii():
            # ASCII has no Cf, Zl or Zp character, and its C* characters are the controls below
            # (the newline is kept). Lines with tabs or a carriage return are common, so this
            # case avoids the per-character loops.
            plain = _ASCII_CTRL.sub("", text)
            return plain != text and any(r.search(plain) for r in self._re)
        # a name split by a soft hyphen, a zero-width space, U+2028 or U+0085 still reads as the
        # name once a viewer drops those characters. Two extra copies are tested: one without
        # Unicode format characters (Cf), one without any C* character and line/paragraph
        # separator (Zl, Zp), except the newline, so patterns never match across lines.
        # The checks only add to the plain test above.
        no_cf = "".join(ch for ch in text if unicodedata.category(ch) != "Cf")
        no_c = "".join(ch for ch in text if ch == "\n" or not (
            unicodedata.category(ch)[0] == "C" or unicodedata.category(ch) in ("Zl", "Zp")))
        return any(v != text and any(r.search(v) for r in self._re) for v in (no_cf, no_c))

    def name_hit(self, path: str) -> bool:
        name = str(path)
        return self._hit(name.replace("\\", "/")) or self._hit(name)

    def mask_text(self, text: str) -> Tuple[str, int]:
        lines = text.split("\n")
        count = 0
        hits = [self._hit(line) for line in lines]
        for i in range(len(lines) - 1 if self._hit(text.replace("\n", "")) else 0):
            if not hits[i] and not hits[i + 1] and lines[i] and lines[i + 1] \
                    and self._hit(lines[i] + lines[i + 1]):
                hits[i] = hits[i + 1] = True
        for i, hit in enumerate(hits):
            if hit:
                lines[i] = ""
                count += 1
        return "\n".join(lines), count

    def _pdf_text(self, path: Path) -> Optional[str]:
        exe = shutil.which("pdftotext")
        if not exe:
            return None
        try:
            r = subprocess.run([exe, "-q", str(path), "-"], timeout=30,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        except (OSError, subprocess.SubprocessError):
            return None
        if r.returncode != 0:
            return None
        return r.stdout.decode("utf-8", "replace")

    def check_file(self, path: Path) -> str:
        path = Path(path)
        if self.name_hit(str(path)):
            return "deny_name"
        ext = path.suffix.lower()
        if ext in _NAME_ONLY_EXT:
            return "ok"
        if ext == ".pdf":
            text = self._pdf_text(path)
        elif ext in _TEXT_EXT:
            try:
                text = path.read_bytes().decode("utf-8", "replace")
            except OSError:
                return "deny_unscannable"
        else:
            return "deny_unscannable"
        if text is None:
            return "deny_unscannable"
        return "deny_content" if self.mask_text(text)[1] else "ok"
