SHELL := /bin/bash
.SHELLFLAGS := -euo pipefail -c
.DEFAULT_GOAL := help
MAKEFLAGS += --no-builtin-rules

RUN := uv run --frozen
REPORTS := build/test-reports
FILES = $(if $(filter-out true false,$(STAGED)),$(error STAGED must be true or false; got $(STAGED)),$(if $(filter true,$(STAGED)),git diff --cached --name-only -z --diff-filter=ACMR --,git ls-files -z --cached --others --exclude-standard --))
EXISTING := xargs -0 -r -n1 sh -c 'test -e "$$0" && printf "%s\0" "$$0" || true'
TEST_PATTERN_ARGS := $(if $(ANIMONIO_TEST_PATTERN),-o python_files='$(ANIMONIO_TEST_PATTERN)')
IMAGE_TAG = $(shell uv version --short --frozen)-$(shell git rev-parse --short=12 HEAD)
APP_IMAGE = animonio/app:$(IMAGE_TAG)
CONTROLLER_IMAGE = animonio/controller:$(IMAGE_TAG)
COMFYUI_CONTEXT := roles/animonio/files/comfyui
COMFYUI_IMAGE = animonio/comfyui:$(IMAGE_TAG)-cpu
COMFYUI_COMMIT = $(shell sed -n 's/^ARG COMFYUI_COMMIT=//p' $(COMFYUI_CONTEXT)/Dockerfile)
COMFYUI_REQUIREMENTS := build/comfyui/requirements.txt
TRIVY_IMAGE := aquasec/trivy:0.76.1@sha256:790fd66d1697395d8693d1acaa1ea702406a20f109b6fc7bac8db623eca6c06c
INVENTORY_SCHEMA := inventories/schema.yml
PLAYBOOK := playbooks/site.yml
WORKSPACE_PLAYBOOK := playbooks/workspace.yml
WORKSPACE_FORMAT := 1
WORKSPACE_IN_CONTROLLER := /srv/workspace
ANSIBLE_COLLECTIONS := $(CURDIR)/build/ansible/collections
ANSIBLE_LOCAL := ANSIBLE_HOME=$(CURDIR)/build/ansible ANSIBLE_COLLECTIONS_PATH=$(ANSIBLE_COLLECTIONS)
TAGS_ARGS = $(if $(TAGS),--tags $(TAGS))
APP_ARCHIVE := build/images/app.tar
COMPOSE = ANIMONIO_CONTROLLER_IMAGE=$(CONTROLLER_IMAGE) docker compose
STACK_COMPOSE = $(COMPOSE) exec -T controller docker compose --project-directory /opt/animonio
PURGE_ARGS = $(if $(filter-out true false,$(PURGE)),$(error PURGE must be true or false; got $(PURGE)),$(if $(filter true,$(PURGE)),--volumes))
UPDATE_ARGS = $(strip $(if $(filter-out true false,$(DRY_RUN)),$(error DRY_RUN must be true or false; got $(DRY_RUN)),$(if $(filter true,$(DRY_RUN)),--dry-run)) $(if $(filter-out true false,$(PULL_REQUESTS)),$(error PULL_REQUESTS must be true or false; got $(PULL_REQUESTS)),$(if $(filter true,$(PULL_REQUESTS)),--pull-requests)))
GPU_ENABLED = $(if $(filter true,$(GPU)),true,false)
WORKER = $(STACK_COMPOSE) exec -T worker
RENDER_ROOT := /var/lib/animonio
RENDER_WORKERS := 2
RENDER_INPUT = $(RENDER_ROOT)/input/$(PROJECT)
RENDER_OUTPUT = $(RENDER_ROOT)/output/$(PROJECT)
OWN_FOLDERS = $(notdir $(wildcard $(addprefix $(WORKSPACE)/,actions movements situations)))
RENDER_FOLDERS = $(strip $(call frozen_versions,characters,(companions/)?[^/]+) $(call frozen_versions,environments,[^/]+) $(OWN_FOLDERS))
BLENDER := 5.3.1
BLENDER_PYTHON := 3.13
BLENDER_PACKAGES_BEFORE := 2026-12-09T00:00:00Z
BLENDER_RESOURCES := $(CURDIR)/build/blender
CHARACTER_DIRECTORY = $(WORKSPACE)/characters/$(CHARACTER)
CHARACTER_MODEL = $(CHARACTER_DIRECTORY)/model
CHARACTER_FILE = find $(CHARACTER_DIRECTORY) -mindepth 1 ! -type d -print -quit
CHARACTER_VERSIONS = $(call frozen_versions,characters,$(CHARACTER))
ENVIRONMENT_DIRECTORY = $(WORKSPACE)/environments/$(ENVIRONMENT)
ENVIRONMENT_MODELS = $(ENVIRONMENT_DIRECTORY)/models
ENVIRONMENT_VERSIONS = $(call frozen_versions,environments,$(ENVIRONMENT))
PROJECT_DIRECTORY = $(WORKSPACE)/projects/$(PROJECT)
VIDEOS = $(WORKSPACE)/videos
UP_FILES = $(if $(filter true,$(GPU))$(CACHE),--file compose.yml $(if $(filter true,$(GPU)),--file compose-gpu.yml) \
	$(if $(CACHE),--file cache/controller.yml))
