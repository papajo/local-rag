# Backlog

Two lists, one file (the "two backlogs" idea from Matt Wynne's software
factory talk, Modern Software Engineering, 2026-11-25):

- **Product backlog**: what local-rag itself should do better.
- **Kaizen backlog**: what the way we build and check it should do
  better: tests, reviews, docs, process.

Work alternates between the two. Ship a product fix, then look at what
went wrong while doing it, and add or fix a Kaizen item.

## The loop (rules)

1. **Spec first.** A new bug or wish gets a scenario in `features/` that
   says, in plain English, what should happen. If it isn't being fixed
   now, tag it `@known-failure` and add a product item below.
2. **Fix, then untag.** When the fix lands, the run prints
   `KNOWN-NOW-OK`: remove the tag and close the item here.
3. **Every miss is a Kaizen item.** A bug that got past review, a wrong
   status in a doc, a check that didn't run: write down what would have
   caught it.
4. **The specs are the contract.** The human owner reads every word of
   `features/*.feature`. The code under them can change freely as long as
   `local-rag eval` exits 0.

Status: `open` · `doing` · `done (date)` · `dropped (why)`

## Product backlog

| ID | What's wrong | Guarded by | Likely fix | Status |
|---|---|---|---|---|
| P1 | A synonym the documents don't use ("homemade" vs "home-cooked") is declined though the answer is there (false decline) | `features/06` K1 | Embeddings (the SIE swap), not threshold tuning | open |
| P2 | A question that shares a name with an unrelated passage ("executive director's salary") gets that passage quoted (false answer) | `features/08` K2, V1 to V3 | Missing-value check: a money question (salary, fee, budget) is declined when no quoted passage names that kind of value | done (2026-11-28) |
| P3 | "What is the deadline for the flat fee?" still quotes "What the flat fee covers" first via RAG fallback | `features/06` K3, `features/05` R1 | Stronger relevance signal (embeddings). A literal "passage must mention the deadline" rule was tried and dropped: it wrongly declined "How much does document review cost?" | open |
| P4 | `ask` reads Markdown folders only; it does not read the LanceDB index built by `ingest` (Qodo PR #1, finding 2) | none yet: needs a spec once decided | Decide: point `ask` at LanceDB, or document Markdown-only as the design | open (decision) |
| P5 | Review queue has no cross-process lock (Qodo PR #2, finding 2) | none | File lock around queue writes | open (low risk) |
| P6 | RAG fallback runs the hybrid search twice (Qodo PR #2, finding 6) | none | Reuse the first result; performance only | open (low risk) |
| P7 | Default review-queue path for a wheel install points inside the package (Qodo PR #2, finding 10) | none | Default to a user data folder; `--queue` / `$LOCAL_RAG_REVIEW_QUEUE` work today | open |
| P8 | Follow-ups remember one turn only | `features/04` M1 to M4 | Only if a real user needs more | open (by design) |
| P9 | Anyone could get any answer: a volunteer asking for the executive director's salary got the board-only figure, quoted and cited ("CEO salary" case) | `features/07` A1 to A6, eval Part 4 | `<!-- access: role -->` tag; restricted files left out of the index unless `ask --role` matches; `ingest` skips tagged files | done (2026-11-28) |
| P10 | `--role` is a label the caller passes, not a sign-in | none (needs a design) | Take the role from the web UI login / an API token when a real deployment needs it | open |
| P11 | "Price of an uncontested divorce" declines instead of finding the flat fee (word gap, like K1). Before the P2 fix it was a false answer from the intake checklist | `features/06` K4 | Embeddings or a small synonym list | open |

## Kaizen backlog

| ID | What went wrong / what's missing | What would catch it | Status |
|---|---|---|---|
| Z1 | Eval cases were JSON only. A non-programmer couldn't read what the assistant is promised to do | Plain-English Gherkin specs in `features/`, run as Part 5 of `local-rag eval`, plus a check that every eval case id has a spec | done (2026-11-26) |
| Z2 | PR #2 was merged about a minute after it opened, before Qodo's review landed, so main carried two wrong answers | Branch protection on `main`: require a review and passing checks before merge (repo Settings → Branches) | open (owner's setting) |
| Z3 | Nothing runs the eval on a pull request; it only runs when someone remembers | A GitHub Action that runs `python -m local_rag.evaluate` on every PR and blocks on a non-zero exit | open |
| Z4 | `docs/p1-rag-upgrade.md` and `docs/p1-demo-script.md` predate the router, review queue and specs | Update them; add "docs touched?" to the PR checklist | open |
| Z5 | Test cases live in two places (`eval/*.json` and `features/`) | Parity check (done) keeps ids aligned. Next: generate one from the other, or make `features/` the single source | open |
| Z6 | K1 to K3 can't move until the TF-IDF stand-in is swapped for embeddings | One decision: when to do the SIE swap. Then re-run and untag whatever passes | open (decision) |
| Z7 | A scenario with no "Then" checks still passes (Qodo PR #5, finding 2) | Require at least one assertion step per scenario in `specs.py`; a scenario that only asks a question must fail | open |
| Z8 | An "it cites" check on a declined answer passes whatever file it names (Qodo PR #5, finding 3) | On a decline, a cites step must fail — a decline cites nothing, so the step to use is "it cites nothing" | open |
| Z9 | Spec coverage counts tags only, so a tag on the wrong scenario still counts as covering that eval case (Qodo PR #5, finding 4) | Check the scenario actually asks the tagged case's question, or generate the specs from the eval ids | open |
| Z10 | One bad spec file crashed the whole eval with a traceback and no results (Qodo PR #5, finding 5) | Guard `run_specs()` in `evaluate.py`: report the spec error as Part 5 failing and exit 2 | done (2026-11-27, local only, unpushed) |
| Z11 | The eval only checked "is the answer from the right file", never "should this person see it", so a correct-but-leaking answer passed | Access specs in `features/07`: every route (list, phrase, section, RAG, decline quote) checked for no restricted text, citation or file name | done (2026-11-28) |

## Done log

- 2026-11-26 Z1: `features/` (6 files, 35 scenarios covering all 36 eval
  cases), `src/local_rag/specs.py` (stdlib runner, no new dependency),
  Part 5 in `local-rag eval`. Checked that the runner catches a wrong
  route, a missing spec, an unknown step, a router that always declines,
  and altered quotes.
- 2026-11-27 Qodo review of PR #3 (3 findings), fixed on top of Z1: a
  decline cites the chunk its refusal sentence came from (also: extra
  spaces inside "does not" no longer hide a refusal); JSON and review-queue
  citations carry `level`/`label`, and listing citations have no chunk
  pointer; listing evidence is the real H1 line. A failing check was
  added first for each (eval Part 4, 15 checks), then fixed. Z2/Z3 would
  have caught these before merge only if Qodo's review was required;
  still open.
- 2026-11-27 Qodo review of PR #5 (5 findings, all about the specs):
  finding 1 (the 3 PR #3 fixes had no plain-English spec) partly fixed the
  same day, local only, unpushed: new steps "the decline names", "the
  listing citations are document-level", "each listing citation's evidence
  is a line from its own file", with scenarios R4/R5/R6 in `features/05`.
  Honest limit found while writing them: only R5 fails on the old code.
  R4 and R6 pin the behaviour on the real files, but no bundled document
  triggers the old bugs (no double-spaced refusal sentence, no oddly
  spaced heading), so those two cases stay covered by the synthetic
  checks in eval Part 4. Finding 5 fixed the same day: a bad spec file
  now reports as Part 5 failing with exit 2 instead of crashing the eval.
  Findings 2–4 logged as Z7–Z9, not fixed yet.
- 2026-11-28 P9 / Z11 (the "CEO salary" case, from Sai Gayatri Vadali's
  free AI engineering course intro): added the invented board-only file
  `sample_corpus_nonprofit/06-staff-pay.md` and six scenarios in
  `features/07_access.feature` first. On the old code 5 of 6 failed: the
  salary was quoted to a volunteer and to a caller with no role, the
  board-only file showed in the document list, an exact phrase pulled its
  pay band, and a decline quoted it as "what the documents do say". Then
  added the `<!-- access: ... -->` tag and `ask --role`; all 41 gated
  scenarios pass, Parts 1 and 2 unchanged. Checked that turning the role
  check off makes 5 scenarios and 4 rule checks fail. (K2 fixed the same day, see below.)
- 2026-11-28 P2 / K2 fixed: moved K2 out of the known failures into
  `features/08_missing_value.feature` with three new scenarios (V1 pay
  question declined, V2 board still gets the salary, V3 "cost" still finds
  the $200/hour fee). Failing first: K2 and V1 failed, V2 and V3 passed.
  Fix: if a question asks for a kind of money value (salary/pay, fee/price,
  budget) and no passage to be quoted names that kind, decline plainly,
  with no quote. Applied to RAG and to the section/phrase routes. All 45
  gated scenarios pass; Part 1 unchanged; Part 2 K2 now passes, nothing
  else moved. Turning the check off makes K2 and V1 fail. Side effect
  found by probing: "What is the price of an uncontested divorce?" used to
  answer from the wrong file and now declines; logged as K4 / P11.
