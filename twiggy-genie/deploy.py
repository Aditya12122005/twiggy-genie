"""Run from a fresh release folder. Credentials stay with the official CLIs."""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

def run(*args,read=False,probe=False):
    cmd=[shutil.which(args[0]) or args[0],*args[1:]]
    result=subprocess.run(cmd,capture_output=read or probe,text=True,encoding="utf-8",errors="replace")
    if probe:
        return result.returncode==0
    if result.returncode:
        if read:
            print(result.stderr[-500:])
        raise SystemExit(f"Stopped at {' '.join(args[:2])}. Fix the error and restart deploy.cmd.")
    if read:
        return result.stdout.strip()

def deploy():
    os.chdir(Path(__file__).resolve().parent)
    for program,package in [('git','Git.Git'),('gh','GitHub.cli'),('npx','OpenJS.NodeJS.LTS')]:
        if not shutil.which(program):
            raise SystemExit(f"Install with: winget install --id {package} -e\nThen reopen deploy.cmd.")
    vc=['npx','--yes','vercel@69.10.0']
    if not run('gh','auth','status','--hostname','github.com',probe=True):
        run('gh','auth','login','--hostname','github.com','--git-protocol','https','--web')
    run('gh','auth','setup-git','--hostname','github.com')
    who=json.loads(run('gh','api','user',read=True))
    owner=who['login']
    slug=owner+'/twiggy-genie'
    if not Path('.git').exists():
        run('git','init','-b','main')
    if not run('git','rev-parse','--verify','HEAD',probe=True):
        run('git','config','--local','user.name',owner)
        run('git','config','--local','user.email',f"{who['id']}+{owner}@users.noreply.github.com")
        run('git','add','--',*Path('release-files.txt').read_text().splitlines())
        run('git','status','--short')
        if input(f"Publish listed files publicly as {slug}? [y/N] ").strip().lower()!='y':
            return
        run('git','commit','-m','Build Twiggy commerce, MCP and Genie')
    if not run('git','remote','get-url','origin',probe=True):
        run('gh','repo','create',slug,'--public','--source=.','--remote=origin','--push')
    url=run('git','remote','get-url','origin',read=True).removesuffix('.git')
    if url not in ['https://github.com/'+slug,'git@github.com:'+slug]:
        raise SystemExit('Unexpected repository. Use a freshly extracted folder.')
    if run('git','status','--porcelain',read=True):
        raise SystemExit('Unexpected local changes. Review them before publishing.')
    local=run('git','rev-parse','HEAD',read=True)
    if not run('git','ls-remote','origin','refs/heads/main',read=True).startswith(local):
        run('git','push','-u','origin','main')
    run('gh','repo','view',slug,'--json','url,visibility,createdAt')
    if not run(*vc,'whoami',probe=True):
        run(*vc,'login')
    if not Path('.vercel/project.json').exists():
        print('Choose your personal team and a NEW project. Keep the root directory ./ and FastAPI.')
        run(*vc,'link')
    def has_database():
        output=run(*vc,'env','ls','--environment','production','--json',read=True)
        return re.search(r'"(?:DATABASE_URL|POSTGRES_URL)"',output) is not None
    if not has_database():
        print('Connect a dedicated Neon PostgreSQL database to Production. Review the terms and select a free plan only. Cancel if payment is requested.')
        if input('Open the interactive Neon installer? [y/N] ').strip().lower()=='y':
            run(*vc,'integration','add','neon','--environment','production','--no-env-pull')
        if not has_database():
            raise SystemExit('Connect Neon to this project from Vercel Storage and rerun deploy.cmd.')
    run(*vc,'deploy','--prod')
    print('GitHub: https://github.com/'+slug)
    url=input('Paste the production HTTPS URL printed by Vercel to test it: ').strip().rstrip('/')
    if re.fullmatch(r'https://[a-zA-Z0-9.-]+',url):
        run(sys.executable,'smoke.py',url)
        print('Verified website:',url,'\nMCP:',url+'/mcp')

if __name__=='__main__':
    deploy()
