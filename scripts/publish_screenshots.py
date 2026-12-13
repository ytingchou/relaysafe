"""Publish only generated screenshots to main, without putting binaries on main.

Avoid rewriting main or publishing captures for a stale source commit.
"""
import os, subprocess, tempfile, shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def git(*args,cwd=ROOT,capture=False):
    return subprocess.check_output(['git',*args],cwd=cwd,text=True).strip() if capture else subprocess.run(['git',*args],cwd=cwd,check=True)
source=os.environ['GITHUB_SHA']
screens=ROOT/'docs'/'screenshots'
if not list(screens.glob('*.png')): raise SystemExit('No generated screenshots')
git('fetch','origin','main')
head=git('rev-parse','origin/main',capture=True)
if head!=source:
    print('main has changed; skipping docs push to avoid stale screenshots. Screenshots remain on the release tag.')
    raise SystemExit(0)
with tempfile.TemporaryDirectory(prefix='relaysafe-docs-') as d:
    work=Path(d)/'main'
    git('worktree','add','--detach',str(work),head)
    try:
        target=work/'docs'/'screenshots';target.mkdir(parents=True,exist_ok=True)
        for p in screens.glob('*.png'): shutil.copy2(p,target/p.name)
        git('add','docs/screenshots',cwd=work)
        if git('diff','--cached','--name-only',cwd=work,capture=True):
            git('-c','user.name=github-actions[bot]','-c','user.email=41898282+github-actions[bot]@users.noreply.github.com','commit','-m','docs: update verified application screenshots',cwd=work)
            git('push','origin','HEAD:refs/heads/main',cwd=work)
        print('Screenshots available on main')
    finally:
        git('worktree','remove','--force',str(work))
