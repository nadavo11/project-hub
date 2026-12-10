# Worked examples: ProjectHub replies

These are complete answers showing the intended shape. Numbers marked *illustrative* are made up so the
templates are complete; in a real reply, every number must come from a run, a file, a paper or a log entry, and the reply must cite it.
Every block here passes `rich_components.validate`.

---

## 1. Explaining a paper

(This is a template for a dense-matching paper. Replace every claim with what the paper actually says, and cite its sections.)

> **The problem:** matchers that use sparse keypoints fail on low-texture and wide-baseline pairs. **The idea:** match
> coarse foundation-model features densely, then refine with fine CNN features, and predict a per-pixel
> certainty used for sampling (Sec. 3).

```mermaid
flowchart LR
  A[Image A] --> E[Frozen coarse features, 1/14 res]
  B[Image B] --> E
  E --> M[Matcher: warp + certainty]
  M --> R[Fine refiners, 1/8 to 1/1]:::intervene
  R --> S([Certainty-balanced sampling]) --> P[RANSAC pose]
```

Certainty loss, as written in the paper (Eq. N):
$$\mathcal{L}_{cert} = \mathrm{BCE}\big(p(x_A),\ \mathbb{1}[\lVert W_{A\to B}(x_A) - x_B^{gt}\rVert < \tau]\big)$$

```table
{"title": "Reported pose AUC on MegaDepth-1500 (paper Table N)", "columns": ["Method", {"key": "a5", "label": "AUC@5", "better": "higher"}, {"key": "a10", "label": "AUC@10", "better": "higher"}], "rows": [["Prior method", 0.62, 0.76], ["This paper", 0.64, 0.78]], "caption": "Reported by the authors, not reproduced here. Illustrative values in this template."}
```

How it relates to our work: it would replace the matcher stage of log#1. We have *not* tested whether the
reported gain transfers to aerial-to-ground pairs. That is a hypothesis.

```sources
{"items": [{"title": "Paper title (arXiv id)", "url": "https://arxiv.org/abs/2511.15706", "kind": "paper", "year": 2025}, {"title": "Our matcher baseline", "log": 1}]}
```

**Bad:** paraphrasing the abstract section by section, numbers without a table reference, no diagram, or claiming
"it will improve our results".

---

## 2. Algorithmic pipeline (with the intervention point)

```mermaid
flowchart TB
  O[Orthophoto tile 3x1024x1024] --> S[SAM AMG masks N x H x W]
  S --> F[Per-mask CLIP embedding N x 768]
  F --> C{Label assignment}:::intervene
  C --> G[(Scene graph: nodes=regions, edges=adjacency)]
  G --> Q[Localization query: text to region]
```

- **Inputs:** one RGB orthophoto tile at 0.3 m/px. **Output:** a scene graph whose nodes carry a label, area
  and centroid.
