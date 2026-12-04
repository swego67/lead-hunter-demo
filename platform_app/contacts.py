"""Explicit public contact links. Never infer a messenger account from a phone."""
import re
from urllib.parse import urlsplit, urlunsplit, quote, parse_qs
from .domain import website_url

DOMAINS = {
    'vk': ('vk.com', 'vk.ru'), 'max': ('max.ru',),
    'telegram': ('t.me', 'telegram.me'),
    'whatsapp': ('wa.me', 'api.whatsapp.com'),
    'instagram': ('instagram.com',), 'ok': ('ok.ru',),
    'facebook': ('facebook.com',), 'youtube': ('youtube.com', 'youtu.be'),
    'tiktok': ('tiktok.com',), 'viber': ('vb.me',),
}
LABELS = {'vk':'ВКонтакте','max':'MAX','telegram':'Telegram','whatsapp':'WhatsApp',
          'instagram':'Instagram','ok':'Одноклассники','facebook':'Facebook',
          'youtube':'YouTube','tiktok':'TikTok','viber':'Viber','email':'Почта',
          'phone':'Телефон','website':'Сайт / страница'}


def social_link(kind, raw, *, shorthand=False):
    if not isinstance(kind,str) or kind not in DOMAINS or not isinstance(raw, str):return None
    raw=raw.strip()
    if not raw or len(raw)>1500 or re.search(r'[\x00-\x20\x7f\\]',raw):return None
    if shorthand:
        if kind=='telegram' and re.fullmatch(r'@?[a-zA-Z0-9_]{5,32}',raw):raw='https://t.me/'+raw.lstrip('@')
        elif kind=='whatsapp' and re.fullmatch(r'\+?\d{7,15}',raw):raw='https://wa.me/'+raw.lstrip('+')
        elif kind in ('vk','instagram','facebook','ok') and re.fullmatch(r'@?[a-zA-Z0-9_.-]{2,80}',raw):raw='https://'+DOMAINS[kind][0]+'/'+raw.lstrip('@')
    try:
        # Click-to-chat uses a query for the explicit account number. Preserve
        # only that number as a canonical wa.me URL, never text or other query
        # parameters. Generic website_url intentionally strips all queries.
        original=urlsplit(raw if '://' in raw else 'https://'+raw)
        url=website_url(raw);p=urlsplit(url)
        host=(p.hostname or '').lower().removeprefix('www.').removeprefix('m.')
        if host not in DOMAINS[kind] or p.username or p.password or p.port or p.path in ('','/'):return None
        if kind=='whatsapp' and host=='api.whatsapp.com':
            if original.path.rstrip('/')!='/send':return None
            numbers=parse_qs(original.query,max_num_fields=40).get('phone',[])
            if len(numbers)!=1 or not re.fullmatch(r'\+?\d{7,15}',numbers[0]):return None
            return {'kind':kind,'url':'https://wa.me/'+numbers[0].lstrip('+')}
        if p.path.lower().rstrip('/') in ('/share','/share/url','/share.php','/sharer','/sharer.php','/intent','/intent/tweet','/login','/accounts/login'):return None
        if re.search(r'%(?:0[ad]|5c)',url,re.I):return None
        # Imported query strings/fragments may contain tokens; domain validation
        # already removed them. Never add a message here.
        return {'kind':kind,'url':urlunsplit(('https',host,p.path,p.query,''))}
    except (ValueError,TypeError):return None


def source_contacts(tags):
    out=[];seen=set()
    for kind in DOMAINS:
        for key in ('contact:'+kind,kind):
            raw=tags.get(key)
            if not isinstance(raw,str):continue
            for value in raw.split(';')[:8]:
                # Phone formatting is allowed only in an explicit WhatsApp tag.
                if kind=='whatsapp' and re.fullmatch(r'[+\d ()-]{7,30}',value.strip()):value=re.sub(r'[^+\d]','',value)
                link=social_link(kind,value,shorthand=True)
                if link and (kind,link['url']) not in seen:
                    seen.add((kind,link['url']));out.append(link)
    # A mapper can put a social page in website/url alongside an actual site.
    # Keep every explicit social URL; never create a profile from a phone/name.
    for key in ('contact:website','website','url'):
        raw=tags.get(key)
        if not isinstance(raw,str):continue
        for value in raw.split(';')[:8]:
            for kind in DOMAINS:
                link=social_link(kind,value)
                if link and (kind,link['url']) not in seen:
                    seen.add((kind,link['url']));out.append(link)
    return out[:40]


