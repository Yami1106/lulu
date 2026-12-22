"""Spelling fixes on Lulu's drafts: plain typos fixed, the owner's voice and technical terms kept.

  python -m tests.test_spelling
Needs aspell (skipped without it). The live part runs when Ollama has the default local model.
"""
from unittest import mock

from lulu import llm, models, ollama, spelling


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


def test_model_veto():
    """A fix is applied only when the local model makes the same correction on its own."""
    def fake_ask(task, prompt, **kw):
        assert task == "chat" and kw.get("private") is True     # never leaves the machine
        phrase = prompt.split("\n\n", 1)[1]
        return phrase.replace("reuslts", "results")             # agrees on one, not on "voxel"
    with mock.patch.object(spelling, "_own_vocabulary", return_value=frozenset()), \
         mock.patch.object(llm, "local_configured", return_value=True), \
         mock.patch.object(llm, "ask", side_effect=fake_ask):
        text, fixed = spelling.fix("the voxel grid and the reuslts")
    assert text == "the voxel grid and the results" and fixed == [("reuslts", "results")], (text, fixed)
    with mock.patch.object(llm, "local_configured", return_value=False):
        assert spelling.fix("the reuslts")[1] == [], "no local model: nothing changed"
    print("model veto ok: only agreed fixes, local only, nothing without a local model")


def test_live():
    s = models.local_settings()
    if not s or not ollama.ping(s["url"]):
        print("live: skipped (Ollama not running)")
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
    test_filters(); test_model_veto(); test_live()
    print("ALL SPELLING TESTS PASSED")


if __name__ == "__main__":
    main()
# Cups_Y1106