UP_CACHE = $(if $(CACHE),ANIMONIO_CACHE_ADDRESS=$(CACHE_ADDRESS) ANIMONIO_CACHE_CERTIFICATES=$(CACHE_CERTIFICATES))
UP_COMPOSE = $(strip $(UP_CACHE) $(COMPOSE) $(UP_FILES))
comma := ,
empty :=
space := $(empty) $(empty)
CACHE_NAME := animonio-cache
# Exception: image stays below 1.31, because nginx gives its stable releases even minor versions.
CACHE_IMAGE := nginx:1.30.7-trixie@sha256:7fad6c0dff97965adbddf28027d934b111fc0221a554315dc274712f3fba24d3
CACHE_SIZE := 100g
CACHE_HOSTS := $(shell cat cache/hosts.txt)
CACHE_DIRECTORY := build/cache
CACHE_CERTIFICATES := $(CURDIR)/$(CACHE_DIRECTORY)/certificates.crt
CACHE_AUTHORITY := $(CURDIR)/$(CACHE_DIRECTORY)/authority.crt
CACHE_COMPOSE = ANIMONIO_CACHE_IMAGE=$(CACHE_IMAGE) ANIMONIO_CACHE_SIZE=$(CACHE_SIZE) docker compose --file cache/compose.yml
CACHE = $(if $(filter-out true false,$(ANIMONIO_CACHE)),$(error ANIMONIO_CACHE must be true or false; got $(ANIMONIO_CACHE)),$(filter true,$(ANIMONIO_CACHE)))
CACHE_ADDRESS = $(if $(CACHE),$(shell docker inspect --format '{{.NetworkSettings.Networks.bridge.IPAddress}}' $(CACHE_NAME) 2>/dev/null))
CACHE_BUILD_ARGS = $(if $(CACHE),$(call cache_hosts,$(CACHE_ADDRESS)) --secret id=animonio-cache$(comma)src=$(CACHE_CERTIFICATES))
CACHE_ROLE = $(if $(CACHE),{"address": "$(CACHE_ADDRESS)"$(comma) "hosts": [$(subst $(space),$(comma) ,$(patsubst %,"%",$(CACHE_HOSTS)))]},{})
CACHE_SUITES := test-image test-e2e test-golden-update test-speech test-deploy
CONTROLLER_ANSIBLE = docker run --rm --volume $(CURDIR):/workspace:ro --workdir /workspace \
	--volume $(abspath $(WORKSPACE)):$(WORKSPACE_IN_CONTROLLER):ro \
	--volume $(abspath $(VAULT_PASSWORD_FILE)):/run/secrets/vault-password:ro \
	--env ANSIBLE_VAULT_PASSWORD_FILE=/run/secrets/vault-password
SSH_AGENT_ARGS = --volume $(SSH_AUTH_SOCK):/run/ssh-agent.sock --env SSH_AUTH_SOCK=/run/ssh-agent.sock

define require_var
	$(if $($(1)),,$(error $(1) is required: run 'make $@ $(1)=<value>'))
endef

# Exception: checked while parsing, because make up would otherwise build both images before refusing GPU.
ifneq ($(filter-out true false,$(GPU)),)
$(error GPU must be true or false; got $(GPU))
endif

define require_tool
	@test -x .venv/bin/$(1) || { echo "$(1) is missing from .venv: run 'make install'" >&2; exit 1; }
endef

define require_image
	@docker image inspect $(1) > /dev/null 2>&1 || { echo "$(1) is missing: run 'make build'" >&2; exit 1; }
endef

# Param: $(1) the address every host of cache/hosts.txt resolves to.
define cache_hosts
$(foreach host,$(CACHE_HOSTS),--add-host $(host):$(1))
endef

define require_cache
	$(if $(CACHE),@test "$$(docker inspect --format '{{.State.Health.Status}}' $(CACHE_NAME) 2>/dev/null)" = healthy || { echo "$(CACHE_NAME) is not healthy: run 'make cache-up' or set ANIMONIO_CACHE=false to download straight from upstream" >&2; exit 1; })
	$(if $(CACHE),@mkdir -p $(CACHE_DIRECTORY))
	$(if $(CACHE),@docker exec $(CACHE_NAME) cat /var/cache/animonio/tls/certificates.crt > $(CACHE_CERTIFICATES))
	$(if $(CACHE),@docker exec $(CACHE_NAME) cat /var/cache/animonio/tls/authority.crt > $(CACHE_AUTHORITY))
endef

define require_workspace
	$(call require_var,WORKSPACE)
	$(if $(word 2,$(WORKSPACE)),$(error WORKSPACE must be a path without spaces; got $(WORKSPACE)))
	$(if $(shell grep -sx 'format: $(WORKSPACE_FORMAT)' $(WORKSPACE)/workspace.yml),,$(error $(WORKSPACE)/workspace.yml does not say 'format: $(WORKSPACE_FORMAT)': 'animonio workspace check $(WORKSPACE)' says what is wrong, and 'animonio workspace new' creates a workspace))
