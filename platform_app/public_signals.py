"""Passive public HTML observations. No execution, authentication or booking."""
from html.parser import HTMLParser
from urllib.parse import urlsplit

class Signals(HTMLParser):
 def __init__(self):super().__init__(convert_charrefs=True);self.cms=[];self.booking=[];self.integration=[]
 def handle_starttag(self,tag,attrs):
  a=dict(attrs)
  for field in ('src','href'):
   raw=a.get(field,'')
   if not raw:continue
   host=(urlsplit(raw if not raw.startswith('//') else 'https:'+raw).hostname or '').lower()
   for name,domains in {'Tilda':('tildacdn.com','tilda.ws'),'Wix':('wixstatic.com','wixsite.com'),'Webflow':('website-files.com','webflow.io')}.items():
    if any(host==d or host.endswith('.'+d) for d in domains):self.cms.append({'label':name,'evidence':raw[:500]})
   if tag in ('script','link') and ('/wp-content/' in urlsplit(raw).path or '/wp-includes/' in urlsplit(raw).path):self.cms.append({'label':'WordPress','evidence':raw[:500]})
   if host=='yclients.com' or host.endswith('.yclients.com') or host=='dikidi.net' or host.endswith('.dikidi.net'):
    self.booking.append({'label':('DIKIDI' if 'dikidi.net' in host else 'YCLIENTS')+' · онлайн-запись','evidence':raw[:500]})
   if tag=='script' and (host=='amocrm.ru' or host.endswith('.amocrm.ru') or host.endswith('.bitrix24.ru')):
    self.integration.append({'label':'Есть публичный признак интеграции','evidence':raw[:500]})
  if tag=='meta' and a.get('name','').lower()=='generator':
   value=a.get('content','')
   for name in ('WordPress','Tilda','Wix','Webflow'):
    if name.casefold() in value.casefold():self.cms.append({'label':name,'evidence':value[:200]})

def detect(html):
 p=Signals();p.feed(html[:2_000_000])
 unique=lambda values:list({(v['label'],v['evidence']):v for v in values}.values())[:8]
 return {'cms':unique(p.cms),'booking':unique(p.booking),'integration':unique(p.integration),
         'explanation':'Наблюдаемые признаки HTML. Работа записи и автоматизации не проверялась. Отсутствие признака означает «не определено».'}
