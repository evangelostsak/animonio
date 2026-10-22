# Agent Settings 🤖

[.claude/settings.json](../../../.claude/settings.json) says which commands an agent runs by itself, which ones wait for a yes, and which ones never run.
This page gives the reason for every rule; how the lists work together is in [AGENTS.md](../../../AGENTS.md#permission-model-), and the format in the [Claude Code reference](https://code.claude.com/docs/en/settings).

The idea is to allow every shell command and to name the exceptions.
A list of single allowed commands would never be complete, and the [sandbox](sandbox.md) limits the damage of what nobody thought of.
A dangerous command that is on neither the `ask` nor the `deny` list therefore runs, so whoever finds one MUST add it.

## Runs by Itself ✅

| Rule | Reason |
|---|---|
| `Bash(*)` | See above |
| `Read`, `Edit`, `Write` | An agent cannot work without them. The sandbox protects secrets from commands, and changes to the policy still wait for a yes. |
| `WebSearch` | It sends a question and changes nothing. |
| `WebFetch` for `github.com`, `raw.githubusercontent.com`, `code.claude.com`, and `agents.md` | The pages that this repository links for agents. Every site needs a rule of its own, because `WebFetch(domain:*)` has no effect. |

## Waits for a Yes ⚠️

### On the Workstation 💻

| Rule | Reason |
|---|---|
| `git commit*` | The operator looks at the change and its message first. |
| `docker run *`, `docker * run *` | A container can get the rights of root ([security.md](security.md#docker-means-root-)). |
| `docker build*`, `docker * build*` | A build runs whatever the `Dockerfile` and its base images contain. |
| `docker push*`, `docker * push*`, `docker login*` | A pushed image is public or shared at once, and a login is stored on the disk. |
| `gh pr checkout*` | It switches the branch below the work in progress. |
| `gh config set*` | A program set as editor or pager is run later, when nobody expects it. |
| `gh auth *` | It prints the token or changes the account. Say no to `gh auth token` unless you want the token in the transcript. |
| `Edit` and `Write` for `**/.claude/*.json`, `Skill(update-config*)` | An agent could otherwise give itself more rights. Look twice at a wider `allowWrite`, a missing `deny` rule, and a new hook. |

### On GitHub 🐙

| Rule | Reason |
|---|---|
| `gh * <verb>*` for `archive`, `cancel`, `close`, `comment`, `create`, `delete`, `develop`, `edit`, `fork`, `link`, `lock`, `pin`, `ready`, `rename`, `reopen`, `rerun`, `review`, `unlink`, `unlock`, `unpin`, and `upload` | Others see the result. The rule fits the verb of every `gh` command, also of those that do not exist yet, and leaves reading free. |
| `gh * field-*`, `gh * item-*`, `gh * mark-template*`, `gh * unmark-template*`, `gh label clone*`, `gh project copy*`, `gh repo set-default*`, `gh repo sync*` | They change something too, under names that the rule above misses. |
| `gh workflow run*` | The workflow has the secrets of the repository and costs money. |
| `gh codespace *` | A codespace costs money and has access to the repository. |
| `gh api` with `-X`, `--method`, `-f`, `-F`, `--field`, `--raw-field`, or `--input` | The first two choose a method that writes. The others send data, and `gh` then writes without being told to. |
| `gh api graphql*` | One address serves reading and writing, so the rule cannot tell them apart. |
| `gh api` for `orgs/*` and, in a repository, `actions/permissions*`, `actions/workflows/*/dispatches`, `branches/*/protection*`, `environments*`, `hooks*`, `releases*`, and `rulesets*` | These places decide who may do what, what CI runs, and what is published. |

## Never Runs 🚫

| Rule | Reason |
|---|---|
| `git push*`, `git send-pack*` | People publish, agents do not ([AGENTS.md](../../../AGENTS.md#pushing-)). |
| `gh pr merge*`, `gh api` for `pulls/*/merge` | The maintainer decides what is merged. |
| `git commit *--amend*` | The last commit may be somebody else's. A correction is a new commit. |
| `git reset --hard*`, `git clean*`, `git branch -D*` | Work that is not committed or merged would be gone. |
| `rm -rf*`, `rm -fr*` | The repository is writable, so one wrong path deletes it with its history. |
| `git -C *`, `git -c *`, `git --git-dir*`, `git --work-tree*` | They lead git to another repository or past its configuration. |
| `for *`, `while *`, `until *` | A loop runs many commands after one look at it, such as a deletion for every file of a folder. |
| `sudo *` | Changes to the system are up to the operator. |
| `gh api` with `DELETE` or `PUT` | The first cannot be undone, and the second replaces everything that it does not mention. |
| `gh repo delete*`, `gh issue transfer*` | They cannot be undone, or move content to a place that others control. |
| `gh secret *`, `gh variable *`, `gh ssh-key *`, `gh gpg-key *`, `gh api` for `actions/secrets*`, `actions/variables*`, `collaborators*`, and `keys*` | Whoever changes these opens a door or locks the maintainer out, and even a list of the names tells too much. |
| `gh workflow enable*`, `gh workflow disable*` | A check that is switched off is not missed until it is needed. |
| `gh extension *` | An extension is a foreign program that uses the operator's GitHub login. |

## Unsigned Commits 🌳

The three `GIT_CONFIG_*` variables under `env` set `commit.gpgsign` to `false` for git in the agent's commands and leave the rest of the operator's git configuration as it is.
The sandbox hides the GPG keys, so a signed commit would fail.
Whoever wants signed commits lets the agent prepare them and runs them in a terminal.

When another tool does not get along with the sandbox, a variable here is a better answer than a wider sandbox.

## Your Own Settings 🖥️

`.claude/settings.local.json` is ignored by git and holds what only your workstation needs: paths, plugins, hooks, and more rules.

- It MAY allow or forbid more, but it MUST NOT lift a `deny` rule or switch off the protection under [Always On](sandbox.md#always-on-).
- What would help everybody SHOULD move to the shared file, and what names your own paths MUST NOT.
