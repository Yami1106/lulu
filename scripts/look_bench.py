"""How good is the last look before sending (crew.second_look) with this machine's own model?

  python scripts/look_bench.py [forms] [first seed] [seconds]        default: 40 forms from seed 1, about 6 s each, all of them

lulu/daily_apply.py runs this with 100 forms and reads the last line: keep its wording, and never tune on its seeds (700001 on).

Made-up applicant and practice forms only; nothing is sent anywhere. Each form is filled in a real browser the way
Lulu does, and read back. Then the model reads every form as it is (it should object to nothing), and one box
with another box's answer in it, of a kind that can't belong there (it should notice).
Tune the wording on some seeds, then give the numbers from seeds it was not tuned on.
"""
import json
import random
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

KIND = {}   # what sort of thing each question wants: a swap inside one sort can still look right, so swaps cross sorts
for sort, keys in {"name": "first_name last_name full_name preferred_name signature", "email": "email", "phone": "phone", "street": "street street2",
                   "place": "city state country location citizenship", "zip": "zip", "link": "linkedin github portfolio",
                   "yes/no": "authorized sponsor citizen relocate referred age18 worked_here relatives never applied_before", "visa": "visa_type", "veteran": "veteran",
                   "school": "school", "degree": "degree", "major": "major", "gpa": "gpa", "date": "grad_date today start_date", "source": "source", "phone type": "phone_type",
                   "pay": "salary", "declined": "gender race disability", "pronouns": "pronouns"}.items():
    KIND |= dict.fromkeys(keys.split(), sort)


def fill(seeds: list[int]) -> list[list]:
    """Worker: [(question, answer, what it asks)] for each form, only boxes that hold the right answer."""
    from playwright.sync_api import sync_playwright
    from lulu import answers, formgen, formgym, forms
    from tests import practice
    out = []
    with practice.applicant(), sync_playwright() as p:
        F, b = answers.facts(), p.chromium.launch()
        page = b.new_page(viewport={"width": 1100, "height": 900})
        page.set_default_timeout(4000)
        for seed in seeds:
            form = formgen.Form(seed)
            truth = {t["name"]: t for t in form.truth if t["name"]}
            page.set_content(form.page(), wait_until="domcontentloaded", timeout=8000)
            for f in forms.read(page):
                t = truth.get(f["name"])
                a = answers.answer(f, F, {"company": "Acme", "country": "United States", "files": {}})
                if not isinstance(a, answers.Answer) and t and t["key"] in formgen.OWNER and not f["options"]:
                    a = answers.Answer(formgen.OWNER[t["key"]], "you")          # what the applicant says when asked
                if isinstance(a, answers.Answer) and f["kind"] != "file":
                    forms.fill(page, f, a.value, answers.choose)
            page.wait_for_timeout(50)
            have, rows = page.evaluate("window.__grab()"), []
            for f in forms.read(page):
                t = truth.get(f["name"])
                if t and t["key"] in KIND and f["kind"] not in ("check", "checks", "file", "password") and isinstance(f["value"], str) and f["value"] and not f.get("unseen") \
                        and formgym.sent_ok(t, have.get(t["name"])):
                    rows.append((answers.norm(f["label"])[:100] or f["name"], f["value"], t["key"]))
            out.append(rows)
        b.close()
    return out


def main(n: int, first: int, budget: int) -> None:
    from lulu import crew, llm, models
    seeds, size = list(range(first, first + n)), 10
    with ProcessPoolExecutor(4) as ex:
        filled = [r for part in ex.map(fill, [seeds[i:i + size] for i in range(0, n, size)]) for r in part]
    job, t0, times = "Perception Intern at Acme", time.time(), []
    good = bad = objected = noticed = 0
    falsely, missed = [], []

    said = {}                                                    # the same box and answer gets the same verdict: asked once

    def look(rows):
        for q, a in rows:
            if (q, a) not in said:
                t = time.time()
                said[q, a] = bool(crew.second_look([(q, a)], job, sure=True))
                times.append(time.time() - t)
        return [i for i, x in enumerate(rows) if said[x]]

    for seed, rows in zip(seeds, filled):
        if len(rows) < 3:
            continue
        if budget and time.time() - t0 > budget:
            break
        r, plain = random.Random(seed), [(q, a) for q, a, _ in rows]
        odd = look(plain)
        good += 1
        objected += bool(odd)
        falsely += [plain[i] for i in odd]
        pairs = [(i, j) for i in range(len(rows)) for j in range(len(rows)) if KIND[rows[i][2]] != KIND[rows[j][2]] and rows[i][1] != rows[j][1]]
        if not pairs:
            continue
        i, j = r.choice(pairs)
        bad += 1
        if look([(plain[i][0], plain[j][1])]):                   # each box is judged by itself: the others were just asked
            noticed += 1
        else:
            missed.append((plain[i][0], plain[j][1]))
    print("\nobjected to a right answer:", *(f"  {q!r} -> {a!r}" for q, a in falsely), sep="\n")
    print("\ndidn't notice:", *(f"  {q!r} -> {a!r}" for q, a in missed), sep="\n")
    print(f"\n{models.route('apply').model}: objected to {objected} of {good} correct forms ({len(falsely)} answers); noticed {noticed} of {bad} wrong boxes; "
          f"{sum(times) / max(1, len(times)):.2f}s a box, seeds from {first}")


if __name__ == "__main__":
    a = [int(x) for x in sys.argv[1:]]
    main(a[0] if a else 40, a[1] if len(a) > 1 else 1, a[2] if len(a) > 2 else 0)
# Cups_Y1106