endef

# Param: $(1) the variable, $(2) the folder of the workspace that holds the folder it names, $(3) an example.
define require_name
	$(call require_workspace)
	$(call require_var,$(1))
	$(if $(shell printf '%s' '$($(1))' | grep -xE '[a-z0-9]+(-[a-z0-9]+)*'),,$(error $(1) must be a folder below $(2)/ such as $(3); got $($(1))))
endef

define require_project
	$(call require_name,PROJECT,projects,speaking-dummy)
	$(if $(wildcard $(PROJECT_DIRECTORY)/project.yml),,$(error $(PROJECT_DIRECTORY)/project.yml is missing))
endef

define require_deploy_vars
	$(call require_name,INVENTORY,inventories,production)
	$(call require_var,VAULT_PASSWORD_FILE)
	$(call require_var,SSH_AUTH_SOCK)
endef

define require_character
	$(call require_workspace)
	$(call require_var,CHARACTER)
	$(if $(shell printf '%s' '$(CHARACTER)' | grep -xE '(companions/)?[a-z0-9][a-z0-9-]*' | grep -vx companions),,$(error CHARACTER must be a folder below characters/ such as dummy or companions/dummy; got $(CHARACTER)))
endef

# Param: $(1) the variable that names a file which git must not be able to commit.
define require_private
	@file="$$(realpath --canonicalize-missing "$($(1))")"; \
	case "$$file" in "$(CURDIR)"/*) git check-ignore --quiet "$$file" 2>/dev/null \
		|| { echo "$($(1)) lies in the repository, where git could commit it: name a file outside of it or below build/" >&2; exit 1; };; esac
endef

# Param: $(1) characters or environments, $(2) the folder below it whose frozen versions are listed, as an extended regular expression.
define frozen_versions
$(shell cd $(WORKSPACE); test ! -d $(1) || find $(1) -regextype posix-extended -type f \
	-regex '$(1)/$(2)/v[1-9][0-9]*/manifest\.yml' -printf '%h\n' | sort --version-sort)
endef

# Param: $(1) the script that Blender's Python runs, and its arguments.
define blender
	BLENDER_USER_RESOURCES=$(BLENDER_RESOURCES) PYTHONDONTWRITEBYTECODE=1 \
		uv run --no-project --python $(BLENDER_PYTHON) --exclude-newer $(BLENDER_PACKAGES_BEFORE) --with bpy==$(BLENDER) \
		python $(1)
endef

# Param: $(1) the options of ansible-playbook besides the inventory, $(2) the playbook.
define run_playbook
	$(CONTROLLER_ANSIBLE) $(SSH_AGENT_ARGS) --entrypoint ansible-playbook $(CONTROLLER_IMAGE) \
		--inventory $(WORKSPACE_IN_CONTROLLER)/inventories/$(INVENTORY) $(1) $(2)
endef

# Param: $(1) the folders of the workspace that are copied to the servers, and nothing else of it.
define run_copy
	$(call run_playbook,--extra-vars '{"animonio_workspace": "$(WORKSPACE_IN_CONTROLLER)"$(comma) "animonio_workspace_folders": [$(subst $(space),$(comma) ,$(patsubst %,"%",$(1)))]}',$(WORKSPACE_PLAYBOOK))
endef

# Param: $(1) the torch backend of uv, which names the lock file of the comfyui image.
define comfyui_lock
	uv pip compile $(COMFYUI_REQUIREMENTS) --constraint $(COMFYUI_CONTEXT)/constraints.txt \
		--python-version 3.12 --python-platform x86_64-manylinux_2_28 --torch-backend $(1) \
		--generate-hashes --no-header --output-file $(COMFYUI_CONTEXT)/requirements-$(1).txt
endef

define run_suite
	$(call require_tool,pytest)
	@mkdir -p $(REPORTS)
	$(RUN) pytest tests/$(1) --junitxml=$(REPORTS)/$(1).xml $(TEST_PATTERN_ARGS) $(2)
endef

.PHONY: help
help: ## List every target with its description
	@grep -hE '^[a-zA-Z0-9_-]+:.*## ' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*## "} {printf "  %-18s %s\n", $$1, $$2}'

.PHONY: install
# Exception: Galaxy has outages, so requirements.yml names the Git repository of every collection, dependencies too, and
# --offline fails on one that is missing there instead of asking Galaxy.
install: ## Create .venv from uv.lock, install the pinned Ansible collections for lint, and the pre-commit hook
	uv sync --frozen
	$(ANSIBLE_LOCAL) $(RUN) ansible-galaxy collection install --requirements-file requirements.yml \
		--collections-path $(ANSIBLE_COLLECTIONS) --offline
	$(RUN) pre-commit install

.PHONY: lock
lock: ## Re-resolve dependencies into uv.lock
	uv lock

.PHONY: format
format: ## Apply ruff formatting and safe fixes
	$(call require_tool,ruff)
	$(RUN) ruff format .
	$(RUN) ruff check --fix .

