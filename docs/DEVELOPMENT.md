# SafaiOS - Developer Setup and Contributing Guide

This guide walks through configuring a local development environment for **SafaiOS**, running the full test suite, launching the local Supabase stack, and contributing to the codebase.

---

## 1. System Prerequisites

Before starting, install the following tools:

- **Python**: Version `3.11` (Python 3.11.x is required for deterministic dependency compatibility).
- **Node.js**: Version `20.x` LTS.
- **Docker**: Docker Desktop (Windows with WSL 2 enabled, or Linux Docker engine).
- **Supabase CLI**: Version `2.x` or latest (`npm install -g supabase` or via package manager).
- **Git**: Git 2.30+.

---

## 2. Step-by-Step Environment Setup

### Environment Variables

After cloning the repository (section 2.1), copy `.env.example` to `.env` in the repository root for local backend development. The backend README launches the API from the repository root, and the backend loads settings from `.env` in its working directory. For deployment, configure the equivalent variables in your deployment environment or secure secret store.

Never commit real credentials or expose server-only values to browser bundles.

| Variable | Required | Description | Safe Default / Example |
|---|---|---|---|
| `SUPABASE_URL` | Yes for deployment | URL of the Supabase project. Local development uses the local Supabase instance. | `http://127.0.0.1:54321` |
| `SUPABASE_PUBLISHABLE_KEY` | Yes | Supabase publishable key required for local authentication and deployment. Browser use is permitted only with Row Level Security (RLS) enabled. | Empty; configure with a publishable key. |
| `SUPABASE_SECRET_KEY` | Conditional | Privileged Supabase credential. Must remain server-only and must never be exposed to browser code. | Empty; configure through a secure secret store. |
| `SUPABASE_DB_PASSWORD` | Conditional | Password for authorized database connections. Must remain server-only. | Empty; use the local Supabase credentials when needed. |
| `GEMINI_API_KEY` | Conditional | Credential for accessing the Gemini AI provider. Server-only. | Empty until the integration requires it. |
| `GOOGLE_OAUTH_CLIENT_ID` | Conditional | Client identifier for Google OAuth configuration. | Empty until Google OAuth is configured. |
| `GOOGLE_OAUTH_CLIENT_SECRET` | Conditional | Secret for Google OAuth authentication. Must remain server-only. | Empty until Google OAuth is configured. |

**Security note:** Never place secret keys, database passwords, AI credentials, or OAuth client secrets in `NEXT_PUBLIC_*` variables or browser bundles. Use placeholders in documentation and secure environment configuration for real credentials.

**Configuration note:** The backend requires `SUPABASE_SERVICE_ROLE_KEY` for privileged Supabase access. However, `.env.example` currently defines `SUPABASE_SECRET_KEY`, which the backend does not read. Do not assume that setting `SUPABASE_SECRET_KEY` configures the backend; provide `SUPABASE_SERVICE_ROLE_KEY` separately in the server-side environment. Keep this credential server-only.

### 2.1 Clone the Repository
```bash
git clone https://github.com/TheVicky1/Safai_OS.git
cd Safai_OS
```

### 2.2 Configure Python Virtual Environment

#### On Windows (PowerShell):
```powershell
# Set execution policy if script activation is restricted
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass

# Create Python 3.11 virtual environment
python -m venv .venv
.venv\Scripts\Activate.ps1
```

#### On Linux / macOS:
```bash
python3.11 -m venv .venv
source .venv/bin/activate
```

### 2.3 Install Python Dependencies
To avoid downloading the massive 12GB+ CUDA binary during initial setup, install the CPU PyTorch wheel first, followed by project dependencies:

```bash
# Upgrade pip
python -m pip install --upgrade pip

# Install CPU-only PyTorch wheel
pip install --no-cache-dir torch torchvision --index-url https://download.pytorch.org/whl/cpu

# Install frozen dependencies and developer tools
pip install -r requirements.txt
pip install -e ".[dev]"
```

---

## 3. Local Supabase Development Stack

SafaiOS includes a full local Supabase development environment with automated PostgreSQL migrations and pgTAP authorization suites.

### 3.1 Launch Supabase Containers
```bash
# Start local containers (PostgreSQL, Storage, Auth, Studio)
supabase start
```
Once started, you can access the local Supabase Studio dashboard at `http://127.0.0.1:54323`.

### 3.2 Apply Database Migrations
```bash
# Reset database and execute foundation migrations
supabase db reset
```

### 3.3 Run Database pgTAP Authorization Tests
```bash
# Execute the pgTAP test suite (24 tests)
supabase test db
```

### 3.4 Run Database Linter
```bash
# Verify schema rules and function security
supabase db lint --level error --fail-on error
```

---

## 4. Running the Quality Gate Suites

Before opening a pull request, run all automated quality gates locally:

```bash
# 1. Run Python ML and Core test suite (222 tests)
pytest tests/ -v

# 2. Run Secret Scanner fixture tests and repository scan
node scripts/test-secret-scan.mjs
node scripts/secret-scan.mjs

# 3. Run documentation link verification
node scripts/check-links.mjs
```

### 4.1 Pre-Commit Hooks

To run formatting (`black`, `flake8`), whitespace checks, secret scanning (`scripts/secret-scan.mjs`), markdown link verification (`scripts/check-links.mjs`), and single-dash style checks (`scripts/check-dashes.mjs`) automatically before each commit:

```bash
pip install pre-commit && pre-commit install
```

You can also run all configured hooks manually against staged or tracked files:

```bash
pre-commit run --all-files
```

---

## 5. Contribution Guidelines

1. **Branching**: Create feature branches from `main` with semantic names:
   ```bash
   git checkout -b feat/enhance-driver-evidence-validation
   ```
2. **Commit Messages**: Use conventional commit prefixes: `feat:`, `fix:`, `docs:`, `test:`, `refactor:`.
3. **Linear History**: Merge commits are prohibited on `main`. Always rebase onto upstream `main`:
   ```bash
   git fetch upstream
   git rebase upstream/main
   ```
4. **Preservation Rule**: Never modify frozen ML checkpoints, dataset files, or frozen baseline parameters.
