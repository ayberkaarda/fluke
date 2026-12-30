# Version report

Checked on 2026-12-30 on Windows 11. Both sets were resolved together and are locked in `uv.lock` and `lab/pnpm-lock.yaml`.

Every package of the planned set resolves at the planned version:

| Part | Versions |
|---|---|
| Language | Python 3.13.18, uv 0.13.9 |
| Package | NumPy 2.5.5, Numba 0.68.1, SciPy 1.18.1, Polars 2.2.0, PyArrow 27.0.0, scikit-learn 1.10.0, LightGBM 4.7.0, Pydantic 2.14.4, Typer 0.29.5, HTTPX 0.29.0 |
| Checks | pytest 9.2.0, pytest-xdist 3.9.0, Hypothesis 6.177.3, Ruff 0.17.8, mypy 2.5.0 |
| Lab | Node.js 26.15.1, pnpm 12.30.1, React 19.3.1, Vite 8.4.5, TypeScript 6.0.3, Zod 4.6.7, comlink 4.4.2, Tailwind CSS 4.3.5 |
| Checks of the lab | Vitest 5.1.2, jsdom 31.3.0, Playwright 1.66.1, @axe-core/playwright 4.14.1, ESLint 10.17.0, typescript-eslint 8.77.0, @vitejs/plugin-react 6.4.0 |
| Scanners in CI | Trivy 0.77.0, gitleaks 8.30.1, pip-audit 2.10.1 |

TypeScript stays on 6.0.3 because of typescript-eslint.

Companions that were added:

| Package | Version | Needed by |
|---|---|---|
| react-dom | 19.3.1 | react |
| @eslint/js | 10.0.1 | eslint |
| @types/node, @types/react, @types/react-dom | 26.6.12, 19.3.4, 19.3.0 | TypeScript |
| uv_build | 0.13.9 | the Python package |
| just | 1.60.0 | the commands of both languages |

## Accepted advisories

| Advisory | Package | Why it is accepted |
|---|---|---|
| CVE-2026-92786 | lightgbm 4.7.0 | A crafted model file can write outside its memory when contributions of features are computed. Fluke never loads a model file that it did not write itself, and no public function takes a path to one. No fixed version exists yet. Remove the exception as soon as there is one |