def email_values(raw):
    if not isinstance(raw,str):return []
    return list(dict.fromkeys(v.strip() for v in re.split(r'[;,]',raw)
        if re.fullmatch(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]{1,100}@[A-Za-z0-9](?:[A-Za-z0-9.-]{0,148}[A-Za-z0-9])?\.[A-Za-z]{2,20}",v.strip())))[:8]


def phone_values(raw):
    if isinstance(raw,list):raw=';'.join(v for v in raw if isinstance(v,str))
    if not isinstance(raw,str):return []
    return list(dict.fromkeys(v.strip() for v in re.split(r'[;,]',raw)
        if re.fullmatch(r'[+\d ()\-.]{7,40}',v.strip()) and 7<=len(re.sub(r'\D','',v))<=15))[:10]


def phone_link(phone,country=''):
    digits=re.sub(r'\D','',phone)
    if country in ('Россия','RU') and len(digits)==11 and digits.startswith('8'):
        return 'tel:+7'+digits[1:]
    # Local numbers without a country code remain local; adding + changes them.
    return 'tel:'+('+' if phone.strip().startswith('+') else '')+digits


def merge_contact_data(previous,incoming):
    """Bounded additive merge. Existing explicit corrections keep precedence."""
    merged=dict(previous)
    for key,value in incoming.items():
        if not merged.get(key) and value:merged[key]=value
    links=[]
    for item in [*(previous.get('contacts') or []),*(incoming.get('contacts') or [])]:
        if not isinstance(item,dict):continue
        link=social_link(item.get('kind'),item.get('url'))
        if link and link not in links and len(links)<40:links.append(link)
    if links:merged['contacts']=links
    phones=[];seen=set()
    for number in phone_values(previous.get('phones',[]))+phone_values(incoming.get('phones',[])):
        key=phone_link(number)
        if key not in seen and len(phones)<10:phones.append(number);seen.add(key)
    if phones:merged['phones']=phones
    emails=[];seen=set()
    for email in email_values(previous.get('email',''))+email_values(incoming.get('email','')):
        if email.casefold() not in seen and len(emails)<8:emails.append(email);seen.add(email.casefold())
    if emails:merged['email']='; '.join(emails)
    return merged


def contact_methods(company):
    """Read projection for cards/imported records; no network or persistence."""
    data=company.get('parser_data') or {};out=[];seen=set()
    def add(kind,url,value):
        if (kind,url) in seen:return
        sources=company.get('fact_sources') or {}
        key='phone' if kind=='phone' else 'parser_data.email' if kind=='email' else 'website' if kind=='website' else 'parser_data.contacts'
        evidence=sources.get('contact:'+url) or sources.get(key) or company.get('parser_source')
        seen.add((kind,url));out.append({'kind':kind,'url':url,'value':value,'label':LABELS[kind],**({'source':evidence} if evidence else {})})
    for item in data.get('contacts') or []:
        if not isinstance(item,dict):continue
        link=social_link(item.get('kind'),item.get('url'))
        if link:add(link['kind'],link['url'],link['url'])
    # A social URL can be the primary URL in older CSV/manual records.
    for kind in DOMAINS:
        link=social_link(kind,company.get('website',''))
        if link:add(kind,link['url'],link['url'])
    for email in email_values(data.get('email','')):add('email','mailto:'+quote(email,safe='@.+-_'),email)
    for phone in phone_values(data.get('phones',[])+phone_values(company.get('phone','')) if isinstance(data.get('phones',[]),list) else company.get('phone','')):
        add('phone',phone_link(phone,company.get('country','')),phone)
    if company.get('website') and not any(social_link(k,company['website']) for k in DOMAINS):
        try:
            url=website_url(company['website']);add('website',url,url)
        except ValueError:pass
    return out
