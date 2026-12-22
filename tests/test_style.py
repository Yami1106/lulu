"""Style pipeline checks with made-up data (no real mail). Run: python -m tests.test_style"""
import json
import mailbox
import re
import tempfile
import zipfile
from email.message import EmailMessage
from pathlib import Path

from lulu import confidential, style

ME = "alex@example.edu"


def _msg(frm, to, subject, body, html=False):
    m = EmailMessage()
    m["From"], m["To"], m["Subject"], m["Date"] = frm, to, subject, "Mon, 02 Nov 2026 10:00:00 -0500"
    if html:
        m.set_content(body, subtype="html")
    else:
        m.set_content(body)
    return m


def main():
    tmp = Path(tempfile.mkdtemp())
    style.STYLE_DIR, style.CORPUS, style.PROFILE = tmp, tmp / "corpus.jsonl", tmp / "profile.json"
    style._settings = lambda: {"my_addresses": [ME], "local_only_sources": {"uni"}}
    confidential._RE = re.compile("secretclient", re.I)          # stand-in protected keyword

    box = mailbox.mbox(str(tmp / "mail.mbox"))
    box.add(_msg(ME, "prof@uni.edu", "RA position",
                 "Prof. Smith,\n\nI read your recent paper on learned odometry and had a question about the "
                 "loss you used for the scale term. Would you have time for a short call next week?\n\n"
                 "Best,\nAlex\nMS student | example.edu | 555-0100\n\n"
                 "On Mon, Nov 2, 2026 at 9:00 AM Prof Smith <prof@uni.edu> wrote:\n> old quoted text here"))
    box.add(_msg("someone@else.com", ME, "Hi", "This was written by someone else entirely, not by you at all."))
    box.add(_msg(ME, "friend@x.com", "re", "ok thanks"))
    box.add(_msg(ME, "boss@x.com", "Update", "Here is the weekly update for the SecretClient work, with all "
                 "the numbers from the last sprint and what we plan to ship next week."))
    box.add(_msg(ME, "lab@uni.edu", "Meeting", "<p>Hi all,</p><p>I can't make Thursday's lab meeting because of "
                 "a midterm, but I'll send my slides tonight so you can go through them.</p><p>Thanks,<br>Alex</p>",
                 html=True))
    box.flush()

    r = style.import_mbox(tmp / "mail.mbox", source="uni")
    assert r["added"] == 2 and r["protected_left_out"] == 1 and r["local_only"], r
    items = [json.loads(l) for l in style.CORPUS.read_text().splitlines()]
    prof_mail = next(i for i in items if i["subject"] == "RA position")
    assert "quoted" not in prof_mail["text"] and "555-0100" not in prof_mail["text"], prof_mail["text"]
    assert prof_mail["text"].rstrip().endswith("Best,\nAlex"), prof_mail["text"]
    assert prof_mail["audience"] == "professor"
    assert all("someone else" not in i["text"] for i in items)
    assert any("midterm" in i["text"] and "<p>" not in i["text"] for i in items)
    # local-only mail never comes back for prompts to an outside AI service
    assert style.similar("call about odometry paper") == []
    assert style.similar("call about odometry paper", allow_local_only=True)[0]["subject"] == "RA position"

    mine_tex = (r"\documentclass{article}\begin{document}\section{Approach} We fuse IMU and camera data in a "
                r"sliding window, which keeps the filter small enough to run on a laptop while still recovering "
                r"metric scale~\cite{x}. In practice we found that the gating network mattered more than depth.\n\n"
                r"Our results show $e=0.12$ m error on the hardest sequences, and the failure cases came from fast "
                r"rotations where motion blur hid most features.\end{document}")
    ai_tex = (r"\begin{document}In today's fast-paced world, this paper delves into the rich tapestry of "
              r"robotics, showcasing a pivotal and seamless approach that underscores the realm of perception. "
              r"Moreover, it delves deeper into the tapestry, showcasing pivotal insights that underscore a "
              r"seamless realm of robotics research and fostering innovation in a tapestry of ideas.\end{document}")
    for name, tex in (("mine-report.zip", mine_tex), ("ai-draft.zip", ai_tex)):
        with zipfile.ZipFile(tmp / name, "w") as z:
            z.writestr("main.tex", tex)
        style.import_overleaf(tmp / name)
    items = [json.loads(l) for l in style.CORPUS.read_text().splitlines()]
    assert any(i["label"] == "ai" for i in items) and any(i["label"] == "mine" and i["kind"] == "document" for i in items)
    doc = next(i for i in items if i["label"] == "mine" and i["kind"] == "document")
    assert "cite" not in doc["text"] and "\\" not in doc["text"], doc["text"]
    try:
        style.import_overleaf(tmp / "mine-report.zip", label="nobody"); raise SystemExit("bad label accepted")
    except SystemExit as e:
        assert "mine" in str(e)

    prof = style.build_profile()
    assert prof["samples"]["emails"] == 2 and prof["samples"]["ai_documents"] >= 1
    assert "tapestry" in prof["ai_markers_from_your_ai_docs"], prof["ai_markers_from_your_ai_docs"]
    issues = style.lint("I hope this email finds you well. This work delves into a tapestry of ideas.")
    assert any("finds you well" in i for i in issues) and any("tapestry" in i for i in issues), issues
    assert style.lint("Hi Prof. Smith, could we move our meeting to Friday? Thanks, Alex") == []

    from ml.style import prepare
    from unittest import mock
    assert prepare.REWRITE_INSTRUCTION == style.REWRITE_INSTRUCTION, "rewrite prompt must match training"
    made = []
    def fake_neutral(t):
        made.append(t)
        return "NEUTRAL: " + t.upper()
    with mock.patch.object(prepare, "neutral", side_effect=fake_neutral):
        prepare.main(corpus=style.CORPUS, out=tmp / "train", new_neutral=1)
        sft = [json.loads(l) for l in (tmp / "train" / "sft_train.jsonl").read_text().splitlines()]
        rw = [r for r in sft + [json.loads(l) for l in (tmp / "train" / "sft_val.jsonl").read_text().splitlines()]
              if r["instruction"].startswith(style.REWRITE_INSTRUCTION)]
        assert len(made) == 1 and len(rw) == 1, (made, rw)          # at most new_neutral per run
        assert rw[0]["instruction"].endswith("NEUTRAL: " + rw[0]["output"].upper())   # neutral -> owner's text
        prepare.main(corpus=style.CORPUS, out=tmp / "train", new_neutral=5)
        assert (tmp / "train" / "rewrite_count.txt").read_text() == str(len(made)) and len(made) > 1, "cached + new"
        n = len(made)
        prepare.main(corpus=style.CORPUS, out=tmp / "train", new_neutral=5)
        assert len(made) == n, "nothing made twice (cached)"
    calls = []
    def echo_first(t):                 # first piece given back unchanged: the rest still get made
        calls.append(t)
        return None if len(calls) == 1 else "N: " + t
    with mock.patch.object(prepare, "neutral", side_effect=echo_first):
        prepare.main(corpus=style.CORPUS, out=tmp / "train2", new_neutral=2)
    assert len(calls) > 1 and (tmp / "train2" / "rewrite_count.txt").read_text() != "0", calls
    def down(t):
        raise OSError("connection refused")
    with mock.patch.object(prepare, "neutral", side_effect=down) as m:
        prepare.main(corpus=style.CORPUS, out=tmp / "train3", new_neutral=5)
    assert m.call_count == 3 and (tmp / "train3" / "rewrite_count.txt").read_text() == "0", "Ollama down: stop after 3"
    prepare.main(corpus=style.CORPUS, out=tmp / "train", new_neutral=-1)
    sft = [json.loads(l) for l in (tmp / "train" / "sft_train.jsonl").read_text().splitlines()]
    assert sft and all(r["instruction"].startswith("Write a") for r in sft)
    assert (tmp / "train" / "ai_rejected.jsonl").read_text().strip()
    # Claude Code history: typed prompts, typed answers and mid-turn messages kept; the rest dropped.
    proj = tmp / "projects"
    (proj / "normal-project").mkdir(parents=True)
    (proj / "SecretClient-app").mkdir()
    lines = [
        {"type": "user", "timestamp": "2026-12-01T10:00:00Z", "message": {"content": "make the planner faster pls"}},
        {"type": "user", "timestamp": "2026-12-01T10:01:00Z", "message": {"content": [
            {"type": "text", "text": "<system-reminder>internal</system-reminder>"},
            {"type": "text", "text": "why does joint 3 never converge"}]}},
        {"type": "user", "isMeta": True, "message": {"content": "meta stuff"}},
        {"type": "user", "message": {"content": "<command-name>/clear</command-name>"}},
        {"type": "user", "message": {"content": "This session is being continued from a previous conversation..."}},
        {"type": "user", "message": {"content": "check this <pasted_content id=\"1\">PASTED TEXT</pasted_content id=\"1\">"}},
        {"type": "user", "message": {"content": "notes for the SecretClient report"}},
        {"type": "user", "message": {"content": [{"type": "tool_result", "content": "ok"}]},
         "toolUseResult": {"questions": [{"options": [{"label": "Yes"}, {"label": "No"}]}],
                           "answers": {"q1": "Yes", "q2": "only if it's free, i can't pay"}}},
        {"type": "attachment", "timestamp": "2026-12-01T10:05:00Z",
         "attachment": {"type": "queued_command", "prompt": "also make it pink", "origin": {"kind": "human"}}},
        {"type": "user", "message": {"content": "Task (from the session that started this one): build X"}},
    ]
    (proj / "normal-project" / "s.jsonl").write_text("\n".join(json.dumps(l) for l in lines))
    (proj / "SecretClient-app" / "s.jsonl").write_text(json.dumps(
        {"type": "user", "message": {"content": "client work that must never be read"}}))
    style.PROMPTS_MD, style.LULU_LOG = tmp / "prompts.md", tmp / "lulu_prompts.jsonl"
    r = style.extract_claude_history(proj)
    md = style.PROMPTS_MD.read_text()
    for keep in ("make the planner faster pls", "why does joint 3 never converge", "check this",
                 "only if it's free", "also make it pink"):
        assert keep in md, keep
    for drop in ("internal", "meta stuff", "/clear", "being continued", "PASTED TEXT", "SecretClient",
                 "must never be read", "Task (from", "\nYes\n"):
        assert drop not in md, drop
    assert r["skipped"] == {"protected project (not opened)": 1, "protected prompt": 1}, r
    style.log_prompt("find me SLAM internships near Boston")
    style.log_prompt("SecretClient numbers please")                     # protected: never logged
    assert "SecretClient" not in style.LULU_LOG.read_text()
    style.log_prompt("pelase make teh plot bigger")
    log_before, md_before = style.LULU_LOG.read_text(), style.PROMPTS_MD.read_text()
    from unittest import mock
    from lulu import spelling
    calls = []
    def fake_fix(t, keep="", confirm=True):
        calls.append(t)
        out = t.replace("pelase", "please").replace("teh", "the")
        return out, [("pelase", "please"), ("teh", "the")] if out != t else []
    with mock.patch.object(spelling, "fix", side_effect=fake_fix):
        # 5 kept prompts + 2 logged; "check this" is under 3 words, so it isn't used for training
        r = style.import_prompts()
        assert r["total_prompts"] == 6 and r["spelling_fixed_in"] == 1, r
        texts = [i["text"] for i in style._load_corpus() if i["kind"] == "prompt"]
        assert "please make the plot bigger" in texts and not any("pelase" in t for t in texts)
        assert style.LULU_LOG.read_text() == log_before and style.PROMPTS_MD.read_text() == md_before, \
            "the original prompts are never changed"
        n = len(calls)
        style.import_prompts()
        assert len(calls) == n, "each prompt is spell-checked once (cached)"

    # claude.ai export: only the owner's typed text; Claude's replies, pasted logs/code and protected chats dropped
    export = [
        {"name": "Planner bug", "summary": "", "chat_messages": [
            {"sender": "human", "created_at": "2026-11-01T09:00:00Z",
             "text": "why does it fail after step 2?\n[Step 1] Extracting predicates...\n=====\n"
                     "Traceback (most recent call last):\n  File \"p.py\", line 4\nValueError: bad state\n"
                     "i already reset the env, any ideas"},
            {"sender": "assistant", "text": "Here is the fix from Claude, which must not be used."},
            {"sender": "human", "text": "% your code here\nfor i = 1:n\n  J(:,i) = t;\nend"},
            {"sender": "human", "text": "make it twice as fast but keep the plots the same"}]},
        {"name": "SecretClient website", "summary": "", "chat_messages": [
            {"sender": "human", "text": "this chat must never be read at all"}]},
    ]
    (tmp / "conversations.json").write_text(json.dumps(export))
    r = style.import_claude_export(tmp / "conversations.json")
    md = style.PROMPTS_MD.read_text()
    assert "why does it fail after step 2?\ni already reset the env, any ideas" in md
    assert "make it twice as fast" in md
    for drop in ("Extracting predicates", "Traceback", "ValueError", "from Claude", "J(:,i)", "never be read"):
        assert drop not in md, drop
    assert r["skipped"]["protected chat (not read)"] == 1 and r["skipped"]["empty after removing pasted/code text"] == 1, r
    assert "make the planner faster pls" in md          # earlier prompts kept (merge, not overwrite)

    print("style ok: sent-only, quotes/signatures stripped, protected left out, local-only kept from prompts, "
          "LaTeX cleaned, labels enforced, AI markers learned, lint, prompts spell-fixed (originals kept), "
          "training data built")


if __name__ == "__main__":
    main()
# Cups_Y1106
