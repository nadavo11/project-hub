If `git stash pop` hits a conflict, Git applies what it can, leaves conflict markers in the affected files, and **does not drop the stash** — the entry stays in `git stash list` so nothing is lost.

What you'll see and do:

- Conflicted files are marked as unmerged (`both modified` in `git status`), with the usual `<<<<<<<` / `=======` / `>>>>>>>` markers. Non-conflicting changes from the stash are already applied.
- Resolve the files, then `git add` them to mark them resolved (or `git restore --staged <file>` if you don't want them staged — stash pop normally leaves changes unstaged).
- Because the pop "failed", remove the stash yourself once you're satisfied: `git stash drop` (it's still `stash@{0}` unless you've stashed since).
- To back out entirely instead: `git checkout -- .` / `git reset --hard` (careful: discards local changes too), and the stash is still there to retry, e.g. on a different base or via `git stash branch <name>`, which creates a branch at the commit you stashed from and applies it cleanly there.

Two related cases: if your uncommitted local changes touch the same files, Git usually refuses to pop at all ("Your local changes would be overwritten…") and changes nothing; and with `--index`, a conflict in restoring the staged state also aborts that part. Note that a stash pop conflict is not a merge in progress — there's no `git merge --abort`; you just resolve or reset.
