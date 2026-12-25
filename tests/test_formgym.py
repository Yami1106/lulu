"""The nightly form gym: generated forms read, marked and learned from, without touching real data.

  python -m tests.test_formgym
"""
import tempfile
from pathlib import Path
from unittest import mock

from lulu import fieldnet, formgen, formgym


def main():
    tmp = Path(tempfile.mkdtemp())
    (Path(tempfile.gettempdir()) / "Resume.pdf").write_bytes(b"%PDF-1.4")
    with mock.patch.object(fieldnet, "FILE", tmp / "fieldnet.json"):
        a, b = formgen.Form(5), formgen.Form(5)
        assert a.page() == b.page() and a.truth == b.truth, "a form is made from its seed"
        assert {t["key"] for t in formgen.Form(9, part="exam").truth} and formgen.Form(9, part="train").truth
        rows = formgym._drill_chunk((list(range(1, 81)), False, {}, "train", 1))
        t = formgym.tally(rows)
        assert t["errors"] == 0 and t["right"] > 80, t
        net = fieldnet.train(formgym._training_rows(rows))
        exam = formgym._drill_chunk((list(range(500, 560)), False, {}, "exam", 1))
        m, prec, share = fieldnet.calibrate(net, formgym._training_rows(exam))
        assert prec >= 0.99 or share == 0, (m, prec, share)
        fieldnet.save(net, {"test": True})
        assert fieldnet.key({"label": "Given name(s)", "kind": "text"}) in ("first_name", "")
        assert fieldnet.key({"label": "Fax", "kind": "text"}) != "fax"
    print(f"formgym ok: {t['boxes']} boxes from 80 new forms, {t['right']}% right by rules; learned part sure on {share:.0%} of unseen wordings at {prec:.0%}")


if __name__ == "__main__":
    main()
# Cups_Y1106
