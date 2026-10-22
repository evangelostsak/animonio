# Tests

[CONTRIBUTING.md](../../../CONTRIBUTING.md#testing-) lists the commands, and [testing.md](../../contributing/testing.md) the rules for tests.

## While Working

- A test that the agent wrote or changed runs before the agent does anything else.
- As long as a test is red, it runs again after each change, until it is green.
- Two test commands MUST NOT run at the same time, because they take each other's memory, ports, and time limits.
- The output goes to a file, as [Command Output Logging](../../../AGENTS.md#command-output-logging-) describes.

## When a Test Fails

The log comes first: the agent MUST know from it why the test failed before it changes anything.
A failure in CI has [a page of its own](debug/ci.md).

A test is right until the operator says otherwise.
The agent MUST NOT delete it, skip it, or make it check less, and MUST NOT lower the coverage limit, take code out of the coverage, or accept a mutant that no test catches.

## Before Saying That It Works

`make lint`, `make test`, `make test-e2e`, and `make test-mutation` MUST have passed.
The agent names each command that ran with its result, and each one that did not run with the reason.
