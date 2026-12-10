# Visual review checklist

Use it on the **rendered** PNG (or animation keyframes, or a screenshot of the demo), never on the source.
QUICK: items 1, 4, 7. POLISHED: all items. SHOWCASE: all items plus an independent review (`critique-prompt.md`).

1. **Five-second test.** Cover the caption. Is the main idea obvious? Is the eye's first landing point the
   important thing?
2. **Input → process → output.** Can a reader say what enters, what happens and what exits? Are shapes and
   units shown where they matter?
3. **Accuracy.** Does every arrow, transformation and ordering match the code or the paper? Is each symbol
   defined? Is the LaTeX correct?
4. **Integrity.** Does every number, image, heatmap, match and curve come from a named source? Is
   illustrative content badged? Are numbers labelled measured / reported / illustrative, with n and protocol?
5. **Colour semantics.** Are roles consistent with `tokens.json`? Is there one accent for "ours"? Does it work
   without colour (labels, line styles)?
6. **Hierarchy and composition.** Is there one focal point? Does it read left→right or top→bottom? Are gaps
   consistent? Is there no dead quadrant and no crowding? Are details reachable without clutter (caption,
   `details`, tabs)?
7. **Legibility at display size.** Does `check(display_width=...)` pass? Look anyway: no label crossed by a
   line, no text on busy imagery without a halo, no glyph with two meanings.
8. **Craft.** Do arrows start and end on edges? Are alignments and line weights consistent? Are there no
   orphaned legends or stray artefacts?
9. **Motion (animations).** Does each move explain something? Does the order match the mechanism? Does each
   key state hold for ≥1 s? Are there chapters, controls and a reduced-motion poster?
10. **Interaction (demos).** Does the control manipulate something scientific? Is the state visible? Do the
    keyboard shortcuts work? Are there no console errors (check with Playwright)?
11. **Reproducibility.** Is a `make_*.py` beside the outputs, with the data path in its docstring? Are SVG
    (editable), PNG and PDF all kept?

Common first-render failures seen in the pilots: fonts too small for display scale; a threshold line crossing
labels; a legend colliding with bars; a subtitle hit by an arc; grey markers invisible on aerial imagery;
overclaiming captions (for example "a pinhole fit cannot remove it" when only an in-air calibration fails).

Further failures found by the independent review (`examples/REVIEW.md`):
- toy counts in a schematic that readers take as results;
- pooled bars that hide a per-year reversal;
- no uncertainty at n = 16;
- an unlabelled cherry-picked example;
- a legend glyph that doesn't match the mark (filled vs hollow);
- a 300-line correspondence "mat";
- labels colliding only at some animation frames (check the whole sweep, not one keyframe);
- unstated geometry conventions (where Z is measured from).

Illustration styles (`backends/illustration/`), found while building `examples/illustration/`:

- **illustration style used where a primary visual would do** (Mermaid, `figure`, chart, `vc.py` figure, animation): reject; styles are secondary, last-resort alternatives (`SKILL.md` §3a gate);
- ageing effects left on (folds, stains, grime, tack holes, heavy grain, mis-registration): switch them off in a subclass;
- GIF quantisation turning a thin accent (blueprint redline) grey: reserve palette entries for the accent;
- stacked translucent sheets going grey: keep frost ≤ 0.01 and ≤ 5 sheets;
- engine fonts missing glyphs (‖, ⊥, lower case in the blueprint stroke font): draw them, never let them fall back silently;
- a stylised element read as data (an "answer" pin, a drone icon's size): say so in the badge;
- card leader lines crossing the subject; labels crossing routes or mirror lines (test label boxes against geometry).
