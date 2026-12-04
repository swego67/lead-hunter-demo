"""Build an offline Python reference from source AST without importing the app.

Run from any directory with Python 3.12+: python tools/build_code_docs.py
Use --check to detect an outdated or missing delivered HTML file.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import html
import os
from pathlib import Path
import sys
from urllib.parse import quote


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs/code/index.html"
ENTRY_POINTS = ("workspace.py", "launcher.py", "restore_workspace.py")
STYLE = """
:root { color-scheme: light dark; --bg:#f3f6f7; --paper:#fff; --ink:#182d35;
  --muted:#4c646d; --line:#b8cbd0; --accent:#05685e; }
* { box-sizing:border-box; }
body { margin:0; background:var(--bg); color:var(--ink);
  font:16px/1.65 system-ui,sans-serif; }
main { max-width:1080px; margin:auto; padding:36px 24px 72px; }
a { color:var(--accent); text-underline-offset:3px; overflow-wrap:anywhere; }
a:focus-visible,summary:focus-visible { outline:3px solid var(--accent); outline-offset:4px; }
.skip { position:absolute; top:8px; left:16px; transform:translateY(-160%); }
.skip:focus { transform:none; background:var(--paper); padding:8px; }
h1 { font-size:clamp(1.8rem,5vw,3rem); line-height:1.2; }
h2,h3 { line-height:1.35; overflow-wrap:anywhere; }
.eyebrow,.muted { color:var(--muted); }
.eyebrow { letter-spacing:.08em; text-transform:uppercase; font-size:.8rem; }
.notice,section.module { background:var(--paper); padding:24px; margin:24px 0;
  border:1px solid var(--line); border-radius:12px; }
nav ul { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(100%,270px),1fr));
  gap:8px 24px; padding-left:24px; }
nav a { display:inline-block; padding:3px 0; }
code,pre { font: .9em/1.6 ui-monospace,Consolas,monospace; }
pre { white-space:pre-wrap; overflow-wrap:anywhere; margin:8px 0; }
.signature { background:var(--bg); padding:12px; border-radius:6px; }
.docstring { white-space:pre-wrap; }
.symbol { border-top:1px solid var(--line); padding:16px 0 4px; }
details { margin:12px 0; }
summary { cursor:pointer; padding:6px 0; overflow-wrap:anywhere; }
details > .symbol { margin-left:12px; }
.source { font-size:.85rem; overflow-wrap:anywhere; }
.hash { word-break:break-all; }
@media (max-width:480px) { main { padding:24px 14px 48px; }
  .notice,section.module { padding:16px; } details > .symbol { margin-left:4px; } }
