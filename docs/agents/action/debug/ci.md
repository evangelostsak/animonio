# Failed CI Runs

The operator sends the link of a run, and the number after `/runs/` in it is the `<id>` below.
The `triage` skill leads through this page, and `ci-artifacts` through the download.

## Collect

A run that is still going is left to finish first, unless the operator wants otherwise.
The agent MUST then have all of it, because the second failed job often explains the first:

```bash
gh run view <id> --json jobs --jq '.jobs[] | select(.conclusion=="failure") | .name'
gh run view <id> --log-failed 2>&1 | tee /tmp/ci-<id>.log
gh run download <id> --dir /tmp/ci-<id>/
```

## Explain

Each failed job gets a cause that its log, its files, and the code prove together, and that leaves no reasonable doubt.
Until then nothing is changed.

The next question is whose failure it is.
The agent fetches the branch that the pull request goes to, or asks for it when there is no pull request, and looks whether the same job fails there too or whether something was changed there recently.

| Cause | Next step |
|---|---|
| Outside of this branch, such as a server that did not answer | [Report it](#report), before anything is repaired |
| In this branch | [Repair it](#repair) |

## Report

A failure from outside comes back, so it belongs in an issue that others find.

1. Search with the error line in quotes: `gh issue list --search '"<error line>"'`. An issue is about the same failure only if it has the same line; one that merely looks alike is not.
2. Add the lines of the log and the link of the run to that issue with `gh issue comment`, or open a new one with `gh issue create` and the links of all runs that failed this way.

Both commands take their text from a file in `/tmp` through `--body-file`, and both need the operator's yes.

## Repair

1. On `main`, create a `fix/<topic>` branch first ([workflow.md](../../../contributing/workflow.md#branches-)).
2. Repair one cause and show on this workstation that it is gone ([testing.md](../testing.md)).
3. Offer it as a commit of its own ([commit.md](../commit.md)). If the operator does not want one now, leave the change as it is.
4. Take the next cause.

What could not be repaired becomes an issue that says what was tried and what is still unclear.
At the end, the operator gets the push command ([Pushing](../../../../AGENTS.md#pushing-)).
