# Independent visual review: pilots A–F

Reviewer: independent agent, 2026-12-10. I judged the rendered outputs at display scale, using the renders and screenshots in `~/.cache/projecthub-visual/tmp/review/`. I recomputed the numbers independently: the refraction geometry and selected counts and errors from `per_episode.json` (`split=="test"`).

Scores run from 1 to 5. Acc = accuracy, Comp = immediate comprehension, Vis = visual quality, Expl = explanatory value, Fit = integration fit.

| Item | Version | Acc | Comp | Vis | Expl | Fit |
|---|---|---|---|---|---|---|
| A HSA method | before: Mermaid/text, log#18 and log#21 | 4 | 2 | 2 | 3 | 3 |
| A HSA method | after: `hsa_method.png` | 4 | 4 | 4 | 4 | 4 |
| B SoftCache | before: paper `teaser.png` | 5 | 4 | 4 | 3 | 3 |
| B SoftCache | after: `softcache_teaser.png` | 3 | 4 | 4 | 4 | 4 |
| B SoftCache | after: `softcache_thumb.png` at 400 px | 3 | 3 | 3 | 2 | 4 |
| C Refraction | before: text only | 4 | 2 | 1 | 2 | 3 |
| C Refraction | after: poster and GIF | 5 | 4 | 3 | 5 | 4 |
| D Benchmark | before: log#21 tables | 5 | 2 | 2 | 2 | 4 |
| D Benchmark | after: `results.png` | 4 | 4 | 4 | 4 | 4 |
| D Benchmark | after: `failures.png` | 5 | 3 | 4 | 3 | 4 |
| E Explorer | before: log#21 tables | 5 | 2 | 2 | 2 | 4 |
| E Explorer | after: `hsa_explorer.html` | 5 | 4 | 4 | 5 | 3 |
| F q3 feature matching | before | 4 | 3 | 3 | 3 | 4 |
| F q3 feature matching | after: `correspondences` | 4 | 2 | 2 | 3 | 2 |
| F q4 Householder | before | 5 | 4 | 3 | 4 | 4 |
| F q4 Householder | after | 5 | 4 | 3 | 4 | 4 |
| F q5 control (git) | before and after | 5 | 5 | n/a | 4 | 5 |

## Verification performed

- **C (refraction).** Assumptions:
  - The camera centre sits d = 0.10 m behind a thin, zero-thickness port, with air between the camera and the port.
  - Z = 2.0 m is measured from the camera centre.
  - The error is lateral, compared at the same depth.
  - Pinhole: x = Z tan θa. True ray: x = d tan θa + (Z − d) tan θw, with sin θw = sin θa / 1.333.

  Results:

  | θa | θw | Lateral error |
  |---|---|---|
  | 35° | 25.49° | 0.425 m → **42 cm ✓** |
  | 40° | 28.83° | 0.549 m → **55 cm ✓** |
  | 36° | | 0.447 m → **46 cm ✓** (GIF frame) |
  | 7° | | 0.059 m → **6 cm ✓** |

  - If Z were measured from the port instead, the errors would be 45 cm and 58 cm, so the figure should state its convention.
  - The axis-crossing claim (3.3–5.2 cm behind the camera) also checks out. The crossing lies d(tan θa / tan θw − 1) behind the camera, which is 3.37 cm at 0° and 5.24 cm at 40° ✓.
- **D/A (benchmark).** Success@25 m on the test split matches the figures:

  | Method | 2025 | 2011 | Total |
  |---|---|---|---|
  | B1 | 8 | 2 | 10/32 |
  | B0 dino | 16 | 3 | 19/32 |
  | B3 | 14 | 7 | 21/32 |
  | M1 | 15 | 8 | 23/32 |
  | B2 v003 | 9 | 4 | |

  Individual errors also match:

  | Query (2011) | B3 | B0 | M1 | B1 |
  |---|---|---|---|---|
  | NE-07 | 10.9 | 58.5 | 2.6 | 174.3 |
  | SW-07 | 277.6 → "278" ✓ | 302.8 → "303" ✓ | | |
  | NE-00 | 294.3 ✓ | 299.8 ✓ | | |

  Caveat: the same file holds B3 replicates. `b3__v003rep` scores 8/16 on 2011 and `b3__v004` scores 9/16, while the figures show only the 7/16 run, with no variance or CI. log#21 itself reports paired CIs and "4 discordant pairs in one quadrant".

