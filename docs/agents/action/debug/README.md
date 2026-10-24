# Failures

Every failure is handled in the same order: read what happened, find the cause, and only then change something.
The `dialectic` skill helps when more than one cause is possible.

Where the evidence is depends on where it failed:

| It failed | The evidence | How to go on |
|---|---|---|
| On this workstation | The log in `/tmp` that the command wrote ([Command Output Logging](../../../../AGENTS.md#command-output-logging-)) | Run the same command after each repair until it passes ([testing.md](../testing.md)). |
| On GitHub | The logs and files of the run | Follow [ci.md](ci.md). |
| Somewhere else | A `*.log` or `*job-logs.txt` file that the operator has put into the repository | Trust this file more than a guess from the code. It MUST NOT be committed, and the operator is reminded to delete it at the end. |

A command that still runs has not failed.
The agent waits for its end unless the operator wants something else.
