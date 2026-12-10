**3D Gaussian Splatting (3DGS)** represents a scene as millions of small, semi-transparent 3D Gaussians that are optimized from posed photos and drawn with a fast rasterizer instead of ray marching. It reaches NeRF-level quality and renders in real time (Kerbl et al., SIGGRAPH 2023 report ≥30 fps at 1080p; **reported**, not measured here). This project's Research Log has no Gaussian Splatting entry yet. `log_search` returned only loose matches (log#18, log#8).

**Pipeline**

```mermaid
flowchart LR
  A["Images N × H×W×3<br/>+ camera poses (COLMAP)"] --> B["SfM sparse points<br/>P × 3"]
  B --> C["Init Gaussians G × {μ∈ℝ³, q∈ℝ⁴, s∈ℝ³, α, SH coeffs 48}"]
  C --> D["Project to 2D<br/>μ', Σ' (2×2) per view"]
  D --> E["Tile-based sort by depth<br/>16×16 tiles"]
  E --> F["α-blend front-to-back<br/>→ image H×W×3"]
  F --> G["Loss vs. photo<br/>L1 + D-SSIM"]
  G -- "∇ to all params" --> C
  G --> H["Adaptive density control<br/>clone / split / prune"]:::intervene
  H --> C
  classDef intervene fill:#fde68a,stroke:#b45309
```

**1. What one Gaussian is.** Each primitive has a mean $\mu\in\mathbb{R}^3$ and an anisotropic covariance, which is factored so it stays positive semi-definite during gradient descent:

$$G(x)=\exp\!\big(-\tfrac12 (x-\mu)^\top \Sigma^{-1}(x-\mu)\big),\qquad \Sigma = R\,S\,S^\top R^\top$$

Here $R$ is a rotation from a quaternion $q$ and $S=\mathrm{diag}(s)$ holds the three axis scales. Each Gaussian also has an opacity $\alpha$ and spherical-harmonic (SH) colour coefficients, so its colour can depend on the viewing direction.

**2. Splatting (projection).** For camera view matrix $W$ and the Jacobian $J$ of the local affine approximation to the perspective projection, the 3D ellipsoid becomes a 2D ellipse on screen:

$$\Sigma' = J\,W\,\Sigma\,W^\top J^\top \quad(\text{keep the top-left }2\times2)$$

**3. Compositing.** Gaussians overlapping a pixel are sorted by depth and alpha-blended front to back, using the same volume-rendering equation as NeRF:

$$C=\sum_{i=1}^{N} c_i\,\alpha_i' \prod_{j=1}^{i-1}\big(1-\alpha_j'\big),\qquad \alpha_i'=\alpha_i\,\exp\!\big(-\tfrac12 d_i^\top \Sigma_i'^{-1} d_i\big)$$

Here $d_i$ is the offset from the pixel to the projected centre. The speed comes from the GPU rasterizer: it sorts all splats by (tile, depth) once per frame and blends each $16\times16$ tile in parallel. It does not sample hundreds of points along every ray through an MLP.

**4. Optimization.** Everything is differentiable, so $\mu, q, s, \alpha$ and the SH coefficients are fit with Adam on $\mathcal{L}=(1-\lambda)\,\mathcal{L}_1+\lambda\,\mathcal{L}_{\text{D-SSIM}}$, with $\lambda=0.2$. Every few hundred iterations, **adaptive density control** changes the set of Gaussians:
- small Gaussians with large positional gradients are **cloned**, to cover under-reconstructed regions;
- large ones with large positional gradients are **split** into two smaller ones;
- nearly transparent ones are **pruned**.

Opacities are also reset periodically to remove floaters.

| | NeRF (MLP field) | 3D Gaussian Splatting |
|---|---|---|
| Representation | implicit, neural network weights | explicit list of primitives |
| Rendering | ray marching, many MLP queries per pixel | sort + rasterize + α-blend |
| Speed | slow (seconds per frame for the original) | real-time |
| Memory | small (MB) | large (often hundreds of MB to GB) |
| Editability | hard | direct: move, delete or recolour Gaussians |

**Caveats (from the literature, not tested here).**
- It needs good poses and an SfM initialization.
- It overfits to the training views when coverage is sparse.
- It produces "floaters" and blur in unobserved regions.
- Geometry is not a clean surface. Variants such as 2DGS and SuGaR flatten the Gaussians into surfels to fix this.

If you want this for the project (for example a splat map as an alternative scene representation to the semantic atlas in log#18), I can start a prior-art Log entry or train a quick run on one of our scenes.