## A. HSA method figure (`pilot-a-hsa/hsa_method.png`)

This is a real improvement over the Mermaid version: three panels give the story (build, map, localize) and the outcome. Top defects:

1. **Bottom success bars (misleading encoding).** The bars pool 2025 and 2011, which hides the key fact: B0 is 16/16 on 2025 and only beats B3 there, while B3 wins only on 2011 (7 vs 3, n = 16). There is no CI, and B2 is absent although `results.png` includes it. Fix: split each bar into 2025 and 2011 segments, or add a "2011 only" column. Add B2, or state that it is omitted. Add the bootstrap CI or "n = 32, exploratory" next to the bars.
2. **Panel c, unlabelled cherry-pick.** The showcased query, NE-07 2011, is one of only 7/16 B3 hits on 2011, and its 10.9 m error is among B3's best. Fix: label it "example success; B3 fails 9/16 on 2011 (see failures)", or pair it with one failure thumbnail.
3. **Text illegible at display width (~1100 px).** These elements are about 8–9 px light grey: π/ρ values, "from polygons, never typed by an agent", "shaded: within 25 m (success)", "recomputed from per_episode.json", "cited ①–④", and "LLM agents: log#19". The 25 m shading in the per-query error bars is nearly invisible. Panel b's map shows every polygon in the same blue, so E0105 (the entity the text discusses) is not highlighted. Fix: raise the minimum size to about 11 px at display and darken the grey. Make the success zone a visible band or tick at 25 m. Outline E0105 in the map in the highlight colour.

Other issues:
- "11 map parts" in panel c is unexplained.
- The "206 entities · 560 attributes · 3,922 relations" counts were not verified by me.

## B. SoftCache teaser and thumbnail

### Teaser
1. **Misleading schedule comparison (accuracy).** The synthetic strip shows hard caching at "9 full passes / 50 steps" and SoftCache at "4 full passes / 17 steps", which visually implies a 2–3× advantage. The paper panel beside it reports 5.28× (SeaCache) vs 5.44× (SoftCache), nearly equal. The "hard caching" row is also not SeaCache. The "illustrative signal" pill is too weak to stop readers from reading the counts as results. Fix: drop the pass/step counts or grey them out as "toy", and caption the strip: "toy signal; counts are not the paper's speedups".
2. **"Landing between nodes" is not visible.** At display scale, the jump landings sit on or next to tick marks, so the core novelty (off-grid landing) does not come through. The paper's own teaser does this better with its magnified inset. Fix: add a zoom inset on one landing that shows it falling between two ticks, or offset the landings visibly.
3. **Legend and notation.**
   - The legend uses a filled orange dot for "reused residual / jump", but the marks are hollow orange rings.
   - The terminal black dot is unexplained.
   - In the jump stride, `a` means staleness, but in r_a it reads like an index.
   - The footer text (`a: staleness…`, `source: arXiv…`) is low-contrast and about 9 px.

   Fix: use a hollow ring in the legend, label the end dot "x̂₀", rename staleness to `s` or explain r_a, and darken the footer.

### Thumbnail (at 400 px)
1. **The schedule strip is illegible.** At about 8 px tall, its arcs and dots are noise. Fix: remove it, or show 3 large arcs.
2. **Unsupported headline.** "Diffusion, 3.5–6.9× faster." overgeneralizes: the speedups are reported on flow-matching DiTs (FLUX, Hunyuan, Wan) and are not credited to the paper. Fix: "Flow-matching DiTs, up to 6.9× faster (reported)".
3. **Subtitle unreadable.** "Training-free · reported on FLUX…" is about 8 px grey on dark, which is unreadable. The caption "cache headroom → longer, off-grid steps" is the actual idea, but it is tiny. Fix: promote the caption and drop the subtitle.

## C. Flat-port refraction poster and GIF

The physics and numbers are correct (see Verification), and the 4-step narrative works. Top defects:

1. **Label collisions in the GIF at small angles (frame t ≈ 9.5 s, θa = 7°).**
   - The Snell equation is drawn on top of both rays.
   - "θw 5.4°" overlaps the orange ray.
   - The "in-air pinhole point" and "true point" labels collide.
   - In the poster and the 36° frame, the error bracket's top cap runs through the "point" of "in-air pinhole point".

   Fix: pin the equation to a fixed empty region (top-left of the water). Offset the point labels perpendicular to the rays, and hide the θw label below about 10°. Move the bracket right of the labels.
