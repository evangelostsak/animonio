# Examples 🎬

Everything that you make with Animonio has an example here to copy and change.

## Projects 🎞️

Every folder in this table holds a project that `make render` turns into a video, with the pictures and sounds that it needs.
`animonio workspace new` copies all of them into the `projects/` of a new [workspace](../docs/guides/workspaces.md), where you can render and change them; [writing-projects.md](../docs/guides/writing-projects.md) shows how to make your own.

| Example | What it shows |
|---|---|
| [narrated-explainer](narrated-explainer/project.yml) | A narrated explainer without characters |
| [speaking-dummy](speaking-dummy/project.yml) | A 3D character who speaks, puts on a winter outfit in the second scene, and holds up a flag |
| [walking-dummies](walking-dummies/project.yml) | 3D characters who walk, turn, and look at each other |
| [forest-walk](forest-walk/project.yml) | A place with a moving camera, birds, steps, and a chime |
| [forest-companions](forest-companions/project.yml) | Two companions on four legs who follow a character |
| [own-moves](own-moves/project.yml) | An action, a small movement, and a situation that do not come with Animonio |

## Characters, Places, and Moves 🧩

A new workspace gets a copy of each of these as well:

| Example | What it is | How to make your own |
|---|---|---|
| [dummy](../characters/dummy/README.md) | A character on two legs | [modelling-characters.md](../docs/guides/modelling-characters.md#your-first-own-character-) |
| [companions/dummy](../characters/companions/dummy/README.md) | A character on four legs | [modelling-companions.md](../docs/guides/modelling-companions.md) |
| [forest](../environments/forest/README.md) | An environment | [building-environments.md](../docs/guides/building-environments.md#your-first-own-environment-) |
| [shrug](actions/two-legged/shrug.yml) | An action, which `own-moves` uses | [writing-actions.md](../docs/guides/writing-actions.md#your-first-own-action-) |
| [nod](movements/two-legged/nod.yml) | A small movement, which `own-moves` uses | [writing-situations.md](../docs/guides/writing-situations.md#small-movements-) |
| [proud](situations/two-legged/proud.yml) | A situation, which `own-moves` uses | [writing-situations.md](../docs/guides/writing-situations.md#your-first-own-situation-) |

## Engines and Servers 🖥️

You need these two only when you run a command without the local stack, or deploy to a server, so a new workspace does not get a copy:

| Example | What it is | How to make your own |
|---|---|---|
| [engines.yml](engines.yml) | An engines file for a speech service on your own computer, with the voices of every project above | [speech.md](../docs/reference/speech.md#example-) |
| [inventory](inventory/host_vars/server/main.yml) | An inventory with one server, filled in | [inventory.md](../docs/deployment/inventory.md), which starts with `make inventory-new` |

## License 📄

Everything in this folder is under [CC0 1.0](../assets/licenses/cc0-1.0.txt) (`CC0-1.0`): copy it, change it, and use it in any video, without asking and without naming anyone.
