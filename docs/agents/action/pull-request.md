# Pull Requests

- You MUST read [PULL_REQUEST.md](../../../PULL_REQUEST.md) before you write a pull request, and follow it for the title, the description, and the test results. You MUST NOT read earlier pull requests to work out the style.
- You MUST NOT open a pull request before the operator has pushed the branch, and you MUST NOT push it yourself.
- Pull requests MUST target `main` of [evangelostsak/animonio](https://github.com/evangelostsak/animonio) unless the operator names a different target. Before creating one, you MUST compare that target with `git remote get-url origin` (host, owner, and repository, ignoring the `.git` suffix and the `https://` versus `git@` scheme). If they differ, stop and ask the operator.
- You MUST write the body file to `/tmp`. `.claude/settings.json` gates `gh pr create` and `gh api --method` behind `ask`.
- When the operator corrects the style of a pull request, you MUST offer to change [PULL_REQUEST.md](../../../PULL_REQUEST.md), so that the correction holds for the next one.
