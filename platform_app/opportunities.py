"""Offer routes from recorded evidence; no sales prediction or network calls."""


def opportunity(company):
    presence = company.get('presence')
    lead = company.get('lead_assessment') or {}
    result = {'ruleset': 'offer-route-v1', 'is_demo': bool(company.get('is_demo'))}
    if presence in ('NOT_FOUND_IN_CHECKED_SOURCES', 'SOCIAL_ONLY_OBSERVED', 'SERVICE_PAGE_OBSERVED'):
        result.update(direction='new_site', label='Новый сайт', stage='clarify',
                      stage_label='Уточнить наличие сайта',
                      reason='Отдельный сайт не установлен по имеющимся сведениям. Соцсеть, страница сервиса или отсутствие ссылки не доказывают, что сайта нет.',
                      next_action='Уточнить наличие сайта',
                      next_reason='Проверьте дополнительные источники или уточните у компании актуальную ссылку и задачи будущего сайта.')
    elif presence == 'OWN_SITE_VERIFIED':
        if lead.get('state') != 'ready':
            stage, label = 'measure', 'Проверить состояние сайта'
            action, reason = 'Завершить проверку сайта', 'Для вывода об улучшениях нужны полные измерения подтверждённого URL. Само наличие сайта не означает необходимость переделки.'
        elif lead.get('redesign_status') in ('RECOMMENDED', 'REVIEW'):
            stage, label = 'review', 'Рассмотреть улучшения'
            action, reason = 'Изучить причины Lead Score', 'Есть измеренные признаки для обсуждения улучшений. Проверьте их вручную и уточните задачи компании.'
        else:
            stage, label = 'no_basis', 'Оснований для редизайна мало'
            action, reason = 'Уточнить задачи компании', 'Полная проверка не дала достаточных оснований рекомендовать редизайн. Низкий балл не исключает другие задачи компании.'
        result.update(direction='improve_site', label='Улучшение сайта', stage=stage,
                      stage_label=label, reason=reason, next_action=action, next_reason=reason)
    else:
        candidate = presence == 'SITE_CANDIDATE'
        result.update(direction='clarify', label='Направление не определено', stage='verify' if candidate else 'collect',
                      stage_label='Проверить ссылку' if candidate else 'Дополнить данные',
                      reason='Сначала подтвердите связь указанного URL с компанией.' if candidate else 'Нет достаточных сведений о присутствии компании в интернете.',
                      next_action='Проверить ссылку' if candidate else 'Дополнить данные',
                      next_reason='Подтвердите актуальный сайт компании или уточните сведения перед выбором предложения.')
    if result['is_demo']:
        result['reason'] = 'Учебный сценарий DEMO. ' + result['reason']
    return result
