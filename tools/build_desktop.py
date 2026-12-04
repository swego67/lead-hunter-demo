"""Build an offline Windows desktop distribution from explicit source assets."""
import argparse
import hashlib
from importlib import metadata
import json
import os
from pathlib import Path
import shutil
import ssl
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]


def run(args, cwd=ROOT):
    subprocess.run([str(a) for a in args],cwd=cwd,check=True)


def stage_frontend(source,destination):
    """Always stage the canonical compiled UI, even with --skip-frontend.

    Previously that switch silently reused a different release's UI. Remove
    only obsolete files inside the verified staging directory; never data/.
    """
    original=Path(destination).absolute();destination=original.resolve();source=Path(source).resolve()
    if original!=destination:raise RuntimeError('Каталог стадии сборки не должен быть ссылкой')
    if source==destination or not (source/'index.html').is_file():raise RuntimeError('Сначала соберите актуальный React')
    destination.mkdir(parents=True,exist_ok=True)
    files={p.relative_to(source):p for p in source.rglob('*') if p.is_file()}
    for path in destination.rglob('*'):
        if path.is_file() and path.relative_to(destination) not in files:
            if not path.resolve().is_relative_to(destination):raise RuntimeError('Недопустимая ссылка в каталоге сборки')
            path.unlink()
    for relative,path in files.items():
        if not path.resolve().is_relative_to(source):raise RuntimeError('Недопустимая ссылка в React-ресурсах')
        target=destination/relative
        if not target.resolve().is_relative_to(destination):raise RuntimeError('Недопустимая ссылка в каталоге сборки')
        target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,target)
        if hashlib.sha256(path.read_bytes()).digest()!=hashlib.sha256(target.read_bytes()).digest():raise RuntimeError('React скопирован с ошибкой')


def verify_frontend(source,frozen):
    source=Path(source);frozen=Path(frozen)
    a={p.relative_to(source):hashlib.sha256(p.read_bytes()).digest() for p in source.rglob('*') if p.is_file()}
    b={p.relative_to(frozen):hashlib.sha256(p.read_bytes()).digest() for p in frozen.rglob('*') if p.is_file()}
    if not a or a!=b:raise RuntimeError('Frozen React не совпадает с актуальной стадией; сборка отклонена')
    return len(a)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--installer',action='store_true')
    parser.add_argument('--skip-frontend',action='store_true')
    parser.add_argument('--output-dir',type=Path,help='Fresh package folder inside .runtime; preserves a running release')
    parser.add_argument('--electron-dist',type=Path,help='Existing Electron runtime directory for an offline build')
    args=parser.parse_args()
    if args.electron_dist and not (args.electron_dist.resolve()/'electron.exe').is_file():
        raise RuntimeError('Electron runtime not found')
    if args.output_dir:
        output=args.output_dir.resolve()
        if not output.is_relative_to((ROOT/'.runtime').resolve()) or output.exists():
            raise RuntimeError('Укажите новый каталог сборки внутри .runtime')
    if os.name!='nt':raise RuntimeError('Windows x64 build requires Windows')
    npm=shutil.which('npm.cmd')
    if not npm:raise RuntimeError('Установите Node.js для сборки (пользователю программы он не нужен)')
    stage=ROOT/'.runtime/desktop-build-assets'
    stage.mkdir(parents=True,exist_ok=True)
    if not args.skip_frontend:
        run([npm,'--prefix','frontend','run','build'])
    stage_frontend(ROOT/'platform_app/react_dist',stage/'react_dist')
    licenses=stage/'licenses';licenses.mkdir(exist_ok=True)
    manifest={}
    for name in ('playwright','Pillow','PyYAML','greenlet','pyee','tinycss2','webencodings','segno','Telethon','pyaes','rsa','pyasn1'):
        try:dist=metadata.distribution(name)
        except metadata.PackageNotFoundError:
            if name=='pyee':continue  # Playwright 1.65 no longer requires it.
            raise
        manifest[name]=dist.version
        for file in dist.files or []:
            if 'license' in file.name.lower() or file.name.lower() in ('copying','notice'):
                src=dist.locate_file(file)
                if src.is_file():shutil.copyfile(src,licenses/(name+'-'+file.name))
    python_license=Path(sys.base_prefix)/'LICENSE.txt'
    if python_license.is_file():shutil.copyfile(python_license,licenses/'PYTHON-LICENSE.txt')
    (licenses/'versions.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    companion=Path(ssl.__file__).with_name('codex-rejected-cas.pem')
    resources={companion.name:hashlib.sha256(companion.read_bytes()).hexdigest()} if companion.is_file() else {}
    (licenses/'python-tls-resources.json').write_text(json.dumps(resources,indent=2),encoding='utf-8')
    from PIL import Image,ImageDraw
    icon=Image.new('RGBA',(256,256));draw=ImageDraw.Draw(icon)
    draw.rounded_rectangle((0,0,255,255),radius=80,fill='#20140e')
    draw.ellipse((48,40,172,164),outline='#ed751f',width=24)
    draw.line([(158,150),(207,204)],fill='#e66616',width=28)
    draw.arc((72,64,146,138),190,270,fill='#ffe3ba',width=7)
    assets=ROOT/'desktop/assets';assets.mkdir(exist_ok=True)
    icon.save(assets/'icon.png');icon.save(assets/'icon.ico',sizes=[(16,16),(32,32),(48,48),(64,64),(128,128),(256,256)])
    run([sys.executable,'-m','PyInstaller','--noconfirm','--distpath',ROOT/'.runtime/desktop-backend','--workpath',ROOT/'.runtime/desktop-pyinstaller',ROOT/'desktop/backend.spec'])
    frozen=ROOT/'.runtime/desktop-backend/lead-hunter-backend/lead-hunter-backend.exe'
    checked=subprocess.run([str(frozen),'--check-tls'],capture_output=True,text=True,encoding='utf-8',timeout=20,check=True)
    if json.loads(checked.stdout)!={'tls_context':True,'certificate_required':True,'check_hostname':True,'network_requests':0}:
        raise RuntimeError('Frozen TLS preflight failed; desktop packaging stopped')
    for name,digest in resources.items():
        if hashlib.sha256((frozen.parent/'_internal'/name).read_bytes()).hexdigest()!=digest:
            raise RuntimeError('Frozen TLS resource changed; desktop packaging stopped')
    print('Frozen TLS preflight passed; certificate and hostname verification required',flush=True)
    count=verify_frontend(stage/'react_dist',frozen.parent/'_internal/platform_app/react_dist')
    print(f'Frozen React preflight passed: {count} files match the canonical stage',flush=True)
    version=json.loads((ROOT/'desktop/package.json').read_text(encoding='utf-8'))['version']
    # A new release must not overwrite the running unpacked executable/resources.
    output=args.output_dir.resolve() if args.output_dir else ROOT/'.runtime'/('desktop-release-'+version)
    run([npm,'run','dist' if args.installer else 'dist-unpacked','--','--config.directories.output='+str(output),*(['--config.electronDist='+str(args.electron_dist.resolve())] if args.electron_dist else [])],ROOT/'desktop')


if __name__=='__main__':main()
