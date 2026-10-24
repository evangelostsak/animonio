# Working with AI Agents 🤖

An agent works on Animonio like any other contributor, and whoever starts it answers for the result.

## Before the First Task 🛠️

1. Install the sandbox programs ([sandbox.md](sandbox.md#installation-)); without them the agent does not start.
2. Install the skills: clone [kevinveenbirkenbach/skills](https://github.com/kevinveenbirkenbach/skills) and run `make project TARGET=<path to this repository>` in the clone. They land in `.agents/skills/` and `.claude/skills/`, which git ignores.
3. Start the agent in the root of the repository, where it finds its instructions in [AGENTS.md](../../../AGENTS.md) and its limits in [.claude/settings.json](../../../.claude/settings.json).

## While It Works 👀

- Read each question before you say yes to it. It is asked because the sandbox alone would not stop the damage ([security.md](security.md#questions-are-read-)).
- Keep passwords, tokens, and private pictures out of your messages, because the agent's provider receives them.
- Say what you want in plain words, and ask the agent what it took for granted.

## Before You Commit ✅

Read the change as if a stranger had sent it.
Agents like to write a helper that already exists, to rely on an option that no program has, and to forget who else can reach a new door.
What you cannot explain yourself MUST NOT be committed.

## Pages 📄

- [cheatsheet.md](cheatsheet.md): the skill for each situation.
- [settings.md](settings.md): the commands an agent may run, has to ask for, or never runs, and why.
- [sandbox.md](sandbox.md): the files and hosts that its commands can reach.
- [security.md](security.md): what has to be true for both to protect you.
