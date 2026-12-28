# Lulu: a private career and research agent

Lulu is a personal assistant that runs on a small server at home. She finds jobs, prepares applications, keeps a resume current, tracks grades and
reads new research papers. She thinks with a local open-source model, so personal details stay on her owner's own machine.

**This page is an overview.** Lulu is in daily use, so her code and data are private. Nothing personal is stored here, not even encrypted.

## What she does

| Job | How |
|---|---|
| Finds openings | Reads public job lists and ranks them against what her owner is looking for |
| Prepares applications | Reads the form, fills it from saved details, and tailors a one-page resume using only true things |
| Knows when to ask | Anything she isn't sure about, or that only her owner can decide, becomes a question on the phone |
| Tracks progress | Keeps a list of applications and their status |
| Studies | Practices every night on made-up forms, and keeps the result only when it beats the day before |
| Research digest | Picks new papers and suggests project ideas |
| Writing | Drafts text in her owner's own style, learned on the server |

## How it fits together

```mermaid
flowchart LR
    O[Owner: phone or computer] <-->|private network| A[Lulu's app]
    A <--> L[Lulu]
    L <--> M[Local language model]
    L <--> C[Crew of six small specialists]
    L <--> D[(Saved details, only on the owner's machines)]
    L <--> B[Browser on the server]
    B <--> S[Job sites]
```

How an application moves from a job link to a sent form is described in [WORKFLOW.md](WORKFLOW.md).

## What she never does

- Guess a fact about her owner, or change one to fit a form
- Solve or dodge a CAPTCHA, or pretend to be a person
- Decide legal, consent or identity questions by herself
- Put confidential work into an application

## Built with

Python, a local model through Ollama (Qwen3 4B), six small learners trained on the processor at night, a browser she controls, and a React app for phone
and desktop. The server is an ordinary laptop with a 6 GB graphics card.

<!-- Cups_Y1106 -->
