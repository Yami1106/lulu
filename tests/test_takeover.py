"""The owner's hands on Lulu's browser come first: she waits, keeps what they changed, and never sends on a yes
given before they changed it. Run: python -m tests.test_takeover"""
import sys
import time
from types import SimpleNamespace as N
from unittest import mock

from playwright.sync_api import sync_playwright

from lulu import apply, takeover, ui
from tests import practice as P

NEW = "555-010-9999"


def hands():
    return next(iter(takeover.OPEN.values()))


def click(sel, *more):
    """The owner taps this on the page, then does the rest."""
    t = hands()
    t.seen = time.time()
    page = t.page_of()
    page.locator(sel).scroll_into_view_if_needed()
    b, v = page.locator(sel).bounding_box(), page.viewport_size
    t.push([{"t": "click", "x": (b["x"] + b["width"] / 2) / v["width"], "y": (b["y"] + b["height"] / 2) / v["height"]}, *more])


def phone():
    click("[name=phone]", {"t": "key", "key": "Control+a"}, {"t": "text", "text": NEW})


def scene(when, act, auto=False, card=None):
    """A whole application on the practice site; the owner does `act` once, when her status says `when`."""
    site, did = P.Site("lever"), []
    with P.applicant(auto=auto) as log, mock.patch.object(takeover, "HOLD", 0.6):
        see, ask = ui.preview, ui.confirm
        def preview(u, picture=b""):
            see(u, picture)
            if when and when in str(u.get("status")) and not did:
                did.append(1)
                act()
        def confirm(q, tick=None, **k):
            if card and q.startswith("Submit") and not did:
                did.append(1)
                card()
                for _ in range(20):
                    tick()
            return ask(q, **k)
        with mock.patch.object(ui, "preview", preview), mock.patch.object(ui, "confirm", confirm):
            out = apply.run(site.url)
    assert did and out.startswith("Submitted") and len(site.sent) == 1, (when, out, len(site.sent))
    asked = [c for c in log["confirm"] if c["q"].startswith("Submit")]
    return site.sent[0], asked, log


def test_while_filling():
    sent, asked, log = scene("Filling: Email", phone, auto=True)
    assert sent["phone"] == NEW, sent
    off = {k: sent.get(k) for k, v in P.LEVER_KEY.items() if k != "phone" and sent.get(k) != v}
    assert not off, ("the rest is still filled right", off, [u.get("status") for u in log["preview"]])
    assert len(asked) == 1 and "by hand" in asked[0]["detail"], "something changed by hand is never sent without asking"
    assert any("Lulu waits" in str(u.get("status")) for u in log["preview"])
    sent, *_ = scene("Filling: Current location", lambda: click("[name=phone]", {"t": "key", "key": "Control+a"}, {"t": "key", "key": "Backspace"}))
    assert sent["phone"] == "", "what they emptied stays empty"
    def late():
        phone()
        hands().page_of().evaluate("setTimeout(() => f.urls_other.value = 'https://example.test', 300)")
    sent, *_ = scene("Filling: Email", late)
    assert sent["phone"] == NEW and sent["urls_other"] == "", "what the site filled meanwhile isn't taken for theirs"
    print("filling ok: she waits, keeps the owner's answer (or their empty box) and asks before sending")


def test_around_submit():
    sent, asked, _ = scene("", None, card=phone)
    assert sent["phone"] == NEW and len(asked) == 1, "changed while the card was up: the yes came after it"
    sent, asked, _ = scene("Lac is pressing Submit", phone)
    assert sent["phone"] == NEW and len(asked) == 2, "changed after the yes: asked again"
    sent, asked, _ = scene("", None, card=lambda: click("button[type=submit]"))
    assert len(asked) == 1, "their own press of Submit counts, and isn't followed by hers"
    print("submit ok: a change after the yes asks again; the owner's own Submit is noticed; never sent twice")


def test_live():
    """Clicks are played while a model thinks; scrolls add up; a phone gets small pictures; letting go works."""
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page(viewport={"width": 1280, "height": 900}, device_scale_factor=1.5)
        page.set_content("<button style='width:100vw;height:80vh' onclick='this.textContent = \"hit\"'>x</button><p style='height:3000px'>" + "words " * 3000)
        t = takeover.Takeover("t1", lambda: page)
        app = apply.Application.__new__(apply.Application)
        app.live = t
        with t:
            t.wait_frame(-1, 0, want=1000)
            t.push([{"t": "click", "x": .5, "y": .3}])
            def think(x):
                end = time.time() + 5
                while t.todo.qsize() and time.time() < end:
                    time.sleep(.02)
                return x, t.todo.qsize()
            assert app.thinking(think, 7) == (7, 0) and page.inner_text("button") == "hit", "played while she thinks"
            try:
                app.thinking(lambda: 1 / 0)
                raise AssertionError("an error is passed on")
            except ZeroDivisionError:
                pass
            assert t.taken() and t.touched
            t.push([{"t": "release"}])
            assert not t.taken() and t.touched, "let go; she still looks at the page afresh"
            t.push([{"t": "wheel", "dy": 100, "x": .5, "y": .5}] * 5)
            t.tick(); page.wait_for_timeout(300)
            assert page.evaluate("scrollY") == 500 and not t.grab
            def size(want):
                t.full_at, t.want = 0, want
                end, n = time.time() + 2, 0
                while time.time() < end:
                    t.wait_frame(t.n, 0, want=want); t.tick()
                    n = len(t.frame)
                return n
            small, full = size(1000), size(0)
            assert 2 * small < full, (small, full)
            t.wait_frame(-1, 0, want=1000)
            assert t.want == 0, "a computer looks too: one size, no switching back and forth"
        b.close()
    print(f"live ok: clicks while thinking, one scroll, phone pictures {small // 1024} KB instead of {full // 1024} KB")


if __name__ == "__main__":
    for t in [globals()[f"test_{n}"] for n in sys.argv[1:]] or [test_while_filling, test_around_submit, test_live]:
        t()
# Cups_Y1106
