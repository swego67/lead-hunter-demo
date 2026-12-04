"""Bounded rendering wait; analytics must not keep a site loading forever."""
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError


def wait_for_render(page, timeout_ms=4000):
    try:
        page.wait_for_load_state("load", timeout=min(timeout_ms, 4000))
    except PlaywrightTimeoutError:
        pass
    page.evaluate("""() => Promise.race([
      document.fonts ? document.fonts.ready : Promise.resolve(),
      new Promise(resolve => setTimeout(resolve, 1000))
    ])""")
    page.wait_for_timeout(600)


VISIBLE_JS = r"""
const visible = el => {
  const r = el.getBoundingClientRect();
  if (r.width < 1 || r.height < 1 || !el.getClientRects().length) return false;
  for (let p = el; p && p !== document.documentElement; p = p.parentElement) {
    const s = getComputedStyle(p);
    if (s.display === 'none' || s.visibility === 'hidden' || Number(s.opacity) < 0.05
        || p.getAttribute('aria-hidden') === 'true') return false;
    if (p !== el && /hidden|clip|auto|scroll/.test(s.overflowX)) {
      const pr = p.getBoundingClientRect();
      if (r.right <= pr.left || r.left >= pr.right) return false;
    }
  }
  return true;
};
const textNodes = Array.from(document.querySelectorAll('p,li,a,button,label,h1,h2,h3,td,span,div,font,strong,em,blockquote'))
  .filter(el => visible(el) && Array.from(el.childNodes)
    .some(n => n.nodeType === Node.TEXT_NODE && n.textContent.trim().length > 2));
"""
