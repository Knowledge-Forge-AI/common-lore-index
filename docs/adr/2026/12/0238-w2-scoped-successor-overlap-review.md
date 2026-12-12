# ADR 0238 W2 scoped successor overlap review

## Status

Accepted by the maintainer on 2026-12-10. Amends the cohort-construction step
of [ADR 0237](0237-w2-matched-successor-study-binding.md). The quality gate,
criteria, schedule and scorecard of ADR 0237 are unchanged.

## Context

Before the successor cohort is selected, each candidate case must be shown not
to overlap with exposed material: no paraphrase of an earlier question and no
equivalent gold. The previous procedure required a manual judgment of every
pair: 24 candidate cases against 36 historical cases, plus 276 internal pairs,
for 1,140 pairs and 2,280 judgments.

Automatic screens found no overlap. Normalized intent never matched exactly,
and the body screen found no exact or trigram match across 825 measured pairs.
Token similarity is low for most pairs: 94 pairs reach 100 per mille, and the
99th percentile is 190.

## Decision

The maintainer judges a screened set and a randomized audit instead of every
pair.

1. The screened set holds every pair with token similarity of at least
   100 per mille and every pair the body screen could not measure. The screen
   records only whether both sides were measured, so all unmeasured pairs are
   included.
2. A uniform sample of 60 pairs is drawn from the rest. The seed is generated
   and committed, with the threshold, sample size, input pins and pair-set
   digests, before any pair is shown.
3. If any audited pair is judged overlapping or unresolved on either prompt,
   the screen has failed and every remaining pair is judged.
4. A case with any judged overlapping or unresolved pair is ineligible. The
   existing ordering and allocation rules select the 12 sealed cases from the
   eligible cases. If fewer than 12 remain, W2 stops for a new decision.
5. The screen parameters, commitment and journal are bound into the cohort
   binding that ADR 0237 requires.

## Consequences

The manual workload falls from 2,280 judgments to about 920, unless the audit
fails. Sixty clean audit draws bound the overlap rate among unscreened pairs
below 5 % with about 95 % confidence. That is weaker than exhaustive review;
it is accepted because the exact, trigram and body screens found nothing.

This decision would be wrong if token similarity systematically misses
paraphrases that the audit happens not to draw, or if the ADR 0237 binding
cannot carry the screen parameters without a separately reviewed change.