.PHONY: lint
lint: lint-python lint-types lint-shell lint-docker lint-yaml lint-ansible lint-markdown lint-actions ## Run every linter, on the staged files only with STAGED=true

.PHONY: lint-python
lint-python: ## Lint and format-check Python with ruff
	$(call require_tool,ruff)
	$(FILES) '*.py' '*.pyi' '*.ipynb' 'pyproject.toml' | $(EXISTING) | xargs -0 -r $(RUN) ruff check
	$(FILES) '*.py' '*.pyi' '*.ipynb' '*.md' | $(EXISTING) | xargs -0 -r $(RUN) ruff format --check

.PHONY: lint-types
lint-types: ## Type-check sources and tests with mypy in strict mode
	$(call require_tool,mypy)
	$(RUN) mypy

.PHONY: lint-shell
lint-shell: ## Lint tracked shell scripts with shellcheck
	$(call require_tool,shellcheck)
	$(FILES) '*.sh' | $(EXISTING) | xargs -0 -r $(RUN) shellcheck

.PHONY: lint-docker
lint-docker: ## Lint tracked Dockerfiles with hadolint
	$(call require_tool,hadolint)
	$(FILES) 'Dockerfile' '*/Dockerfile' '*.Dockerfile' | $(EXISTING) | xargs -0 -r $(RUN) hadolint

.PHONY: lint-yaml
lint-yaml: ## Lint tracked YAML with yamllint
	$(call require_tool,yamllint)
	$(FILES) '*.yml' '*.yaml' | $(EXISTING) | xargs -0 -r $(RUN) yamllint --strict

.PHONY: lint-ansible
lint-ansible: ## Lint Ansible content with ansible-lint
	$(call require_tool,ansible-lint)
	$(ANSIBLE_LOCAL) $(RUN) ansible-playbook --syntax-check --inventory localhost, $(PLAYBOOK) $(WORKSPACE_PLAYBOOK)
	$(if $(filter true,$(STAGED)),$(FILES) '*.yml' '*.yaml' | $(EXISTING) | $(ANSIBLE_LOCAL) xargs -0 -r,$(ANSIBLE_LOCAL)) $(RUN) ansible-lint --offline

.PHONY: lint-markdown
lint-markdown: ## Lint tracked Markdown with PyMarkdown
	$(call require_tool,pymarkdown)
	$(FILES) '*.md' | $(EXISTING) | xargs -0 -r $(RUN) pymarkdown scan

.PHONY: lint-actions
lint-actions: ## Lint GitHub Actions workflows with actionlint
	$(call require_tool,actionlint)
	$(FILES) '.github/workflows/*.yml' '.github/workflows/*.yaml' | $(EXISTING) | xargs -0 -r $(RUN) actionlint

.PHONY: schema
schema: ## Write the JSON Schema of the project file format to schema/project.schema.json
	$(call require_tool,animonio)
	$(RUN) animonio schema --output schema/project.schema.json

.PHONY: website
website: ## Build the documentation website from docs/ into build/website/site/ and fail on every link that leads nowhere
	$(call require_tool,zensical)
	rm -rf build/website
	$(RUN) python -m animonio.maintenance.website
	NO_COLOR=1 $(RUN) zensical build --strict --config-file build/website/zensical.toml

.PHONY: test
test: test-lint test-unit test-integration ## Run the hermetic suites: lint, unit, integration

.PHONY: test-unit
test-unit: ## Run unit tests with the 100 % line and branch coverage gate
	$(call run_suite,unit,--cov=animonio --cov-report=term-missing --cov-report=xml:$(REPORTS)/coverage.xml)

.PHONY: test-integration
test-integration: ## Run integration tests against real tools
	$(call run_suite,integration)

.PHONY: test-lint
test-lint: ## Run repository rule tests
	$(call run_suite,lint)

.PHONY: test-e2e
test-e2e: export ANIMONIO_APP_IMAGE = $(APP_IMAGE)
test-e2e: ## Build the wheel, render every example inside the app image, and follow the quick start (needs make build)
	$(call require_image,$(APP_IMAGE))
	$(call require_cache)
	$(call run_suite,e2e)

.PHONY: test-golden-update
test-golden-update: export ANIMONIO_APP_IMAGE = $(APP_IMAGE)
test-golden-update: export ANIMONIO_GOLDEN_UPDATE = true
test-golden-update: ## Render every example and replace its golden frames under tests/e2e/golden/ (needs make build)
	$(call require_image,$(APP_IMAGE))
	$(call require_cache)
	$(call run_suite,e2e,-k golden)

.PHONY: test-external
test-external: ## Run tests against live third-party systems
	$(call run_suite,external)

.PHONY: test-performance
test-performance: ## Run performance budget tests on this host
	$(call run_suite,performance)

.PHONY: test-speech
test-speech: ## Run animonio speak and captions against a real speaches container serving Kokoro and faster-whisper (needs Docker)
	$(call require_cache)
	$(call run_suite,speech)

