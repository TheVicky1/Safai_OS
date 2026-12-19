<!-- SAFAIOS_WIKI_HEADER -->
<div align="right">
  <a href="Home"><img src="https://raw.githubusercontent.com/TheVicky1/Safai_OS/main/assets/safai-logo.png" alt="SafaiOS" width="120" /></a>
</div>

[🏠 SafaiOS Wiki](Home) &rsaquo; **Local Development & Environment Setup**

---
<!-- SAFAIOS_WIKI_HEADER_END -->

# Local Development & Environment Setup

<div align="center">

**Complete Installation Runbook for Windows, macOS, and Linux**

</div>

---

## 💻 System Prerequisites

Before setting up SafaiOS locally, ensure the following core tools are installed:

| Tool | Minimum Version | Purpose |
| :--- | :---: | :--- |
| **Git** | `2.38+` | Source control management and branching |
| **Python** | `3.11.x` | Core ML runtime, dataset pipelines, and regression tests |
| **Docker Desktop** | `4.x+` (Linux engine) | Local Supabase stack (Postgres 17, Storage, Auth, Studio) |
| **Supabase CLI** | `2.x+` | Local database migrations, pgTAP tests, and linter |

---

## 🐧 1. Standard Setup (macOS / Linux)

### Step 1: Clone the Repository
```bash
git clone https://github.com/TheVicky1/Safai_OS.git
cd Safai_OS
```

### Step 2: Configure Python Virtual Environment
```bash
# Create dedicated virtual environment
python3.11 -m venv .venv
source .venv/bin/activate

# Upgrade pip and install package in editable development mode
pip install --upgrade pip
pip install -e ".[dev]"
```

### Step 3: Verify the Python Test Suite
```bash
# Run all 222 Python ML unit and regression tests
pytest tests/ -v
```

### Step 4: Configure Environment Variables
```bash
cp .env.example .env
```

---

## 🪟 2. Windows 11 / 10 Setup Guide

Windows development requires special attention to execution policies and Docker Desktop WSL integration.

### Step 1: PowerShell Execution Policy
If PowerShell blocks virtual environment activation scripts, run this one-time command in PowerShell:
```powershell
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
```

### Step 2: Virtual Environment & Python Dependencies
```powershell
# In PowerShell:
git clone https://github.com/TheVicky1/Safai_OS.git
cd Safai_OS

python -m venv .venv
.\.venv\Scripts\Activate.ps1

pip install --upgrade pip
pip install -e ".[dev]"

# Run tests
pytest tests/ -v
```

### Step 3: Docker Desktop & WSL 2 Setup
On Windows, Docker Desktop requires the **WSL 2 backend** (`Virtual Machine Platform`):

1. **Verify WSL status**:
   ```powershell
   wsl --status
   ```
2. If WSL is not enabled, open an **Elevated (Administrator) PowerShell** and run:
   ```powershell
   wsl --install --no-distribution
   dism.exe /online /enable-feature /featurename:VirtualMachinePlatform /all /norestart
   ```
3. Restart your computer.
4. Launch **Docker Desktop** and verify that `docker info` returns server information.

---

## 🗄️ 3. Starting the Local Supabase Stack

Once Docker is running, you can launch the complete local backend in seconds:

```bash
# 1. Start local Supabase containers (PostgreSQL 17, Storage, Auth, Studio)
supabase start

# 2. Apply all schema migrations and seeds to local Postgres
supabase db reset

# 3. Execute the 24-point pgTAP security and RLS test suite
supabase test db

# 4. Run database lint checks
supabase db lint --level error --fail-on error
```

### Local Endpoint Dashboard
- **Supabase Studio (Web UI)**: [http://localhost:54323](http://localhost:54323)
- **REST API Gateway**: [http://localhost:54321](http://localhost:54321)
- **Local PostgreSQL Connection**: `postgresql://postgres:postgres@localhost:54322/postgres`

---

## 🧹 Quality Gate Verification

Before committing changes, execute the local quality gates:

```bash
# 1. Python ML & core unit test matrix
pytest tests/ -v

# 2. Database authorization tests (requires supabase start)
supabase test db

# 3. Database linting
supabase db lint --level error --fail-on error
```

---

<div align="center">

[← Previous: Contributor Guide & Issues](Contributor-Guide-and-Good-First-Issues) | [Next: Testing & Quality Gates →](Testing-and-Quality-Gates)

</div>


<!-- SAFAIOS_WIKI_NAV -->
---

| Previous | Home | Next |
| :--- | :---: | ---: |
| [&larr; Contributor Guide & Good First Issues](Contributor-Guide-and-Good-First-Issues) | [🏠 Wiki Home](Home) | [Testing & Quality Gates &rarr;](Testing-and-Quality-Gates) |

## API request size

The backend limits each HTTP request body to 12 MiB by default. Set
`MAX_REQUEST_BODY_BYTES` to change the limit (minimum 1024 bytes).
Multipart framing counts toward the total. Requests above the limit receive
HTTP 413 before the endpoint runs, including requests without a declared length.
The server allows 60 seconds to receive the whole body and returns HTTP 408 on timeout.
