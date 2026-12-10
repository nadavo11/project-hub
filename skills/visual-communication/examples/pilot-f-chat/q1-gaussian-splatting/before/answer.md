**3D Gaussian Splatting (3DGS; Kerbl et al., SIGGRAPH 2023)** represents a scene as millions of explicit, colored, semi-transparent 3D Gaussian "blobs" and renders it by projecting ("splatting") them onto the image and alpha-blending them front to back. Because rendering is a differentiable rasterizer rather than a ray-marched neural network, it trains in minutes and renders at real-time rates (≥100 FPS at 1080p *reported*) with NeRF-level quality.

*(No Research Log entry in this project covers 3DGS — `log_search "gaussian splatting"` returned only unrelated hits — so the facts below are from the original paper, labelled **reported**.)*

```mermaid
flowchart LR
  A["Posed images<br/>N × H×W×3 + cameras"] --> B["SfM (COLMAP)<br/>sparse points P×3"]
  B --> C["Init Gaussians<br/>μ, Σ=(s,q), α, SH colour<br/>~59 floats each"]
  C --> D["Project to 2D<br/>μ', Σ' = J W Σ Wᵀ Jᵀ"]
  D --> E["Tile rasterizer<br/>16×16 tiles, depth sort"]
  E --> F["α-blend front→back<br/>rendered H×W×3"]
  F --> G["Loss vs GT image<br/>L1 + D-SSIM"]
  G -- "∇ via backprop" --> C
  G -. "every ~100 it" .-> H["Adaptive density control<br/>clone / split / prune"]:::intervene
  H --> C
  classDef intervene fill:#fde68a,stroke:#b45309;
```

**1. The primitive.** Each Gaussian has a center $\mu\in\mathbb{R}^3$, an anisotropic covariance, an opacity $\alpha$ and view-dependent colour (degree-3 spherical harmonics, 48 coefficients):
$$G(x)=\exp\!\big(-\tfrac12 (x-\mu)^\top \Sigma^{-1}(x-\mu)\big),\qquad \Sigma = R\,S\,S^\top R^\top$$
$\Sigma$ is parameterised by a scale vector $s$ ($S=\mathrm{diag}(s)$) and a rotation quaternion $q$ ($R$), which keeps it positive semi-definite during gradient descent.

**2. Splatting.** With view transform $W$ and the Jacobian $J$ of the (locally linearised) perspective projection, each 3D Gaussian becomes a 2D Gaussian on screen: $\Sigma' = J W \Sigma W^\top J^\top$ (EWA splatting, Zwicker et al. 2001).

**3. Compositing.** Gaussians covering a pixel are sorted by depth and blended exactly like NeRF's volume-rendering sum, but over a short list of primitives instead of many network queries:
$$C=\sum_{i=1}^{N} c_i\,\alpha_i'\prod_{j=1}^{i-1}\big(1-\alpha_j'\big),\qquad \alpha_i' = \alpha_i\, G_i'(x_{\text{pixel}})$$

**4. Optimisation.** All parameters are fitted by SGD (Adam) on $\mathcal{L}=(1-\lambda)\mathcal{L}_1+\lambda\,\mathcal{L}_{\text{D-SSIM}}$ with $\lambda=0.2$. Periodically, *adaptive density control* clones small Gaussians in under-reconstructed regions and splits large ones with high view-space positional gradients, and prunes near-transparent ones — this is how a sparse SfM cloud grows into a dense scene representation.

```table
{"columns":["Aspect","NeRF (MLP)","3D Gaussian Splatting"],"rows":[
["Representation","Implicit: MLP / feature grid","Explicit: list of 3D Gaussians"],
["Rendering","Ray marching, many network queries per pixel","Rasterize + sort + α-blend"],
["Speed (reported)","Mip-NeRF360: ~0.06 FPS","≥100 FPS at 1080p"],
["Training (reported)","Mip-NeRF360: ~48 h","~35–45 min (Instant-NGP-level speed in ~5–7 min)"],
["Memory","Small (MBs)","Large (hundreds of MB to ~1 GB per scene)"],
["Editability","Hard","Direct: move / delete / recolour primitives"]
],"caption":"Numbers reported by Kerbl et al. 2023 on Mip-NeRF360 scenes (single A6000 GPU); not measured here."}
```

**Caveats.** Needs accurate camera poses (usually COLMAP); storage is heavy (motivates compressed/compact variants); quality degrades on sparse views, reflective surfaces and for viewpoints far from training views (floaters, needle-like artefacts); the raw Gaussians are not a clean surface (follow-ups like 2DGS/SuGaR address meshing). Common extensions: dynamic/4D scenes, anti-aliasing (Mip-Splatting), feed-forward prediction from few images (pixelSplat, MVSplat), and SLAM.

If you want this tied to our work (e.g. a 3DGS map as a localisation prior next to the semantic atlas in log#18), I can scope that as a separate prior-art entry.
