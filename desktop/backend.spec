# Explicit resource allowlist: never collect the repository or user data tree.
from pathlib import Path
import ssl
from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

root=Path(SPECPATH).parent
stage=root/'.runtime/desktop-build-assets'
datas=[]
# This Python runtime's ssl.SSLContext loads this companion PEM during creation.
# Preserve its certificate policy in the frozen build; never disable verification.
tls_companion=Path(ssl.__file__).with_name('codex-rejected-cas.pem')
if tls_companion.is_file():datas.append((str(tls_companion),'.'))
for source,destination in [
    (root/'platform_app/static','platform_app/static'),
    (stage/'react_dist','platform_app/react_dist'),
    (root/'platform_app/demo_assets','platform_app/demo_assets'),
    (root/'app/web_static/demo_site.html','app/web_static'),
    (stage/'licenses','licenses'),
]:datas.append((str(source),destination))
# The browser used by this exact Playwright installation, with its license.
for directory in sorted((root/'.browsers').iterdir()):
    if directory.is_dir() and directory.name.startswith(('chromium-','chromium_headless_shell-','ffmpeg-','winldd-')):
        for file in directory.rglob('*'):
            if file.is_file() and file.suffix.lower() not in ('.log','.tmp'):
                datas.append((str(file),str(Path('.browsers')/file.relative_to(root/'.browsers').parent)))
datas+=collect_data_files('playwright')+copy_metadata('playwright')+copy_metadata('Pillow')+copy_metadata('PyYAML')
datas+=copy_metadata('tinycss2')+copy_metadata('webencodings')
datas+=copy_metadata('segno')+copy_metadata('Telethon')+copy_metadata('pyaes')+copy_metadata('rsa')+copy_metadata('pyasn1')
a=Analysis([str(root/'desktop_backend.py')],pathex=[str(root)],binaries=[],datas=datas,
    # Inherited analyzer imports are discovered normally. Do not force all old
    # CLI collectors/web/selftest modules into the commercial desktop.
    hiddenimports=collect_submodules('platform_app'),
    hookspath=[],hooksconfig={},runtime_hooks=[],excludes=['pytest','zxingcpp','tkinter','numpy','pandas','matplotlib'],noarchive=False)
pyz=PYZ(a.pure)
exe=EXE(pyz,a.scripts,[],exclude_binaries=True,name='lead-hunter-backend',debug=False,
    bootloader_ignore_signals=False,strip=False,upx=False,console=True,disable_windowed_traceback=False)
coll=COLLECT(exe,a.binaries,a.datas,strip=False,upx=False,name='lead-hunter-backend')
