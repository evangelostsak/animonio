# Caveman

[Caveman](https://github.com/JuliusBrussee/caveman) is a skill that makes an agent answer in fewer words, which saves tokens and reading time.
It comes with the other [skills](../../../AGENTS.md#skills-).

## What It Covers

Only the answers in the chat are shortened.
Code, pages, commit messages, and pull requests are read without the chat, so they MUST be written in full, as [documentation.md](../../contributing/documentation.md) and [workflow.md](../../contributing/workflow.md) ask.

## Levels

An agent starts at `lite` unless the operator has chosen another level.

| Level | How the answers read |
|---|---|
| `lite` | Short, complete sentences |
| `full` | Fragments without articles |
| `ultra` | As few words as the meaning allows |
| `wenyan-lite`, `wenyan`, `wenyan-ultra` | The same three steps in classical Chinese |

The operator changes the level with `/caveman <level>` and ends it with `stop caveman`.

## Status Line

The first answer of a conversation MUST begin with the current level and the ways to change it:

```text
[caveman: lite] change with /caveman full, ultra, wenyan-lite, wenyan, or wenyan-ultra, end with "stop caveman"
```

## When the Conversation Gets Long

An agent sees that its context fills up by the number and length of the messages, or because older ones were summarised.
It MUST then propose the next level by itself: `full` from about a fifth of the context, `ultra` from about half, and from about three quarters it also says that little room is left.

The proposal is one line at the top of the next answer, for example `[caveman: lite, a third of the context is used, /caveman full would save some]`.
The work goes on without waiting for a reply.
