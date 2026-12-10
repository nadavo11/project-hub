# Pilot F: chat answers with and without the visual-judgment pointer

**Setup.** Five questions, each answered by two fresh general-purpose agents in parallel (n=1 per cell).
- **before** follows `protocol_before.md`, the current `agent_presentation.md`.
- **after** follows `protocol_after.md`, which is the same text plus the "Visual judgment" paragraph.
- q5 is a proportionality control: a plain git question that should stay plain text.
- Wall time comes from `start.txt`/`end.txt` (epoch seconds written by each agent). The agents report their own tool-call counts.
- Words for q3/after include roughly 4.5k words of inline match JSON from the `correspondences` block.

| Question | Protocol | Wall time (s) | Tool calls | Words | Rich blocks |
|---|---|---|---|---|---|
| q1-gaussian-splatting | before | 25.9 | 6 | 520 | mermaid, table |
| q1-gaussian-splatting | after | 25.7 | 6 | 590 | mermaid |
| q2-cosine | before | 10.0 | 2 | 228 | none |
| q2-cosine | after | 16.4 | 3 | 262 | none |
| q3-feature-matching | before | 52.9 | 12 | 717 | mermaid, table, links |
| q3-feature-matching | after | 79.4 | 14 | 5439 | mermaid, correspondences |
| q4-householder | before | 32.6 | 5 | 472 | figure |
| q4-householder | after | 28.8 | 5 | 489 | figure |
| q5-control-git | before | 6.3 | 2 | 217 | none |
| q5-control-git | after | 7.0 | 2 | 241 | none |

**Observations (measured, n=1, so treat these as anecdotal).**
- **Baseline.** The existing protocol already produces visuals where they matter: Mermaid for 3DGS and LightGlue, and an SVG `figure` for Householder.
- **Control.** The pointer did not make q5 visual. It also added no visual to q2 (cosine), where an angle figure would arguably help.
- **The one behavioural change is q3, and it backfired.** With the pointer, the agent ran SuperPoint+LightGlue
  output from a real local result (`pointmatch-atlas`, HPatches `i_ajuntament`) into a `correspondences` block,
  with measured matches and the inlier rate against the ground-truth homography. That is good integrity. But the
  independent review (`../REVIEW.md`) found the render unreadable: about 300 near-parallel lines on an
  illumination-only pair. The answer also inlines about 4.5k words of JSON, and the agent spent 26 s and 2 tool
  calls more. Review scores were comprehension 3→2 and fit 4→2. Fix applied to the skill: subsample matches to
  40–80 and keep payloads in files (`SKILL.md` §4).
- **q4 (Householder)** is equal before and after, and both already draw an SVG `figure`. **q2 (cosine)** got no angle
  sketch in either version, which is a missed opportunity.
- **No regressions.** All 10 answers pass `validate_components`. Median latency change is under 7 s, apart from q3.

**Verdict.** On a protocol that already demands visuals, the pointer adds little to routine chat. Its one
behavioural effect was a richer but over-dense visual, now addressed by an explicit density rule. The control
stayed plain text. The skill's value lies in POLISHED/SHOWCASE work (pilots A–E). Pilot F does not demonstrate a
chat-quality gain; re-running it after the density rule, with n > 1, would be needed to claim one.
