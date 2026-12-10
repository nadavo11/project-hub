A Householder transformation is a **mirror**. You pick a vector $v$; the hyperplane perpendicular to $v$ acts as the mirror, and every vector is reflected through it. The part of a vector along $v$ flips sign, and the part lying in the mirror stays the same.

$$
H = I - 2\,\frac{v v^\top}{v^\top v},\qquad
Hx = x - 2\,\underbrace{\frac{v^\top x}{v^\top v}\,v}_{\text{projection of }x\text{ onto }v}
$$

Read the formula from right to left. First take the component of $x$ along $v$. Subtracting it once lands $x$ on the mirror (that would be a projection). Subtracting it a **second** time carries $x$ through to the other side, which is the reflection.

```figure
{"title": "Householder reflection sending x = (3,4) to ‖x‖e₁ = (5,0)", "illustrative": true, "svg": "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 330 240' font-family='sans-serif'><defs><marker id='a' markerWidth='8' markerHeight='8' refX='7' refY='4' orient='auto'><path d='M0,0 L8,4 L0,8 z' fill='context-stroke'/></marker></defs><line x1='20' y1='200' x2='320' y2='200' stroke='#4a5068' stroke-width='1'/><line x1='60' y1='230' x2='60' y2='20' stroke='#4a5068' stroke-width='1'/><line x1='30' y1='215' x2='310' y2='75' stroke='#8fb3ff' stroke-width='2' stroke-dasharray='6 4'/><text x='255' y='92' fill='#8fb3ff' font-size='12'>mirror (v⊥)</text><line x1='150' y1='80' x2='210' y2='200' stroke='#adb6ce' stroke-width='1' stroke-dasharray='3 3'/><rect x='174' y='130' width='8' height='8' fill='none' stroke='#adb6ce' stroke-width='1' transform='rotate(26.6 180 140)'/><line x1='60' y1='200' x2='150' y2='80' stroke='#f3cf86' stroke-width='2.5' marker-end='url(#a)'/><text x='134' y='72' fill='#f3cf86' font-size='14'>x</text><line x1='60' y1='200' x2='210' y2='200' stroke='#7fd6a4' stroke-width='2.5' marker-end='url(#a)'/><text x='196' y='220' fill='#7fd6a4' font-size='14'>Hx = ‖x‖e₁</text><line x1='60' y1='200' x2='40' y2='160' stroke='#f08f8f' stroke-width='2.5' marker-end='url(#a)'/><text x='22' y='154' fill='#f08f8f' font-size='14'>v</text><text x='190' y='118' fill='#adb6ce' font-size='11'>equal distance</text><text x='190' y='130' fill='#adb6ce' font-size='11'>on both sides</text></svg>"}
```

**Why anyone uses it.** You can pick the mirror so that it sends a given vector $x$ to any other vector of the **same length**. The usual choice is $v = x - \lVert x\rVert e_1$. Then

$$Hx = \lVert x\rVert\, e_1 = (\lVert x\rVert, 0, \dots, 0)^\top,$$

so a single reflection zeroes every entry of $x$ below the first. Apply one reflection per column of a matrix and you get **Householder QR**:

$$H_n \cdots H_2 H_1 A = R \;\Rightarrow\; A = QR,\quad Q = H_1 H_2 \cdots H_n.$$

The same idea reduces a matrix to tridiagonal or Hessenberg form before eigenvalue algorithms run.

**Properties that make it useful:**
- $H$ is **orthogonal** ($H^\top H = I$), so it preserves lengths and angles and is numerically very stable. No error gets amplified.
- $H$ is **symmetric** and its **own inverse** ($H^2 = I$): reflecting twice brings you back.
- $\det H = -1$. It is a reflection, not a rotation.
- You never form $H$ explicitly. Computing $Hx = x - 2v\,(v^\top x)/(v^\top v)$ costs $O(n)$, not $O(n^2)$.

**One practical detail.** In practice, use $v = x + \operatorname{sign}(x_1)\lVert x\rVert e_1$, which sends $x$ to $-\operatorname{sign}(x_1)\lVert x\rVert e_1$. The textbook choice $v = x - \lVert x\rVert e_1$ subtracts two nearly equal numbers when $x$ already points close to $e_1$. That causes cancellation error, and the sign flip avoids it.

Compare this with **Givens rotations**, which zero one entry at a time. A Householder reflection zeroes an entire column below the diagonal in one step.
