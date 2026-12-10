# Research Log — Mandatory Documentation Protocol

> **Document knowledge, not work.** Every entry should make the next researcher more able to
> understand, question, reproduce, break or improve the methods we investigate.

The Research Log (Project Hub → **Log**) is the persistent scientific memory of our research: a
living **research knowledge graph**, not a development journal. Each meaningful contribution is an
independent, navigable report, connected to the work that preceded it. Section 11 shows how to file
an entry.

**Success criterion:** six months from now, anyone can open any method we investigated, understand
exactly how it works, see everything already tried on it, and pick the next meaningful experiment.

---

## 1. Purpose

A researcher or agent **without access to the original conversation** must be able to:

- understand every research direction and its motivation;
- understand exactly how every method works;
- identify assumptions, limitations and intervention points;
- reproduce experiments and verify claims;
- see which approaches succeeded, failed or remain inconclusive, and why;
- continue the research without rediscovering what we already know.

The log is a scientific knowledge base, **not** an activity tracker, task manager, conversation
archive or commit history.

## 2. When to report

Logging is a mandatory part of completing any meaningful research task. Report when:

- a research direction or hypothesis is formulated;
- a prior-art investigation produces relevant findings;
- a method, baseline or pipeline is implemented;
- an existing pipeline gets a scientifically meaningful modification;
- an experiment or evaluation is run;
- a failure, unexpected behaviour or limitation is found;
- a previous result is invalidated or corrected;
- a mechanistic insight is obtained;
- a direction is abandoned, redirected or selected for further work.

**Do not** log routine engineering, cosmetic UI changes, refactoring, installation or intermediate
debugging, unless they materially affect scientific understanding, reproducibility or validity.
Then end the reply with `LOG: none (reason)`.

**Log scientific contributions, not agent activity.**

## 3. Entry types (`kind`)

| Type | `kind` | Purpose |
| --- | --- | --- |
| Direction | `direction` | Research question, motivation, hypothesis |
| Prior art | `prior-art` | Existing methods, established findings, research gaps |
| Method | `method` | A baseline, architecture, algorithm or pipeline |
| Intervention | `intervention` | A targeted modification to an existing method |
| Experiment | `experiment` | A controlled evaluation or comparison |
| Diagnosis | `diagnosis` | Mechanistic analysis, failure investigation |
| Insight | `insight` | A meaningful discovery supported by evidence |
| Decision | `decision` | Continue, redirect, abandon or prioritise a direction |
| Correction | `correction` | Revision or invalidation of previous findings |

Use `tags` for finer distinctions. Do not invent categories or create duplicate entries.

## 4. Report structure

Every entry opens as a human-readable report. **Scale it to the contribution. Do not fill in
irrelevant sections mechanically.** Lead with visuals, keep prose short, and be clinical where
precision matters.

### A. Executive summary → `summary`
In a few sentences: what question we investigated, what we did, what we learned, and what it
implies for the research. A reader must grasp the significance without reading further.

### B. Motivation and context → `body` (`## Motivation`)
Why this work exists: the problem, the relevant previous findings, the hypothesis and the expected
contribution. Link the entries it depends on (`parents`, and `log#N` in the text).

A `## Showcase…` (or `## Gallery…`, `## At a glance…`) section is shown right after Motivation,
before the contract: use it for the live visual evidence a reader should see first.

### C. Method contract → `contract` (mandatory for methods and interventions)
Define **inputs, outputs and success criteria before the mechanism**.

- **Inputs:** modalities, formats, dimensions, coordinate systems; any auxiliary information,
  supervision or priors; assumptions about the inputs; which inputs are mandatory or optional.
- **Outputs:** exact representation, format and dimensionality, and how to interpret it;
  confidence, uncertainty or failure indicators; which outputs are intermediate and which are final.
- **Success criteria:** what the method should accomplish, and the metrics, baselines and
  thresholds that define success. State the conditions it is expected to work in, and what counts
  as a meaningful improvement, a partial success or a failure.

A pipeline producing an output is not scientific success. Define criteria **before** running. If no
defensible threshold exists yet, say the experiment is exploratory.

### D. Method and mechanism → `diagrams` + `blocks` + `body`
Explain the method in enough depth to understand, reproduce and modify it. Include:

- a pipeline diagram;
- the data flow;
- intermediate representations and what they mean;
- mathematical operations with tensor dimensions;
- models, checkpoints, parameters and dependencies;
- algorithmic assumptions;
- which components are **original, borrowed or modified** (`blocks[].origin`).

No black boxes that merely name a model or an operation.

