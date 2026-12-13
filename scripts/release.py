"""Package a tested Windows build and publish an immutable binary-bearing Git tag."""
import argparse, hashlib, json, os, re, subprocess, sys, zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
def git(*args, capture=False):
    return subprocess.check_output(['git',*args],cwd=ROOT,text=True).strip() if capture else subprocess.run(['git',*args],cwd=ROOT,check=True)
def version(raw):
    raw=raw.strip()
    if raw.startswith('v'): raw=raw[1:]
    if not re.fullmatch(r'(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(?:-[0-9A-Za-z]+(?:[.-][0-9A-Za-z]+)*)?',raw):
        raise SystemExit('Expected a SemVer version, such as 0.1.0-preview or 0.2.0')
    return raw
def tag_exists(tag):
    result=subprocess.run(['git','ls-remote','--exit-code','--tags','origin','refs/tags/'+tag],cwd=ROOT,text=True,capture_output=True)
    if result.returncode==2: return False
    if result.returncode!=0: raise SystemExit('Cannot inspect remote tags: '+result.stderr)
    return True
def sha256(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()
def package(v):
    app=ROOT/'dist'/'RelaySafe'
    if not (app/'RelaySafe.exe').is_file(): raise SystemExit('Windows build is missing RelaySafe.exe')
    binary=ROOT/'binary'; binary.mkdir(exist_ok=True)
    archive=binary/'RelaySafe-windows-x64.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for p in sorted(app.rglob('*')):
            if p.is_file():
                z.write(p,Path('RelaySafe')/p.relative_to(app))
    if archive.stat().st_size>=95*1024*1024: raise SystemExit('ZIP is too large for safe inclusion in Git; split packages before release.')
    with zipfile.ZipFile(archive) as z:
        if z.testzip() is not None: raise SystemExit('ZIP integrity test failed')
        if 'RelaySafe/RelaySafe.exe' not in z.namelist(): raise SystemExit('Missing EXE in ZIP')
    digest=sha256(archive)
    (binary/'SHA256SUMS.txt').write_text(digest+'  '+archive.name+'\n',encoding='ascii')
    (binary/'build.json').write_text(json.dumps({'version':v,'source_commit':git('rev-parse','HEAD',capture=True),'archive':archive.name,'sha256':digest,'platform':'windows-x64','entrypoint':'RelaySafe/RelaySafe.exe'},indent=2)+'\n',encoding='utf-8')
    (binary/'README.md').write_text('# Windows x64 portable binary\n\nUnzip RelaySafe-windows-x64.zip, then run RelaySafe/RelaySafe.exe. Keep the extracted directory together. Verify SHA256SUMS.txt before use.\n',encoding='utf-8')
    return archive
def main():
    ap=argparse.ArgumentParser(); ap.add_argument('action',choices=['check','publish']); ap.add_argument('--version',default=''); ap.add_argument('--output')
    args=ap.parse_args()
    v=version(args.version or (ROOT/'VERSION').read_text()); tag='v'+v
    if args.action=='check':
        exists=tag_exists(tag)
        if exists:
            git('fetch','--no-tags','origin','refs/tags/'+tag+':refs/tags/'+tag)
            for p in ['binary/RelaySafe-windows-x64.zip','binary/SHA256SUMS.txt','binary/build.json']:
                git('cat-file','-e',tag+':'+p)
        if args.output:
            with open(args.output,'a',encoding='utf-8') as f: f.write(f'version={v}\ntag={tag}\nexists={str(exists).lower()}\n')
        print(tag, 'already exists with binary' if exists else 'ready to build')
        return
    if tag_exists(tag): raise SystemExit('Refusing to overwrite an existing immutable release tag')
    archive=package(v)
    git('config','user.name','github-actions[bot]')
    git('config','user.email','41898282+github-actions[bot]@users.noreply.github.com')
    git('add','-f','binary')
    if list((ROOT/'docs'/'screenshots').glob('*.png')): git('add','docs/screenshots')
    git('commit','-m',f'Release {tag}: verified Windows x64 portable binary')
    git('tag','-a',tag,'-m',f'RelaySafe {tag}')
    git('push','origin','refs/tags/'+tag)
    print('Published immutable binary tag:',tag,'ZIP bytes:',archive.stat().st_size)
if __name__=='__main__': main()
