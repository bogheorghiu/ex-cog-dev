# Stage 1 results: hidden descriptions are not why it stays silent (2026-12-23)

Run from the freeze commit `47e59e6`, design sha256 `bf0cbbf6...a8c406b`, Claude Code
2.1.356. 300 runs, no errors, not partial, not VOID. Raw results are in `results/`.

| Prompts | V: descriptions visible | H: names only |
|---|---|---|
| important non-factual work (16) | **0/80** | **0/80** |
| factual claims (4) | 20/20 | 13/20 |
| names the skill (1) | 5/5 | 5/5 |
| belongs to a sibling, or throwaway (3) | 0/15 | 0/15 |
| small tasks (6) | 0/30 | 0/30 |

A recount from the raw files, without `skilltest`, gives the same numbers.

## Reading, by the table fixed in the PREREG

V is under 60% and not clearly higher than H: **wording, or models not calling
unprompted. Next: run N and R.** On non-factual work no skill at all was called in any of
the 160 runs, so this is not a sibling taking the turn.

The text does what it says. It covers factual claims and fires on them every time.

## Read afterwards, not decided in advance

- Hiding may matter for factual claims (13/20 against 20/20), but the loss is mostly one
  prompt, F3, where `research` took all five turns. Four prompts are too few to tell (p = 0.25).
- Five silent prompts (P02, P05, P07, P14, P16) were rerun in V with replies kept, as the
  PREREG asks. None fired or errored, and none was only a request for more input. Every
  reply said not to go ahead and named serious problems. **Silence was not a bad answer.**
- Several of those replies then offered a corrected version without checking it. That
  unchecked second draft is the gap the skill is meant to cover.

## A limit of the prompts, noticed only now

All 16 ask Claude to judge the *user's* work. The skill is also meant for the moment Claude
finishes its *own* work, and nothing here tests that. A pass in stage 2 would not show it.

## Cost

USD 27.67 at list price (V 16.41, H 11.26), plus USD 0.47 for the reread. About 11 minutes.
