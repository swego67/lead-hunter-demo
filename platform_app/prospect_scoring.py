"""Explainable source-based lead priority, independent of website access/analysis."""
import re
from datetime import datetime, timedelta, timezone
from .domain import classify
from .contacts import contact_methods, source_contacts

OFFSETS={'krasnodar':3,'sochi':3,'moscow':3,'kazan':3,'petersburg':3,'rostov':3,
         'ekaterinburg':5,'novosibirsk':7,'nizhny':3,'samara':4,'ufa':5,'perm':5,
         'voronezh':3,'volgograd':3,'tyumen':5,'chelyabinsk':5,'omsk':6,
         'krasnoyarsk':7,'kaliningrad':2,'vladivostok':10}
def open_at(hours,offset,at):
    """Only unambiguous daily/weekday HH:MM intervals; unknown syntax stays unknown."""
    if not hours or offset is None:return None
    local=at.astimezone(timezone(timedelta(hours=offset)))
    if hours.strip()=='24/7':return True
    days=['Mo','Tu','We','Th','Fr','Sa','Su'];rules=[]
    for rule in hours.split(';'):
        match=re.fullmatch(r'\s*(?:(Mo|Tu|We|Th|Fr|Sa|Su)(?:-(Mo|Tu|We|Th|Fr|Sa|Su))?\s+)?(\d{2}):(\d{2})-(\d{2}):(\d{2})\s*',rule)
        if not match:return None
        first,last,h,m,eh,em=match.groups();h,m,eh,em=map(int,(h,m,eh,em))
        if h>23 or eh>24 or m>59 or em>59 or (eh==24 and em):return None
        start,end=h*60+m,eh*60+em
        if end<=start:return None  # Overnight and ambiguous combinations are not guessed.
        selected=set(range(7)) if first is None else {days.index(first)}
        if last:
            a,b=days.index(first),days.index(last)
            selected={i%7 for i in range(a,b+1 if b>=a else b+8)}
        rules.append((selected,start,end))
    minutes=local.hour*60+local.minute
    return any(local.weekday() in d and a<=minutes<b for d,a,b in rules)


def assess_prospect(company,*,at=None):
    if company.get('is_demo'):return None
    at=at or datetime.now(timezone.utc)
    data=company.get('parser_data') or {}
    presence=classify(company)['presence']
    has_site=presence in ('OWN_SITE_VERIFIED','SITE_CANDIDATE')
    crosscheck=(data.get('site_crosscheck') or {}).get('status')
    corroborated=crosscheck=='matched'
    checked_missing=not has_site and (
        presence=='NOT_FOUND_IN_CHECKED_SOURCES' or data.get('website_check_status')=='not_found_in_checked_sources'
    )
    opened=open_at(data.get('opening_hours',''),data.get('utc_offset'),at)
    from .business_activity import assess
    activity=assess(company,at)
    channels={method['kind'] for method in contact_methods(company) if method['kind']!='website'}
    social=bool(channels & {'vk','instagram','facebook','ok'})
    direct=bool(channels & {'phone','email'})
    closed=activity['state']=='closed'
    if closed or has_site or not channels:
        priority='low'
    elif checked_missing and activity['recent_review'] and (direct or social) and crosscheck in (None,'matched'):
        priority='high'
    elif checked_missing or activity['state']=='signals':
        priority='medium'
    else:
        priority='low'
    level={'low':1,'medium':2,'high':3}[priority]
    reasons=[]
    if closed:reasons.append(('closed','Организация отмечена закрытой'))
    if has_site:reasons.append(('has_site','Есть ссылка на отдельный сайт'))
    elif checked_missing:reasons.append(('opportunity','Сайт не найден в проверенных источниках'))
    else:reasons.append(('unknown_site','Данных о сайте пока мало'))
    if crosscheck:
        crosscheck_labels={
            'matched':'Организация сопоставлена с объектом OpenStreetMap',
            'no_match':'Совпадающая организация в OpenStreetMap не найдена',
            'no_coordinates':'Для сверки с OpenStreetMap нужны координаты из карточки',
            'unavailable':'Сверка с OpenStreetMap недоступна',
        }
        reasons.append(('crosscheck',crosscheck_labels.get(crosscheck,'Сверка не завершена')))
    if channels:reasons.append(('reachability','Есть опубликованный канал связи'))
    else:reasons.append(('no_contact','Контакты не найдены'))
    if social:reasons.append(('social','Указана ссылка на соцсеть'))
    if activity['recent_review']:reasons.append(('recent_review','Есть отзыв за последние 90 дней'))
    elif data.get('latest_review_at'):reasons.append(('older_review','Последний известный отзыв старше 90 дней'))
    elif data.get('reviews_count') or data.get('ratings_count'):reasons.append(('undated_reviews','Есть отзывы или оценки, свежесть неизвестна'))
    else:reasons.append(('unknown_reviews','Нет данных об отзывах'))
    checks=[{'key':key,'label':label,'weight':0,'triggered':True,'points':0} for key,label in reasons]
    # Keep a bounded internal ordering for existing consumers of the score field.
    tie=min(30,activity['score']//5+len(channels)*2+int(corroborated)*3)
    score=0 if closed or (not channels and not activity['score']) else min(100,(level-1)*35+tie)
    return {'score':score,'ruleset':'first-site-priority-v1','priority':priority,'priority_rank':level,
            'activity':activity,'quality_score':score,'source_url':company.get('parser_source',{}).get('url','') if isinstance(company.get('parser_source'),dict) else '',
            'measured_at':at.isoformat(timespec='seconds'),'checks':checks,'open_now':opened,
            'explanation':'Приоритет предложения первого сайта по опубликованным контактам, сведениям о сайте и активности бизнеса.'}
