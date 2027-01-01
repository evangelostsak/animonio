# Commands 🛠️

This page lists every command that you can type, and links the page that explains it.
`make` commands run in the folder of Animonio and use the stack that `make up` starts.
`animonio` commands do one step alone; type them there with `uv run` in front, such as `uv run animonio --version`.

## Make Targets 🎯

`make help` prints this list too.
A variable is written after the target, such as `make render PROJECT=speaking-dummy`.
`WORKSPACE` names your [workspace](guides/workspaces.md), and `export WORKSPACE=~/animonio-workspace` sets it for the whole terminal.

### Films and Their Material

| Target | Variables | What it does |
|---|---|---|
| `render` | `WORKSPACE`, `PROJECT` | [Render](reference/render.md#running-stack-) a project into `videos/` of the workspace |
| `character-build` | `WORKSPACE`, `CHARACTER` | [Build](guides/modelling-characters.md#the-model-) a 3D character and the things that it holds from its scripts |
| `character-sheet` | `WORKSPACE`, `CHARACTER`, `OUTPUT` | [Draw](guides/modelling-characters.md#into-a-video-) everything that a character can show into one SVG file |
| `character-pack` | `WORKSPACE`, `CHARACTER`, `ARCHIVE` | [Pack](guides/modelling-characters.md#where-a-character-lives-) the folder of a character into an archive |
| `character-unpack` | `WORKSPACE`, `CHARACTER`, `ARCHIVE` | [Unpack](guides/modelling-characters.md#where-a-character-lives-) a character from an archive |
| `environment-build` | `WORKSPACE`, `ENVIRONMENT` | [Build](guides/building-environments.md#commands-) the models of an environment from its script |
| `action-sheet` | `WORKSPACE`, `CHARACTER`, `ACTION`, `OUTPUT` | [Draw](guides/writing-actions.md#commands-) eight moments of an action into one SVG file |

### Your Computer

| Target | Variables | What it does |
|---|---|---|
| `help` | | List every target |
| `up` | `GPU` | [Start the stack](deployment/local.md#commands-), and update it after a change; `GPU=true` passes NVIDIA cards in |
| `down` | `PURGE` | Stop the stack; `PURGE=true` also deletes its images, models, and unfinished work |
| `ps` | | List the services of the stack |
| `logs` | | Follow what the services print |
| `shell` | | Open a shell in the `controller` container |
| `cache-up` | `CACHE_SIZE` | Start the [download cache](deployment/local.md#download-cache-) |
| `cache-down` | `PURGE` | Stop the download cache; `PURGE=true` also deletes what it holds |
| `nvidia-toolkit-install` | | Install the [NVIDIA Container Toolkit](deployment/local.md#gpu-) with `sudo` |
| `nvidia-toolkit-remove` | | Remove that toolkit with `sudo` |

### Your Servers

| Target | Variables | What it does |
|---|---|---|
| `inventory-new` | `WORKSPACE`, `NAME` | [Create an inventory](deployment/inventory.md#layout-) with every value to fill in |
| `inventory-check` | `WORKSPACE`, `INVENTORY`, `VAULT_PASSWORD_FILE` | [Check an inventory](deployment/inventory.md#checks-) |
| `vault-encrypt` | `WORKSPACE`, `FILE`, `VAULT_PASSWORD_FILE` | Encrypt a file with secrets |
| `deploy-check` | `WORKSPACE`, `INVENTORY`, `VAULT_PASSWORD_FILE`, `SSH_AUTH_SOCK`, `TAGS` | Show what a deploy would change |
| `deploy` | `WORKSPACE`, `INVENTORY`, `VAULT_PASSWORD_FILE`, `SSH_AUTH_SOCK`, `TAGS` | [Deploy](deployment/first-deploy.md#deploy-) the stack to the servers of an inventory |
| `character-deploy` | `WORKSPACE`, `CHARACTER`, `INVENTORY`, `VAULT_PASSWORD_FILE`, `SSH_AUTH_SOCK` | [Copy](deployment/workspace.md) the frozen versions of a character to the servers |
| `environment-deploy` | `WORKSPACE`, `ENVIRONMENT`, `INVENTORY`, `VAULT_PASSWORD_FILE`, `SSH_AUTH_SOCK` | Copy the frozen versions of an environment to the servers |
| `project-deploy` | `WORKSPACE`, `PROJECT`, `INVENTORY`, `VAULT_PASSWORD_FILE`, `SSH_AUTH_SOCK` | Copy a project, and your own actions, small movements, and situations, to the servers |

### Changing Animonio Itself

[CONTRIBUTING.md](../CONTRIBUTING.md#testing-) says when to run which.

| Target | Variables | What it does |
|---|---|---|
| `install` | | Set up the tools for a contributor |
| `format` | | Format the code |
| `lint` | `STAGED` | Run every linter below |
| `lint-python` | `STAGED` | Check Python |
| `lint-types` | | Check the types of Python |
| `lint-shell` | `STAGED` | Check shell scripts |
| `lint-docker` | `STAGED` | Check Dockerfiles |
| `lint-yaml` | `STAGED` | Check YAML |
| `lint-ansible` | `STAGED` | Check Ansible content |
| `lint-markdown` | `STAGED` | Check Markdown |
| `lint-actions` | `STAGED` | Check GitHub Actions workflows |
| `test` | | Run the rule, unit, and integration tests |
| `test-lint` | | Run the tests of the repository rules |
| `test-unit` | | Run the unit tests |
| `test-integration` | | Run the integration tests |
| `test-e2e` | | Render every example and follow the quick start |
| `test-golden-update` | | Replace the golden frames of the examples |
| `test-mutation` | | Check that the unit tests notice every change to the code |
| `test-speech` | | Test against a real speech engine |
| `test-image` | | Test the tools inside the images |
| `test-deploy` | | Deploy into disposable servers |
| `test-external` | | Test what the repository takes from other places |
| `test-performance` | | Run performance tests on this computer |
| `schema` | | Write the JSON Schema of the project file |
| `website` | | Build the documentation website |
| `lock` | | Resolve the Python packages again |
| `build` | | Build the `app` and `controller` images |
| `build-comfyui` | | Build the `comfyui` image for a processor |
| `comfyui-lock` | | Resolve the packages of the `comfyui` image again |
| `image-scan` | | Look for known holes in the images |
| `update-images` | `DRY_RUN`, `PULL_REQUESTS` | Move every pinned image to its newest version |
| `private-check` | `WORDS` | Look for private words in what git would publish |
| `clean` | | Delete build output and caches |

## Animonio Commands 🎬

`animonio <command> --help` lists the options of a command.

| Command | What it does |
|---|---|
| `animonio render` | [Run every stage](reference/render.md) from the project file to the finished video |
| `animonio validate` | [Check a project file](reference/project-format.md) |
| `animonio speak` | [Speak every line](reference/speech.md) |
| `animonio timeline` | [Lay out](reference/timeline.md) every line and scene |
| `animonio captions` | [Time every word](reference/captions.md) and write the captions |
| `animonio lipsync` | [Time the mouths](reference/lipsync.md) |
| `animonio compose` | [Write the pages](reference/composition.md) that the renderer turns into frames |
| `animonio acting` | [List](guides/writing-situations.md#trying-seeds-) what every 3D character does on its own |
| `animonio video` | [Render the picture](reference/video.md) without sound |
| `animonio mix` | [Mix all sounds](reference/mix.md) |
| `animonio verify` | [Check a finished video](reference/verify.md) |
| `animonio sheet` | [Draw a contact sheet](reference/verify.md) of a finished video |
| `animonio schema` | Write the JSON Schema of the project file |
| `animonio workspace new` | [Create a workspace](guides/workspaces.md#create-one-) |
| `animonio workspace check` | [Check a workspace](guides/workspaces.md#check-it-) |
| `animonio character validate` | Check a character against its [format](reference/character-format.md) |
| `animonio character sheet` | Draw everything that a character can show |
| `animonio character freeze` | Store the next [frozen version](reference/character-format.md#frozen-versions-) of a character |
| `animonio character build` | Assemble a character from its [recipe](reference/character-format.md#recipe-) |
| `animonio character random` | Write a recipe of random parts |
| `animonio character describe` | [Suggest](reference/character-format.md#character-assistant-) a recipe or a brief from your own words |
| `animonio character accept` | Take over that suggestion |
| `animonio character generate` | Draw candidates of a [generated character](reference/character-format.md#generated-characters-) |
| `animonio character pick` | Pick one of the candidates |
| `animonio character variants` | Make every layer of a generated character |
| `animonio character rig` | Rig a [puppet](reference/character-format.md#puppet-characters-) from a layered drawing |
| `animonio action validate` | [Check an action](guides/writing-actions.md#commands-) |
| `animonio action sheet` | Draw eight moments of an action |
| `animonio situation validate` | [Check a situation](guides/writing-situations.md#your-first-own-situation-) |
| `animonio environment validate` | [Check an environment](guides/building-environments.md#commands-) |
| `animonio environment freeze` | Store the next frozen version of an environment |
| `animonio generate` | [Run an image workflow](../workflows/README.md) |

## Options of Animonio Commands ⚙️

| Option | Meaning |
|---|---|
| `--help` | Print how a command is used |
| `--version` | Print the version of Animonio |
| `--engines` | The [engines file](reference/speech.md#example-), which says where the speech engine and the other services run |
| `--characters` | The folder that holds the characters |
| `--environments` | The folder that holds the environments; `environments/` when left out |
| `--workspace` | The workspace whose own actions, small movements, and situations can be named |
| `--work` | The folder for everything between the project file and the video |
| `--workers` | How many browsers draw frames at the same time |
| `--output` | The file or folder to write |
| `--from` | The first [stage](reference/render.md#stages-) to run again although nothing changed |
| `--seed` | The number that chance is drawn from; the same number gives the same result |
| `--source` | The folder of Animonio that a new workspace is copied from; the current one when left out |
| `--character` | The 3D character that plays an action |
| `--voice` | The voice of a new character, as `<engine>/<model>/<voice>` |
| `--parts` | The folder with the parts of recipe characters |
| `--kind` | What to suggest, `recipe` or `generation` |
| `--canvas` | The size of a generated character, as `<width>x<height>` |
| `--candidates` | How many candidates to draw |
| `--workflows` | The folder that holds the image workflows |
| `--workflow` | One image workflow |
| `--input` | One value for that workflow, as `<name>=<value>` |
| `--only` | One layer of a generated character to make again |