.PHONY: build
build: ## Build the app and controller images from the Dockerfile
	$(call require_cache)
	docker build $(strip $(CACHE_BUILD_ARGS) --target app --tag $(APP_IMAGE)) .
	docker build $(strip $(CACHE_BUILD_ARGS) --target controller --tag $(CONTROLLER_IMAGE)) .

.PHONY: build-comfyui
build-comfyui: ## Build the CPU variant of the comfyui image that make test-image runs ComfyUI from
	$(call require_cache)
	docker build $(strip $(CACHE_BUILD_ARGS) --build-arg COMFYUI_TORCH=cpu --tag $(COMFYUI_IMAGE)) $(COMFYUI_CONTEXT)

.PHONY: cache-up
cache-up: ## Start the animonio-cache container that ANIMONIO_CACHE=true sends the downloads of builds, make up, and tests through
	$(CACHE_COMPOSE) up --detach --wait

.PHONY: cache-down
cache-down: ## Stop the animonio-cache container and keep its store, or remove the store too with PURGE=true
	$(CACHE_COMPOSE) down $(PURGE_ARGS)

.PHONY: comfyui-lock
comfyui-lock: ## Re-resolve the hashed Python packages of the comfyui image from ComfyUI's requirements at its pinned commit
	curl -fsSL --create-dirs --output $(COMFYUI_REQUIREMENTS) \
		https://raw.githubusercontent.com/Comfy-Org/ComfyUI/$(COMFYUI_COMMIT)/requirements.txt
	$(call comfyui_lock,cpu)
	$(call comfyui_lock,cu130)

.PHONY: up
up: build ## Build both images, start the controller, and deploy inventories/local inside it (GPU=true passes the NVIDIA GPUs in)
	mkdir -p $(dir $(APP_ARCHIVE))
	docker image save --output $(APP_ARCHIVE) $(APP_IMAGE)
	$(UP_COMPOSE) up --detach --wait controller
	$(COMPOSE) exec -T controller ansible-playbook --inventory inventories/local --extra-vars \
		'{"animonio_version": "$(IMAGE_TAG)", "animonio_gpu": $(GPU_ENABLED), "animonio_download_cache": $(CACHE_ROLE)}' \
		$(PLAYBOOK)

.PHONY: down
down: ## Stop the controller and keep its volumes, or remove them too with PURGE=true
	$(COMPOSE) down $(PURGE_ARGS)

.PHONY: shell
shell: ## Open a shell in the running controller
	$(COMPOSE) exec controller bash

.PHONY: logs
logs: ## Follow the logs of the application services inside the controller
	$(STACK_COMPOSE) logs --follow

.PHONY: ps
ps: ## List the application services inside the controller
	$(STACK_COMPOSE) ps --all

.PHONY: render
render: ## Render a project through the running local stack into videos/ of the workspace, with its captions, poster, and report (WORKSPACE, PROJECT)
	$(call require_project)
	$(WORKER) rm -rf $(RENDER_INPUT) $(RENDER_OUTPUT)
	$(WORKER) mkdir -p $(RENDER_INPUT)/project $(RENDER_INPUT)/characters $(RENDER_INPUT)/environments $(RENDER_OUTPUT)
	tar --create --file - --directory $(PROJECT_DIRECTORY) . \
		| $(WORKER) tar --extract --file - --directory $(RENDER_INPUT)/project
	$(if $(RENDER_FOLDERS),tar --create --file - --directory $(WORKSPACE) $(RENDER_FOLDERS) \
		| $(WORKER) tar --extract --file - --directory $(RENDER_INPUT))
	status=0; $(WORKER) animonio render --engines /etc/animonio/engines.yml \
		--characters $(RENDER_INPUT)/characters --environments $(RENDER_INPUT)/environments \
		--workspace $(RENDER_INPUT) --work $(RENDER_ROOT)/work/$(PROJECT) \
		--workers $(RENDER_WORKERS) --output $(RENDER_OUTPUT)/$(PROJECT).mp4 \
		$(RENDER_INPUT)/project/project.yml || status=$$?; \
	mkdir -p $(VIDEOS); \
	$(WORKER) tar --create --file - --directory $(RENDER_OUTPUT) . \
		| tar --extract --file - --directory $(VIDEOS); \
	exit $$status

.PHONY: character-build
character-build: ## Build a 3D character's model/character.glb from its model/build.py, and model/props/ from its model/props.py if it has one, with the pinned Blender package (WORKSPACE, CHARACTER)
	$(call require_character)
	$(if $(wildcard $(CHARACTER_MODEL)/build.py),,$(error $(CHARACTER_MODEL)/build.py is missing: only a 3D character has a model to build))
	$(call blender,$(CHARACTER_MODEL)/build.py $(CHARACTER_MODEL)/character.glb)
	$(if $(wildcard $(CHARACTER_MODEL)/props.py),@mkdir -p $(CHARACTER_MODEL)/props)
	$(if $(wildcard $(CHARACTER_MODEL)/props.py),$(call blender,$(CHARACTER_MODEL)/props.py $(CHARACTER_MODEL)/props))

