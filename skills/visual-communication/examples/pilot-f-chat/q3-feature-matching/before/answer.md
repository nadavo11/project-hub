SuperPoint + LightGlue is a **sparse** matcher. SuperPoint runs once per image and finds a few thousand repeatable keypoints, each with a 256‑d descriptor. LightGlue is a transformer that lets the two keypoint sets attend to each other, then produces a soft assignment between them. RANSAC on that assignment gives the geometry. In our baseline it was nearly as accurate as dense RoMa on HPatches and about 13× faster, but it was weaker on hard geometry (log#1).

```mermaid
flowchart LR
  A["Image A<br/>H×W×1 gray"] --> SP1
  B["Image B<br/>H×W×1 gray"] --> SP2
  subgraph SuperPoint ["SuperPoint (shared weights, per image)"]
    SP1["VGG-style encoder<br/>→ H/8×W/8×128"] --> D1["Detector head<br/>65-ch softmax → H×W heatmap<br/>NMS + top-K"]
    SP1 --> E1["Descriptor head<br/>H/8×W/8×256, bicubic-sampled<br/>at keypoints, L2-norm"]
    SP2["VGG-style encoder"] --> D2["Detector head"]
    SP2 --> E2["Descriptor head"]
  end
  D1 & E1 --> KA["A: N keypoints p∈ℝ², d∈ℝ²⁵⁶"]
  D2 & E2 --> KB["B: M keypoints p∈ℝ², d∈ℝ²⁵⁶"]
  KA & KB --> LG
  subgraph LG ["LightGlue (L ≤ 9 layers)"]
    L1["Self-attn (rotary rel. position)<br/>+ Cross-attn A↔B"] --> L2["Confidence head<br/>early exit · point pruning"]
    L2 -->|not confident| L1
    L2 -->|confident| L3["Assignment: similarity S (N×M)<br/>+ matchability σ<br/>→ P (N×M)"]
  end
  L3 --> M["Mutual best + P > τ<br/>→ K matches"]
  M --> R["RANSAC / MAGSAC<br/>H or F/E"]:::intervene
  R --> O["Inliers + geometry"]
  classDef intervene fill:#fde68a,stroke:#b45309;
```
*Highlighted: robust fitting. In log#1 we scored the fitted geometry against ground truth rather than accepting a RANSAC success (intervention I1).*

**1. SuperPoint (Detone et al., 2018).** A shared encoder downsamples by 8. The detector head classifies each 8×8 cell into 65 classes: 64 pixel positions plus a "no keypoint" bin. A softmax and a reshape give a full‑resolution heatmap. Non-maximum suppression and top‑K selection (usually 2048 points) then pick the keypoints. The descriptor head outputs a coarse 256‑d map, which is interpolated at each keypoint and L2‑normalized. SuperPoint is trained self‑supervised: synthetic shapes first, then *homographic adaptation*, so points stay repeatable under known warps.

**2. LightGlue (Lindenberger et al., ICCV 2023).** Each keypoint starts as its descriptor $x_i$. Each layer applies two steps:
- **self‑attention** inside the same image, using rotary relative‑position encoding of $p_i$;
- **cross‑attention** to the other image.

So a point's state comes to encode "what I look like, where my neighbours are, and what in the other image resembles me." Matching is then a lightweight, decoupled head:

$$
S_{ij} = \mathrm{Linear}(x^A_i)^\top \mathrm{Linear}(x^B_j), \qquad \sigma_i = \mathrm{sigmoid}(\mathrm{Linear}(x_i))
$$

$$
P_{ij} = \sigma^A_i\,\sigma^B_j\;\mathrm{softmax}_{k}(S_{kj})_i\;\mathrm{softmax}_{k}(S_{ik})_j
$$

Here $S$ is pairwise similarity and $\sigma_i$ is the probability that point $i$ has *any* match (it handles occlusion and points outside the overlap). $P$ is the dual‑softmax assignment. A pair is kept if it is the mutual argmax and $P_{ij}>\tau$ (default $\tau=0.1$).

**What "Light" means.** SuperGlue runs a fixed stack of GNN layers plus Sinkhorn optimal transport. LightGlue replaces that with:
- a cheap dual‑softmax head;
- **adaptive depth:** after each layer, a classifier predicts whether the assignments are final and stops early on easy pairs;
- **adaptive width:** confidently unmatchable points are pruned from attention.

Easy pairs therefore cost a few layers, and hard ones use all of them. It is trained with supervision from ground‑truth pose and depth or homography on MegaDepth.

**3. Geometry.** Matches still contain outliers. RANSAC (or MAGSAC/LO‑RANSAC) fits a homography, or a fundamental/essential matrix, and labels the inliers.

**How it behaved in our baseline (measured, log#1):** these are subset results on 2 HPatches scenes (10 pairs) and 4 HardMatch pairs, with native settings per model. That is too small to rank the methods.

```table
{"columns":["Model",{"key":"a10","label":"HPatches AUC@10","better":"higher"},{"key":"maa","label":"HardMatch mAA@10","better":"higher"},{"key":"s","label":"median s/pair","better":"lower"},{"key":"mem","label":"peak CUDA MiB","better":"lower"}],
"rows":[["RoMa (dense)",0.931,0.611,2.72,2217],["LoMa-R",0.907,0.618,3.38,1808],["SuperPoint+LightGlue",0.909,0.504,0.20,911],["SIFT",0.580,0.269,0.04,"CPU"]],
"caption":"Subset: 2 HPatches scenes (10 pairs), 4 eligible HardMatch pairs; native defaults, not equal compute; latency includes model loading. Source: /home/nadavo/pointmatch-atlas/docs/REPORT.md via log#1."}
```

Caveats:
- The sparse design is fast because it depends on the detector. Where SuperPoint finds no repeatable corners, LightGlue has nothing to match: low texture, strong viewpoint or modality change, or drone↔satellite imagery.
- On the HardMatch amphitheater pairs in log#1, SP+LG returned *insufficient consensus / no model*, while the dense methods still produced estimable geometry.
- That cross-modal gap is the motivation for the dense matchers in log#3 and log#8. My explanation is that this is caused by the sparse detector (**hypothesis**); log#1 does not isolate the cause.

```links
{"items":[{"label":"log#1 — matcher baseline incl. SP+LG","target":"log#1"},{"label":"log#2 — drone↔satellite GT gap","target":"log#2"},{"label":"log#3 — RoMa v2 (dense alternative)","target":"log#3"}]}
```
