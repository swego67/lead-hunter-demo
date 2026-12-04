"""Evidence-based activity signals; lack of evidence never means abandonment."""
from datetime import datetime,timezone

def assess(company,at=None):
    at=at or datetime.now(timezone.utc);d=company.get('parser_data') or {};signals=[];score=0
    def add(points,label,condition):
        nonlocal score
        if condition:score+=points;signals.append(label)
    add(20,'Есть канал связи',bool(company.get('phone') or d.get('email') or d.get('contacts')))
    add(10,'Указан адрес',bool(company.get('address')))
    add(10,'Есть расписание',bool(d.get('opening_hours')))
    count=d.get('reviews_count');votes=d.get('ratings_count');rating=d.get('rating')
    add(15,'Есть отзывы в картах',type(count) is int and count>0)
    add(15,'Есть оценки в картах',not (type(count) is int and count>0) and type(votes) is int and votes>0)
    add(10,'Не менее 10 отзывов',type(count) is int and count>=10)
    add(10,'Рейтинг от 4',type(rating) in (int,float) and 4<=rating<=5)
    recent=False
    try:
        date=datetime.fromisoformat(d.get('latest_review_at','').replace('Z','+00:00'))
        recent=0<=(at-date).total_seconds()<=90*86400
    except (ValueError,TypeError):pass
    add(25,'Есть отзыв за последние 90 дней',recent)
    closed=d.get('business_closed') is True
    return {'score':0 if closed else min(100,score),'state':'closed' if closed else 'signals' if score>=45 else 'unknown',
        'label':'В источнике отмечено закрытие' if closed else 'Есть признаки активности' if score>=45 else 'Мало данных об активности',
        'signals':signals,'recent_review':recent,'explanation':'Сигналы из доступных данных, не подтверждение работы или даты открытия. Отсутствие отзывов не означает, что бизнес заброшен.'}
