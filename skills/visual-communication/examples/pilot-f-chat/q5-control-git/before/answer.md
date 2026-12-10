If `git stash pop` hits a conflict, Git applies the stash as far as it can, leaves conflict markers in the affected files, and **does not drop the stash** — the entry stays in `git stash list` so you can't lose it.

What you'll see and do:

- Conflicting files are marked as unmerged ("both modified") in `git status`, with the usual `<<<<<<< Updated upstream` / `=======` / `>>>>>>> Stashed changes` markers. Non-conflicting changes from the stash are already applied.
- Resolve the files, then `git add` them (or `git restore --staged <file>` if you don't want them staged — no commit is needed, the stash changes are meant to remain uncommitted work).
- Once you're happy, remove the stash manually with `git stash drop` (pop only drops automatically on a clean apply).
- To back out instead: `git reset --merge` (or `git checkout -- .` / `git restore .` for the affected files) returns you to the pre-pop state, and the stash is still there to retry later, e.g. on a different branch with `git stash branch <name>`.

One related case: if the stash would overwrite *uncommitted* local changes in the same files, Git refuses to start at all ("Your local changes would be overwritten…") and nothing is applied — commit or stash those changes first.
