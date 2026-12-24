# PanchamPatil Profile Repository — Setup & Deployment Guide

Everything in this folder is repository-ready for GitHub's special profile repository (`https://github.com/PanchamPatil/PanchamPatil`). Nothing has been published yet.

## 1. Repository Structure

```text
PanchamPatil/
├── README.md
├── preview.html
├── SETUP.md
├── assets/
│   ├── banner.svg / banner-light.svg
│   ├── typing.svg / typing-light.svg
│   ├── terminal.svg / terminal-light.svg
│   ├── certifications.svg / certifications-light.svg
│   ├── achievements.svg / achievements-light.svg
│   ├── tech-stack.svg / tech-stack-light.svg
│   ├── footer.svg / footer-light.svg
│   ├── icons/
│   ├── projects/
│   └── stats/
│       ├── stats-overview.svg / stats-overview-light.svg
│       ├── languages.svg / languages-light.svg
│       ├── streak-activity.svg / streak-activity-light.svg
│       ├── github-snake-dark.svg / github-snake-light.svg
│       └── stats.json
├── scripts/
│   └── generate_stats.py
└── .github/
    └── workflows/
        ├── snake.yml
        └── update-stats.yml
```

## 2. Publish to GitHub (When You Approve the Preview)

1. Create a **new public repository** named **`PanchamPatil`** (exact match to your username) under `https://github.com/new`. Leave it empty (no README/gitignore/license).
2. Open PowerShell inside this `PanchamPatil/` directory:
   ```powershell
   git init -b main
   git add README.md SETUP.md assets scripts .github
   git commit -m "feat: redesign GitHub profile README (Midnight Cybersecurity Intelligence)"
   git remote add origin https://github.com/PanchamPatil/PanchamPatil.git
   git push -u origin main
   ```
   *(Optional: keep `preview.html` local or include it — GitHub ignores it on the profile page.)*

## 3. Enable Daily GitHub Actions Updates

1. Go to **`Settings → Actions → General`** in the `PanchamPatil/PanchamPatil` repository.
2. Under **Workflow permissions**, verify the default token has **Read and write permissions** (both workflows already declare minimal `permissions: contents: write` explicitly).
3. Open the **Actions** tab and manually run once:
   - **Update Contribution Snake** (`snake.yml`) — regenerates `assets/stats/github-snake-dark.svg` & `github-snake-light.svg` daily at `00:17 UTC` using `Platane/snk/svg-only@v3`.
   - **Update GitHub Analytics SVGs** (`update-stats.yml`) — refreshes `stats-overview`, `languages`, `streak-activity`, and `stats.json` daily at `00:42 UTC` using Python stdlib only.

## 4. Recommended GitHub Profile Settings

### Bio (copy-paste ready, under 160 chars)
```text
B.E. Cybersecurity | CPENT · eJPT · ICCA | Pentesting, AppSec & Security Automation | 48th @ Pentathon 2025 | Exploring SIEM & SOC
```

### Profile Fields
- **Name:** `Pancham Patil`
- **Location:** `India`
- **Website / Social:** `https://www.linkedin.com/in/panchampatil/`
- **Status:** `Open to entry-level cybersecurity roles`

### Recommended Pinned Repositories
1. **`Adv-Recon`** — your strongest original security engineering project (add GitHub topics: `cybersecurity`, `reconnaissance`, `bug-bounty`, `bash`, `appsec`, `security-automation`).
2. **`Pancham-Apexplanet-Internship-Clean`** — add a concise description: `Five-module cybersecurity internship covering networking, Wireshark, iptables, web app security, and Metasploitable2.`
3. *(Once published)* **`DRISHTI`**, **`OSINT Analysis Tool`**, **`BWallet`**, **`Raksha Ring`** — push clean READMEs with architecture notes and screenshots before pinning.

> Tip: Consider adding a clear description and topics to `Adv-Recon`, and review `TCETPHISH` and `Deploy` to confirm whether you want them public, documented, or archived on a recruiter-facing profile.

## 5. Local Refresh & Preview

Regenerate analytics locally anytime:
```powershell
python scripts/generate_stats.py
```

Include a fresh baseline snake SVG from your live public contribution grid:
```powershell
python scripts/generate_stats.py --with-snake
```

Open `preview.html` in any browser to inspect dark/light mode switching and desktop/tablet/mobile layouts before pushing.

## 6. Linking Future Public Projects

When `DRISHTI`, `OSINT Analysis Tool`, `BWallet`, or `Raksha Ring` become public:
1. Update the corresponding card's `footer_left`, `footer_right`, and `status` in the SVG.
2. Wrap that project's `<picture>` block inside `<a href="https://github.com/PanchamPatil/<repo>">...</a>` in `README.md`.
