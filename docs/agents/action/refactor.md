# Refactoring

A commit is the moment to look back at what it touched.
After each one, the agent MUST ask the operator whether the changed files should be cleaned up, and leaves them alone unless the answer is yes.

A cleanup makes files easier to read and MUST NOT change what they do.

1. Read [AGENTS.md](../../../AGENTS.md) and the pages below `docs/contributing/` again, because a long conversation forgets details.
2. When the files belong to more than one module or top-level directory, list these areas and let the operator pick. The others stay as they are.
3. Hold every picked file against the rules: names, structure, and comments in code, and in a page also the wording, the links, and the requirement keywords of [documentation.md](../../contributing/documentation.md).
4. Run the checks of [testing.md](testing.md), and ask for a commit once they pass.
