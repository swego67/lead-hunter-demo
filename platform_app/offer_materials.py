"""Bounded AI copy; model output never supplies executable HTML or contacts."""
import re

def message_body(body, sender_name=''):
    if not isinstance(body,str):raise ValueError('ИИ вернул неподходящий текст сообщения')
    # A model occasionally leaves an identity placeholder despite the prompt.
    # Remove that introduction only when no sender identity was provided.
    if not sender_name:
        body=re.sub(r'(?i)\b(?:меня зовут|я)\s*\[\s*(?:ваше\s+)?имя\s*\][,.]?\s*','',body)
        body=re.sub(r'([.!?]\s+)([а-яё])',lambda m:m[1]+m[2].upper(),body)
    if re.search(r'\[(?:ваше?\s+)?(?:имя|компания|название)[^\]]*\]|\{(?:name|company)\}',body,re.I):
        raise ValueError('ИИ оставил незаполненные поля. Черновик не изменён; попробуйте ещё раз.')
    return body.strip()

def template_for(category):
    rules=[(r'стомат|клиник|мед|ветерин','health'),(r'салон|красот|ногт|парикмах|барбер','noir'),(r'каф|коф|ресторан|пекар','table'),(r'цвет|флор','petal'),(r'фитнес|спорт|йог','pulse'),(r'отел|гост|апартамент','haven'),(r'авто|шиномон','auto'),(r'дизайн|архит|интерьер','forma')]
    return next((key for pattern,key in rules if re.search(pattern,category,re.I)),'services')

def materials(value,company):
    demo=value.get('demo')
    if not isinstance(demo,dict):raise ValueError('ИИ не подготовил концепт сайта. Попробуйте ещё раз; материалы не изменены.')
    out={}
    for key,limit in [('title',200),('description',2000),('about',2000),('eyebrow',80)]:
        item=demo.get(key,'')
        if not isinstance(item,str) or len(item)>limit or '<' in item or any(ord(c)<32 and c not in '\n\t' for c in item):raise ValueError('ИИ вернул неподходящие материалы сайта')
        out[key]=item.strip()
    if not out['title'] or not out['description']:raise ValueError('ИИ вернул неполный концепт')
    services=demo.get('services',[])
    if not isinstance(services,list) or len(services)>6 or any(not isinstance(s,str) or not 1<=len(s.strip())<=120 or '<' in s for s in services):raise ValueError('ИИ вернул неподходящие направления')
    strategy=value.get('strategy','')
    if not isinstance(strategy,str) or len(strategy)>1000:raise ValueError('ИИ вернул неподходящее обоснование')
    return {'demo':{**out,'services':[s.strip() for s in services],'template':template_for(company.get('category',''))},'strategy':strategy.strip(),'notice':'Концепт и направления предложены ИИ. Проверьте их с владельцем бизнеса; они ещё не сохранены и не опубликованы.'}
