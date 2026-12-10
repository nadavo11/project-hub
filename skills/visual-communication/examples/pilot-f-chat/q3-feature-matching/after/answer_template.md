SuperPoint + LightGlue is a **sparse** matcher in two learned stages: SuperPoint turns each image into a few hundred to a few thousand keypoints with 256‑D descriptors, and LightGlue, a transformer, lets the two keypoint sets attend to each other and outputs a soft partial assignment. You threshold it into matches and pass them to RANSAC for geometry. In our baseline (log#1) it was the fast option: 0.20 s/pair and 911 MiB, against 2.72 s and 2217 MiB for dense RoMa. Its accuracy on HPatches was close to RoMa's (AUC@10 0.909 vs 0.931), but it fell behind on hard pairs (mAA@10 0.504 vs 0.611). That campaign used only 10 + 4 pairs, so it is too small to rank the methods.

```mermaid
flowchart LR
  IA["Image A<br/>H×W gray"] --> SPA
  IB["Image B<br/>H×W gray"] --> SPB
  subgraph SP["SuperPoint (shared weights, per image)"]
    SPA["VGG encoder<br/>→ H/8×W/8×128"] --> DA["Detector head<br/>65 ch = 8×8 cell + dustbin<br/>softmax → H×W heatmap<br/>NMS, top‑k"]
    SPA --> EA["Descriptor head<br/>H/8×W/8×256<br/>sample at kpts, L2‑norm"]
    SPB["VGG encoder<br/>→ H/8×W/8×128"] --> DB["Detector head"]
    SPB --> EB["Descriptor head"]
  end
  DA --> KA["kpts A: N×2<br/>desc A: N×256"]
  EA --> KA
  DB --> KB["kpts B: M×2<br/>desc B: M×256"]
  EB --> KB
  subgraph LG["LightGlue (up to 9 layers)"]
    L1["Self‑attention<br/>rotary pos. enc. of kpts"] --> L2["Cross‑attention<br/>A ↔ B"]
    L2 --> L3{"Confident?<br/>exit early /<br/>prune unmatchable"}
    L3 -- no --> L1
  end
  KA --> L1
  KB --> L1
  L3 -- yes --> AS["Assignment head<br/>P: N×M<br/>similarity × matchability"]
  AS --> MM["Mutual argmax<br/>and P > τ = 0.1<br/>→ K matches"]
  MM --> RS["RANSAC<br/>H or F/E"]:::intervene
  RS --> OUT["Geometry + inliers"]
  classDef intervene fill:#fff3cd,stroke:#d97706,stroke-width:2px;
```

*Highlighted:* in log#1 we score the fitted geometry against ground truth rather than accepting any RANSAC result as success. In that run, SIFT found a fit on `i_ajuntament` that was still 443 px off.

**SuperPoint (detector + descriptor).** A single VGG‑style encoder downsamples by 8. The detector head predicts, for each 8×8 cell, 64 "keypoint at this pixel" logits plus one "no keypoint" dustbin. A softmax over the 65 channels, reshaped back to full resolution, gives a heatmap. Non‑maximum suppression on the heatmap keeps the top‑k points. The descriptor head gives a coarse 256‑D map, which is interpolated at each keypoint and L2‑normalised. The network is trained self‑supervised: *homographic adaptation* warps each image with random homographies, which gives the detector pseudo‑labels and the descriptors known correspondences. Its outputs per image are $N$ positions and $N\times256$ descriptors.

**LightGlue (matcher).** This is a faster and adaptive successor to SuperGlue. Each keypoint state $x_i$ starts as its descriptor. Each layer does:
- **self‑attention** within the image, with relative position encoded by rotary embeddings of the keypoint coordinates (geometry‑aware context);
- **cross‑attention** to the other image, so each point "looks for" its partner.

After every layer, a small classifier predicts which points have a confident final answer. If enough points do, inference **stops early**, which is fast on easy pairs. Points that are confidently unmatchable are **pruned**, which shrinks the attention cost. The assignment combines pairwise similarity with a per‑point *matchability* $\sigma_i\in[0,1]$:

$$
S_{ij}=\mathrm{Linear}(x^A_i)^\top \mathrm{Linear}(x^B_j),\qquad
\sigma_i=\mathrm{sigmoid}\big(\mathrm{Linear}(x_i)\big),
$$

$$
P_{ij}=\sigma^A_i\,\sigma^B_j\;\operatorname{softmax}_{k\in A}(S_{kj})_i\;\operatorname{softmax}_{k\in B}(S_{ik})_j .
$$

A pair $(i,j)$ becomes a match if $P_{ij}$ is the maximum of both its row and its column (mutual nearest) and $P_{ij}>\tau$ ($\tau=0.1$ by default). Low $\sigma$ lets occluded or out‑of‑view points stay unmatched. This replaces SuperGlue's costly Sinkhorn optimal transport with a dual softmax. Training uses ground‑truth correspondences from homographies or from MegaDepth depth and poses, with a log‑likelihood loss on $P$ (and on $\sigma$ for unmatched points) applied at every layer, so that early exit works.

**What it looks like on a real pair** (our smoke run, measured):

@@CORR@@

**Caveats and why it matters for us**
- *Reported* (LightGlue paper, Lindenberger et al., ICCV 2023): accuracy matches or beats SuperGlue at a fraction of its cost.
- *Measured* (log#1): it is fastest among the learned matchers, but it trails dense matchers on hard pairs. A sparse pipeline can only match points that SuperPoint detects in **both** images. Under large appearance or modality change, such as drone↔satellite (log#2, log#3), repeatable keypoints are rare, and that is where dense methods like RoMa and RoMa v2 gain.
- The pair above has only an illumination change, so it is an easy case. Do not read its 98% inlier rate as typical.

**Next step, if useful:** render the same correspondence view for one failing HardMatch pair, using equal keypoint budgets, to see whether the failure comes from detection (no repeatable points) or from matching.