.PHONY: environment-build
environment-build: ## Build every model of an environment from its models/build.py with the pinned Blender package (WORKSPACE, ENVIRONMENT)
	$(call require_name,ENVIRONMENT,environments,forest)
	$(if $(wildcard $(ENVIRONMENT_MODELS)/build.py),,$(error $(ENVIRONMENT_MODELS)/build.py is missing))
	$(call blender,$(ENVIRONMENT_MODELS)/build.py $(ENVIRONMENT_MODELS))

.PHONY: character-sheet
character-sheet: ## Write the contact sheet of a character to OUTPUT inside the app image (WORKSPACE, CHARACTER, OUTPUT)
	$(call require_character)
	$(call require_var,OUTPUT)
	$(call require_image,$(APP_IMAGE))
	@mkdir -p $(dir $(OUTPUT))
	docker run --rm --network none --user $(shell id -u):$(shell id -g) --env HOME=/tmp \
		--volume $(abspath $(WORKSPACE))/characters:/workspace/characters:ro --workdir /workspace \
		--volume $(abspath $(dir $(OUTPUT))):/output $(APP_IMAGE) \
		character sheet --characters characters --output /output/$(notdir $(OUTPUT)) $(CHARACTER)

.PHONY: action-sheet
action-sheet: ## Write a 3D character's frames of an action of the library, of the workspace, or of a .yml file to OUTPUT inside the app image (WORKSPACE, CHARACTER, ACTION, OUTPUT)
	$(call require_character)
	$(call require_var,ACTION)
	$(call require_var,OUTPUT)
	$(if $(filter %.yml,$(ACTION)),$(if $(wildcard $(ACTION)),,$(error $(ACTION) is missing)))
	$(call require_image,$(APP_IMAGE))
	@mkdir -p $(dir $(OUTPUT))
	docker run --rm --network none --user $(shell id -u):$(shell id -g) --env HOME=/tmp \
		--volume $(abspath $(WORKSPACE))/characters:/workspace/characters:ro --workdir /workspace \
		$(if $(filter actions,$(OWN_FOLDERS)),--volume $(abspath $(WORKSPACE))/actions:/workspace/actions:ro) \
		$(if $(filter %.yml,$(ACTION)),--volume $(abspath $(ACTION)):/workspace/$(notdir $(ACTION)):ro) \
		--volume $(abspath $(dir $(OUTPUT))):/output $(APP_IMAGE) \
		action sheet --workspace . --characters characters --character $(CHARACTER) \
		--output /output/$(notdir $(OUTPUT)) $(notdir $(ACTION))

.PHONY: character-pack
character-pack: ## Pack the whole folder of a character, hidden files included, into ARCHIVE, compressed by its suffix (WORKSPACE, CHARACTER, ARCHIVE)
	$(call require_character)
	$(call require_var,ARCHIVE)
	@test -n "$$($(CHARACTER_FILE) 2>/dev/null)" || { echo "$(CHARACTER_DIRECTORY)/ holds no files to pack" >&2; exit 1; }
	@test ! -e "$(ARCHIVE)" || { echo "$(ARCHIVE) exists already: name another file or remove it first" >&2; exit 1; }
	$(call require_private,ARCHIVE)
	@archive="$(ARCHIVE)"; packed=; trap 'test "$$packed" || rm -f "$$archive"' EXIT; \
	tar --create --auto-compress --force-local --file "$$archive" --directory $(WORKSPACE)/characters $(CHARACTER); \
	packed=true; echo "$(CHARACTER_DIRECTORY)/ is packed into $$archive"

.PHONY: character-unpack
character-unpack: ## Unpack a character from ARCHIVE all or nothing, only where its folder holds no files yet (WORKSPACE, CHARACTER, ARCHIVE)
	$(call require_character)
	$(call require_var,ARCHIVE)
	@test -f "$(ARCHIVE)" || { echo "$(ARCHIVE) is missing" >&2; exit 1; }
	@found=; test ! -d $(CHARACTER_DIRECTORY) || found="$$($(CHARACTER_FILE))"; \
	test -z "$$found" || { echo "$(CHARACTER_DIRECTORY)/ holds files already, such as $$found: move them away first" >&2; exit 1; }
	@stage="$$(mktemp --directory $(WORKSPACE)/.unpack.XXXXXX)"; trap 'rm -rf "$$stage"' EXIT; \
	tar --extract --preserve-permissions --force-local --file "$(ARCHIVE)" --directory "$$stage" $(CHARACTER) \
		|| { echo "$(ARCHIVE) is damaged or holds no character $(CHARACTER): nothing was unpacked" >&2; exit 1; }; \
	test ! -d $(CHARACTER_DIRECTORY) || mv --no-target-directory $(CHARACTER_DIRECTORY) "$$stage/.empty"; \
	mkdir -p $(dir $(CHARACTER_DIRECTORY)); \
	mv --no-target-directory "$$stage/$(CHARACTER)" $(CHARACTER_DIRECTORY); \
	echo "$(CHARACTER_DIRECTORY)/ is unpacked from $(ARCHIVE)"

