"""Rendered evidence, not an AI judgement of beauty."""
from app.website.rendering import VISIBLE_JS

ASSESSMENT_VERSION = 2


def analyze_presentation(page):
    return page.evaluate("() => {" + VISIBLE_JS + r"""
      const texts = textNodes.filter(el => {
        const r = el.getBoundingClientRect();
        return r.right > 0 && r.left < innerWidth;
      });
      const count = texts.length;
      const visibleEls = sel => Array.from(document.querySelectorAll(sel)).filter(visible);
      const headings = visibleEls('h1,h2,h3,[role="heading"]');
      const sizes = texts.map(el => parseFloat(getComputedStyle(el).fontSize));
      const hierarchy = headings.length > 0 || sizes.some(n => n >= 24);
      const tiny = texts.filter(el => parseFloat(getComputedStyle(el).fontSize) < 12).length;
      const legacy = visibleEls('font,center,marquee,blink').length;
      const tables = visibleEls('table').filter(el => {
        const r = el.getBoundingClientRect();
        return !el.querySelector('th,thead,caption') && el.querySelector('table, img, form')
          && r.width > 500 && r.height > 250;
      }).length;
      const defaultStyle = texts.filter(el => {
        const s = getComputedStyle(el);
        return /Times New Roman/i.test(s.fontFamily) && parseFloat(s.fontSize) <= 16;
      }).length;
      const links = visibleEls('a[href]');
      const contact = links.some(el => /^(tel:|mailto:)|wa\.me|t\.me|vk\.com|whatsapp/i.test(el.getAttribute('href') || ''));
      const actions = visibleEls('a,button,input[type="submit"]');
      const cta = actions.some(el => /запис|заказ|заявк|связ|позвон|рассчит|купить|консультац|contact|book|call/i.test(el.innerText || el.value || ''));
      const brokenImages = visibleEls('img').filter(el => {
        const r = el.getBoundingClientRect();
        return el.complete && el.currentSrc && el.naturalWidth === 0 && r.width >= 80 && r.height >= 50
          && r.top < innerHeight * 2 && r.bottom > 0;
      }).length;
      const text = document.body ? document.body.innerText : '';
      const plain = count >= 8 && defaultStyle / count > 0.7 && !hierarchy;
      return {
        rendered: text.trim().length >= 80 && count >= 3,
        text_count: count, text_length: text.trim().length,
        desktop_small_text_ratio: count ? tiny / count : 0,
        dated_presentation: (legacy >= 5 && tables > 0) || plain,
        presentation_reasons: [
          ...(legacy >= 5 && tables > 0 ? ['Видимая табличная вёрстка с устаревшими элементами оформления'] : []),
          ...(plain ? ['Почти весь текст оформлен стандартным мелким шрифтом без визуальной иерархии'] : [])
        ],
        no_contact_action: !contact && !cta && visibleEls('form').length === 0,
        no_hierarchy: count >= 12 && !hierarchy,
        broken_visible_images: brokenImages
      };
    }""")
