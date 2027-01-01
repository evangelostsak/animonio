# Documentation 📝

## What Belongs Where 🗂️

- Everything that someone needs to use, set up, or change Animonio MUST be in the repository. A page holds what the code cannot say: how to do something, what a format means, why a decision was made.
- A page MUST NOT retell how the code works, because the code already shows it and the page would soon be wrong.
- Every directory under `docs/` MUST have a `README.md` that says what the directory is about and links its pages.
- Whoever moves or renames a page MUST correct the links to it.
- Comments in code are limited to the three kinds in [AGENTS.md](../../AGENTS.md#comments-), for people as well. Clear names and small functions take the place of the others.
- A pin that stays behind on purpose MUST say so where it stands, in a `TODO` comment with the reason. A container image takes the comment of [image-updates.md](image-updates.md#holding-back-a-pin-) instead.
- Plans are not kept in the repository. A file MUST NOT name a requirement by its number or path, and says what is true today instead.

## Keywords 📋

The words in capitals mean what [RFC 2119](https://www.rfc-editor.org/rfc/rfc2119) defines, and a rule MUST use one of them, so that nobody has to guess how strict it is.

| Keyword | A change that does not follow it |
|---|---|
| `MUST`, `MUST NOT` | is not merged |
| `SHOULD`, `SHOULD NOT` | says in its pull request why |
| `MAY` | is fine |

`SHALL` and `REQUIRED` say the same as `MUST`, `RECOMMENDED` the same as `SHOULD`, and `OPTIONAL` the same as `MAY`.

## Writing ✍️

- Code, comments, and pages are in English.
- One line holds one sentence, however long it is. An editor MUST NOT wrap it, because a changed word would then show up as a changed paragraph in a diff.
- A sentence ends with a period and not with a dash: the em dash (`—`) MUST NOT be used. Hyphens stay for compound words and lists.
- A page describes today. What something was called or how it worked before a change belongs in the commit message, so it MUST NOT use words such as "previously", "formerly", or "the old way".
- A page MUST NOT call itself the "single source of truth" or the like. It becomes one because the others link to it.
- Whoever changes a page SHOULD also correct the mistakes next to the changed line.

## Headlines 🏷️

A headline SHOULD end with an emoji, which helps the eye to find it, and the text MAY have some where they help too.
The emoji MUST NOT stand at the beginning, where some programs read it as part of the outline.
Pages in `docs/agents/` MUST NOT have any in their headlines, because programs read these pages.

## Links 🔗

The text of a link tells the reader where it leads and MUST NOT be an address or a path.

| Leads to | Write | Not |
|---|---|---|
| A page of the repository | its file name or its title: `workflow.md`, `Workflow` | `docs/contributing/workflow.md` |
| A website | its name, its domain, or what is there: `speaches`, `github.com` | `https://github.com/speaches-ai/speaches` |
| An email address or a phone number | the address or number alone | `mailto:name@example.com` |

`here` is a link text only inside a sentence that needs it, and never after "See".

## Website 🌐

`make website` builds the documentation website from `docs/` with [Zensical](https://zensical.org/) into `build/website/site/docs/`.
To look at it, run `python3 -m http.server --directory build/website/site` and open `http://localhost:8000/docs/`.

- The menu in [zensical.toml](../../website/zensical.toml) names every page below `docs/`, except those in `agents/`, `architecture/`, and `contributing/`, which are for people who change Animonio and stay on GitHub. A new page MUST be added to it, or `make test-integration` fails.
- A page is written for GitHub and is not changed for the website: [pages.py](../../src/animonio/maintenance/website/pages.py) points every link that leaves the website to GitHub, in a copy below `build/`.
- A link to a page or a headline that does not exist stops the build, and `make test-integration` builds the website too.
- The website MUST NOT load anything from another server. `website/theme/` holds the parts of the theme that differ for it.
