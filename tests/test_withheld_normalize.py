"""Normalized matching of the withheld filter (audit 2026-12-02, docs/issues/2026-12-02-*.md).

Strings are built with chr() so that this file holds no escape sequence a viewer could decode.
"""
from __future__ import annotations

import pytest

from rb_node.withheld import Withheld

BS = chr(92)  # backslash
W = Withheld.load(None)

BYPASS = [
    "pp" + BS + "_seedext",                    # TeX or Markdown escaped underscore
    "cleanr1" + BS + "_",
    "pp" + BS + "_ltf" + BS + "_a",
    "EXP-013 seed" + BS + "_5",
    BS + "u0048108N",                          # JSON escape
    "H&#49;08N",                               # XML character reference
    "h108n",                                   # case
    chr(0xFF28) + "108N",                      # fullwidth H
    "H" + chr(0x301) + "108N",                 # combining mark
    chr(0x41D) + "108N",                       # Cyrillic lookalike of H
    "H" + BS + "-108N",                        # TeX hyphen hint
    "H{}108N",
    "EXP-013 seed 5",                          # fallback EXP-013 spellings
    "EXP-013 seed=5",
    "EXP-013 seeds 2-9",
]

BENIGN = ["EXP-013 seed_1", "EXP-013 seed 0", "EXP-012 seed 5", "H108", "pp_seed", "plain text"]


@pytest.mark.parametrize("line", BYPASS)
def test_bypass_line_is_masked(line):
    assert W.mask_text("a\n" + line + "\nb") == ("a\n\nb", 1)


@pytest.mark.parametrize("line", BENIGN)
def test_benign_line_passes(line):
    assert W.mask_text(line) == (line, 0)


def test_name_split_over_two_lines_is_masked():
    assert W.mask_text("pp_seed\next") == ("\n", 2)
    assert W.mask_text("EXP-013\nseed_5") == ("\n", 2)


def test_unrelated_adjacent_lines_pass():
    assert W.mask_text("pp_seed\nother") == ("pp_seed\nother", 0)


def test_name_hit_with_backslash_in_path():
    assert W.name_hit("figs/pp" + BS + "_seedext.png")
    assert W.name_hit("figs" + BS + "h108n.png")
    assert not W.name_hit("figs/other.png")


def test_check_file_denies_escaped_name_in_tex_and_json(tmp_path):
    tex = tmp_path / "note.tex"
    tex.write_text("see pp" + BS + "_seedext here", encoding="utf-8")
    assert W.check_file(tex) == "deny_content"
    js = tmp_path / "t.json"
    js.write_text('{"k": "' + BS + 'u0048108N"}', encoding="utf-8")
    assert W.check_file(js) == "deny_content"
