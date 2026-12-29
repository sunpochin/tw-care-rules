# Repository Conventions (`tw-care-rules`)

## Visibility & Safety
- `sunpochin/tw-care-rules` is **public** (open source) to enable free CodeRabbit PR reviews and welcome community contributions (following `sunpochin/reviewlatch`'s contributing layout in `CONTRIBUTING.md` and `.github/ISSUE_TEMPLATE/`).
- Never commit raw downloaded PDFs (`data/raw/`), secrets, `.env*`, or personal/medical PII.
- Never bypass CAPTCHAs, Cloudflare challenges, anti-bot gates, or member-only logins. Use open official pages (`law.moj.gov.tw`, `.gov.tw`) or documented local drop-in files.

## Environment & Commands
- **Python pipeline (`pipeline/`)**: pinned to Python `3.13` via `.python-version` and `uv`.
  - Sync: `cd pipeline && uv sync --python 3.13`
  - Test: `cd pipeline && uv run pytest -v`
  - Fetch PDFs: `cd pipeline && uv run tw-care-rules fetch`
  - Verify rules strictly against PDFs: `cd pipeline && uv run tw-care-rules verify --strict-pdf`
  - Compile frontend rulepack: `cd pipeline && uv run tw-care-rules build-rulepack`
- **Static Web App (`web/`)**: Vite + React + TypeScript + Tailwind CSS v4 (deployed via Cloudflare Pages, output `web/dist`).
  - Checks: `cd web && npm run lint && npm run typecheck && npm run test && npm run build`

## Anti-Hallucination & Code Conventions
- **Zero fabricated rules**: never invent quotas, copay percentages, drug lines, biomarker thresholds, or county subsidies. Every rule node MUST carry a `CitationAnchor` referencing an actual official source, section/article, PDF page number, and `verbatim_quote` verified against downloaded source text.
- **Pure deterministic runtime**: `web/` performs zero runtime LLM calls and sends zero user answers to any server.
- **Zero TypeScript `as` assertions**: ESLint enforces `@typescript-eslint/consistent-type-assertions: ["error", { "assertionStyle": "never" }]` (`as const` is allowed).
- **Comments**: write concise Traditional Chinese Why-Not-What comments on non-obvious decisions, pitfalls, and invariants (without prefix labels).
- **Framing**: clearly state the site helps citizens read official rules and prepare questions for doctors or agencies; it is NOT medical advice or an eligibility guarantee.