- **Intervention:** replace argmax label assignment with a calibrated top-k assignment.
- **Success criterion:** top-1 entity resolution of at least 0.8 on the 12 dev descriptors, compared with the current 10/12 (log#24).

**Bad:** `Input --> Model --> Output`; shapes omitted; no success criterion.

---

## 3. Presenting a benchmark

```metrics
{"items": [{"label": "AUC@10", "value": 0.931, "delta": "+0.022", "note": "vs log#1 baseline", "href": "log#1"}, {"label": "Median time", "value": 2.72, "unit": "s/pair", "delta": "-0.66", "direction": "down_good"}, {"label": "Pairs", "value": 540, "direction": "neutral"}]}
```

```chart
{"chart_type": "bar", "title": "AUC@10 on HPatches (illustrative)", "data": [{"method": "SIFT+NN", "auc10": 0.58}, {"method": "LoFTR", "auc10": 0.86}, {"method": "RoMa", "auc10": 0.931}], "x": "method", "y": "auc10", "y_range": [0, 1], "reference": [{"value": 0.909, "label": "baseline log#1"}], "caption": "n = 540 pairs, full HPatches; one seed."}
```

```table
{"columns": ["Method", {"key": "a5", "label": "AUC@5", "better": "higher"}, {"key": "a10", "label": "AUC@10", "better": "higher"}, {"key": "t", "label": "Time", "unit": "s/pair", "better": "lower"}], "rows": [["SIFT+NN", 0.41, 0.58, 0.31], ["LoFTR", 0.71, 0.86, 0.92], ["RoMa", 0.80, 0.931, 2.72]], "caption": "Illustrative template values; cite the results file, e.g. outputs/hpatches/summary.csv."}
```

**Bad:** a plain markdown table with no units and no n, mixing splits, or the best value not highlighted.

---

## 4. Comparing models on one input

```compare
{"before": {"src": "outputs/cmp/tile_017_unsam.png", "label": "UnSAMv2+"}, "after": {"src": "outputs/cmp/tile_017_sam.png", "label": "SAM ViT-H AMG"}, "caption": "Same tile 017, same resolution and thresholds."}
```

```callout
{"tone": "warning", "title": "Protocol mismatch", "text": "UnSAMv2+ numbers come from its paper (COCO); ours are on aerial tiles. Only the aerial columns are comparable."}
```

**Bad:** two images of different crops side by side; using different thresholds per model without saying so.

---

## 5. Qualitative computer-vision results

```images
{"columns": 3, "items": [{"src": "outputs/qual/0003.png", "label": "success", "caption": "Urban, day"}, {"src": "outputs/qual/0011.png", "label": "success", "caption": "Rural road"}, {"src": "outputs/qual/0007.png", "label": "failure", "caption": "Night: no matches above certainty 0.2"}]}
```

```overlay
{"base": "outputs/qual/0007_rgb.png", "base_label": "Input", "layers": [{"src": "outputs/qual/0007_cert.png", "label": "Certainty", "opacity": 0.6, "blend": "multiply"}, {"src": "outputs/qual/0007_gt.png", "label": "GT mask", "opacity": 0.4, "visible": false}]}
```

Selection rule: choose a fixed set of cases, such as the first N, a random sample with its seed, or the worst-k by metric, and say
which. Show at least one failure.

---

## 6. A failed experiment

```callout
{"tone": "failure", "title": "Hypothesis not supported", "text": "Expected the iterative solver (M1) to beat one-shot B3 by at least 10 pp top-1. Measured 0.625 vs 0.625 (n = 16 episodes), so there is no gain. This rules out 'more turns' as the bottleneck at this crop size."}
```

```chart
{"chart_type": "bar", "title": "Top-1 by arm (dev, n = 16)", "data": [{"arm": "B1 text", "top1": 0.31}, {"arm": "B3 atlas", "top1": 0.625}, {"arm": "M1 solver", "top1": 0.625}], "x": "arm", "y": "top1", "y_range": [0, 1], "reference": [{"value": 0.725, "label": "success threshold"}], "caption": "Illustrative values; cite the run summary and log entry."}
```

Diagnosis (*hypothesis*): the solver never revisits its first candidate; cite the measured trace statistic, e.g. "11/16 traces stop after one step".
Next step: force two alternatives before committing. Recorded as an appendix to log#23.

**Bad:** "didn't quite work, trying again", with no numbers, no success criterion and no link.

---

## 7. Campaign summary

```metrics
{"items": [{"label": "Runs", "value": 14, "direction": "neutral"}, {"label": "Best val mIoU", "value": 0.612, "delta": "+0.041", "href": "log#20"}, {"label": "GPU hours", "value": 37.5, "direction": "down_good"}]}
```

```chart
{"chart_type": "line", "title": "Best-so-far val mIoU", "data": [{"run": 1, "best": 0.571}, {"run": 4, "best": 0.588}, {"run": 9, "best": 0.603}, {"run": 14, "best": 0.612}], "x": "run", "y": "best", "caption": "Illustrative values; read from outputs/campaign/summary.csv."}
```

```links
{"items": [{"label": "Campaign plan", "target": "log#19"}, {"label": "Best run report", "target": "log#20"}, {"label": "Flaky eval issue", "target": "#issues/4"}]}
```

Open questions: does the gain survive the test split? Is the run-9 jump caused by the new augmentation or by the seed?

**Bad:** a diary of every command and retry.

---

## 8. Linking Research Log entries

Inline: "This extends the network-only pilot (log#24) and follows the verdict in log#23."
For navigation chips, get each target from `hub_links(kind="log", id="24")` and use its `target` value:

```links
{"items": [{"label": "Pilot: network-only localization", "target": "log#24", "note": "PRELIMINARY · CONTINUE"}, {"label": "Atlas app", "target": "project:sample4geo"}]}
```

**Bad:** `http://localhost:8765/#log/24`, or an entry number you did not look up.

---

## 9. A long-running background task

The agent calls `run_background` with `command=["python3","train.py","--cfg","b3.yaml"]`, `stall_seconds=900` and
`note="B3 training"`. The tool returns `run #4 (pid 81234)`, `watch #12 [exit] expires 2026-12-08T03:10:00+02:00`
and `watch #13 [stall] …`. The reply is:

> Started B3 training as run #4 (pid 81234; log `…/runs/4/output.log`).
> I registered **watch #12** (exit, expires 03:10) and **watch #13** (log stalls for 15 min). The hub will wake
> this thread when either one fires. I will then read the final val mIoU from `outputs/b3/metrics.json` and compare it with
> log#20.
>
> TASK_STATUS: IN_PROGRESS

For a plain re-check later: `schedule_wakeup(seconds=1800, note="check loss curve")` returns watch #14.
Quote watch #14 in the reply.

**Bad:**
- "I'll monitor training and report back" with no watch registered;
- `sleep 600` inside the turn;
- ending with `TASK_STATUS: DONE`, which cancels the watches;
- claiming a watch id the tool never returned.

---

## 10. A localization result: matches, poses and ground position

The question is "how did query 17 localize?". Start with the conclusion and the error. Then put each view of the
same result in its own tab: matches, 3D, and map. All files come from the run folder.

```tabs
{"title": "Query 17", "tabs": [{"label": "Matches", "blocks": [{"type": "correspondences", "spec": {"left": {"src": "outputs/q17.jpg", "label": "Query"}, "right": {"src": "outputs/ref_0412.jpg", "label": "Reference tile"}, "matches": [[120, 88, 140, 92, true], [300, 210, 322, 205, true], [40, 400, 510, 30, false]], "caption": "RANSAC inliers green, outliers red; full set in outputs/q17_matches.json."}}]}, {"label": "3D", "blocks": [{"type": "scene3d", "spec": {"up": "-y", "points": [{"label": "Sparse model", "src": "recon/points.ply"}], "cameras": [{"position": [0.4, -1.2, 3.1], "look_at": [0, 0, 0], "label": "estimate", "colour": "#f3cf86"}, {"position": [0.3, -1.1, 3.0], "look_at": [0, 0, 0], "label": "ground truth", "colour": "#7ee2a8"}]}}]}, {"label": "Map", "blocks": [{"type": "map", "spec": {"image": {"src": "outputs/ortho.jpg", "bounds": [[32.07, 34.77], [32.076, 34.779]]}, "layers": [{"type": "points", "label": "Ground truth", "coords": [[32.0731, 34.7741]], "colour": "#7ee2a8"}, {"type": "points", "label": "Estimate", "coords": [[32.0733, 34.7745]], "colour": "#f3cf86"}]}}]}]}
```

**Bad:** three separate screenshots with no counts, or a map that loads internet tiles.

---

## 11. Explaining a parameter

The question is "why does a larger RANSAC threshold accept more outliers?". Use a `demo` whose formula is the real
one. Label it illustrative unless the curve comes from data.

```demo
{"title": "RANSAC iterations", "params": [{"id": "w", "label": "inlier ratio w", "min": 0.05, "max": 0.95, "step": 0.05, "value": 0.3}, {"id": "s", "label": "sample size s", "control": "select", "value": 4, "options": [{"value": 4, "label": "4 (homography)"}, {"value": 8, "label": "8 (fundamental)"}]}], "derived": {"N": "log(1-0.99)/log(1-w^s)"}, "tex": "N = \\frac{\\log(1-p)}{\\log(1-w^{s})} = {{N | 0}}", "text": "Iterations for $p=0.99$ confidence."}
```
