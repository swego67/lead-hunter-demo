from dataclasses import dataclass, field


DEFAULT_WEIGHTS = {
    'mobile_layout': 25, 'mobile_text': 15, 'missing_viewport': 10,
    'dated_presentation': 30, 'desktop_text': 12, 'no_hierarchy': 8,
    'no_contact_action': 8, 'broken_images': 12, 'no_https': 3, 'broken_links': 2,
}


@dataclass
class WebsiteScoreResult:
    score: int | None
    problems: list[str] = field(default_factory=list)


def _value(source, name, default=None):
    return source.get(name, default) if isinstance(source, dict) else getattr(source, name, default)


def calculate_website_score(metrics, weights=None, performance_good_seconds=3.0):
    weights = {**DEFAULT_WEIGHTS, **(weights or {})}
    u = _value(metrics, 'usability_metrics') or {}
    if not u.get('rendered') or not u.get('mobile_measured'):
        return WebsiteScoreResult(None, ['Недостаточно данных о видимой странице и мобильной версии'])
    problems = []
    mobile_penalty = 0
    def weight(key):
        return max(0, min(100, int(weights[key])))
    if u.get('mobile_overflow'):
        mobile_penalty += weight('mobile_layout')
        problems.append('На телефоне основной текст выходит за границы экрана')
    if u.get('mobile_small_text_ratio', 0) >= 0.25:
        mobile_penalty += weight('mobile_text')
        problems.append('Не менее четверти видимых текстовых блоков на телефоне мельче 12 px')
    if _value(metrics, 'has_viewport') is False:
        mobile_penalty += weight('missing_viewport')
        problems.append('Не задан мобильный масштаб страницы')
    # Correlated mobile measurements must not penalize the same defect thrice.
    penalty = min(40, mobile_penalty)
    if u.get('dated_presentation'):
        penalty += weight('dated_presentation')
        problems.extend(u.get('presentation_reasons') or ['Есть признаки устаревшего оформления'])
    if u.get('desktop_small_text_ratio', 0) >= 0.25:
        penalty += weight('desktop_text')
        problems.append('Основной текст на компьютере слишком мелкий')
    if u.get('no_hierarchy') and not u.get('dated_presentation'):
        penalty += weight('no_hierarchy')
        problems.append('В объёмном тексте не найдены заметные заголовки')
    if u.get('no_contact_action'):
        penalty += weight('no_contact_action')
        problems.append('На главной не найден видимый способ связаться или оставить заявку')
    if u.get('broken_visible_images', 0) >= 2:
        penalty += weight('broken_images')
        problems.append('В видимой части страницы не загрузились несколько крупных изображений')
    if _value(metrics, 'https_enabled') is False:
        penalty += min(3, weight('no_https'))
        problems.append('Отсутствует HTTPS')
    if (_value(metrics, 'broken_links') or 0) >= 2:
        penalty += min(2, weight('broken_links'))
        problems.append('Несколько внутренних страниц вернули HTTP 404/410')
    # One page, library age, analytics/JS errors and raw network speed do not
    # tell us whether the design is ugly or the business needs a redesign.
    return WebsiteScoreResult(max(0, 100 - penalty), problems)
