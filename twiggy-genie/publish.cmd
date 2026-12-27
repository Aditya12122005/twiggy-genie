@echo off
setlocal
cd /d "%~dp0"
where git >nul 2>nul || (echo Install Git first with winget install --id Git.Git -e & goto fail)
where gh >nul 2>nul || (echo Install GitHub CLI with winget install --id GitHub.cli -e & goto fail)
gh auth status || gh auth login --hostname github.com --git-protocol https --web || goto fail
gh auth setup-git || goto fail
if not exist .git (
  git init -b main || goto fail
)
for /f "tokens=1,2" %%a in ('gh api user --jq "[.login,.id] | @tsv"') do (
  git config --local user.name "%%a"
  git config --local user.email "%%b+%%a@users.noreply.github.com"
)
git add .python-version .vercelignore vercel.json DEPLOY.md WALKTHROUGH.md semantic.py smoke.py guardrails.py frontend .gitignore .dockerignore .github Dockerfile README.md ARCHITECTURE.md requirements.txt commerce.py gateway.py invoice.py tools.py main.py genie.py browser_check.py google_browser_check.py evaluate.py test_system.py results.json data web start.cmd publish.cmd || goto fail
git status --short
choice /M "Publish the listed files as a new PUBLIC twiggy-genie repository"
if errorlevel 2 exit /b 1
git diff --cached --quiet || git commit -m "Build Twiggy commerce, MCP and Genie" || goto fail
git remote get-url origin >nul 2>nul
if not errorlevel 1 (
  echo A remote already exists. Verify it before pushing any changes.
  git remote -v
  goto fail
)
gh repo create twiggy-genie --public --source=. --remote=origin --push || goto fail
gh repo view --json url,visibility,createdAt
start "" "https://vercel.com/new"
pause
exit /b 0
:fail
echo Publishing stopped. Check the message above before continuing.
pause
exit /b 1