### E. Block-level documentation (progressive disclosure) → `blocks`
- **Level 1, overview:** a clean diagram of the main stages, data flow, inputs and outputs. Each
  block has an intuitive name and a one-line description of what it accomplishes.
- **Level 2, block inspection** (clickable in the hub): the block's purpose, exact inputs and
  outputs, the representations it manipulates, the actual operations, dimensions and parameters,
  assumptions, design decisions, the source implementation, limitations and intervention options.
- **Level 3, technical details:** the maths, implementation details, configuration, references
  and supporting evidence needed to reproduce the block.

Keep the main diagram uncluttered and the detail one click away.

**No undefined operations.** An operation never explains itself. For example:

- *Similarity:* which representations are compared, how they are normalised, which function is
  used, along which dimensions, and how scores are aggregated.
- *Feature extraction:* which model, layer, tokens, resolution and preprocessing.
- *Fusion:* concatenation, averaging, attention, learned projection, or something else?
- *Filtering:* the criterion, the thresholds and where they come from.
- *Optimisation:* the objective, the variables, the constraints and the procedure.
- *Attention:* what the queries, keys and values are, and where the output goes.

"Compute affinity", "align features", "aggregate information" and "apply refinement" are
insufficient on their own. No one should need to reverse-engineer the code to know what a block does.

### F. Mathematical notation
All maths is **LaTeX**, rendered by the hub (KaTeX). Use `$…$` inline and `$$…$$` for display.

- Define every variable, index, operator and nonstandard symbol when it is introduced.
- Give tensor dimensions, normalisation, units and coordinate systems.
- Say in plain language what each important equation means.
- Keep notation consistent across related reports.

Do not use ASCII or improvised Unicode formulas, screenshots of equations, or unrendered source.
Code stays in fenced code blocks.

### G. Intervention surface → `interventions` (mandatory for methods)
For each meaningful component:

- What function does it serve?
- What assumptions does it make?
- What information does it receive, preserve or discard?
- What might happen if we remove, replace, perturb or modify it?
- Which measurable failure modes would expose its limits?

Give every intervention point a **stable id** (`I1`, `I2`, …) tied to a block, so future entries
can target it (`parents: [{"number": N, "block": "I2"}]`). Mark each as `basis: "established"`
(shown experimentally) or `"hypothesis"` (proposed). The hub lists, under each intervention point,
every entry that targets it.

### H. Experimental methodology → `body` (`## Methodology`)
Document:

- the question or hypothesis tested;
- baselines and controls;
- independent and dependent variables;
- datasets, subsets, sample counts and selection procedure;
- exact metric definitions (in LaTeX);
- configurations, seeds and thresholds;
- acceptance criteria fixed in advance.

**Disclose post-hoc analyses and protocol changes.**

### I. Results → `results`, `diagrams` (images), `artifacts`
Use the most informative format available:

- comparison tables;
- plots;
- qualitative examples;
- visualisations of intermediate representations;
- failure cases;
- ablations;
- overlays and heatmaps.

Always give baselines, units, sample sizes and metric direction (↑/↓ in column names). Never show
only the successes. Link the raw results.

### J. Interpretation → `body` (`## Interpretation`)
Keep four parts separate:

1. **Observations:** what was actually measured.
2. **Interpretation:** what we believe explains it.
3. **Unknowns:** what the experiment does not establish.
4. **Implications:** what it means for the direction.

Do not present correlation as causation, hypotheses as mechanisms, or preliminary runs as
conclusions.

### K. Limitations and transparency → `limitations`
Disclose anything that could affect validity:

- incomplete implementations;
- deviations from the original method;
- unverified assumptions;
- missing ground truth;
- small or biased subsets;
- possible leakage;
- unfair baselines;
- failed or incomplete runs;
- confounders;
- unresolved discrepancies.

A negative or inconclusive result is a legitimate contribution. Never conceal it, and never
manufacture a positive conclusion.

### L. Prior art and provenance → inline links, `prior_art`, prior-art nodes
Prior art is part of the argument, not a bibliography appended at the end. Use three levels:

1. **Inline citations (always).** Wherever a report relies on someone else's method, claim, number
   or code (in the body, block `details`, interventions or result notes), link the primary
   source right there: `[RoMa v2, Sec. 3.3](https://arxiv.org/abs/...)`, or `log#N` when a
   prior-art node exists. A reader must be able to tell, sentence by sentence, what is borrowed.
2. **`prior_art` list (always, when sources are used).** Every source cited in the report, with a
   `note` explaining its specific relevance. This renders as *Prior art & provenance*.
