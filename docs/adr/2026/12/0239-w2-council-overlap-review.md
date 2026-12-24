# ADR 0239 W2 council overlap review

## Status

Accepted by the maintainer on 2026-12-10. Supersedes the judging procedure of
[ADR 0238](0238-w2-scoped-successor-overlap-review.md). ADR 0237's quality
gate, criteria, schedule and scorecard are unchanged, as are ADR 0238's
eligibility rules. Rule 4 is amended for the supplement council's
second-round review by [ADR 0242](0242-w2-supplement-authoring-and-attempt-3.md).

## Context

ADR 0238 had the maintainer judge a screened set of pairs plus a seeded
audit. The maintainer instead directed a council of three models to judge
every pair, with the prompter reviewing their findings and referring to the
maintainer only pairs whose residual uncertainty stayed at or above 5 %.

## Decision

1. Three council members, each at high reasoning effort, independently judge
   all 1,140 pairs (paraphrase and equivalent gold) from the same
   instructions and the same case text: Claude Fable 5.2, GPT-6.2 Astra and
   Gemini 4 Neon.
2. A pair is settled as distinct when all three members judge it distinct on
   both questions with confidence of at least 0.95.
3. Every other pair goes to a second, deliberative round. Each member sees both
   cases and all first-round votes and reasons, and gives a probability of
   contamination. Contamination means that exposure to one case would advantage
   the system on the other beyond general capability. Two negative controls
   overlap only when they test the same control behavior on the same kind of
   restriction and source.
4. The prompter reviews every second-round pair, may consult the product
   source to resolve a factual question, and refers to the maintainer only
   pairs whose residual uncertainty remains at or above 5 %.
5. Similarity at the level of a task template is not contamination. ADR 0237's
   matched design requires each new case to share its calibration family's
   template; disjoint symbols, files and gold regions keep such pairs distinct.
6. ADR 0238's eligibility rules apply to the final dispositions: any overlap
   makes a new case ineligible, an internal overlap makes both ineligible, and
   fewer than 12 eligible cases stops W2.

## Consequences

Coverage is exhaustive rather than screened plus audited. The candidate cases
were shown to three model providers and to the prompter. None of them tunes
CLOE's retrieval, and the cases are not passed to implementation work; the
cohort binding records this exposure.

The 2026-12-10 run settled 1,096 pairs in the first round. Two rounds and the
prompter's review settled the remaining 44 without referral. One case
overlapped exposed negative controls and is ineligible, leaving 23 eligible
cases. Every allocation slot keeps at least one eligible candidate.

This decision would be wrong if the three models shared a blind spot for a
kind of paraphrase. The exact, trigram and body screens, which found nothing,
remain the independent check against that.
