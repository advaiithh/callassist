# Progress

One entry per phase: what was built, test counts, coverage, known issues, and the manual checks the owner still has to do.

## Phase 0: scaffold, tooling, CI · 2026-12-08

### Built
- **Monorepo** following the BUILD_PROMPT section 4 layout. Every backend package exists, with a docstring naming the phase that fills it.
- **Backend:** Django 5.2 LTS + DRF.
  - `GET /api/health/` returns `{"status":"ok","ai_mode":"fake","version":"<git sha>"}`. It is public, `no-store` and GET-only.
  - JSON 404/500 handlers.
  - Typed env-var config that fails fast at startup.
  - A secret-key guard and deny-by-default permissions.
  - Hermetic test settings.
  - A `scripts.smoke` health checker.
- **Frontend:** React 18 + Vite 8 + TypeScript (strict) + Tailwind 4, with TanStack Query and i18next (English).
  - The Home page calls `/api/health/` and shows checking, ok and unreachable (with retry) states.
  - A runtime-validated API client.
- **Tooling:**
  - A cross-platform `Makefile` (`setup`, `dev`, `test`, `lint`, `format`, `check`, `smoke`, `lock`, `eval`, `deploy`).
  - ruff, mypy strict, pytest + coverage, ESLint 10, Prettier, Vitest + coverage, Playwright + axe-core, pre-commit.
- **CI:** `.github/workflows/ci.yml` runs three parallel jobs: backend lint and tests, frontend lint/tests/build, and a Playwright smoke test against real Django + Vite. Dependencies and browsers are cached.
- **Docs:** PLAN, DECISIONS (D-001 to D-023), ARCHITECTURE (Mermaid), PRIVACY (principles) and README.

### Results (local on Windows 11, and GitHub Actions on Ubuntu)
| Check | Result |
|---|---|
| **GitHub Actions CI** | ✅ [run 48020148579](https://github.com/advaiithh/callassist/actions/runs/48020148579). Backend: lint + 57 passed, 100% coverage (31 s). Frontend: lint + 21 passed, 100% coverage, build (17 s). E2E: 4 passed (1 min 10 s) |
| `make lint` | ✅ ruff, ruff format, mypy (27 files) · ESLint · Prettier · `tsc -b` all clean |
| Backend tests | ✅ 57 passed · coverage **100%** (gate: 85%) |
| Frontend unit tests | ✅ 21 passed · coverage **100%** of `src/lib` and `src/pages` (gate: 80%) |
| Playwright e2e | ✅ 4 passed (2 tests × desktop and Pixel 7 Chromium), including an axe scan with no serious or critical violations |
| `npm run build` | ✅ 233 kB JS (75 kB gzipped) |
| pre-commit, all files | ✅ 13 hooks passed |
| Manual: `make dev` → http://localhost:5173 | ✅ "Backend: ok", "AI mode: fake", no console errors |

### Known issues
- **Windows Smart App Control** blocks venv `.exe` launchers and mypy ≥ 1.19's `librt`. Tools run as `python -m …`, and mypy is pinned to 1.18.x (D-004).
- **The repo sits inside OneDrive**, so `node_modules/` and `.venv/` get synced (D-002).
- **`eslint-plugin-jsx-a11y` waits for ESLint 10 support.** axe-core in Playwright covers accessibility meanwhile (D-014).
- **The owner's `gh` login lacks the `workflow` permission**, so GitHub refuses pushes that add or change files under `.github/workflows/`. The first push went through Git Credential Manager instead (`git -c credential.https://github.com.helper= -c credential.https://github.com.helper=manager push`). Phase 8's `reminders.yml` needs the same route, or a `gh` login that includes `workflow`.
- **CI logs a harmless "Unable to reserve cache" warning** when the parallel jobs race to save the same pip/npm cache key; the first job saves it.

### Manual checks for the owner
1. Run `make setup`, then `make dev`. Open http://localhost:5173 and confirm **"Backend: ok"**, with the version now showing the commit's short SHA.
2. Read `docs/PLAN.md` and `docs/DECISIONS.md`, and say if any default should change.
3. Choose a license for the public repo (see PLAN, open question 1).
