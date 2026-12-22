"""Spelling fixes on Lulu's drafts: plain typos fixed, the owner's voice and technical terms kept.

  python -m tests.test_spelling
Needs aspell (skipped without it). The live part runs when LanguageTool is installed (pip install language_tool_python + Java).
"""
from unittest import mock

from lulu import grammar, llm, spelling


def test_filters():
    """aspell + rules alone (no model): what may be changed at all."""
    with mock.patch.object(spelling, "_own_vocabulary", return_value=frozenset({"odometry"})):
        text, fixed = spelling.fix("i dont think im going to recieve teh results, thats ok. the colour "
                                   "and optimise are british, the ekf, imu and rosbag stay, odometry too. "
                                   "Dear Professor Gajera, see https://exmaple.com/recieve and `datset`.",
                                   confirm=False)
    got = dict(fixed)
    assert got == {"recieve": "receive", "teh": "the"}, got
    for kept in ("i dont think im", "thats ok", "colour", "optimise", "ekf", "imu", "rosbag", "odometry",
                 "Gajera", "exmaple.com/recieve", "`datset`"):
        assert kept in text, kept
    _, fixed = spelling.fix("the algorithmto use and the dataor labels, wheni run it", confirm=False)
    assert fixed == [], f"run-together words keep both words: {fixed}"
    _, fixed = spelling.fix("the datset", keep="load my datset folder", confirm=False)
    assert fixed == [], "words in the request are kept"
    print("filters ok: typos only; casual forms, names, acronyms, British spelling, URLs, code kept")


class _M:                                  # a LanguageTool match, as grammar.matches returns
    def __init__(self, text, word, first):
        self.rule_id, self.offset, self.error_length = "MORFOLOGIK_RULE_EN_US", text.index(word), len(word)
        self.replacements = [first]


def test_dictionary_veto():
    """A fix is applied only when LanguageTool's dictionary makes the same correction. No AI."""
    t = "the voxel grid and the reuslts"
    with mock.patch.object(spelling, "_own_vocabulary", return_value=frozenset()), \
         mock.patch.object(grammar, "matches", return_value=[_M(t, "reuslts", "results"), _M(t, "voxel", "vex")]), \
         mock.patch.object(llm, "ask", side_effect=AssertionError("no AI in the spelling check")):
        text, fixed, unsure = spelling.check(t)
    assert text == "the voxel grid and the results" and fixed == [("reuslts", "results")], (text, fixed)
    assert unsure == ["voxel (vex?)"], unsure
    with mock.patch.object(grammar, "matches", return_value=[]):
        assert spelling.fix("the reuslts")[1] == [], "LanguageTool can't run: nothing changed"
    print("dictionary veto ok: only fixes both dictionaries agree on; the rest reported as unsure")


def test_live():
    if not grammar.available():
        print("live: skipped (LanguageTool not installed)")
        return
    with mock.patch.object(spelling, "_own_vocabulary", return_value=frozenset()):
        text, fixed = spelling.fix("wont, cant, thats ok. the datset loader and the rosbag topics, the "
                                   "voxel grid, and the reuslts are wierd, i definately saw thier ekf")
    got = dict(fixed)
    assert got == {"datset": "dataset", "reuslts": "results", "wierd": "weird",
                   "definately": "definitely", "thier": "their"}, got
    assert "voxel" in text and "rosbag" in text and "ekf" in text and "thats" in text
    print("live ok:", ", ".join(f"{a}->{b}" for a, b in fixed))


def main():
    if not spelling.available():
        print("aspell not installed: skipped")
        return
    test_filters(); test_dictionary_veto(); test_live()
    print("ALL SPELLING TESTS PASSED")


if __name__ == "__main__":
    main()
# Cups_Y1106
