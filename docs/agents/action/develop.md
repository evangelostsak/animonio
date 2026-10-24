# Changes

[CONTRIBUTING.md](../../../CONTRIBUTING.md) and the pages it links hold for agents too; this page adds what agents tend to get wrong.

## Size

An agent begins with the least that can be tried out, tries it out, and adds more only where the task asks for more.
Code, tests, pages, and the text of the pull request describe the same thing at every moment, so that a reviewer never has to guess what was meant.

## Finished Means Seen

Code that compiles is a beginning.
The agent MUST have used the change as a user would, from the command to the result, before it calls the change finished.

## Warnings

A warning about our own code, its setup, or its behaviour is a bug that has not hurt anybody yet, and it MUST be repaired like one.
Being tedious is no reason to leave it, and a comment that explains a bug does not repair it.
Where a warning has to stay, the place says why and what would end it.

## Long Runs and Failures

A run that takes long is left alone until it ends, unless the operator wants something else.
When it fails, [debug/](debug/README.md) says how to go on.

## Work That Stays Open

What a change leaves open for the whole repository, the agent MUST name to the operator, who decides whether it becomes an issue.
If users can do something new with it, [README.md](../../../README.md) MUST say so.
