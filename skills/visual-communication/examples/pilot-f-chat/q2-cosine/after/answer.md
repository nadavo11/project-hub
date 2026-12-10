Cosine similarity is the dot product of the two embeddings divided by the product of their lengths. It gives the cosine of the angle between the vectors and ignores their magnitudes.

For embeddings $\mathbf{a}, \mathbf{b} \in \mathbb{R}^d$:

$$
\cos(\mathbf{a},\mathbf{b}) \;=\; \frac{\mathbf{a}\cdot\mathbf{b}}{\lVert\mathbf{a}\rVert_2\,\lVert\mathbf{b}\rVert_2}
\;=\; \frac{\sum_{i=1}^{d} a_i b_i}{\sqrt{\sum_{i=1}^{d} a_i^2}\;\sqrt{\sum_{i=1}^{d} b_i^2}} \;\in\; [-1, 1]
$$

A value of $1$ means the vectors point the same way, $0$ means they're orthogonal (unrelated), and $-1$ means they point in opposite directions. Scaling either vector by a positive constant leaves the result unchanged. That's why it's the usual choice for comparing CLIP, text or DINO features, where direction carries the meaning and norm is mostly a nuisance.

**Worked example (illustrative):** take $\mathbf{a}=(1,2,2)$ and $\mathbf{b}=(2,0,1)$. Then $\mathbf{a}\cdot\mathbf{b}=4$, $\lVert\mathbf{a}\rVert=3$ and $\lVert\mathbf{b}\rVert=\sqrt5\approx2.236$, so $\cos = 4/6.708 \approx 0.596$, an angle of about $53.4^\circ$.

**In practice:**

- **Normalize once, then take dot products.** Normalize each embedding to unit length, $\hat{\mathbf{a}}=\mathbf{a}/\lVert\mathbf{a}\rVert$, and cosine becomes a plain dot product. For a whole set this is one matrix multiply: $S = \hat{A}\hat{B}^\top$.
- **Guard against zero vectors** by adding a small $\varepsilon$ to the denominator. PyTorch does this in `F.cosine_similarity(a, b, dim=-1, eps=1e-8)`.
- **Relation to Euclidean distance:** for unit vectors, $\lVert\hat{\mathbf{a}}-\hat{\mathbf{b}}\rVert^2 = 2 - 2\cos(\mathbf{a},\mathbf{b})$. Ranking by cosine and ranking by L2 distance on normalized embeddings therefore give the same order.
- **Cosine distance** is usually defined as $1-\cos$. It isn't a true metric because it doesn't satisfy the triangle inequality.

```python
import torch.nn.functional as F
a, b = F.normalize(a, dim=-1), F.normalize(b, dim=-1)
sim = a @ b.T          # (N, M) pairwise cosine similarities
```
