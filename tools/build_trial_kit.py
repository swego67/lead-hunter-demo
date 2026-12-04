"""Package an accepted desktop release with isolated trial launchers, no user data."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = 'kit-manifest.json'


def filesystem_path(path):
    """Read shipped Chromium's deep paths without changing Windows settings."""
    path = Path(path).resolve()
    value = str(path)
    if os.name == 'nt' and not value.startswith('\\\\?\\'):
        value = '\\\\?\\UNC\\' + value[2:] if value.startswith('\\\\') else '\\\\?\\' + value
    return Path(value)


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def release_files(folder):
    root = filesystem_path(folder)
    def walk(directory):
        for item in sorted(directory.iterdir()):
            if item.is_symlink() or item.is_junction() or not item.resolve().is_relative_to(root):
                raise ValueError('Release contains a link outside the immutable package')
            if item.is_dir():
                if item.name.lower() in {'.git', '.runtime', '.venv'}:
                    raise ValueError('Development folder inside release')
                yield from walk(item)
            elif item.is_file():
                if item.name.lower().endswith(('.sqlite', '.sqlite3', '.sqlite3-wal', '.sqlite3-shm')) or item.name == '.env':
                    raise ValueError('Workspace or private configuration inside release')
                yield item
    yield from walk(root)


def verify_kit(path):
    with zipfile.ZipFile(path) as archive:
        infos = archive.infolist()
        names = [info.filename for info in infos]
        if len(names) != len(set(names)) or len(names) > 20000:
            raise ValueError('Duplicate entries or too many files')
        if sum(info.file_size for info in infos) > 8 * 1024**3:
            raise ValueError('Unexpected uncompressed size')
        for info in infos:
            name = info.filename
            if (info.is_dir() or '\\' in name or ':' in name or
                    PurePosixPath(name).is_absolute() or '..' in PurePosixPath(name).parts or
                    name != str(PurePosixPath(name)) or (info.external_attr >> 16) & 0o170000 == 0o120000):
                raise ValueError('Unsafe archive entry')
        if MANIFEST not in names or archive.getinfo(MANIFEST).file_size > 8_000_000:
            raise ValueError('Missing or oversized manifest')
        manifest = json.loads(archive.read(MANIFEST))
        if manifest.get('schema') != 1 or not re.fullmatch(r'\d+\.\d+\.\d+', manifest.get('version', '')):
            raise ValueError('Invalid kit manifest')
        entries = manifest['files']
        expected = {entry['path']: entry for entry in entries}
        if len(expected) != len(entries) or set(names) != set(expected) | {MANIFEST}:
            raise ValueError('Manifest file set differs from archive')
        required = {'app/Lead Hunter.exe', 'app/resources/app.asar',
                    'app/resources/backend/lead-hunter-backend.exe', 'start-trial.cmd',
                    'prepare-session.cmd', 'start-session.cmd', 'start-P01.cmd',
                    'start-P02.cmd', 'start-PERSONAL.cmd', 'README.txt', 'MODERATOR.txt',
                    'forms/SESSION_TEMPLATE.md', 'forms/ISSUES_TEMPLATE.md'}
        if not required <= expected.keys():
            raise ValueError('Incomplete application or trial helpers')
        for name, entry in expected.items():
            if archive.getinfo(name).file_size != entry['bytes']:
                raise ValueError('File length differs from manifest: ' + name)
            with archive.open(name) as stream:
                if hashlib.file_digest(stream, 'sha256').hexdigest() != entry['sha256']:
                    raise ValueError('File checksum differs from manifest: ' + name)
        return {'version': manifest['version'], 'files_verified': len(expected),
                'archive_bytes': Path(path).stat().st_size, 'archive_sha256': digest(path),
                'accepted_source_commit': manifest['accepted_source_commit'],
                'signed': False, 'clean_windows_tested': False}


def create_kit(release, assets, forms, output, version, source_commit):
    if not re.fullmatch(r'\d+\.\d+\.\d+', version) or not re.fullmatch(r'[0-9a-f]{7,40}', source_commit):
        raise ValueError('Invalid release identity')
    release, assets, forms, output = map(Path, (release, assets, forms, output))
    release = filesystem_path(release)
    files = list(release_files(release))
    if filesystem_path(output).is_relative_to(release):
        raise ValueError('Output must be outside the immutable release')
    output.parent.mkdir(parents=True, exist_ok=True)
    entries = []
    owned = False
    try:
        with output.open('xb') as target:
            owned = True
            with zipfile.ZipFile(target, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
                def add_bytes(name, body):
                    archive.writestr(name, body)
                    entries.append({'path': name, 'bytes': len(body), 'sha256': hashlib.sha256(body).hexdigest()})
                for path in files:
                    name = 'app/' + path.relative_to(release).as_posix()
                    before = path.stat()
                    checksum, size = hashlib.sha256(), 0
                    with path.open('rb') as src, archive.open(name, 'w', force_zip64=True) as dst:
                        while chunk := src.read(1024 * 1024):
                            dst.write(chunk); checksum.update(chunk); size += len(chunk)
                    after = path.stat()
                    if before.st_size != size or (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                        raise ValueError('Release changed while packaging')
                    entries.append({'path': name, 'bytes': size, 'sha256': checksum.hexdigest()})
                for name in ('prepare-session.cmd', 'start-session.cmd', 'start-trial.cmd', 'README.txt', 'MODERATOR.txt'):
                    text = (assets / name).read_text(encoding='utf-8').replace('@VERSION@', version)
                    encoding = 'ascii' if name.endswith('.cmd') else 'utf-8-sig'
                    add_bytes(name, text.replace('\n', '\r\n').encode(encoding))
                for session in ('PERSONAL', 'P01', 'P02'):
                    body = '@echo off\r\nsetlocal\r\nset "LH_TRIAL_SESSION=' + session + '"\r\ncall "%~dp0start-session.cmd"\r\nexit /b %errorlevel%\r\n'
                    add_bytes('start-' + session + '.cmd', body.encode('ascii'))
                for name in ('SESSION_TEMPLATE.md', 'ISSUES_TEMPLATE.md'):
                    add_bytes('forms/' + name, (forms / name).read_bytes())
                manifest = {'schema': 1, 'version': version, 'platform': 'windows-x64',
                            'accepted_source_commit': source_commit, 'signed': False,
                            'files': entries}
                archive.writestr(MANIFEST, json.dumps(manifest, ensure_ascii=False, indent=2).encode('utf-8'))
        return verify_kit(output)
    except BaseException:
        if owned:
            output.unlink(missing_ok=True)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if args.verify:
        report = verify_kit(args.verify)
    else:
        acceptance = json.loads((ROOT / 'docs/qa/0411-local-acceptance.json').read_text(encoding='utf-8'))
        if not acceptance.get('acceptance_complete'):
            raise ValueError('Desktop acceptance must be complete first')
        result = subprocess.run(['node', str(ROOT / 'tools/verify_desktop_release.cjs')],
                                cwd=ROOT, check=True, capture_output=True, text=True, encoding='utf-8')
        verified = json.loads(result.stdout)
        if verified != acceptance['build']:
            raise ValueError('Release differs from the accepted build; accept it before making a trial kit')
        version = verified['version']
        output = args.output or ROOT / '.runtime/trial-kits' / f'Lead-Hunter-Trial-{version}-windows-x64.zip'
        report = create_kit(ROOT / f'.runtime/desktop-release-{version}/win-unpacked',
                            ROOT / 'tools/trial_kit', ROOT / 'docs/testing', output,
                            version, acceptance['verified_source_commit'])
        report['archive'] = str(output.resolve())
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
