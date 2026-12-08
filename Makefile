# Development shortcuts. Run `make help` for the list.
#
# `make dev` runs BOTH the desktop app and the backend: the Tauri shell starts the FastAPI backend itself
# (apps/desktop/src-tauri/src/backend.rs) with a fresh token and free port, and stops it when the window closes.
# Its data lives in ~/.local/share/local.txdatasetscraper.desktop.
#
# `make backend` runs the API alone (for curl/CLI work) on DATA_DIR. Do not point it at the desktop app's data
# directory while the app is open: the second runner fails with runner_busy.

SHELL := /bin/bash
.DEFAULT_GOAL := help

# rustup installs cargo here; it is not on every shell's PATH.
export PATH := $(HOME)/.cargo/bin:$(PATH)

BACKEND_DIR := apps/backend
DESKTOP_DIR := apps/desktop
DATA_DIR ?= $(HOME)/txds-data
PORT ?= 8765

.PHONY: help setup check-deps dev desktop backend migrate seed jobs collect batch test test-backend test-desktop test-tauri

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*## ' $(firstword $(MAKEFILE_LIST)) | awk -F':.*## ' '{printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

setup: ## Install backend (uv) and desktop (pnpm) dependencies
	cd $(BACKEND_DIR) && uv sync --frozen
	pnpm install --frozen-lockfile

check-deps: ## Check the tools and system libraries the desktop app needs
	@ok=1; \
	for tool in uv pnpm cargo; do \
	  command -v $$tool >/dev/null || { echo "missing: $$tool"; ok=0; }; \
	done; \
	pkg-config --exists webkit2gtk-4.1 2>/dev/null || { \
	  echo "missing: webkit2gtk-4.1 (sudo apt install libwebkit2gtk-4.1-dev libxdo-dev libssl-dev libayatana-appindicator3-dev librsvg2-dev)"; ok=0; }; \
	[ $$ok = 1 ] && echo "all desktop prerequisites found" || exit 1

dev: desktop ## Run the desktop app together with its backend (one command)

desktop: check-deps ## Same as dev: Tauri window + Vite (port 1420) + backend started by Tauri
	pnpm --dir $(DESKTOP_DIR) tauri dev

backend: ## Run only the API on 127.0.0.1:8765 (PORT=...) with DATA_DIR (default ~/txds-data)
	@token=$$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))'); \
	echo "data dir: $(DATA_DIR)"; \
	echo "API:      http://127.0.0.1:$(PORT)/api/v1  (health needs no token)"; \
	echo "token:    $$token"; \
	cd $(BACKEND_DIR) && TXDS_DATA_DIR="$(DATA_DIR)" TXDS_API_TOKEN="$$token" \
	  uv run --frozen uvicorn app.main:app --host 127.0.0.1 --port $(PORT)

migrate: ## Apply database migrations to DATA_DIR
	cd $(BACKEND_DIR) && TXDS_DATA_DIR="$(DATA_DIR)" uv run --frozen python -m app.cli migrate

seed: migrate ## Load the 37 Acts and amendment links into DATA_DIR
	cd $(BACKEND_DIR) && TXDS_DATA_DIR="$(DATA_DIR)" uv run --frozen python -m app.cli seed

jobs: ## List jobs in DATA_DIR (JOB=<id> for one job's items)
	cd $(BACKEND_DIR) && TXDS_DATA_DIR="$(DATA_DIR)" uv run --frozen python -m app.cli jobs $(JOB)

collect: ## Collect one law: make collect ID="RA 10863"
	@[ -n "$(ID)" ] || { echo 'usage: make collect ID="RA 10863"'; exit 2; }
	cd $(BACKEND_DIR) && TXDS_DATA_DIR="$(DATA_DIR)" uv run --frozen python -m app.cli collect "$(ID)"

batch: ## Collect several laws as one job: make batch IDS='"RA 10863" "RA 9280"'
	@[ -n '$(IDS)' ] || { echo "usage: make batch IDS='\"RA 10863\" \"RA 9280\"'"; exit 2; }
	cd $(BACKEND_DIR) && TXDS_DATA_DIR="$(DATA_DIR)" uv run --frozen python -m app.cli batch $(IDS)

test: test-backend test-desktop test-tauri ## Run all test suites

test-backend: ## Backend tests (pytest)
	cd $(BACKEND_DIR) && uv run --frozen pytest -q

test-desktop: ## Frontend tests (vitest)
	pnpm --dir $(DESKTOP_DIR) test

test-tauri: ## Rust shell tests
	cd $(DESKTOP_DIR)/src-tauri && cargo test
