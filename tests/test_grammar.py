"""Spelling + grammar checks on Lulu's emails and documents: rule-based (LanguageTool), no AI.

  python -m tests.test_grammar
Needs Java and language_tool_python (skipped without them).
"""
from unittest import mock

from lulu import grammar, llm

EMAIL = """Hi Professor Gajera,

i wanted to let you know that i has finished the the dataset cleanup and teh results are in a attached file. Their is one issue with the voxel grid , i will recieve the rosbag tomorrow. He go to the lab yesterday. The colour scheme is optimised.

Run `pip install datset` or see https://exmaple.com/recieve. The formula $x = a lot$ stays.

Thanks,
Ashish"""


def test_proofread():
    with mock.patch.object(llm, "ask", side_effect=AssertionError("no AI in the checks")):
        d = grammar.proofread(EMAIL, keep="write to Professor Gajera")
    t = d["text"]
    for good in ("I wanted", "I have finished the dataset", "the results are in an attached file",
                 "There is one issue", "voxel grid, I will receive the rosbag"):
        assert good in t, (good, t)
    # kept as written: names, British spelling, technical words, code, links, LaTeX, sign-off
    for kept in ("Professor Gajera", "colour", "optimised", "`pip install datset`",
                 "https://exmaple.com/recieve", "$x = a lot$", "Thanks,\nAshish"):
        assert kept in t, kept
    # two possible fixes ("goes" / "went"): reported, not guessed
    assert "He go to the lab" in t and any('"go"' in x for x in d["grammar_left"]), d["grammar_left"]
    assert set(d["spelling_fixed"]) == {"teh -> the", "recieve -> receive"}, d["spelling_fixed"]
    print("proofread ok:", grammar.summary(d))


def test_tone_kept():
    """Style, wordiness and formality rules never run: casual but correct text comes back as is."""
    casual = ("Hey Sam, thanks a ton for the help yesterday! Honestly it was super useful. "
              "Gonna send the slides over tonight. Very very excited about this.")
    d = grammar.proofread(casual)
    assert d["text"] == casual, d
    print("tone ok: casual wording untouched")


def main():
    if not grammar.available():
        print("LanguageTool not installed: skipped")
        return
    test_proofread(); test_tone_kept()
    print("ALL GRAMMAR TESTS PASSED")


if __name__ == "__main__":
    main()
# Cups_Y1106
