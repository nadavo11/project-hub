A Householder transformation is a **mirror**. You pick a plane through the origin, given by its unit normal $v$. Every vector is reflected through that plane: the part along $v$ flips sign, and the part inside the plane stays the same.

$$
H = I - 2\,v v^\top \qquad (\lVert v\rVert = 1)
$$

Here is how to read it: $v v^\top x = (v^\top x)\,v$ is the component of $x$ along the normal. Subtracting it **once** lands you on the mirror. Subtracting it **twice** takes you through the mirror to the other side.

```figure
{"title": "Householder reflection in 2-D", "illustrative": true, "svg": "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 300 240'><defs><marker id='a' viewBox='0 0 10 10' refX='9' refY='5' markerWidth='6' markerHeight='6' orient='auto'><path d='M0,0L10,5L0,10z' fill='context-stroke'/></marker></defs><line x1='18' y1='198' x2='282' y2='102' stroke='#8fb3ff' stroke-width='2'/><text x='236' y='98' fill='#8fb3ff' font-size='11'>mirror (v⊥)</text><line x1='178.5' y1='43.7' x2='240.2' y2='213.3' stroke='#adb6ce' stroke-dasharray='4 3'/><circle cx='209.3' cy='128.5' r='3' fill='#adb6ce'/><text x='214' y='145' fill='#adb6ce' font-size='10'>x − (vᵀx)v</text><line x1='150' y1='150' x2='133' y2='103' stroke='#f3cf86' stroke-width='2' marker-end='url(#a)'/><text x='112' y='98' fill='#f3cf86' font-size='12'>v</text><line x1='150' y1='150' x2='178.5' y2='43.7' stroke='#7ee0a1' stroke-width='2.5' marker-end='url(#a)'/><text x='182' y='42' fill='#7ee0a1' font-size='13'>x</text><line x1='150' y1='150' x2='240.2' y2='213.3' stroke='#ff9a8a' stroke-width='2.5' marker-end='url(#a)'/><text x='244' y='222' fill='#ff9a8a' font-size='13'>Hx</text><circle cx='150' cy='150' r='3' fill='#fff'/><text x='138' y='166' fill='#adb6ce' font-size='11'>0</text></svg>"}
```

**Properties that follow from the mirror picture**
- $H$ is symmetric and orthogonal, and reflecting twice gives back the original vector: $H = H^\top = H^{-1}$, so $H^2 = I$. Lengths and angles are preserved.
- Eigenvalues: $-1$ once (along $v$) and $+1$ with multiplicity $n-1$ (every direction in the plane). So $\det H = -1$, which makes it a reflection, not a rotation.
- You never need to form $H$. Computing $Hx = x - 2(v^\top x)\,v$ costs $O(n)$, not $O(n^2)$.

**Why it matters: zeroing a vector in one step**
Given any $x$, you can choose the mirror that sends it onto the first axis. Use the bisector between $x$ and $\lVert x\rVert e_1$:

$$
u = x - \lVert x\rVert e_1,\qquad v = u/\lVert u\rVert \;\Rightarrow\; Hx = \lVert x\rVert e_1 = (\lVert x\rVert, 0, \dots, 0)^\top .
$$

Example: take $x = (3,4)$. Then $u = (-2,4)$ and

$$
H = I - \frac{2uu^\top}{u^\top u} = \begin{pmatrix}0.6 & 0.8\\ 0.8 & -0.6\end{pmatrix},\qquad Hx = (5,0).
$$

This is the building block of **Householder QR**. Reflector $H_1$ zeroes column 1 below the diagonal. $H_2$ zeroes column 2 without touching row 1, and so on. The result is $H_k\cdots H_1 A = R$, which gives $Q = H_1\cdots H_k$. The same idea reduces matrices to Hessenberg form in eigenvalue solvers and to bidiagonal form for the SVD. Each step uses only orthogonal maps, so the method is numerically very stable.

In practice, implementations use $u = x + \operatorname{sign}(x_1)\lVert x\rVert e_1$, which maps $x$ to $-\operatorname{sign}(x_1)\lVert x\rVert e_1$ instead. The minus version above subtracts two nearly equal numbers when $x$ already points close to $e_1$, and that cancellation loses precision.
