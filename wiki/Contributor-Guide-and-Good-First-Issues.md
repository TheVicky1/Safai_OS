<!-- SAFAIOS_WIKI_HEADER -->
<div align="right">
  <a href="Home"><img src="https://raw.githubusercontent.com/TheVicky1/Safai_OS/main/assets/safai-logo.png" alt="SafaiOS" width="120" /></a>
</div>

[🏠 SafaiOS Wiki](Home) &rsaquo; **Contributor Guide & Good First Issues**

---
<!-- SAFAIOS_WIKI_HEADER_END -->

# Contributor Guide & Good First Issues

<div align="center">

**Join the Mission to Build Clean, Transparent, and Intelligent Cities**

[![Contributions Welcome](https://img.shields.io/badge/Contributions-Welcome-brightgreen.svg?style=flat-square)](https://github.com/TheVicky1/Safai_OS/issues)
[![Active Contributors](https://img.shields.io/badge/Active_Contributors-28-00c853.svg?style=flat-square)](https://github.com/TheVicky1/Safai_OS/blob/main/CONTRIBUTORS.md)
[![Open Issues](https://img.shields.io/badge/Open_Issues-25-blue.svg?style=flat-square)](https://github.com/TheVicky1/Safai_OS/issues)
[![First Timers Friendly](https://img.shields.io/badge/First--Timers--Only-Friendly-7057ff.svg?style=flat-square)](https://github.com/TheVicky1/Safai_OS/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22)
[![Hacktoberfest](https://img.shields.io/badge/Hacktoberfest-2026-ff79c6.svg?style=flat-square)](https://hacktoberfest.com/)

</div>

---

## 🌟 Why Contribute to SafaiOS?

Whether you are an aspiring open-source contributor, a computer vision researcher, a backend engineer, or a technical writer, **SafaiOS is built for you**:

- ⚡ **Zero-Database Friction**: Run the full application test suite and all **380+ automated tests** (222 ML, 81 Backend, 77 UI) locally without needing a cloud account or local database.
- 🎯 **Scored Micro-Contributions**: Our beginner issues are intentionally scoped into **tiny, single-file tasks** (5 to 30 minutes of work) with exact file pointers and step-by-step acceptance criteria.
- 🚀 **Fast Maintainer Turnaround**: First-time contributor pull requests receive priority review from core maintainers (target turnaround under 48 hours).
- 🏛️ **Permanent Attribution**: Every merged pull request is permanently acknowledged in the repository and celebrated in release notes.
- 🌍 **Civic & Social Good**: Your contributions directly power software that keeps urban streets clean, safe, and transparent.

---

## ⚡ 8-Step Zero-to-PR Quickstart

Follow this streamlined workflow to submit your first contribution:

### 1. Browse Open Issues
Look for issues labeled [`good first issue`](https://github.com/TheVicky1/Safai_OS/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22) or [`help wanted`](https://github.com/TheVicky1/Safai_OS/issues?q=is%3Aissue+is%3Aopen+label%3A%22help+wanted%22).

### 2. Claim the Issue
Leave a short comment on the issue (e.g., *"I'd like to work on this issue! Please assign it to me."*). A maintainer will assign it to you so work isn't duplicated.

### 3. Fork & Clone
Fork the repository to your own GitHub account and clone it to your local machine:
```bash
git clone https://github.com/<your-username>/Safai_OS.git
cd Safai_OS
```

### 4. Create a Clean Feature Branch
Create a descriptive branch pointing to your issue:
```bash
git checkout -b fix/issue-14-bounding-box-doc
```

### 5. Set Up Local Environment & Run Tests
Set up your virtual environment and verify existing tests:
```bash
python -m venv .venv
# Windows (PowerShell):
.\.venv\Scripts\Activate.ps1
# Linux / macOS:
source .venv/bin/activate

pip install -e ".[dev]"
pytest tests/ -v
```

### 6. Make Your Changes
Make the minimal, clean code or documentation edits required by your issue.

### 7. Verify Local Quality Gates
Ensure the test suite passes with zero regressions:
```bash
pytest tests/ -v
```

### 8. Commit & Open Your Pull Request
Commit your changes using Conventional Commits and push to your fork:
```bash
git commit -m "docs(taxonomy): clarify glass bottle container boundary examples"
git push origin fix/issue-14-bounding-box-doc
```
Then visit GitHub and click **Compare & pull request**! Link your issue in the description (e.g., `Closes #14`).

---

## 🎯 Browse Open Issues by Label & Area

> **Live Issue Tracker:** Browse all **25 open issues** on the [GitHub Issues page](https://github.com/TheVicky1/Safai_OS/issues). Every issue includes exact target files, step-by-step instructions, and clear acceptance criteria.

### By Experience Level
| Label | Best For | Direct Link |
| :--- | :--- | :--- |
| `first-timers-only` | Your very first open-source PR (10-20 min) | [Browse `first-timers-only`](https://github.com/TheVicky1/Safai_OS/labels/first-timers-only) |
| `good first issue` | Beginner-friendly scoped enhancements & tests | [Browse `good first issue`](https://github.com/TheVicky1/Safai_OS/labels/good%20first%20issue) |
| `beginner-friendly` | Guided tasks with clear file pointers | [Browse `beginner-friendly`](https://github.com/TheVicky1/Safai_OS/labels/beginner-friendly) |
| `quick-win` | Small, self-contained single-file improvements | [Browse `quick-win`](https://github.com/TheVicky1/Safai_OS/labels/quick-win) |
| `up-for-grabs` / `hacktoberfest` | Open community tasks ready to claim | [Browse `up-for-grabs`](https://github.com/TheVicky1/Safai_OS/labels/up-for-grabs) |

### By Technical Domain
| Domain | Target Directories | Direct Link |
| :--- | :--- | :--- |
| **AI / Computer Vision** | `src/`, `tests/` | [Browse `area:ai-ml`](https://github.com/TheVicky1/Safai_OS/labels/area%3Aai-ml) |
| **Backend API (FastAPI)** | `Application/Backend/` | [Browse `area:backend`](https://github.com/TheVicky1/Safai_OS/labels/area%3Abackend) |
| **Frontend UI (React / TS)** | `Application/Shared/`, `Citizen/`, `Driver/`, `Admin/` | [Browse `area:frontend`](https://github.com/TheVicky1/Safai_OS/labels/area%3Afrontend) |
| **Database & pgTAP** | `supabase/migrations/`, `supabase/tests/` | [Browse `area:database`](https://github.com/TheVicky1/Safai_OS/labels/area%3Adatabase) |
| **Security & Hardening** | RLS policies, auth, rate limiting, media guards | [Browse `area:security`](https://github.com/TheVicky1/Safai_OS/labels/area%3Asecurity) |
| **Testing & QA** | Pytest, Vitest, pgTAP suites | [Browse `area:testing`](https://github.com/TheVicky1/Safai_OS/labels/area%3Atesting) |
| **DevOps & CI/CD** | `docker-compose.yml`, `.github/workflows/` | [Browse `area:tooling`](https://github.com/TheVicky1/Safai_OS/labels/area%3Atooling) |
| **Documentation** | `docs/`, `wiki/`, `README.md` | [Browse `area:documentation`](https://github.com/TheVicky1/Safai_OS/labels/area%3Adocumentation) |

---

## 🤝 Community Guidelines & Code of Conduct

SafaiOS is committed to providing a welcoming, inclusive, and harassment-free environment for everyone. All contributors and participants are expected to adhere to our [Code of Conduct](https://github.com/TheVicky1/Safai_OS/blob/main/CODE_OF_CONDUCT.md).

### Need Help?
- 💬 **Ask in Discussions**: Have questions or need guidance? Open a thread on [GitHub Discussions](https://github.com/TheVicky1/Safai_OS/discussions).
- 🏷️ **Labels**: Check our issue labels to find tasks matching your skillset (`good first issue`, `documentation`, `python`, `computer-vision`, `sql`).

---

<div align="center">

[← Previous: Safai Coins & Civic Ledger](Safai-Coins-and-Civic-Ledger) | [Next: Local Development & Setup →](Local-Development-and-Environment-Setup)

</div>


<!-- SAFAIOS_WIKI_NAV -->
---

| Previous | Home | Next |
| :--- | :---: | ---: |
| [&larr; Safai Coins & Civic Ledger](Safai-Coins-and-Civic-Ledger) | [🏠 Wiki Home](Home) | [Local Development & Environment Setup &rarr;](Local-Development-and-Environment-Setup) |
