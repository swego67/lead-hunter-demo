"""Read-only installation diagnosis. No workspace data, network or account keys."""
import argparse
from importlib.metadata import PackageNotFoundError, version
from importlib import import_module
import json
import os
from pathlib import Path
import sys


def check_installation(root, require_local=False):
    root = Path(root).resolve()
    checks = {'python': sys.version_info >= (3, 12),
              'project_environment': Path(sys.prefix).resolve() == (root / '.venv').resolve()}
    versions = {}
    for package, module in (('playwright', 'playwright.sync_api'), ('Pillow', 'PIL.Image'), ('PyYAML', 'yaml')):
        try:
            versions[package] = version(package)
            import_module(module)
            checks[package] = True
        except (PackageNotFoundError, ImportError, OSError):
            checks[package] = False
    local = root / '.browsers'
    if local.is_dir():
        os.environ['PLAYWRIGHT_BROWSERS_PATH'] = str(local)
    browser_local = False
    error = None
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            executable = Path(p.chromium.executable_path).resolve()
            browser_local = executable.is_relative_to(local)
            with p.chromium.launch() as browser:
                page = browser.new_page()
                page.route('**/*', lambda route: route.abort())
                page.set_content('<title>Lead Hunter installation check</title><p>Local check</p>')
                checks['chromium'] = page.title() == 'Lead Hunter installation check'
    except Exception as exc:
        checks['chromium'] = False
        error = type(exc).__name__
    if require_local:
        checks['local_browser'] = browser_local
    return {'ok': all(checks.values()), 'checks': checks, 'versions': versions,
            'python_version': '.'.join(map(str, sys.version_info[:3])),
            'browser_source': 'project' if browser_local else 'shared_cache' if checks.get('chromium') else 'missing_or_unavailable',
            'browser_error_type': error,
            'next_step': 'Open start.cmd' if all(checks.values()) else 'Run setup.cmd; inspect the failed checks above'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Check the local Lead Hunter installation')
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--require-local-browser', action='store_true')
    args = parser.parse_args()
    result = check_installation(Path(__file__).resolve().parents[1], args.require_local_browser)
    if args.json:
        print(json.dumps(result))
    else:
        print('Lead Hunter installation: ' + ('OK' if result['ok'] else 'INCOMPLETE'))
        for key, value in result['checks'].items():
            print(f'  {key}: ' + ('OK' if value else 'FAILED'))
        print('  Chromium: ' + result['browser_source'])
        print(result['next_step'])
    raise SystemExit(0 if result['ok'] else 1)
