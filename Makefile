UNAME_S := $(shell uname -s)

RAYFORCE_GITHUB ?= https://github.com/RayforceDB/rayforce.git
RAYFORCE_REF ?= v3.5.0
RAYFORCE_LOCAL_PATH ?=
# KDB+ wire-format plugin, shared across bindings. Pinned by ref so every
# binding builds the identical version. Override RAYFORCE_Q_LOCAL_PATH to
# build against a local checkout instead of cloning.
RAYFORCE_Q_GITHUB ?= https://github.com/RayforceDB/rayforce-q.git
RAYFORCE_Q_REF ?= 2.7.1
RAYFORCE_Q_LOCAL_PATH ?=
EXEC_DIR = $(shell pwd)
LIBNAME = _rayforce.so
PYTHON_VERSION = $(shell python3 -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
PYTHON_INCLUDE = $(shell python3 -c "import sysconfig; print(sysconfig.get_config_var('INCLUDEPY'))")


ifeq ($(UNAME_S),Darwin)
  RELEASE_LDFLAGS_PY = $(shell python3 -c "import sysconfig; print(sysconfig.get_config_var('LDFLAGS') or '')")
  SHARED_COMPILE_FLAGS = -undefined dynamic_lookup
else ifeq ($(UNAME_S),Linux)
  RELEASE_LDFLAGS_PY =
  SHARED_COMPILE_FLAGS =
else
  $(error Unsupported platform: $(UNAME_S))
endif

pull_rayforce_from_github:
	@rm -rf $(EXEC_DIR)/tmp/rayforce-c
	@if [ -n "$(RAYFORCE_LOCAL_PATH)" ]; then \
		echo "📂 Copying rayforce from $(RAYFORCE_LOCAL_PATH)..."; \
		mkdir -p $(EXEC_DIR)/tmp && \
		rsync -a \
			--exclude='.git' --exclude='tmp' --exclude='build*' \
			--exclude='*.o' --exclude='*.so' --exclude='*.a' --exclude='*.dylib' \
			"$(RAYFORCE_LOCAL_PATH)/" "$(EXEC_DIR)/tmp/rayforce-c/"; \
	else \
		echo "⬇️  Cloning rayforce ($(RAYFORCE_REF)) from $(RAYFORCE_GITHUB)..."; \
		git clone --depth 1 --branch $(RAYFORCE_REF) \
			$(RAYFORCE_GITHUB) $(EXEC_DIR)/tmp/rayforce-c; \
	fi

pull_rayforce_q:
	@rm -rf $(EXEC_DIR)/tmp/rayforce-q
	@if [ -n "$(RAYFORCE_Q_LOCAL_PATH)" ]; then \
		echo "📂 Copying rayforce-q from $(RAYFORCE_Q_LOCAL_PATH)..."; \
		mkdir -p $(EXEC_DIR)/tmp && \
		rsync -a --exclude='.git' \
			"$(RAYFORCE_Q_LOCAL_PATH)/" "$(EXEC_DIR)/tmp/rayforce-q/"; \
	else \
		echo "⬇️  Cloning rayforce-q ($(RAYFORCE_Q_REF)) from $(RAYFORCE_Q_GITHUB)..."; \
		git clone --depth 1 --branch $(RAYFORCE_Q_REF) \
			$(RAYFORCE_Q_GITHUB) $(EXEC_DIR)/tmp/rayforce-q; \
	fi

patch_rayforce_makefile:
	@echo "🔧 Patching Makefile for Python support..."
	@mkdir -p $(EXEC_DIR)/tmp/rayforce-c/pyext
	@printf '\n\n# ---- Python extension target (added by rayforce-py) ----\n' >> $(EXEC_DIR)/tmp/rayforce-c/Makefile
	@printf 'PY_SRC = $$(wildcard pyext/*.c)\n' >> $(EXEC_DIR)/tmp/rayforce-c/Makefile
	@printf 'PY_OBJ = $$(PY_SRC:.c=.o)\n' >> $(EXEC_DIR)/tmp/rayforce-c/Makefile
	@printf 'python: CFLAGS = $$(RELEASE_CFLAGS) -DPY_SSIZE_T_CLEAN -I$(PYTHON_INCLUDE) -Ipyext -Wno-macro-redefined -Wno-unused-variable -Wno-unused-function\n' >> $(EXEC_DIR)/tmp/rayforce-c/Makefile
	@printf 'python: LDFLAGS = $$(RELEASE_LDFLAGS) $(RELEASE_LDFLAGS_PY)\n' >> $(EXEC_DIR)/tmp/rayforce-c/Makefile
	@printf 'python: $$(LIB_OBJ) $$(PY_OBJ)\n' >> $(EXEC_DIR)/tmp/rayforce-c/Makefile
	@printf '\t$$(CC) -shared -o $(LIBNAME) $$(CFLAGS) $$(LIB_OBJ) $$(PY_OBJ) $$(LIBS) $$(LDFLAGS) $(SHARED_COMPILE_FLAGS)\n' >> $(EXEC_DIR)/tmp/rayforce-c/Makefile

clean: ## Remove the build, the caches and the cloned sources
	@echo "🧹 Cleaning cache and generated files..."
	@cd $(EXEC_DIR) && rm -rf \
		rayforce/_rayforce_c.so  \
		rayforce/_rayforce.c*.so  \
		rayforce/librayforce.* \
		rayforce/bin \
		build/ \
		*.egg-info \
		dist/ && \
		find . -type d -name "__pycache__" -exec rm -rf {} +
	@cd $(EXEC_DIR) && rm -rf \
		tmp/

rayforce_binaries:
	@mkdir -p tmp/rayforce-c/pyext
	@cp rayforce/capi/*.c tmp/rayforce-c/pyext/
	@cp rayforce/capi/*.h tmp/rayforce-c/pyext/
	@cp tmp/rayforce-q/*.c tmp/rayforce-c/pyext/
	@cp tmp/rayforce-q/*.h tmp/rayforce-c/pyext/
	@cd tmp/rayforce-c && $(MAKE) python
	@cd tmp/rayforce-c && $(MAKE) release
	@cp tmp/rayforce-c/$(LIBNAME) rayforce/_rayforce_c.so
	@mkdir -p rayforce/bin
	@cp tmp/rayforce-c/rayforce rayforce/bin/rayforce
	@chmod +x rayforce/bin/rayforce

app: pull_rayforce_from_github pull_rayforce_q patch_rayforce_makefile rayforce_binaries ## Clone the pinned core and rayforce-q and build the extension and the rayforce binary

test: ## Run the test suite
	python3 -u -m pytest -x -vv tests/

test-cov: ## Run the suite, the slow tests too, with a coverage report
	python3 -u -m pytest -m "" -x -vv --durations=20 --cov=rayforce --cov-report=term-missing --cov-report=html tests/

lint: ## Format and lint: ruff, mypy, clang-format (rewrites files)
	python3 -m ruff format tests/ rayforce/ benchmark/
	python3 -m ruff check rayforce/ benchmark/ --fix
	python3 -m ruff check tests/ --fix --select I
	python3 -m mypy rayforce/
	clang-format -i rayforce/capi/*

# What CI's Lint job runs: the same linters as `lint`, changing nothing.
check: ## The same linters, changing nothing: what CI runs
	python3 -m ruff format tests/ rayforce/ benchmark/ --check
	python3 -m ruff check rayforce/ benchmark/
	python3 -m ruff check tests/ --select I
	python3 -m mypy rayforce/

ipython: ## An IPython shell with rayforce imported
	ipython -i -c "from rayforce import *"

benchmarkdb: ## Run the benchmarks; ARGS go to benchmark/run.py
	python3 benchmark/run.py $(ARGS)

# CI {{
wheels: ## Build the wheels locally with cibuildwheel
	cibuildwheel --platform linux --archs x86_64
	cibuildwheel --platform macos --archs arm64

citest: ## The linters and the suite, in one go
	python3 -m ruff format tests/ rayforce/ --check
	python3 -m ruff check rayforce/
	python3 -m ruff check tests/ --select I
	python3 -m mypy rayforce/
	python3 -u -m pytest -x -vv tests/

# }}

# Releases {{
# Step 1: open the pull request into dev that sets VERSION=X.Y.Z.
release: ## Step 1 of a release: open the pull request into dev that sets VERSION=X.Y.Z
	./scripts/release-pr.sh "$(VERSION)"

# Step 2, once dev carries the version: open the dev -> master pull request.
# Its merge builds the wheels and publishes them.
ship: ## Step 2, once dev carries the version: open the dev -> master pull request
	git fetch --quiet origin dev
	@v="$$(git show origin/dev:pyproject.toml | sed -n 's/^version = "\(.*\)"$$/\1/p' | head -1)"; \
	if git ls-remote --exit-code --tags origin "refs/tags/$$v" > /dev/null; then \
	  echo "dev is at $$v, which is released; run 'make release VERSION=...' and merge its pull request first" >&2; exit 1; \
	fi; \
	gh pr create --base master --head dev --title "$$v" \
	  --body "Releases $$v: the merge builds and tests the wheels, publishes them to PyPI, tags the commit and creates the GitHub Release from the changelog section. Merge with a merge commit, not a squash."

# }}

help: ## List the targets
	@awk -F':.*## ' '/^[a-z-]+:.*## / { printf "  %-12s %s\n", $$1, $$2 }' $(MAKEFILE_LIST)
