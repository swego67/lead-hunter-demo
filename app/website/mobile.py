from dataclasses import dataclass
from app.website.rendering import VISIBLE_JS, wait_for_render


@dataclass
class MobileResult:
    has_viewport: bool
    mobile_friendly: bool
    responsive: bool
    horizontal_overflow: bool
    overflowing_elements: int
    readable: bool
    has_responsive_css: bool
    has_mobile_menu: bool
    small_text_ratio: float = 0.0
    measured_text_count: int = 0


def analyze_mobile(page, url: str, viewport: dict, timeout_ms: int) -> MobileResult:
    page.set_viewport_size({'width': int(viewport.get('width', 390)),
                            'height': int(viewport.get('height', 844))})
    response = page.goto(url, wait_until='domcontentloaded', timeout=timeout_ms)
    if response and response.status >= 400:
        raise RuntimeError(f'Мобильная проверка: HTTP {response.status}')
    wait_for_render(page)
    values = page.evaluate('() => {' + VISIBLE_JS + r'''
      const viewport = document.querySelector('meta[name="viewport"]');
      const texts = textNodes.filter(el => {
        const r = el.getBoundingClientRect();
        return r.top < innerHeight * 3 && r.bottom > 0 && r.right > 0 && r.left < innerWidth;
      });
      const small = texts.filter(el => parseFloat(getComputedStyle(el).fontSize) < 12).length;
      const overflowing = texts.filter(el => {
        const r = el.getBoundingClientRect();
        if (r.right <= innerWidth + 12 && r.left >= -12) return false;
        for (let p = el.parentElement; p && p !== document.body; p = p.parentElement) {
          if (/hidden|clip|auto|scroll/.test(getComputedStyle(p).overflowX)) return false;
        }
        return true;
      }).length;
      let css = false;
      for (const sheet of document.styleSheets) {
        try { css ||= Array.from(sheet.cssRules || []).some(r => r.type === CSSRule.MEDIA_RULE); }
        catch (_) {}
      }
      return {
        viewport: Boolean(viewport && /width\s*=\s*device-width/i.test(viewport.content)),
        overflowing, count: texts.length, smallRatio: texts.length ? small / texts.length : 0,
        css, menu: Boolean(document.querySelector('button[aria-expanded], [class*="burger"], [class*="hamburger"]'))
      };
    }''')
    overflow = values['overflowing'] >= 2
    readable = values['smallRatio'] < 0.25
    responsive = bool(values['viewport'] and not overflow)
    return MobileResult(bool(values['viewport']), responsive and readable, responsive,
                        overflow, int(values['overflowing']), readable, bool(values['css']),
                        bool(values['menu']), values['smallRatio'], values['count'])
