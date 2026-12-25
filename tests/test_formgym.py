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
    person()
    filled = formgym._fill_chunk((list(range(1, 25)), {}, 0))
    kinds = formgym.by_kind(filled)
    assert not any(r["role"] == "error" for r in filled), [r["why"] for r in filled if r["role"] == "error"][:2]
    ok = sum(r["ok"] for r in filled if r["role"] in ("fact", "file", "decoy")) / max(1, sum(r["role"] in ("fact", "file", "decoy") for r in filled))
    assert ok > 0.9 and len(kinds) >= 12, (ok, kinds)
    print("filled for real:", ", ".join(f"{k} {v[0]:.0f}%" for k, v in kinds.items()))
    print(f"formgym ok: {t['boxes']} boxes from 80 new forms, {t['right']}% right by rules; learned part sure on {share:.0%} of unseen wordings at {prec:.0%}")


def person():
    """Fill what a person can see: hidden boxes are never filled, a visible 'leave blank' stays empty,
    and real controls hidden behind a visible label or button are still read."""
    from playwright.sync_api import sync_playwright
    from tests import practice
    from lulu import answers, forms
    page_html = """<form>
      <label for=a>First name</label><input id=a>
      <div style="position:absolute;left:-9999px"><label for=h1>Website</label><input id=h1></div>
      <div style="opacity:0;position:absolute"><label for=h2>Phone</label><input id=h2></div>
      <div style="position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)"><label for=h3>Email</label><input id=h3></div>
      <div style="position:absolute;top:-600px"><label for=h4>City</label><input id=h4></div>
      <label for=v>Leave this field blank</label><input id=v>
      <p>Resume</p><button type=button>Upload</button><input type=file name=resume style="position:absolute;left:-9999px">
      <fieldset><legend>Are you at least 18?</legend><label><input type=radio name=r value=Yes style="opacity:0;position:absolute">Yes</label><label><input type=radio name=r value=No style="opacity:0;position:absolute">No</label></fieldset>
      <label><input type=checkbox style="position:absolute;left:-9999px">I agree to the privacy policy</label>
      <div style="height:80px;overflow:auto"><div style="height:300px"></div><label for=s>Last name</label><input id=s></div>
    </form>"""
    with sync_playwright() as p, practice.applicant():
        b = p.chromium.launch(); pg = b.new_page(); pg.set_content(page_html)
        fs = forms.read(pg); b.close()
        F = answers.facts()
        labels = [answers.norm(f["label"]) for f in fs]
        for hidden in ("Website", "Phone", "Email", "City"):
            assert all(f.get("unseen") and answers.answer({**f, "required": True}, F) is answers.SKIP for f in fs if answers.norm(f["label"]) == hidden), (hidden, labels)
        for real in ("First name", "Leave this field blank", "Last name", "I agree to the privacy policy"):
            assert real in labels, (real, labels)
        assert not any(f.get("unseen") for f in fs if answers.norm(f["label"]) in ("First name", "Leave this field blank", "Last name"))
        assert any(f["kind"] == "file" for f in fs) and any(f["kind"] == "radio" for f in fs), labels
        blank = next(f for f in fs if answers.norm(f["label"]) == "Leave this field blank")
        assert answers.answer(blank, F) is answers.SKIP


if __name__ == "__main__":
    main()
# Cups_Y1106
