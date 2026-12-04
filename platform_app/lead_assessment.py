"""Manual company/site evidence and an explanation of the inherited lead-v2 rules.

This module performs no network requests. A user's recorded verification is not
an automated identity check or proof of domain control.
"""
import math

from app.leads.scorer import DEFAULT_WEIGHTS, calculate_lead_score
from .domain import classify, text, website_url
from .outbound import target_url

METHODS = {'matching_details':'Сопоставлены название и контакты',
           'official_source':'Ссылка из официального источника компании',
           'company_contact':'Подтверждено представителем компании'}
RULESET = 'lead-v2-default'
MEASUREMENT_VERSION = 2


def canonical_url(value):
    url=website_url(value)
    if not url:
        raise ValueError('Укажите URL сайта')
    # Syntax/literal IP check only. DNS is checked by the analyzer when run.
    return target_url(url)[0]


def verification_fields(payload):
    if payload.get('confirm_reviewed') is not True:
        raise ValueError('Подтвердите, что вы проверили связь сайта с компанией')
    method=payload.get('method')
    if not isinstance(method,str) or method not in METHODS:
        raise ValueError('Выберите основание подтверждения')
    note=text(payload.get('evidence_note'),'Основание',2000,True)
    if len(note)<10:
        raise ValueError('Опишите основание подробнее: не менее 10 символов')
    source=text(payload.get('source_url'),'Источник подтверждения',1500)
    source=canonical_url(source) if source else ''
    if method=='official_source' and not source:
        raise ValueError('Укажите ссылку на официальный источник')
    url=canonical_url(payload.get('url'))
    if classify({'website':url})['presence'] in ('SOCIAL_ONLY_OBSERVED','SERVICE_PAGE_OBSERVED'):
        raise ValueError('Для оценки сайта выберите отдельный сайт компании, а не соцсеть или страницу сервиса')
    return {'url':url,'method':method,'evidence_note':note,'source_url':source}


def unavailable(state,reason,**extra):
    return {'state':state,'score':None,'priority':None,'redesign_status':'INSUFFICIENT_DATA',
            'ruleset':RULESET,'measurement_version':MEASUREMENT_VERSION,
            'reasons':[reason],'checks':[],**extra}


def assess(company,verification):
    if company.get('is_demo'):
        return unavailable('demo','Оценка DEMO-образца показана отдельно и не относится к компании')
    if not verification or verification['status']!='confirmed':
        return unavailable('needs_verification','Lead Score не рассчитан: принадлежность сайта компании не подтверждена')
    a=company.get('analysis') or {}
    if a.get('scope')!='external_url':
        return unavailable('no_analysis','Связь подтверждена вручную. Теперь выполните технический анализ этого URL.')
    try:
        effective=canonical_url(a.get('final_url') or a.get('analyzed_url'))
    except ValueError:
        return unavailable('invalid_url','В измерениях нет корректного конечного URL. Повторите анализ.')
    context={'verification_id':verification['id'],'analysis_url':effective,'measured_at':a.get('measured_at')}
    if effective!=verification['url']:
        return unavailable('url_mismatch','Конечный URL анализа отличается от подтверждённого. Проверьте перенаправление и подтвердите нужный адрес.',**context)
    if a.get('state')!='completed' or not a.get('rendered') or not a.get('mobile_measured') or a.get('error') or any((a.get('network') or {}).get(k) for k in ('blocked','failures')):
        return unavailable('incomplete','Нужны полные измерения компьютера и телефона. Повторите неполную проверку.',**context)
    if a.get('assessment_version')!=MEASUREMENT_VERSION:
        return unavailable('obsolete_rules','Измерения сделаны другой версией правил. Выполните анализ заново.',**context)
    u=a.get('usability_metrics')
    booleans=('rendered','mobile_measured','dated_presentation','mobile_overflow','no_contact_action')
    ratios=('mobile_small_text_ratio','desktop_small_text_ratio')
    valid=isinstance(u,dict) and all(type(u.get(k)) is bool for k in booleans)
    valid=valid and u['rendered'] and u['mobile_measured']
    valid=valid and all(type(u.get(k)) in (int,float) and math.isfinite(u[k]) and 0<=u[k]<=1 for k in ratios)
    valid=valid and type(u.get('broken_visible_images')) is int and u['broken_visible_images']>=0
    valid=valid and type((a.get('metrics') or {}).get('has_viewport')) is bool
    if not valid:
        return unavailable('metrics_missing','В этой проверке не сохранены все признаки для Lead Score. Выполните анализ заново.',**context)
    site={'website_status':'WEBSITE_VERIFIED','usability_metrics':u,'has_viewport':a['metrics']['has_viewport']}
    result=calculate_lead_score(site)
    checks=[('dated_presentation',u['dated_presentation'],'Признаки устаревшего оформления',
             '; '.join(u.get('presentation_reasons') or []) or 'Совокупность видимых признаков по правилам анализатора'),
            ('mobile_usability',u['mobile_overflow'] or u['mobile_small_text_ratio']>=.25 or site['has_viewport'] is False,
             'Читаемость и компоновка на телефоне',f"Выход текста: {'да' if u['mobile_overflow'] else 'нет'}; мелкие блоки: {u['mobile_small_text_ratio']:.1%}; viewport: {'есть' if site['has_viewport'] else 'нет'}"),
            ('desktop_text',u['desktop_small_text_ratio']>=.25,'Мелкий текст на компьютере',f"Доля блоков мельче 12 px: {u['desktop_small_text_ratio']:.1%}; порог 25%"),
            ('no_contact_action',u['no_contact_action'],'Не найден способ связаться','Поиск видимых контактных ссылок, форм и призывов к действию'),
            ('broken_images',u['broken_visible_images']>=2,'Не загрузились крупные изображения',f"Найдено: {u['broken_visible_images']}; порог 2")]
    details=[{'key':key,'triggered':bool(failed),'weight':DEFAULT_WEIGHTS[key],
              'points':DEFAULT_WEIGHTS[key] if failed else 0,'label':label,'evidence':evidence}
             for key,failed,label,evidence in checks]
    raw=sum(c['points'] for c in details)
    return {'state':'ready','score':result.score,'priority':result.priority,
            'redesign_status':result.redesign_status,'reasons':result.reasons,'checks':details,
            'ruleset':RULESET,'measurement_version':MEASUREMENT_VERSION,'raw_points':raw,
            'cap':100 if result.redesign_status=='RECOMMENDED' else 69 if result.redesign_status=='REVIEW' else 15,
            'explanation':'Приоритет проверки редизайна по правилам; не вероятность продажи и не оценка ИИ.',**context}
