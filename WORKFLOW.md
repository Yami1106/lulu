# How Lulu fills in an application

```mermaid
flowchart TD
    J[Job link approved by the owner] --> R[Read the posting and tailor the resume]
    R --> F[Open the form and find every box]
    F --> Q{What is this box asking?}
    Q -->|a rule knows| A[Take the saved detail]
    Q -->|unclear| T[The crew compares notes]
    T -->|they agree| A
    T -->|they don't| O[Ask the owner]
    Q -->|legal, consent or identity, not settled by a saved detail| O
    A --> P{Does an option say exactly that?}
    P -->|yes| W[Fill the box]
    P -->|no| O
    O --> W
    W --> B[Read every box back from the page]
    B --> G{Final check}
    G -->|everything matches and all six accept| S[Send, by the owner's rule]
    G -->|anything else| O2[The owner decides]
    S --> K[Record what was sent]
```

## The crew

There is one language model and six small specialists. Each looks at a box in its own way.

| Name | Job |
|---|---|
| Doomking | Finds every box and reads what it asks |
| Cupsy | Fetches the owner's true answer |
| Haba | Matches the answer to the choices on offer |
| Spirit | Signs in where the owner allowed it, and finds the button that moves on |
| Mel | Drafts open questions in the owner's words |
| Lac | Reads everything back at the end and goes over it with Lulu |

They only settle what a box is *asking*. The answer always comes from the saved details.

## The final check

A form goes out without asking only when all of this is true:

1. All six specialists accept it.
2. 98 to 100% of the filled boxes come from the owner's own details and read back correctly from the page.
3. Nothing on the form contradicts a saved detail.
4. No question is left that only the owner can answer.

Otherwise it waits for the owner. When in doubt, she asks.

## How she gets better

1. **Measure** on forms she has never seen, with made-up applicants.
2. **Sort** the mistakes by cause.
3. **Fix the cause**, never one particular wording.
4. **Check** on forms from other employers. If it isn't better there, she only memorized it, and the change is dropped.
5. **Exam** on a third group that nobody looks at in between.

Two numbers count: how many of the boxes she fills are **true**, and how many of the boxes she could fill she **does** fill. The first always goes before
the second.

## How private details stay private

- They live only on the owner's machines. The app is reachable only from the owner's own devices.
- The default model runs on the server, so forms are filled without sending details to an outside AI service.
- Before anything is published, a check searches it for the owner's details and stops if it finds one.
- Tests and examples use made-up people and made-up companies.

<!-- Cups_Y1106 -->
