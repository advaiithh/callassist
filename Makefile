# CallAssist AI developer commands. Run `make help` for the list.
#
# Works with GNU make on Linux/macOS (sh) and Windows (cmd.exe). Every recipe
# line is a single `cd <dir> && <command>` so it means the same thing in both.
# Python tools always run as `python -m <tool>`: on Windows with Smart App
# Control, the venv's *.exe launchers are blocked (see docs/DECISIONS.md, D-004).

ifeq ($(OS),Windows_NT)
SHELL := cmd.exe
PYTHON_BOOT ?= py -3.12
VENV_PY := .venv\Scripts\python.exe
COPY_IF_MISSING = if not exist $(2) copy $(1) $(2) >NUL
else
PYTHON_BOOT ?= python3.12
VENV_PY := .venv/bin/python
COPY_IF_MISSING = [ -f $(2) ] || cp $(1) $(2)
endif

SMOKE_URL ?= http://127.0.0.1:8000
# Phase 12: the deployed API and web app, and the Firebase project to deploy to.
SMOKE_API ?=
SMOKE_APP ?=
SMOKE_ARGS ?=
FIREBASE_PROJECT ?=

# firebase-tools from the firebase/ package, run through node so the same line
# works in cmd and sh. The Firestore emulator needs Java 11+.
FIREBASE := node ../firebase/node_modules/firebase-tools/lib/bin/firebase.js
FIRESTORE_EMULATOR := $(FIREBASE) emulators:exec --only firestore --project demo-callassist
PYTEST_COV := -m pytest --cov --cov-report=term-missing:skip-covered --cov-report=xml

.DEFAULT_GOAL := help
.PHONY: help setup setup-backend setup-frontend setup-firebase setup-browsers setup-localmodels hooks \
        dev dev-backend dev-frontend \
        test test-backend test-backend-fast test-rules test-frontend test-e2e \
        lint lint-backend lint-frontend lint-firebase lint-localmodels audit format check lock smoke smoke-health smoke-prod samples conversation-samples eval deploy

# $(info) prints without a shell, so the layout is identical on every OS.
empty :=
help:
	$(info Usage: make <target>)
	$(info $(empty))
	$(info $(empty)  setup              install everything: backend venv, npm packages, Chromium, git hooks)
	$(info $(empty)  dev                run Django on :8000 and Vite on :5173 together)
	$(info $(empty)  test               every automated test: backend, rules, frontend, Playwright)
	$(info $(empty)  test-backend       backend tests + coverage, with the Firestore emulator (needs Java))
	$(info $(empty)  test-backend-fast  backend tests without the emulator, no coverage gate)
	$(info $(empty)  test-rules         Firestore security-rules tests on the emulator)
	$(info $(empty)  test-localmodels   privacy-mode model service tests (fake engines))
	$(info $(empty)  lighthouse         build, then Lighthouse CI: accessibility >= 0.95, performance >= 0.80)
	$(info $(empty)  screens            refresh docs/screens/ from the Playwright journeys)
	$(info $(empty)  demo-gif           record the escalation demo as docs/escalation-demo.gif)
	$(info $(empty)  lint               ruff, ruff format, mypy, ESLint, Prettier, tsc)
	$(info $(empty)  audit              dependency audit: pip-audit and npm audit)
	$(info $(empty)  format             auto-fix formatting everywhere)
	$(info $(empty)  check              lint, then test)
	$(info $(empty)  smoke              live AI smoke test: one Hindi + one Tamil extraction (needs keys))
	$(info $(empty)  smoke-health       health-check a running API (SMOKE_URL=..., default $(SMOKE_URL)))
	$(info $(empty)  lock               re-pin backend dependencies with pip-tools)
	$(info $(empty)  samples            render every legal template to docs/samples/ for review)
	$(info $(empty)  conversation-samples  run 5 sample conversations end to end (live mode: docs/samples/live/))
	$(info $(empty)  eval               evaluation report in eval/reports/; EVAL_MODE=live for real models,)
	$(info $(empty)                     EVAL_ARGS="--languages hi,ta --limit 10 --pause 4" to sample)
	$(info $(empty)  deploy             build the web app, deploy it and the Firestore rules (FIREBASE_PROJECT=...))
	$(info $(empty)  smoke-prod         smoke-test the deployment (SMOKE_API=... SMOKE_APP=...; SMOKE_ARGS=--live))
	@exit 0

# --------------------------------------------------------------------- setup
setup: setup-backend setup-frontend setup-firebase setup-localmodels setup-browsers hooks

setup-backend:
	cd backend && $(PYTHON_BOOT) -m venv .venv
	cd backend && $(VENV_PY) -m pip install --quiet --upgrade pip
	cd backend && $(VENV_PY) -m pip install --quiet -r requirements.txt -r requirements-dev.txt
	$(call COPY_IF_MISSING,.env.example,.env)

setup-frontend:
	cd frontend && npm ci --no-fund --no-audit

setup-localmodels:
	cd localmodels && $(PYTHON_BOOT) -m venv .venv
	cd localmodels && $(VENV_PY) -m pip install --quiet --upgrade pip
	cd localmodels && $(VENV_PY) -m pip install --quiet -r requirements.txt -r requirements-dev.txt

