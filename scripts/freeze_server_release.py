"""Freeze a committed server release without live user data or secrets."""
import argparse
import io
import json
from pathlib import Path
import shutil
import subprocess
import zipfile

ROOT=Path(__file__).resolve().parents[1]

def freeze(revision='HEAD'):
    def git(*args):
        return subprocess.check_output(['git','-c','safe.directory='+ROOT.as_posix(),*args],cwd=ROOT)
    sha=git('rev-parse','--verify',revision+'^{commit}').decode().strip()
    target=ROOT/'.runtime'/'server-releases'/sha
    if not target.exists():
        archive=zipfile.ZipFile(io.BytesIO(git('archive','--format=zip',sha)))
        if sum(item.file_size for item in archive.infolist())>250_000_000:raise ValueError('Release exceeds size limit')
        for item in archive.infolist():
            path=(target/item.filename).resolve()
            if not path.is_relative_to(target.resolve()) or (item.external_attr>>16)&0o170000==0o120000:raise ValueError('Unsafe archive entry')
        target.mkdir(parents=True)
        archive.extractall(target)
        tools=target/'.runtime/server-tools';tools.mkdir(parents=True)
        known=ROOT/'.runtime/server-tools/known_hosts'
        if known.is_file():shutil.copy2(known,tools/'known_hosts')
    if not (target/'server_mode.py').is_file():raise ValueError('Incomplete release')
    pointer=ROOT/'data/server-mode/release.json';pointer.parent.mkdir(parents=True,exist_ok=True)
    tmp=pointer.with_suffix('.tmp');tmp.write_text(json.dumps({'revision':sha,'path':str(target.relative_to(ROOT))},indent=2),encoding='utf-8');tmp.replace(pointer)
    print('Frozen server release: '+sha)
    return target

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--revision',default='HEAD');args=parser.parse_args();freeze(args.revision)
