Cosine similarity is the dot product of the two embeddings divided by the product of their Euclidean norms. It measures the angle between the vectors and ignores their length:

$$
\cos(\mathbf{a},\mathbf{b}) \;=\; \frac{\mathbf{a}\cdot\mathbf{b}}{\lVert\mathbf{a}\rVert_2\,\lVert\mathbf{b}\rVert_2}
\;=\; \frac{\sum_{i=1}^{d} a_i b_i}{\sqrt{\sum_{i=1}^{d} a_i^2}\;\sqrt{\sum_{i=1}^{d} b_i^2}}
$$

Here $\mathbf{a},\mathbf{b}\in\mathbb{R}^d$ must have the same dimension $d$. The result is in $[-1, 1]$:

- $1$ means the vectors point the same way.
- $0$ means they are orthogonal.
- $-1$ means they point in opposite directions.

For non-negative features (for example, post-ReLU features) the result is in $[0,1]$.

In practice, you $L_2$-normalise each embedding once, $\hat{\mathbf{a}} = \mathbf{a}/\lVert\mathbf{a}\rVert_2$. Cosine similarity then becomes a plain dot product, $\cos(\mathbf{a},\mathbf{b}) = \hat{\mathbf{a}}\cdot\hat{\mathbf{b}}$. For whole sets of embeddings stacked as rows of $A\in\mathbb{R}^{n\times d}$ and $B\in\mathbb{R}^{m\times d}$, the full $n\times m$ similarity matrix is one matmul, $\hat{A}\hat{B}^\top$:

```python
import torch.nn.functional as F
a, b = F.normalize(a, dim=-1), F.normalize(b, dim=-1)   # eps guards zero vectors
sim = a @ b.T                                           # (n, m) cosine similarities
# single pair: F.cosine_similarity(a, b, dim=-1)
```

Cosine similarity is also tied to Euclidean distance between unit vectors: $\lVert\hat{\mathbf{a}}-\hat{\mathbf{b}}\rVert_2^2 = 2 - 2\cos(\mathbf{a},\mathbf{b})$. Nearest-neighbour search by either one therefore returns the same ranking. Two practical caveats:

- An all-zero vector has no defined cosine, so libraries add a small $\varepsilon$ to the norm.
- In low precision (fp16), normalise in fp32 to avoid overflow in $\sum a_i^2$.