@media (prefers-color-scheme:dark) { :root { --bg:#102129; --paper:#192e37;
  --ink:#e3eff2; --muted:#b0c6ce; --line:#45626d; --accent:#73dfca; } }
@media print { body { background:white; color:black; } main { max-width:none; }
  a { color:inherit; } .skip { display:none; } section.module { break-inside:auto; } }
"""


def escape(value: str) -> str:
    return html.escape(value, quote=True)


def sources(root: Path) -> list[Path]:
    """Use a fixed scope; never traverse data, environments, or account files."""
    return [root / name for name in ENTRY_POINTS] + sorted((root / "platform_app").glob("*.py"))


def signature(node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef) -> str:
    parameters = getattr(node, "type_params", ())
    generics = "[" + ", ".join(ast.unparse(p) for p in parameters) + "]" if parameters else ""
    if isinstance(node, ast.ClassDef):
        bases = [ast.unparse(base) for base in node.bases]
        bases += [ast.unparse(keyword) for keyword in node.keywords]
        return f"class {node.name}{generics}" + (f"({', '.join(bases)})" if bases else "")
    prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
    returns = f" -> {ast.unparse(node.returns)}" if node.returns else ""
    return f"{prefix} {node.name}{generics}({ast.unparse(node.args)}){returns}"


def symbol(node: ast.AST) -> str:
    heading = escape(signature(node))
    doc = ast.get_docstring(node)
    doc_html = f'<pre class="docstring">{escape(doc)}</pre>' if doc else ""
    decorators = "\n".join("@" + ast.unparse(d) for d in node.decorator_list)
    decoration = f'<pre>{escape(decorators)}</pre>' if decorators else ""
    body = f'{decoration}<pre class="signature">{heading}</pre>{doc_html}'
    children = [n for n in node.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
    # Local function implementations are not members of the exported symbol.
    if isinstance(node, ast.ClassDef) and children:
        body += '<details open><summary>Методы и вложенные классы</summary>'
        body += "".join(symbol(child) for child in children) + "</details>"
    return f'<div class="symbol"><p class="source">Строка {node.lineno}</p>{body}</div>'


def render(root: Path, output: Path) -> str:
    """Return deterministic UTF-8 HTML for the current source contents."""
    pages = []
    catalog = []
    count = 0
    for number, path in enumerate(sources(root), 1):
        raw = path.read_bytes()
        source = raw.decode("utf-8-sig").replace("\r\n", "\n")
        tree = ast.parse(source, filename=str(path))
        relative = path.relative_to(root).as_posix()
        digest = hashlib.sha256(source.encode("utf-8")).hexdigest()
        module_id = f"module-{number}"
        catalog.append(f'<li><a href="#{module_id}">{escape(relative)}</a></li>')
        members = [n for n in tree.body if isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))]
        count += len(members)
        doc = ast.get_docstring(tree)
        description = f'<pre class="docstring">{escape(doc)}</pre>' if doc else ""
        # os.path.relpath also supports --output outside the default docs directory.
        source_link = quote(Path(os.path.relpath(path, output.parent)).as_posix(), safe="/")
        pages.append(
            f'<section class="module" id="{module_id}" data-source="{escape(relative)}" '
            f'data-source-sha256="{digest}"><h2>{escape(relative)}</h2>'
            f'<p class="source"><a href="{source_link}">Исходный файл</a> · '
            f'<a href="#catalog">К списку модулей</a></p>'
            f'<p class="source hash">SHA-256: {digest}</p>{description}'
            + ("".join(symbol(member) for member in members) if members else '<p>Объявлений классов и функций верхнего уровня нет.</p>')
            + '</section>'
        )
    return f'''<!doctype html>
<html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<title>Python-справочник · Lead Hunter 0.25</title>
<style>{STYLE}</style></head><body>
<a class="skip" href="#main">Перейти к содержимому</a>
<main id="main" tabindex="-1"><p class="eyebrow">Lead Hunter · документация к ревью</p>
<h1>Python-справочник</h1>
<p>Автоматически извлечён из {len(pages)} файлов: {count} объявлений верхнего уровня
и методы классов. Отражает локальные исходники на момент сборки.</p>
<div class="notice"><strong>Как читать</strong>
<p>Сигнатуры, наследование, строки и docstrings получены из AST без импорта модулей.
Функции не выполнялись, БД и настройки не читались. Отсутствующий docstring не
заменяется выдуманным описанием поведения. Для поиска имени используйте Ctrl+F.</p>
<p>Область: platform_app и три команды запуска/восстановления. React, прежний
сборщик app и полный HTTP-контракт этим справочником не описываются.
Версия 0.25 не означает готовность публичного сервиса.</p>
<p><a href="../USER_GUIDE.md">Руководство пользователя (Markdown)</a> ·
<a href="../REACT_API_CONTRACT.md">Контракт React/API</a> ·
<a href="../SESSION_HANDOFF.md">Передача проекта</a></p>
<p>Пересборка из корня: <code>python tools/build_code_docs.py</code>;
проверка актуальности: <code>python tools/build_code_docs.py --check</code>.
Требуется Python 3.12+, сторонних пакетов нет. SHA-256 вычисляется по UTF-8
без BOM с переводами строк LF, чтобы Windows и Linux давали одинаковый результат.</p></div>
<nav id="catalog" aria-label="Модули Python"><h2>Модули</h2><ul>{''.join(catalog)}</ul></nav>
{''.join(pages)}
<footer><p class="muted">Сгенерировано tools/build_code_docs.py. Правьте исходники и
генератор, затем повторите сборку. Внешние ресурсы и JavaScript не используются.</p></footer>
</main></body></html>
'''


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Fail if delivered HTML is missing or differs")
    parser.add_argument("--output", type=Path, default=OUTPUT, help="HTML output path (default: docs/code/index.html)")
    args = parser.parse_args()
    output = args.output.resolve()
    try:
        content = render(ROOT, output).encode("utf-8")
        if args.check:
            if not output.is_file() or output.read_bytes() != content:
                print("Code reference is missing or stale; run tools/build_code_docs.py", file=sys.stderr)
                return 1
            print("Code reference is current.")
        else:
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(content)
            print(f"Built {output}")
    except (OSError, SyntaxError, UnicodeError, ValueError) as exc:
        print(f"Code reference failed: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
