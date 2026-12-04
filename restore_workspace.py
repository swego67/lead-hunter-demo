"""Restore a local backup to a NEW directory. Never opens or replaces the live DB."""
import argparse
from pathlib import Path
from platform_app.backups import restore_backup


def main():
    parser = argparse.ArgumentParser(description='Восстановить Lead Hunter в новую папку')
    parser.add_argument('archive', type=Path)
    parser.add_argument('--destination', type=Path, required=True)
    args = parser.parse_args()
    try:
        result = restore_backup(args.archive, args.destination)
    except (ValueError, OSError) as exc:
        parser.exit(1, str(exc) + '\n')
    print('Копия восстановлена: ' + result['directory'])
    print('Запуск: .\\.venv\\Scripts\\python.exe workspace.py --database "' + str(args.destination.absolute() / 'platform.sqlite3') + '" --open')


if __name__ == '__main__':
    main()
