# Night Owls — editorial / risograph demo

> ⚠ **Secondary alternative, last resort only.** Use an illustration style only when the primary visuals (Mermaid, `figure`, charts/tables, `vc.py` figures, animations) definitely won't suffice. Gate: `SKILL.md` §3a.

- **Subject:** a reader with round glasses in a coral armchair under an arched floor lamp; arched window with teal night sky,
  crescent moon, stars, rooftops with lit windows and a cat on the sill; book stacks (one with a steaming mug); framed owl print;
  title "Night Owls · reading by lamplight".
- **Background:** full-bleed midnight-blue stock `#18244a` (soft mottling) with a navy halftone dusk toward the floor,
  and a darker floor band. No white anywhere at the edges.
  Border strips of 40 px, mean RGB: top (30, 40, 75), bottom (22, 39, 68), left (22, 34, 71), right (22, 34, 71).
- **Engine:** `editorial.Editorial`, subclassed as `NightEditorial`. The upstream engine only multiplies inks onto cream, so
  every print call takes a blend mode: `normal` is the default (opaque-ish riso ink on coloured stock), `multiply` is used for
  overprinted shading (navy halftone on the chair, sweater and rug; coral on the lampshade), and `screen` is used for the lamp glow,
  light cone and hot bulb.
  Settings: `misreg=1.2`, grain capped at 0.05, density unevenness 0.05, paper specks removed.
- **Inks (5):** yellow `#ffc44d`, coral `#ff6a5c`, teal `#2db3a3`, cream `#f3e3c3`, deep navy `#0a1130`.
- **Seeds:** `Editorial(seed=2207)`, stars and lit windows from `default_rng(11)`, books from `default_rng(3)`. Render takes about 30 s on CPU at 1600×1000.
- **Rounds:** (1) the lamp pole crossed the title, and weight 800 fell back to a thin face. (2) The pole arc was lowered, the title moved up
  and set to weight 700, the rooftops were lightened so the cat separates from them, and the wall halftone ring was toned down.
  (3) The halftone on the chair back was lightened.
- **Limitations:** the screened grain in the light cone shows as fine speckle at full size (intended riso texture, but busy).
  The cat partly overlaps the rooftop silhouettes, and the coral rim light is what separates it. The figure is stylised and frontal,
  with no perspective on the floor.
