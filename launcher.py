"""Install the project into its own environment; never replace local settings."""
import json
import os
import subprocess
import sys
import venv
from pathlib import Path


def environment_python(root):
    return root / '.venv' / ('Scripts/python.exe' if sys.platform == 'win32' else 'bin/python')


def setup():
    if sys.version_info < (3, 12):
        raise RuntimeError("Python 3.12 or newer is required.")
    root = Path(__file__).resolve().parent
    environment = root / ".venv"
    if environment.absolute() != environment.resolve():
        raise RuntimeError('The .venv directory is redirected. Choose a separate project directory.')
    python = environment_python(root)
    print('[1/4] Preparing the project Python environment...', flush=True)
    if not python.exists():
        venv.EnvBuilder(with_pip=True).create(environment)
    result = subprocess.run([str(python), '-c', 'import json,sys; print(json.dumps(list(sys.version_info[:2])))'],
                            check=True, capture_output=True, text=True, timeout=20)
    if tuple(json.loads(result.stdout)) < (3, 12):
        raise RuntimeError('Existing .venv needs Python 3.12+. Keep it and install into a new project directory.')
    env = {**os.environ, 'PLAYWRIGHT_BROWSERS_PATH': str(root / '.browsers')}
    print('[2/4] Installing pinned project dependencies...', flush=True)
    subprocess.run([str(python), "-m", "pip", "install", '--no-input', '--disable-pip-version-check', "-r", str(root / "requirements.txt"),
                    "-c", str(root / "requirements-tested.txt")],
                   check=True, cwd=root, env=env, timeout=600)
    print('[3/4] Installing Chromium into this project (.browsers)...', flush=True)
    subprocess.run([str(python), "-m", "playwright", "install", "chromium"], check=True, cwd=root, env=env, timeout=600)
    print('[4/4] Checking dependencies and launching local Chromium...', flush=True)
    subprocess.run([str(python), str(root / 'platform_app/installation.py'), '--require-local-browser'],
                   check=True, cwd=root, env=env, timeout=60)
    config = root / "config.yaml"
    if not config.exists():
        try:
            with config.open('xb') as output:
                output.write((root / 'config.example.yaml').read_bytes())
        except FileExistsError:
            pass
    print("Setup complete. Open start.cmd (Windows) or run .venv/bin/python workspace.py --open.")


if __name__ == "__main__":
    if sys.argv[1:] not in (["setup"], ['doctor'], ['doctor', '--json']):
        raise SystemExit("Usage: python launcher.py setup | doctor [--json]")
    try:
        if sys.argv[1] == 'setup':
            setup()
        else:
            root = Path(__file__).resolve().parent
            python = environment_python(root)
            if not python.exists():
                raise RuntimeError('Project environment is missing. Run setup.cmd first.')
            command = [str(python), str(root / 'platform_app/installation.py'), *sys.argv[2:]]
            raise SystemExit(subprocess.run(command, cwd=root, timeout=60).returncode)
    except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        print(f"Setup failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
