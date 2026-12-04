import re
from dataclasses import dataclass, field


@dataclass
class TechnologyResult:
    old_technologies: list[str] = field(default_factory=list)
    modern_html: bool = True

    @property
    def modern_technology(self) -> bool:
        return not self.old_technologies


def analyze_technology(page) -> TechnologyResult:
    values = page.evaluate("""
        () => {
          const scripts = Array.from(document.scripts).map(item => item.src).filter(Boolean);
          const tables = Array.from(document.querySelectorAll('table'));
          const layoutTables = tables.filter(table =>
            !table.querySelector('th, thead') && table.querySelectorAll('tr, td').length >= 8
          ).length;
          return {
            doctype: Boolean(document.doctype && /html/i.test(document.doctype.name)),
            frames: document.querySelectorAll('frame, frameset').length,
            flash: document.querySelectorAll('object[type*="flash" i], embed[src$=".swf" i]').length,
            obsoleteTags: document.querySelectorAll('font, center, marquee, blink').length,
            layoutTables,
            semanticTags: document.querySelectorAll('main, header, footer, nav, article, section').length,
            scripts,
          };
        }
    """)
    old = []
    if values["frames"]:
        old.append("frames")
    if values["flash"]:
        old.append("flash")
    if values["obsoleteTags"]:
        old.append("obsolete_html_tags")
    if values["layoutTables"]:
        old.append("table_layout")
    for source in values["scripts"]:
        lowered = source.casefold()
        jquery = re.search(r"jquery(?:-|\.)(\d+)(?:\.(\d+))?", lowered)
        if jquery and int(jquery.group(1)) < 3:
            old.append(f"jquery_{jquery.group(1)}")
        if any(library in lowered for library in ("mootools", "prototype.js", "scriptaculous")):
            old.append("legacy_javascript_library")
    old = sorted(set(old))
    modern_html = bool(
        values["doctype"]
        and not values["frames"]
        and not values["flash"]
        and not values["obsoleteTags"]
        and not values["layoutTables"]
    )
    return TechnologyResult(old, modern_html)