.PHONY: nvidia-toolkit-install
nvidia-toolkit-install: ## Install the nvidia role's pinned NVIDIA Container Toolkit on this workstation with sudo, for make up GPU=true
	sudo bash scripts/system/nvidia/install.sh

.PHONY: nvidia-toolkit-remove
nvidia-toolkit-remove: ## Remove the NVIDIA Container Toolkit that nvidia-toolkit-install put on this workstation, with sudo
	sudo bash scripts/system/nvidia/remove.sh

.PHONY: test-image
test-image: export ANIMONIO_APP_IMAGE = $(APP_IMAGE)
test-image: export ANIMONIO_CONTROLLER_IMAGE = $(CONTROLLER_IMAGE)
test-image: export ANIMONIO_COMFYUI_IMAGE = $(COMFYUI_IMAGE)
test-image: export ANIMONIO_CACHE_IMAGE = $(CACHE_IMAGE)
test-image: ## Check the tools inside the images built by make build and make build-comfyui
	$(call require_image,$(COMFYUI_IMAGE))
	$(call require_cache)
	$(call run_suite,image)

.PHONY: test-deploy
test-deploy: export ANIMONIO_APP_IMAGE = $(APP_IMAGE)
test-deploy: export ANIMONIO_CONTROLLER_IMAGE = $(CONTROLLER_IMAGE)
test-deploy: ## Deploy over SSH into disposable Debian and Ubuntu servers and through make up into a fresh controller (needs make build)
	$(call require_image,$(APP_IMAGE))
	$(call require_image,$(CONTROLLER_IMAGE))
	$(call require_cache)
	$(call run_suite,deploy)

$(CACHE_SUITES): export ANIMONIO_CACHE_ADDRESS = $(CACHE_ADDRESS)
$(CACHE_SUITES): export ANIMONIO_CACHE_CERTIFICATES = $(if $(CACHE),$(CACHE_CERTIFICATES))
$(CACHE_SUITES): export ANIMONIO_CACHE_AUTHORITY = $(if $(CACHE),$(CACHE_AUTHORITY))

.PHONY: image-scan
image-scan: ## Fail on fixable critical vulnerabilities in the app, controller, and comfyui images
	docker run --rm --volume /var/run/docker.sock:/var/run/docker.sock --volume animonio-trivy-cache:/root/.cache \
		$(TRIVY_IMAGE) image --severity CRITICAL --ignore-unfixed --exit-code 1 --no-progress $(APP_IMAGE)
	docker run --rm --volume /var/run/docker.sock:/var/run/docker.sock --volume animonio-trivy-cache:/root/.cache \
		$(TRIVY_IMAGE) image --severity CRITICAL --ignore-unfixed --exit-code 1 --no-progress $(CONTROLLER_IMAGE)
	docker run --rm --volume /var/run/docker.sock:/var/run/docker.sock --volume animonio-trivy-cache:/root/.cache \
		$(TRIVY_IMAGE) image --severity CRITICAL --ignore-unfixed --exit-code 1 --no-progress $(COMFYUI_IMAGE)

.PHONY: update-images
update-images: ## Move every pinned container image to its newest stable version (DRY_RUN=true only lists them, PULL_REQUESTS=true pushes a branch and opens a pull request for each)
	$(call require_tool,python)
	$(RUN) python -m animonio.maintenance.images $(UPDATE_ARGS)

.PHONY: private-check
private-check: export LC_ALL = C.UTF-8
private-check: ## Fail on every tracked file, file name, and commit message of the branch that holds a word of a list that git does not track (WORDS)
	$(call require_var,WORDS)
	@test -f "$(WORDS)" || { echo "$(WORDS) is missing" >&2; exit 1; }
	$(call require_private,WORDS)
	@words="$$(sed -E 's/^[[:space:]]+|[[:space:]]+$$//g; /^$$/d' "$(WORDS)" | paste --serial --delimiters='|')"; \
	test -n "$$words" || { echo "$(WORDS) holds no words" >&2; exit 1; }; \
	pattern="(^|[^[:alpha:]])($$words)([^[:alpha:]]|$$)"; \
	files="$$(git grep --ignore-case --line-number --only-matching --extended-regexp -e "$$pattern")" || test "$$?" -eq 1; \
	tracked="$$(git ls-files -z | tr '\0' '\n')"; \
	names="$$(grep --ignore-case --extended-regexp -e "$$pattern" <<< "$$tracked" | sed 's/^/file name: /')" || test "$$?" -eq 1; \
	commits="$$(git log --regexp-ignore-case --extended-regexp --grep="$$pattern" --format='commit %h: %s' HEAD --not --remotes='*/main')"; \
	found="$$(printf '%s\n' "$$files" "$$names" "$$commits" | sed '/^$$/d')"; \
	test -z "$$found" || { echo "$$found" >&2; echo "words of $(WORDS) are in what git would publish" >&2; exit 1; }; \
	echo "no word of $(WORDS) is in a tracked file, a file name, or a commit message of the branch"

