# Lulu: start here

Read context.md before working in this repo, above all "Rules for anyone (or any AI agent) working in this repo".

**Every push gets a version number** (v1, v2 ..., on both computers): run `python scripts/version.py "what is new, in one plain
sentence"` after pulling and right before pushing, and commit `VERSIONS.md`. See *Version numbers* in context.md.

**On the owner's Windows laptop:** at the start of a session, run `git pull` (if there are uncommitted changes,
leave them alone and tell the owner). Then look at "For the Windows laptop" in Instructions.md. If an item there is
marked (open) and its *Result* says "not run yet", tell the owner in a line and do its Part 1, unless they asked
for something else first. Follow its limits: ask before any download, and do Part 2 only after the owner's yes.

**On the Ubuntu server:** follow "Instructions to server" in context.md, and skip "For the Windows laptop". **Do every
open item under "Owner's instructions" in Instructions.md now, in this session**: the owner doesn't want them to wait for the
6-hourly check. (Without a session open, auto-update starts Claude on new instructions by itself: `server/claude-now.sh`.)
