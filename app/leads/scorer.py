from dataclasses import dataclass, field

DEFAULT_WEIGHTS = {'dated_presentation': 40, 'mobile_usability': 35,
                   'desktop_text': 10, 'no_contact_action': 10, 'broken_images': 10}

@dataclass
class LeadScoreResult:
    score: int | None
    priority: str | None
    reasons: list[str] = field(default_factory=list)
    redesign_status: str = 'INSUFFICIENT_DATA'


def _value(source, name, default=None):
    return source.get(name, default) if isinstance(source, dict) else getattr(source, name, default)


def calculate_lead_score(website, config=None, performance_good_seconds=3.0):
    config = config or {}
    if _value(website, 'website_status') != 'WEBSITE_VERIFIED':
        return LeadScoreResult(None, None)
    u = _value(website, 'usability_metrics') or {}
    if not u.get('rendered') or not u.get('mobile_measured'):
        return LeadScoreResult(None, None, ['Нужна визуальная проверка: данных недостаточно'])
    weights = {**DEFAULT_WEIGHTS, **(config.get('weights') or {})}
    mobile = (u.get('mobile_overflow') or u.get('mobile_small_text_ratio', 0) >= 0.25
              or _value(website, 'has_viewport') is False)
    dated = bool(u.get('dated_presentation'))
    checks = [
        ('dated_presentation', dated, 'Есть признаки устаревшего оформления'),
        ('mobile_usability', mobile, 'Основное содержимое неудобно читать на телефоне'),
        ('desktop_text', u.get('desktop_small_text_ratio', 0) >= 0.25, 'Мелкий текст на компьютере'),
        ('no_contact_action', u.get('no_contact_action'), 'Не найден понятный способ связаться с компанией'),
        ('broken_images', u.get('broken_visible_images', 0) >= 2, 'Сломаны крупные изображения'),
    ]
    score = min(100, sum(max(0, int(weights[key])) for key, failed, _ in checks if failed))
    reasons = [reason for _, failed, reason in checks if failed]
    functional = sum(bool(failed) for key, failed, _ in checks if key != 'dated_presentation')
    if dated and functional:
        status = 'RECOMMENDED'
    elif dated or mobile or functional >= 2:
        status = 'REVIEW'
        score = min(score, 69)
        reasons.append('Перед предложением редизайна просмотрите снимки сайта')
    else:
        status = 'NOT_NEEDED'
        score = min(score, 15)
        reasons.append('Явных оснований для полного редизайна не обнаружено')
    high = int(config.get('high', 70)); medium = int(config.get('medium', 30))
    priority = 'HIGH' if score >= high else 'MEDIUM' if score >= medium else 'LOW'
    return LeadScoreResult(score, priority, reasons, status)