2. **Geometry convention not stated.** d = 0.10 m appears nowhere on screen, and it is not said whether Z is measured from the camera or the port; the second convention gives 45/58 cm instead of 42/55 cm. "thin port" means zero glass thickness. Fix: add a dimension mark "d = 10 cm" between camera and port, plus "Z from camera centre; glass thickness ignored".
3. **Error curve panel and overreach.**
   - The grey curve runs past the "55 cm" top tick and the 40° end, so the axis does not bound the data.
   - The 0–40° x-axis has only 3 labels, and the y-axis has no units at intermediate ticks.
   - "Gaussians fitted along straight rays land in the wrong place" is an unsupported application claim in a generic-physics figure.

   Fix: clip the curve at 40°, add 20 cm and 40 cm gridlines, and reword the claim to "any reconstruction that assumes straight rays…".

## D. Benchmark figures

### `results.png`
1. **Inconsistent method sets and no uncertainty.** Panel a has B2; panel b (ECDF) omits B2; panel c includes B2. Nothing shows n = 16 noise or the replicate spread: B3 scores 7, 8 and 9 on 2011 across runs in `per_episode.json`. Fix: put B2 in all panels or none. Add Wilson intervals to panel a, or a footnote giving the replicate range.
2. **Panel b readability.** B1 (light grey) is nearly invisible against the grid, the B0 and B1 greys are hard to tell apart, and the "25 m" label is tiny. Fix: use a darker grey for B0 with a dashed B1, label the curves directly at their right ends, and enlarge the 25 m marker.
3. **Panel a legend.** The year encoding is explained only by the inline "(2025)" and "(2011)" on the first row; elsewhere it is light vs dark. The x label says "of 16", but readers may compare it to /32 in fig A. Fix: add a small year legend and title it "per year, n = 16 each".

### `failures.png`
1. **No diagnosis.** The figure shows where B3 fails but not why: there is no predicted location, no cited entity, and no caption naming the obvious cause (land-use change between 2011 and 2025, e.g. NE-00 allotments → highway). Fix: add a one-line reason per pair, or overlay the B3 guess on the 2025 crop.
2. **Column semantics only in the subtitle.** The errors are printed under the 2025 image but belong to the 2011 query. Fix: label the columns "2025 (map year)" and "2011 query", and put the error under the query.
3. **Hierarchy and colour.** Every B0 error is red at the same weight as B3, which dilutes the B3 focus. There is also large dead whitespace at the bottom. Fix: grey out B0 and trim the canvas.

## E. Explorer (`hsa_explorer.html`)

This is the strongest artifact for exploring the data: truth vs guesses, per-method table, and year toggle, with the numbers checked against the JSON. Defects:

1. **"all methods" mode: markers are ambiguous.** B1 and B0 are white or grey rings, which look like the "white rings: other test episodes" markers (e2, SW-06). Labels B2 and M1 overlap each other and the truth dot. Fix: use filled coloured markers for methods, small grey dots for other episodes, and collision-avoiding labels.
2. **The selected guess is tiny and can hide.** In e3 the M1 label covers the truth dot. A miss far away (e1, NE-00) is shown only by a thin dashed line. Fix: draw the truth on top, enlarge the guess marker, and offset the label.
3. **Unexplained column, empty space and integration.**
   - "truth rank" values such as 8312 are unexplained (8312 out of what?).
   - At wide layouts about 40% of the right column below the bars is empty.
   - The page is a standalone HTML with no link back to log#21 sections or a statement of the replicate it shows (b3 vs b3__v003rep).

   Fix: add a tooltip for truth rank, a "run: b3 (rev 18)" tag and a log link.

## F. Chat answers

- **q5 (control) behaved correctly.** Both versions stayed plain text, and the after version is 24 words longer with no visual. ✓
- **q3 after is a regression in practice, not an improvement.**
  1. The `correspondences` render (`q3_mock.png`) draws hundreds of nearly horizontal lines, an unreadable green mat that hides both images. Fix: subsample to about 40–60 matches spread over the image, with inliers vs outliers distinguished by more than a thin red line.
  2. The answer carries about 4.5k words of inline JSON, a 7.6× size increase. Fix: reference the `matches.json` artifact instead of inlining it.
  3. The pair has only an illumination change, so the visual is weakly informative. The answer caveats this itself, which is honest, but then the figure costs more than it explains. Swap in a viewpoint-change pair, or omit the visual.