setup-firebase:
	cd firebase && npm ci --no-fund --no-audit

setup-browsers:
	cd frontend && npx playwright install chromium

hooks:
	cd backend && $(VENV_PY) -m pre_commit install

# --------------------------------------------------------------------- dev
dev:
	@$(call COPY_IF_MISSING,.env.example,.env)
	$(MAKE) --no-print-directory -j 2 dev-backend dev-frontend

dev-backend: export DJANGO_DEBUG ?= 1
dev-backend:
	cd backend && $(VENV_PY) manage.py runserver 127.0.0.1:8000

dev-frontend:
	cd frontend && npm run dev

# --------------------------------------------------------------------- test
test: test-backend test-rules test-frontend test-localmodels test-e2e

test-backend:
	cd backend && $(FIRESTORE_EMULATOR) "$(VENV_PY) $(PYTEST_COV)"

test-backend-fast:
	cd backend && $(VENV_PY) -m pytest

test-rules:
	cd firebase && npm test

test-frontend:
	cd frontend && npm run test

test-e2e:
	cd frontend && npm run test:e2e

test-localmodels:
	cd localmodels && $(VENV_PY) -m pytest -q --cov

lighthouse:
	cd frontend && npm run build && npx lhci autorun

screens: export CAPTURE_SCREENS := 1
screens:
	cd frontend && npx playwright test journey --project=mobile-chromium

demo-gif: export CAPTURE_GIF := 1
demo-gif:
	cd frontend && npx playwright test escalation --project=desktop-chromium
	cd frontend && node scripts/make_gif.mjs test-results/gif-frames ../docs/escalation-demo.gif

# --------------------------------------------------------------------- lint
lint: lint-backend lint-frontend lint-firebase lint-localmodels

lint-backend:
	cd backend && $(VENV_PY) -m ruff check .
	cd backend && $(VENV_PY) -m ruff format --check .
	cd backend && $(VENV_PY) -m mypy .

lint-frontend:
	cd frontend && npm run lint
	cd frontend && npm run format:check
	cd frontend && npm run typecheck

lint-firebase:
	cd firebase && npm run typecheck
	cd firebase && npm run format:check

lint-localmodels:
	cd localmodels && $(VENV_PY) -m ruff check .
	cd localmodels && $(VENV_PY) -m ruff format --check .
	cd localmodels && $(VENV_PY) -m mypy

audit:
	cd backend && $(VENV_PY) -m pip_audit --disable-pip --no-deps --progress-spinner off -r requirements.txt
	cd backend && $(VENV_PY) -m pip_audit --disable-pip --no-deps --progress-spinner off -r requirements-dev.txt
	cd backend && $(VENV_PY) -m pip_audit --disable-pip --no-deps --progress-spinner off -r ../localmodels/requirements.txt
	cd frontend && npm audit --audit-level=high
	cd firebase && npm audit --audit-level=critical

format:
	cd backend && $(VENV_PY) -m ruff check --fix-only .
	cd backend && $(VENV_PY) -m ruff format .
	cd localmodels && $(VENV_PY) -m ruff format .
	cd frontend && npm run format
	cd firebase && npm run format

check: lint test

# --------------------------------------------------------------------- tools
lock:
	cd backend && $(VENV_PY) -m piptools compile --quiet --strip-extras --no-emit-index-url --output-file requirements.txt requirements.in
	cd backend && $(VENV_PY) -m piptools compile --quiet --strip-extras --no-emit-index-url --output-file requirements-dev.txt requirements-dev.in

smoke:
	cd backend && $(VENV_PY) -m scripts.smoke_ai

smoke-health:
	cd backend && $(VENV_PY) -m scripts.smoke $(SMOKE_URL)

samples:
	cd backend && $(VENV_PY) -m scripts.render_samples

conversation-samples:
	cd backend && $(VENV_PY) -m scripts.conversation_samples

# The evaluation harness (Phase 11). Fake mode is a plumbing check; live mode needs keys.
EVAL_MODE ?= fake
EVAL_ARGS ?=

eval:
	cd backend && $(VENV_PY) -m evaluation --mode $(EVAL_MODE) $(EVAL_ARGS)

# Phase 12. The API deploys itself on Render (render.yaml) once CI passes on main;
# this target ships the web app and the Firestore rules to Firebase (docs/DEPLOY.md).
deploy:
ifeq ($(strip $(FIREBASE_PROJECT)),)
	$(error Set FIREBASE_PROJECT=<your Firebase project ID>; see docs/DEPLOY.md)
endif
	cd frontend && npm run build
	cd frontend && $(FIREBASE) deploy --only hosting,firestore:rules,firestore:indexes --project $(FIREBASE_PROJECT)

smoke-prod:
ifeq ($(strip $(SMOKE_API)),)
	$(error Set SMOKE_API=<the API URL> and SMOKE_APP=<the web app URL>; see docs/DEPLOY.md)
endif
	cd backend && $(VENV_PY) -m scripts.smoke_prod --api $(SMOKE_API) $(if $(SMOKE_APP),--app $(SMOKE_APP)) $(SMOKE_ARGS)