3. **Prior-art nodes (when the source shapes the research).** When a paper, method, dataset or
   established finding is something we **build on, implement, evaluate, compare against,
   contradict or are motivated by**, or is cited by more than one report, give it its own entry
   with `"kind": "prior-art"`. It is a node in the graph, so our work draws arrows **from** it:
   the citing entry lists it in `parents` with a meaningful relation, e.g.
   `{"number": 7, "relation": "implements"}` or `{"number": 7, "relation": "compares_to"}`.
   - **Search first and reuse:** one node per source, cited by many entries. Update it rather
     than creating duplicates.
   - **Its report** states what the source claims (problem, method, key equations in LaTeX,
     reported numbers with their protocol), the official links in `prior_art`, and, if useful,
     its pipeline `blocks` so our interventions can target them (`"block": "refine"`).
   - **Its evidence** is our verification status: `proposed` (claimed, not checked by us),
     `supported` (we reproduced it), `contradicted` (our results disagree), with the
     reproduction linked as a child entry.
   - A prior-art node may relate to other prior-art nodes (`builds_on`, `supersedes`).
     Set `project` to the project that uses it, or leave it empty if it is shared.

Keep these apart:

- what the original authors **claim**;
- what **we reproduced**;
- **our** modifications and contributions;
- what remains **unverified**.

Never invent citations, results, implementations or claims of novelty. Link only sources you have
actually opened.

### M. Conclusion and next steps → `body` (`## Conclusion`), `next_steps`, `verdict`
State:

- what we now know;
- what remains unresolved;
- whether the hypothesis is supported;
- the most informative next experiments or interventions.

Where appropriate, give a verdict: `CONTINUE`, `ITERATE`, `INCONCLUSIVE` or `NO-GO`, justified
by the evidence.

## 5. Visual standards

- Visuals are first-class: **show, then explain.**
- Every nontrivial method has a pipeline diagram that shows its actual mechanism: the data flow,
  the intermediate representations, the key operations, and the intervention points, marked
  `:::intervene` in Mermaid.
- **Mermaid node ids must equal block ids**, so clicking a node opens that block.
- Reuse terminology, component ids and visual conventions across related reports.
- For an intervention, show the original and the modified pipeline, or highlight exactly what
  changed.
- Prefer real experimental outputs (images in `data/log-assets/`). Label conceptual or hypothetical
  illustrations as such.

## 6. Research lineage → `parents`

Every entry has a stable id (`log#N`) and explicit, **scientifically meaningful** relations:

`builds_on`, `implements`, `modifies`, `evaluates`, `compares_to`, `diagnoses`, `supports`,
`contradicts`, `supersedes`, `corrects`, `motivates`.

Arrows may start at a **prior-art node** (section 4.L): our method `implements` a paper, an
experiment `compares_to` a published baseline, a finding `contradicts` a published claim.

Do not link entries merely because they are consecutive or came from the same agent. It must be
possible to trace an idea from its motivation, through implementation and experiment, to its
conclusion.

## 7. Update, append or create?

Classify the contribution **before** starting, and prefer an appendix when in doubt. The number of
entries is not a measure of progress.

- **Update** (`"number": N`) to fix minor errors, improve an explanation or add artifacts. The
  history is preserved.
- **Append** to an existing entry for incremental work on the same contribution: extra examples,
  parameter sweeps, minor ablations, another dataset, implementation checks, supplementary
  observations, extra supporting or contradicting evidence. Add it at the **end** of `body` as
  `## Appendix A — <title> (YYYY-MM-DD)` (then B, C …). Each appendix states its purpose, what
  changed, what was tested, what was learned, and links its artifacts. The hub renders appendices
  collapsed after Artifacts, so they never interrupt the main report or its diagram.
- **Create** a linked entry only for a distinct scientific contribution: a new direction or
  hypothesis, a new method or baseline, a meaningful algorithmic change, an independent
  investigation, a substantial insight or diagnosis, or a finding that changes the direction. Not
  because a new task, agent or run happened. Promote an appendix to its own entry if it grows into one.
- Never silently overwrite historical findings. If an appendix invalidates the entry's conclusions,
  update its summary, results and evidence transparently and keep the original findings in an
  appendix. File a separate `correction` that `corrects` or `supersedes` an entry only when the
  correction is itself a distinct finding or spans several entries; `supersedes` marks the old
  entry's evidence `superseded`.
- **One entry = one coherent scientific contribution.** Avoid both hundreds of trivial entries
  and giant mixed reports. Edit for the reader: the main report states the contribution; history
  and incremental work live in appendices.

