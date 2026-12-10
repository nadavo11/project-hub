# Independent visual critique (SHOWCASE; optional for POLISHED)

Launch a reviewer on a **different model** from the implementer, with read access to the rendered files. Prompt:

> You are an exacting reviewer of scientific figures (the standard of CVPR and SIGGRAPH teasers, Distill and
> 3Blue1Brown). Open and look at each rendered file listed below; do not judge from the source code.
> For animations, view the keyframes or poster and the GIF. For HTML demos, load the file in Playwright,
> interact, and screenshot it.
> Context for each item: [what it must communicate, the audience, the data source, the "before" artefact].
> Score BEFORE and AFTER from 1 to 5 on: scientific accuracy, immediate comprehension, visual quality,
> explanatory value and integration fit. For each AFTER, list the three most important concrete defects
> (where, what, how to fix) and any claim that is not supported by the stated source. Be blunt; do not praise
> by default. Return a table plus the defect list.

Fix the defects you agree with, re-render, and record the scores and any remaining defects in the deliverable.
