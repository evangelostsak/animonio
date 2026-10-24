# Commits

A commit is the operator's decision, so the agent MUST ask for each one and wait for the answer.

## Before It

- The branch has a name from [workflow.md](../../contributing/workflow.md#branches-). Only an operator who names `main` gets a commit on `main`.
- `make format`, `make lint`, `make test`, `make test-e2e`, and `make test-mutation` MUST have passed on exactly these files. What `make format` changed is staged again.
- The message follows [workflow.md](../../contributing/workflow.md#commits-).

## The Pre-commit Hook

When the hook stops a commit, the agent repairs what the hook found and commits again.

`--no-verify` skips the hook, and it is the operator who skips it, not the agent.
The operator has to say so in words that mean only this, such as "without the hook", and it then holds for the next commit alone.
A plain "commit this" does not say so, and neither does anything that leaves a doubt.

## After It

- A mistake in a commit is corrected by another commit, because `--amend` is denied.
- The agent goes on with [refactor.md](refactor.md).
- The operator gets the push command, as described under [Pushing](../../../AGENTS.md#pushing-).
