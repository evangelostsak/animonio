# Workflow 🔀

## Branches 🌿

All work happens on a short-lived branch off `main`.
The branch name MUST be `<prefix>/<topic>`, where `<topic>` is short `kebab-case` (lowercase words separated by hyphens).

| Prefix | Use for | Example |
|---|---|---|
| `feature` | New features or enhancements | `feature/user-login` |
| `fix` | Bug fixes | `fix/login-redirect` |
| `chore` | Newer versions of what Animonio uses, and work on its tools | `chore/newer-ffmpeg` |
| `documentation` | Documentation-only changes outside the agent paths | `documentation/setup-guide` |
| `agent` | Agent instructions and policy: `AGENTS.md`, `docs/agents/`, `docs/contributing/agents/`, `.claude/settings.json` | `agent/commit-rules` |

## Commits 📝

- Each commit MUST hold one logical change. Diffs MUST stay focused, readable, and free of unrelated cosmetic churn.
- The subject line MUST use the imperative mood, start with a capital letter, omit the trailing period, and stay within 72 characters (e.g. `Add login form validation`).
- When the reason is not obvious from the subject, the body MUST explain why the change was made, separated from the subject by a blank line.
- Agent-authored commits MUST end with the `Co-Authored-By` trailer of the agent that wrote them.

## Pushing 🚢

Only humans push.
Agents commit locally and hand over the `git push` command (see [AGENTS.md](../../AGENTS.md#pushing-)).

What is pushed is public, and deleting it later does not take it back.
Keep a list of the words that must never get there, such as the names in your own story, and run the check before every push:

```bash
make private-check WORDS=~/private-words.txt
```

- It names every tracked file, file name, and commit message of the branch that holds a word of the list, and fails when it finds one.
- The list holds one word or phrase per line. Upper and lower case make no difference, `Max` is not found in `maximum`, and a line can be an extended regular expression, such as `old mills?`.
- The list itself MUST NOT enter the repository. It lies outside of it or where git ignores it, and the check refuses any other place.
- The check reads the files as they are now. A word that one commit of the branch adds and a later one removes is still pushed with the first, so such a branch needs new commits.
- A very short word can turn up in a picture or a model by chance. A longer phrase avoids that.

## Pull Requests 🔁

Pull requests target `main`.
See [PULL_REQUEST.md](../../PULL_REQUEST.md) for the title, the description, the test results, and the commands.
