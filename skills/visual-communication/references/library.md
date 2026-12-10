# Visual reference library — organised by communication purpose

> Links and analysis only; images are © their authors.

Every link below was fetched and confirmed on 2026-12-10 (HTTP 200, matching title; arXiv
figure numbers/captions checked via ar5iv). Entries marked **UNVERIFIED** could not be
fetched. Study *why* a visual works and re-implement the technique with our own tokens —
never copy, trace or re-colour someone else's figure.

## 1. Method / pipeline diagrams

1. **[NeRF](https://arxiv.org/abs/2003.08934)** — Mildenhall, Srinivasan, Tancik, Barron, Ramamoorthi, Ng. *Look at:* Fig. 2 overview.
   Technique: four panels (a)→(d) follow one camera ray from 5D input → MLP → volume rendering → rendering loss; the ray itself is the visual thread connecting panels.
2. **[Latent Diffusion Models](https://arxiv.org/abs/2112.10752)** — Rombach, Blattmann, Lorenz, Esser, Ommer. *Look at:* Fig. 3 conditioning architecture.
   Technique: background colour bands mark *spaces* (pixel space vs latent space vs conditioning), so the reader sees where computation lives before reading any box.
3. **[DiT](https://arxiv.org/abs/2212.09748)** — Peebles, Xie. *Look at:* Fig. 3 architecture.
   Technique: macro pipeline on the left, then the same block drawn in three variants side by side (adaLN-Zero, cross-attention, in-context) — a design space shown as aligned small multiples.
4. **[ControlNet](https://arxiv.org/abs/2302.05543)** — Zhang, Rao, Agrawala. *Look at:* Fig. 2 (block before/after) and Fig. 3 (U-Net + ControlNet).
   Technique: frozen weights drawn grey/locked, trainable copy in colour, "zero convolution" as a distinct glyph — trainability is encoded visually, not only in text.
5. **[DUSt3R](https://arxiv.org/abs/2312.14132)** — Wang, Leroy, Cabon, Chidlovskii, Revaud. *Look at:* Fig. 2 network architecture.
   Technique: mirror-symmetric two-branch layout (shared encoder, cross-talking decoders) makes the Siamese structure obvious; outputs are shown as data (pointmaps, confidence), not boxes.
6. **[MASt3R](https://arxiv.org/abs/2406.09756)** — Leroy, Cabon, Revaud. *Look at:* Fig. 2 overview.
   Technique: extends the DUSt3R diagram rather than redrawing it — the new head is the only new colour, so the delta over prior work is visible at a glance.
7. **[LoFTR](https://arxiv.org/abs/2104.00680)** — Sun, Shen, Wang, Bao, Zhou. *Look at:* Fig. 2 overview.
   Technique: numbered stages (1–4) with coarse→fine resolution conveyed by feature-map size; numbers in the figure match numbered paragraphs in the text.
8. **[Segment Anything](https://arxiv.org/abs/2304.02643)** — Kirillov et al. (Meta AI). *Look at:* Fig. 4 model overview.
   Technique: one heavy component (image encoder) drawn large, light prompt encoder/decoder small — box size encodes compute cost and explains the amortised interactive design.

## 2. Teaser figures

9. **[Segment Anything](https://arxiv.org/abs/2304.02643)** — Kirillov et al. *Look at:* Fig. 1 (task / model / data).
   Technique: three panels that each answer one question; the whole contribution reads in one row without the caption.
10. **[3D Gaussian Splatting](https://repo-sam.inria.fr/fungraph/3d-gaussian-splatting/)** — Kerbl, Kopanas, Leimkühler, Drettakis. *Look at:* paper Fig. 1 (also on the project page).
    Technique: same view rendered by competing methods with speed/quality figures beside each crop — the teaser *is* the headline comparison.
11. **[ControlNet](https://arxiv.org/abs/2302.05543)** — Zhang, Rao, Agrawala. *Look at:* Fig. 1.
    Technique: condition (Canny edges, pose) placed immediately left of several outputs — input→output causality without any arrow.
12. **[DUSt3R](https://arxiv.org/abs/2312.14132)** — Wang et al. *Look at:* Fig. 1 overview.
    Technique: unposed photo collection on one side, reconstructed 3D with recovered cameras on the other; the gap between "what you give" and "what you get" is the message.
13. **[DiT](https://arxiv.org/abs/2212.09748)** — Peebles, Xie. *Look at:* Fig. 1 sample grid.
    Technique: dense mosaic of mixed-size samples signals quality and diversity; tile sizes vary so the grid reads as curated, not a contact sheet.

## 3. Mechanism & geometry illustrations

14. **[3D Gaussian Splatting](https://arxiv.org/abs/2308.04079)** — Kerbl et al. *Look at:* Fig. 3 (Gaussians shrunk 60%) and Fig. 4 (clone vs split densification).
    Technique: make the hidden representation visible by an honest transform (shrinking ellipsoids); Fig. 4 is a two-row before/after diagram for two failure regimes.
15. **[DINOv2](https://arxiv.org/abs/2304.07193)** — Oquab et al. (Meta AI). *Look at:* Fig. 1 PCA of patch features.
    Technique: first three PCA components → RGB; the same colour on different objects shows semantic correspondence directly ("same colour = same feature").
16. **[NeRF](https://arxiv.org/abs/2003.08934)** — Mildenhall et al. *Look at:* Fig. 3 view-dependent radiance.
    Technique: the same 3D point seen from two directions with its full directional colour distribution — a function plotted on the geometry it lives on.
17. **[LoFTR](https://arxiv.org/abs/2104.00680)** — Sun et al. *Look at:* Fig. 4 receptive fields (convolution vs transformer).
    Technique: minimal abstract schematic contrasts two mechanisms with identical layout; only the connectivity differs.
18. **[MASt3R](https://arxiv.org/abs/2406.09756)** — Leroy et al. *Look at:* Fig. 3 fast reciprocal matching.
    Technique: an iterative algorithm drawn as successive states of a shrinking point set — iterations become space.
19. **[RoMa](https://arxiv.org/abs/2305.15404)** — Edstedt, Sun, Bökman, Wadenbäck, Felsberg. *Look at:* Fig. 2 (contributions vs prior) and Fig. 3 (match localizability).
    Technique: prior components grey, contributions green with a check mark; Fig. 3 reduces a 2D distribution to 1D curves to explain resolution effects.

## 4. Quantitative result figures

20. **[DiT](https://arxiv.org/abs/2212.09748)** — Peebles, Xie. *Look at:* Fig. 2 (FID vs compute; bubble area = Gflops).
    Technique: a third variable as mark area plus "lower is better" stated on-axis; the scaling trend is visible before reading numbers.
21. **[DINOv2](https://arxiv.org/abs/2304.07193)** — Oquab et al. *Look at:* Fig. 2 scaling across eight task types.
    Technique: small multiples, one per task family, with identical x-axis (parameters) — consistency across tasks is the claim, so the layout makes it comparable.
22. **[SoftCache project page](https://www.malnick.net/softcache)** — Malnick, Orenstein, Fried, Avidan. *Look at:* "Benchmarks" (speed-band picker) and step-placement heat map.
    Technique: the reader picks a speed band and the table *and* the example videos below update together — numbers and pixels stay linked.
23. **[Visualizing the Impact of Feature Attribution Baselines](https://distill.pub/2020/attribution-baselines/)** — Sturmfels, Lundberg, Lee (Distill). *Look at:* interactive baseline comparisons.
    Technique: a hidden hyper-choice (the baseline) is exposed as a control, so readers see how much the result depends on it.

## 5. Qualitative comparisons & failure galleries

24. **[Segment Anything](https://arxiv.org/abs/2304.02643)** — Kirillov et al. *Look at:* Fig. 3 (three valid masks per ambiguous point).
    Technique: shows ambiguity honestly — one prompt, several correct answers — instead of a single cherry-picked mask.
25. **[DUSt3R](https://arxiv.org/abs/2312.14132)** — Wang et al. *Look at:* Fig. 3 (RGB / depth / confidence / reconstruction).
    Technique: fixed column order per row with a confidence map, so failure regions are predicted by the figure itself.
26. **[LoFTR](https://arxiv.org/abs/2104.00680)** and **[RoMa](https://arxiv.org/abs/2305.15404)** — *Look at:* LoFTR Fig. 1 (vs SuperGlue on low texture); RoMa Fig. 1 (extreme changes).
    Technique: match lines coloured by correctness/confidence on the hardest pairs — the comparison is chosen where baselines fail.
27. **[ControlNet](https://arxiv.org/abs/2302.05543)** — Zhang et al. *Look at:* Fig. 4 "sudden convergence".
    Technique: training-step strip for a fixed prompt/condition — a temporal failure→success gallery documenting a phenomenon, not just final quality.

## 6. Explorable explanations

28. **[Why Momentum Really Works](https://distill.pub/2017/momentum/)** — Gabriel Goh (Distill). *Look at:* opening interactive (step-size α and momentum β sliders).
    Technique: reader manipulates step size and immediately sees oscillation or divergence; the math follows the intuition the reader just built.
29. **[Attention and Augmented RNNs](https://distill.pub/2016/augmented-rnns/)** — Olah, Carter (Distill). *Look at:* attention diagrams.
    Technique: attention weight = connection opacity/width between sequence elements; hover isolates one query's distribution.
30. **[Feature Visualization](https://distill.pub/2017/feature-visualization/)** — Olah, Mordvintsev, Schubert (Distill). *Look at:* regularisation spectrum and diversity sections.
    Technique: a continuum of methods laid out as one spectrum (weak→strong regularisation) instead of a list of separate techniques.
31. **[The Building Blocks of Interpretability](https://distill.pub/2018/building-blocks/)** — Olah et al. (Distill). *Look at:* semantic-dictionary and attribution interfaces.
    Technique: abstract activation vectors replaced by thumbnails of what each unit detects — label with meaning, not indices.
32. **[Activation Atlas](https://distill.pub/2019/activation-atlas/)** — Carter, Armstrong, Schubert, Johnson, Olah (Distill). *Look at:* the zoomable atlas.
    Technique: overview-first, zoom-for-detail: a 2D layout of averaged activations where position carries similarity and zoom reveals finer concepts.
33. **[Cameras and Lenses](https://ciechanow.ski/cameras-and-lenses/)** and **[Lights and Shadows](https://ciechanow.ski/lights-and-shadows/)** — Bartosz Ciechanowski. *Look at:* any slider-driven 3D demo.
    Technique: one physical parameter per slider, each demo adding a single new concept to the previous one; the 3D view can be rotated to verify the geometry.
34. **[Introduction to the A\* Algorithm](https://www.redblobgames.com/pathfinding/a-star/introduction.html)** — Amit Patel (Red Blob Games). *Look at:* draggable start/goal/walls grids.
    Technique: readers drag inputs and watch the frontier expand; BFS → Dijkstra → A\* shown on the same grid so only the algorithm changes.
35. **[Seeing Theory](https://seeing-theory.brown.edu/)** — Daniel Kunin et al. (Brown University). *Look at:* chapter landing interactives (Basic Probability … Regression Analysis).
    Technique: sampling animated in real time so convergence (e.g., of empirical frequency) is experienced, not asserted.
36. **[The Illustrated Transformer](https://jalammar.github.io/illustrated-transformer/)** — Jay Alammar. *Look at:* self-attention step-by-step vector illustrations.
    Technique: the same colour encodes the same tensor across every panel; dimensions are drawn as cell counts so shapes are checkable.
37. **Observable gallery** (https://observablehq.com/@d3/gallery) — Observable / D3 authors. **UNVERIFIED** (HTTP 429 during fetch). Use as an index of d3 idioms only after re-checking.

## 7. Mathematical / algorithmic animation

38. **[Linear transformations and matrices](https://www.3blue1brown.com/lessons/linear-transformations)** — Grant Sanderson (3Blue1Brown). *Look at:* grid deformation with highlighted basis vectors.
    Technique: the whole grid moves while î and ĵ stay colour-coded, so the matrix columns are literally where the basis vectors land.
39. **[But what is a Neural Network?](https://www.3blue1brown.com/lessons/neural-networks)** — Grant Sanderson (3Blue1Brown). *Look at:* activation-as-brightness network.
    Technique: numbers rendered as luminance of neurons; equations appear only after the visual model, and terms are coloured like their visual counterparts.
40. **[Manim Community Example Gallery](https://docs.manim.community/en/stable/examples.html)** — Manim Community developers. *Look at:* `ArgMinExample`, `SineCurveUnitCircle`, `MovingFrameBox`, `ThreeDSurfacePlot`.
    Technique: value trackers drive linked objects (point on curve ↔ readout); `MovingFrameBox` highlights one term of an equation at a time. Note: we run 0.19.1 without LaTeX — substitute mathjax-full SVG for `MathTex`.

## 8. Project pages & thumbnails

41. **[Nerfies](https://nerfies.github.io/)** — Park, Sinha, Barron, Bouaziz, Goldman, Seitz, Martin-Brualla. *Look at:* page structure: title/authors/links → teaser video → abstract → results with interpolation slider → BibTeX.
    Technique: the widely reused academic template; links row (Paper/Video/Code/Data) above the fold. Template is **CC BY-SA 4.0** (per repo README) — reuse requires attribution + share-alike.
42. **[HyperNeRF](https://hypernerf.github.io/)** — Park et al. *Look at:* side-by-side result videos.
    Technique: same template, synchronised comparison videos — one shared timeline makes differences legible.
43. **[NeRF project page](https://www.matthewtancik.com/nerf)** — Mildenhall, Srinivasan, Tancik et al. *Look at:* looping result videos.
    Technique: short silent loops autoplay as the "thumbnail" for each scene — motion proves 3D consistency better than stills.
44. **[3D Gaussian Splatting page](https://repo-sam.inria.fr/fungraph/3d-gaussian-splatting/)** — Kerbl et al. *Look at:* top video + comparison sliders.
    Technique: before/after wipe slider at matched views lets readers judge quality themselves.
45. **[mip-NeRF 360](https://jonbarron.info/mipnerf360/)** — Barron, Mildenhall, Verbin, Srinivasan, Hedman. *Look at:* minimal single-video page.
    Technique: restraint — one strong video, abstract, links; nothing competes with the result.
46. **[DiT page](https://www.wpeebles.com/DiT)** — Peebles, Xie. **[RoMa page](https://parskatt.github.io/RoMa/)** — Edstedt et al. **[LoFTR page](https://zju3dv.github.io/loftr/)** — Sun et al.
    Technique: each leads with its own strongest single visual (sample grid / dense warps / live matching video); the thumbnail is the paper's best evidence, cropped tight.
47. **[DINOv2 demo](https://dinov2.metademolab.com/)** and **[Segment Anything demo](https://segment-anything.com/)** — Meta AI.
    Technique: the project page *is* the interactive model; users test claims on their own inputs.
48. **[SoftCache](https://www.malnick.net/softcache)** — Malnick, Orenstein, Fried, Avidan. *Look at:* hero "Reference vs SoftCache ✓ 3.6× faster" with replay, inline SVG "how it works" walk.
    Technique: the teaser animates the mechanism (fresh vs cached steps on a trajectory) next to the outcome; light/dark-aware SVG instead of raster figures.

---
**Count:** 48 entries (some sources appear under several purposes); 47 verified, 1 UNVERIFIED (Observable gallery).