## 8. Reproducibility → `artifacts`

Where applicable, link:

- the implementation;
- the configs;
- checkpoints and their versions;
- dataset manifests;
- raw results;
- figures;
- interactive explorers;
- commit or run ids.

The report must not depend on conversation context. Check that the artifacts exist, and that the
figures, tables and conclusions match the underlying data.

## 9. Metadata and evidence status

Every entry has a title and stable id, a `direction` (the research direction), a `kind`, creation
and modification dates, the contributing agent, parents and children, artifacts, a `status` and an
`evidence` label.

The `status` (proposed | running | done | abandoned) **is not** the `evidence`. A finished pipeline
is not a validated method, and a completed experiment is not necessarily conclusive.

| `evidence` | Meaning |
| --- | --- |
| `proposed` | Idea or plan; nothing measured yet |
| `preliminary` | Early or small-sample evidence |
| `supported` | Experimentally supported under the stated protocol |
| `inconclusive` | Evidence does not decide the question |
| `contradicted` | Evidence goes against the claim or hypothesis |
| `superseded` | Replaced by a later entry |

## 10. Completion checklist

Before a research task is complete:

1. Decide whether it needs a new entry, an appendix, an update, or `LOG: none`.
2. Search the existing entries (the log file, read-only) to avoid duplicates and find the parents.
3. Document the contribution, connect its lineage, and include diagrams, results, sources and
   artifacts.
4. Check every scientific claim and number against the data.
5. Check that it renders in the hub (Log tab → the entry). The hub replies with the applied
   result or the validation errors in the thread; fix any errors.
6. **Put the entry link (`log#N`) in the final task summary.**

Documentation is part of research execution, not an optional follow-up.

---

## 11. Filing an entry in Project Hub

The hub is the only writer. End your final reply with a fenced `log-json` block. Use
`{"entries": [...]}` for several entries, `"key"` to link to one created earlier in the same
reply, and `"number": N` to revise an existing entry (send only the fields that change).

````text
```log-json
{"title": "RoMa v2 — dense matching pipeline", "kind": "method", "status": "done",
 "evidence": "preliminary", "verdict": "CONTINUE", "direction": "Cross-view matching",
 "tags": ["matching"], "project": "roma-v2",
 "summary": "Question / what we did / what we learned / implication (2-4 sentences).",
 "contract": {"inputs": ["Image pair $I_A, I_B \\in \\mathbb{R}^{3\\times H\\times W}$, RGB"],
              "outputs": ["Warp $W \\in \\mathbb{R}^{H\\times W\\times 2}$ and confidence $c\\in[0,1]$"],
              "success_criteria": ["AUC@5° on MegaDepth-1500 ≥ baseline; exploratory otherwise"]},
 "diagrams": [{"title": "Pipeline", "format": "mermaid",
               "source": "flowchart LR\n enc[Encoder] --> match[Coarse match]:::intervene --> refine[Refiner]"}],
 "blocks": [{"id": "match", "name": "Coarse match", "summary": "one line, level 1",
             "inputs": "...", "outputs": "...", "origin": "borrowed", "source": "repo/file.py:L10",
             "details": "Level 2/3 markdown with LaTeX: $$s_{ij}=\\frac{f_i^\\top g_j}{\\tau}$$ ..."}],
 "interventions": [{"id": "I1", "block": "match", "title": "Matching temperature",
                    "change": "what to modify", "observable": "what to measure", "basis": "hypothesis"}],
 "results": [{"title": "Main", "columns": ["Model", "Dataset", "AUC@5 ↑"], "rows": [["X", "Y", "0.610"]],
              "source": "run id / commit / file", "note": "n=1500 pairs"}],
 "limitations": ["..."], "next_steps": ["..."],
 "prior_art": [{"title": "Paper", "url": "https://...", "note": "why it matters; claimed vs reproduced"}],
 "parents": [{"number": 3, "relation": "modifies", "block": "I2"}],
 "artifacts": [{"label": "raw results", "path": "/abs/path/or/url"}], "issues": [11],
 "body": "## Motivation\n...\n## Methodology\n...\n## Interpretation\n**Observations** ...\n## Conclusion\n..."}
```
````

- Quote numbers as strings to keep trailing zeros (`"0.770"`).
- Images must be copied under `data/log-assets/` and referenced as
  `{"format": "image", "path": "<relative path>"}`.
- JSON strings need escaped backslashes (`\\frac`).
- The legacy kinds `pipeline`, `change`, `result` and `finding` are still accepted and mapped to
  `method`, `intervention`, `experiment` and `insight`.