- **q4 before and after are roughly equal.** The after figure uses a concrete example, x = (3,4) → (5,0). I checked the geometry: the mirror has slope 0.5, is perpendicular to v ∝ (−2,4), and |Hx| = |x| ✓. But the label "equal distance on both sides" collides with the dashed mirror line, and "mirror (v⊥)" sits on top of the line. In the before figure, "x − (vᵀx)v" overlaps the dashed projection line.
- **q2.** Neither version gave a visual where an angle sketch would help. This was a missed opportunity, consistent with `results.md`.
- **results.md.** Its conclusion is fair, with n = 1 per cell acknowledged. However, it calls the q3 change "material" without judging that the render is unreadable.

## Prioritized defects worth fixing

1. **B teaser:** synthetic 9-vs-4 pass counts imply an advantage the paper does not report (5.28× vs 5.44×). Remove or neutralize them.
2. **A bottom bars / D results:** the pooled score hides that B0 wins 2025 and B3 wins only 2011. There is no CI or replicate spread (B3 2011 is 7, 8 or 9 across runs), and B2 is inconsistently included.
3. **F q3:** the correspondence render is an unreadable mat of lines, and the answer has 4.5k words of inline JSON. Subsample the matches and reference the artifact.
4. **C GIF:** at small angles the equation, θw label, point labels and bracket collide. The poster does not state d = 10 cm or that Z is measured from the camera.
5. **A panel c:** the success example is not flagged as cherry-picked. The 25 m shading is invisible, and E0105 is not highlighted in panel b.
6. **E all-methods mode:** method markers are confusable with the other-episode rings, and the labels overlap the truth.
7. **B thumbnail:** "Diffusion, 3.5–6.9× faster" overgeneralizes, and the strip and subtitle are illegible at 400 px.
8. **D failures:** it gives no reason for the failures, and its column labels are only in the subtitle.
9. **A/B global:** about 9 px light-grey annotations are illegible at display size, and the legends do not match the glyphs.

---

## Resolution (after the review, 2026-12-10)

Each pilot was fixed by its own agent and re-rendered. The fixes were then re-checked (`Fig.check` at display width,
Playwright for E) and inspected visually.

| Item | Fixed | Not fixed / deviation |
|---|---|---|
| A | Per-year bars with B2, log#21 paired CIs, "example success · B3 misses 9/16 on 2011" pill, visible 25 m band, E0105 highlighted, all text ≥ 11 px at display, counts asserted against the map's `stats` | No failure thumbnail beside the example (the pill points to log#21 and the failures figure instead) |
| B teaser | Toy counts removed; "toy signal · real decision rule" badge plus caption; top row renamed "Hard caching (same rule, no jumps)"; zoom inset shows the landing at σ = 0.187 between nodes 0.20 and 0.18; legend glyphs match the marks; `s` for staleness; footer legible | End dot labelled "final sample at σ = 0", not x̂₀ (the paper's sample notation differs) |
| B thumb | Pictogram of 3 arcs; "Flow-matching DiTs: up to 6.9× faster (reported)"; key idea at 32 px; checked at 400 px | — |
| C | Fixed equation area and readouts; labels offset perpendicular to the rays; bracket right of the labels; on-screen "d = 10 cm" and "Z from the camera centre, glass thickness ignored"; curve clipped at 40° with gridlines; application claim reworded; 8-frame sweep at 5–40° checked | θw arc label removed at all angles (the value is shown in the readout) |
| D results | B2 in every panel; Wilson 95 % whiskers; year legend; B3 replicate spread footnote (8/16, 9/16 vs 7/16); ECDF styles and labels at 25 m | Labels sit at the 25 m crossing, not at the curves' ends (all curves end at 1.0) |
| D failures | Column labels; error under the query; B0 greyed; whitespace trimmed; per-pair "visible change" observations (by eye, not causes) | No B3-guess overlay |
| E | Filled method markers vs grey episode dots; truth on top; collision-avoiding labels; "truth rank k / N" with a tooltip; "run: b3 as in log#21" tag; layout tightened | The log#21 pointer is plain text (a hash route does not resolve from a standalone file) |
| F | Density rule in `SKILL.md` §4 and `projecthub-presentation` (`max_lines` 40–80); `results.md` now reports q3 as a regression | Pilot F not re-run after the rule |