.PHONY: inventory-check
inventory-check: ## Validate an inventory against inventories/schema.yml (WORKSPACE, INVENTORY, VAULT_PASSWORD_FILE)
	$(call require_name,INVENTORY,inventories,production)
	$(call require_var,VAULT_PASSWORD_FILE)
	$(call require_image,$(CONTROLLER_IMAGE))
	$(call require_tool,python)
	$(CONTROLLER_ANSIBLE) --entrypoint ansible-inventory $(CONTROLLER_IMAGE) \
		--inventory $(WORKSPACE_IN_CONTROLLER)/inventories/$(INVENTORY) --list \
		| $(RUN) python -m animonio.maintenance.inventory check --schema $(INVENTORY_SCHEMA) --inventory $(WORKSPACE)/inventories/$(INVENTORY)

.PHONY: vault-encrypt
vault-encrypt: ## Encrypt a file of the workspace in place with ansible-vault inside the controller (WORKSPACE, FILE, VAULT_PASSWORD_FILE)
	$(call require_workspace)
	$(call require_var,FILE)
	$(call require_var,VAULT_PASSWORD_FILE)
	$(call require_image,$(CONTROLLER_IMAGE))
	docker run --rm --user $(shell id -u):$(shell id -g) --env HOME=/tmp \
		--volume $(abspath $(WORKSPACE)):$(WORKSPACE_IN_CONTROLLER) --workdir $(WORKSPACE_IN_CONTROLLER) \
		--volume $(abspath $(VAULT_PASSWORD_FILE)):/run/secrets/vault-password:ro \
		--entrypoint ansible-vault $(CONTROLLER_IMAGE) encrypt --vault-password-file /run/secrets/vault-password $(FILE)

.PHONY: inventory-new
inventory-new: ## Scaffold inventories/NAME of the workspace from the schema with every required value marked (WORKSPACE, NAME)
	$(call require_name,NAME,inventories,production)
	$(call require_tool,python)
	$(RUN) python -m animonio.maintenance.inventory new --schema $(INVENTORY_SCHEMA) --inventory $(WORKSPACE)/inventories/$(NAME)

.PHONY: deploy
deploy: ## Run the playbook from the controller (WORKSPACE, INVENTORY, VAULT_PASSWORD_FILE, SSH_AUTH_SOCK, optional TAGS)
	$(call require_deploy_vars)
	+$(MAKE) --no-print-directory inventory-check
	$(call run_playbook,$(TAGS_ARGS),$(PLAYBOOK))

.PHONY: deploy-check
deploy-check: ## Dry-run the playbook with diffs from the controller (WORKSPACE, INVENTORY, VAULT_PASSWORD_FILE, SSH_AUTH_SOCK, optional TAGS)
	$(call require_deploy_vars)
	+$(MAKE) --no-print-directory inventory-check
	$(call run_playbook,$(strip $(TAGS_ARGS) --check --diff),$(PLAYBOOK))

.PHONY: character-deploy
character-deploy: ## Copy only the frozen versions of a character to the servers (WORKSPACE, CHARACTER, INVENTORY, VAULT_PASSWORD_FILE, SSH_AUTH_SOCK)
	$(call require_character)
	$(call require_deploy_vars)
	$(if $(CHARACTER_VERSIONS),,$(error $(CHARACTER_DIRECTORY)/ holds no frozen version: run 'animonio character freeze' first))
	+$(MAKE) --no-print-directory inventory-check
	$(call run_copy,$(CHARACTER_VERSIONS))

.PHONY: environment-deploy
environment-deploy: ## Copy only the frozen versions of an environment to the servers (WORKSPACE, ENVIRONMENT, INVENTORY, VAULT_PASSWORD_FILE, SSH_AUTH_SOCK)
	$(call require_name,ENVIRONMENT,environments,forest)
	$(call require_deploy_vars)
	$(if $(ENVIRONMENT_VERSIONS),,$(error $(ENVIRONMENT_DIRECTORY)/ holds no frozen version: run 'animonio environment freeze' first))
	+$(MAKE) --no-print-directory inventory-check
	$(call run_copy,$(ENVIRONMENT_VERSIONS))

.PHONY: project-deploy
project-deploy: ## Copy a project file, everything next to it, and the workspace's own actions, movements, and situations to the servers (WORKSPACE, PROJECT, INVENTORY, VAULT_PASSWORD_FILE, SSH_AUTH_SOCK)
	$(call require_project)
	$(call require_deploy_vars)
	+$(MAKE) --no-print-directory inventory-check
	$(call run_copy,$(strip projects/$(PROJECT) $(OWN_FOLDERS)))

.PHONY: test-mutation
test-mutation: ## Fail when any mutant of the sources survives the unit tests
	$(call require_tool,mutmut)
	rm -rf mutants
	$(RUN) mutmut run
	survivors="$$($(RUN) mutmut results)"; if [ -n "$$survivors" ]; then echo "$$survivors" >&2; exit 1; fi

.PHONY: clean
clean: ## Remove build output, caches, and mutation results
	rm -rf build dist mutants .coverage .hypothesis .mypy_cache .ruff_cache .pytest_cache
