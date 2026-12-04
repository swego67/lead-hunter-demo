"""Evidence-based missing fields. No entity search by name, no invented contacts."""
import copy
import json
import math
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone,timedelta
from html.parser import HTMLParser
from xml.etree import ElementTree
from urllib.parse import urljoin,urlsplit,unquote,quote,parse_qs

from .domain import classify,website_url
from .outbound import PublicFetcher,NetworkDenied
from .prospect_scoring import source_contacts
from .contacts import DOMAINS, social_link, email_values, phone_values, merge_contact_data, contact_methods
from .contact_store import revision as contact_revision

COUNTRIES={'RU':'Россия','KZ':'Казахстан','BY':'Беларусь','UA':'Украина','GE':'Грузия','AM':'Армения','AZ':'Азербайджан','US':'США','GB':'Великобритания','DE':'Германия','FR':'Франция'}
FIELDS=('country','address','phone','website')
def stamp():return datetime.now(timezone.utc).isoformat(timespec='seconds')
def clean(value,limit=500):return value.strip()[:limit] if isinstance(value,str) else ''

def country_context(city,coordinates):
    from .parser_workspace import CITIES
    if not coordinates:return ''
    for c in CITIES:
        if city!=c['name']:continue
        a,b=coordinates.get('lat'),coordinates.get('lon')
        if type(a) not in (int,float) or type(b) not in (int,float) or not all(math.isfinite(v) for v in (a,b)) or abs(a)>90 or abs(b)>180:return ''
        dy=math.radians(a-c['lat']);dx=math.radians(b-c['lon'])
        h=math.sin(dy/2)**2+math.cos(math.radians(a))*math.cos(math.radians(c['lat']))*math.sin(dx/2)**2
        if 6371008.8*2*math.asin(min(1,math.sqrt(h)))<=30000:return 'Россия'
    return ''

def tag_facts(tags):
    get=lambda k,n=500:clean(tags.get(k),n)
    country=get('addr:country',120) or get('country',120)
    street=get('addr:street') or get('addr:place')
    address=get('addr:full') or get('contact:address') or ', '.join(x for x in (street,get('addr:housenumber',50),get('addr:unit',50)) if x)
    phones=phone_values(';'.join(get(k) for k in ('contact:phone','phone','contact:mobile','mobile')))
    sites=[]
    for key in ('contact:website','website','url'):
        for raw in get(key,1500).split(';')[:8]:
            try:
                social=next((link for k in DOMAINS if (link:=social_link(k,raw))),None)
                site=social['url'] if social else website_url(raw)
            except ValueError:continue
            if site and site not in sites:sites.append(site)
    # Prefer an explicit standalone URL when the same object also lists a social.
    site=next((s for s in sites if not any(social_link(k,s) for k in DOMAINS)),sites[0] if sites else '')
    emails=email_values(';'.join(get(k,1000) for k in ('contact:email','email')))
    return {'country':COUNTRIES.get(country.upper(),country),'address':address[:500],
            'phone':'; '.join(phones)[:100],'website':site,
            'parser_data':{'phones':phones,'contacts':source_contacts(tags),'opening_hours':get('opening_hours',300),
                           'email':'; '.join(emails),'district':get('addr:suburb',150) or get('addr:district',150),'description':get('description',600)}}

def contains(point,ring):
    """Closed simple OSM building ring; never substitute nearest neighbour."""
    if len(ring)<4 or ring[0]!=ring[-1]:return False
    if abs(sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(ring,ring[1:])))<1e-14:return False
    x,y=point['lon'],point['lat'];inside=False
    for a,b in zip(ring,ring[1:]):
        ax,ay=a;bx,by=b
        cross=(x-ax)*(by-ay)-(y-ay)*(bx-ax)
        if abs(cross)<1e-12 and min(ax,bx)<=x<=max(ax,bx) and min(ay,by)<=y<=max(ay,by):return True
        if (ay>y)!=(by>y) and x<(bx-ax)*(y-ay)/(by-ay)+ax:inside=not inside
    return inside

def building_facts(elements,point):
    nodes={e['id']:(e['lon'],e['lat']) for e in elements if e.get('type')=='node' and type(e.get('lat')) in (int,float) and type(e.get('lon')) in (int,float)}
    ways={e['id']:e.get('nodes',[]) for e in elements if e.get('type')=='way'}
    def rings(parts):
        parts=[list(p) for p in parts];closed=[]
        while parts:
            chain=parts.pop()
            if len(chain)<2:return None
            while chain[0]!=chain[-1]:
                for i,p in enumerate(parts):
                    if p and p[0]==chain[-1]:chain+=p[1:];parts.pop(i);break
                    if p and p[-1]==chain[-1]:chain+=list(reversed(p))[1:];parts.pop(i);break
                else:return None
            if any(n not in nodes for n in chain):return None
            closed.append([nodes[n] for n in chain])
        return closed
    matches=[]
    for e in elements:
        t=e.get('tags',{})
        if not t.get('building') or t.get('building')=='no':continue
        if e.get('type')=='way':
            outer=rings([e.get('nodes',[])]);inner=[]
        elif e.get('type')=='relation' and t.get('type')=='multipolygon':
            members=e.get('members',[])
            if not members or any(m.get('type')!='way' or m.get('role') not in ('outer','inner','') or m.get('ref') not in ways for m in members):continue
            outer=rings([ways[m['ref']] for m in members if m.get('role') in ('outer','')])
            inner=rings([ways[m['ref']] for m in members if m.get('role')=='inner'])
        else:continue
        if not outer or inner is None or not any(contains(point,r) for r in outer) or any(contains(point,r) for r in inner):continue
        f=tag_facts(t)
        # A house number without a street is not a complete address.
        if f['address'] and (t.get('addr:full') or (t.get('addr:street') or t.get('addr:place')) and t.get('addr:housenumber')):
            matches.append((f,'https://www.openstreetmap.org/'+e['type']+'/'+str(e['id'])))
    if not matches:return None
    # Ambiguous overlapping buildings: do not silently select one.
    if len({f['address'] for f,_ in matches})!=1:return None
    f,url=matches[0]
    # The building's business phone/website must never become the tenant's.
    return {'country':f['country'],'address':f['address']},url

def matching_osm_business(elements,name,point,*,include_without_contacts=False):
    """Use contacts only from one explicitly named OSM business at the 2GIS point."""
    def identity(value):return re.sub(r'[^\w]+','',value.casefold()) if isinstance(value,str) else ''
    wanted=identity(name)
    if not wanted or not point:return None
    lat,lon=point.get('lat'),point.get('lon')
    if type(lat) not in (int,float) or type(lon) not in (int,float) or not all(math.isfinite(v) for v in (lat,lon)) or abs(lat)>85 or abs(lon)>179.99:return None
    nodes={e['id']:(e['lon'],e['lat']) for e in elements if e.get('type')=='node' and type(e.get('id')) is int and type(e.get('lat')) in (int,float) and type(e.get('lon')) in (int,float)}
    matches=[]
    for e in elements:
        if e.get('type') not in ('node','way') or type(e.get('id')) is not int:continue
        tags=e.get('tags') or {}
        if not isinstance(tags,dict) or not any(k in tags for k in ('shop','amenity','office','craft','tourism','leisure','healthcare')):continue
        if wanted not in {identity(tags.get(k)) for k in ('name','name:ru','official_name')}:continue
        if e['type']=='node':
            coords=nodes.get(e['id'])
            if not coords:continue
            dy=math.radians(lat-coords[1]);dx=math.radians(lon-coords[0])
            h=math.sin(dy/2)**2+math.cos(math.radians(lat))*math.cos(math.radians(coords[1]))*math.sin(dx/2)**2
            near=6371008.8*2*math.asin(min(1,math.sqrt(h)))<=40
        else:
            refs=e.get('nodes',[])
            ring=[nodes.get(n) for n in refs] if isinstance(refs,list) else []
            near=bool(ring and all(ring) and contains(point,ring))
        if near:matches.append(e)
    if len(matches)!=1:return None
    e=matches[0];facts=tag_facts(e['tags'])
    contacts={'phone':facts['phone'],'website':facts['website'],
              'parser_data':{k:facts['parser_data'][k] for k in ('phones','email','contacts')}}
    if not include_without_contacts and not any((contacts['phone'],contacts['website'],contacts['parser_data']['email'],contacts['parser_data']['contacts'])):return None
    return contacts,'https://www.openstreetmap.org/'+e['type']+'/'+str(e['id'])

def decode_page(body,content_type):
    """Respect common declared website encodings instead of corrupting Cyrillic."""
    declaration=re.search(r'charset\s*=\s*[\"\']?([a-zA-Z0-9_-]+)',content_type,re.I)
    if not declaration:
        declaration=re.search(r'<meta\b[^>]{0,500}?charset\s*=\s*[\"\']?([a-zA-Z0-9_-]+)',body[:8192].decode('ascii',errors='ignore'),re.I)
    aliases={'utf-8':'utf-8-sig','utf8':'utf-8-sig','windows-1251':'cp1251','cp1251':'cp1251','koi8-r':'koi8-r','windows-1252':'cp1252','iso-8859-1':'latin-1'}
    encoding=aliases.get(declaration[1].lower(),'utf-8-sig') if declaration else 'utf-8-sig'
    return body.decode(encoding,errors='replace')


class ContactHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.phones=[];self.emails=[];self.links=[];self.blocks=[];self.script=False;self.buffer=[]
        self.visible=[];self.suppressed=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs);href=a.get('href') or ''
        if tag=='script' and a.get('type','').lower()=='application/ld+json':self.script=True;self.buffer=[]
        void=tag in ('area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr')
        hidden=tag in ('script','style','template','noscript') or 'hidden' in a or a.get('aria-hidden','').lower()=='true' or bool(re.search(r'(?:display\s*:\s*none|visibility\s*:\s*hidden)',a.get('style',''),re.I))
        if self.suppressed or hidden:
            if not void:self.suppressed.append(tag)
            return
        if tag in ('br','p','div','li','section','footer','header','address','tr','h1','h2','h3'):self.visible.append('\n')
        if href.startswith('//'):href='https:'+href
        if tag=='a':
            for kind in DOMAINS:
                link=social_link(kind,href)
                if link and link not in self.links and len(self.links)<40:self.links.append(link)
        if tag=='a' and href.lower().startswith('tel:'):
            number=unquote(href[4:].split('?')[0])
            if re.fullmatch(r'[+\d ()\-\.]{7,40}',number) and 7<=len(re.sub(r'\D','',number))<=15:self.phones.append(number)
        if tag=='a' and href.lower().startswith('mailto:'):
            self.emails.extend(email_values(unquote(href[7:].split('?')[0])))
    def handle_data(self,data):
        if self.script:self.buffer.append(data)
        if not self.suppressed:self.visible.append(data)
    def handle_endtag(self,tag):
        if tag=='script' and self.script:
            self.blocks.append(''.join(self.buffer));self.script=False
        if tag in self.suppressed:
            self.suppressed=self.suppressed[:len(self.suppressed)-1-self.suppressed[::-1].index(tag)]
        if not self.suppressed and tag in ('p','div','li','section','footer','header','address','tr','h1','h2','h3'):self.visible.append('\n')

def page_facts(html,name):
    p=ContactHTML();p.feed(html[:2_000_000])
    visible=''.join(p.visible).replace('\xa0',' ')
    # Read published text, never infer accounts or treat arbitrary IDs as phones.
    p.emails.extend(email_values(';'.join(re.findall(r'(?<![\w.+-])[A-Za-z0-9_.+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,63}(?![\w.-])',visible))))
    for line in visible.splitlines():
        labelled=re.search(r'^\s*(?:телефон|тел\.?|phone|telephone|звоните|позвонить)\s*[:：.]?\s*((?:\+?[\d(][\d ()\u2011\u2013\u2014.-]{5,38}\d))',line,re.I)
        if labelled:
            number=labelled[1].strip().replace('\u2011','-').replace('\u2013','-').replace('\u2014','-')
            if 10<=len(re.sub(r'\D','',number))<=15:p.phones.append(number)
    out={'phone':'; '.join(dict.fromkeys(p.phones))[:100],
        'parser_data':{'email':'; '.join(dict.fromkeys(p.emails))[:1000],'contacts':p.links,'phones':phone_values(p.phones)}}
    def key(s):return re.sub(r'[^\w]','',str(s).casefold())
    def walk(v,depth=0):
        if depth>10:return
        if isinstance(v,list):
            for x in v[:100]:walk(x,depth+1)
        if not isinstance(v,dict):return
        if key(v.get('name',''))==key(name) and key(name):
            emails=email_values(v.get('email',''))
            if emails:out['parser_data']=merge_contact_data(out['parser_data'],{'email':'; '.join(emails)})
            same=v.get('sameAs',[])
            for raw in (same if isinstance(same,list) else [same])[:40]:
                for kind in DOMAINS:
                    link=social_link(kind,raw)
                    if link and link not in out['parser_data']['contacts'] and len(out['parser_data']['contacts'])<40:out['parser_data']['contacts'].append(link)
            tel=clean(v.get('telephone'),100)
            if phone_values(tel):
                out['phone']=out['phone'] or tel
                out['parser_data']=merge_contact_data(out['parser_data'],{'phones':phone_values(tel)})
            a=v.get('address')
            if isinstance(a,dict):
                out['address']=clean(a.get('streetAddress'),500)
                country=a.get('addressCountry','')
                if isinstance(country,dict):country=country.get('name','')
                country=clean(country,120);out['country']=COUNTRIES.get(country.upper(),country)
        for k in ('@graph','mainEntity','department'):walk(v.get(k),depth+1)
    for b in p.blocks[:20]:
        try:walk(json.loads(b))
        except (ValueError,RecursionError):pass
    from .public_signals import detect
    out['parser_data']['public_signals']=detect(html)
    return out

def search_links(xml):
    """Extract URLs only; RSS titles and snippets are never stored as facts."""
    root=ElementTree.fromstring(xml[:500_000])
    return list(dict.fromkeys(link.text.strip() for link in root.findall('./channel/item/link')
                              if link.text and link.text.strip().startswith(('https://','http://'))))[:8]

def candidate_identity(html,name,city):
    """A search hit is only a candidate; require the business and locality on its own page."""
    visible=re.sub(r'<(script|style)\b[^>]*>.*?</\1>',' ',html[:500_000],flags=re.I|re.S)
    visible=re.sub(r'<[^>]+>',' ',visible).casefold().replace('ё','е')
    words=[x for x in re.findall(r'[a-zа-я0-9]{3,}',name.casefold().replace('ё','е')) if x not in ('ооо','ип','компания')]
    locality=city.casefold().replace('ё','е').strip()
    return bool(words and all(w in visible for w in words) and locality and locality in visible)

class FactEnricher:
    def __init__(self,store,fetcher_factory=PublicFetcher):
        self.store=store;self.fetcher_factory=fetcher_factory;self.lock=threading.RLock();self.stop=threading.Event();self.closed=False
        self.executor=ThreadPoolExecutor(max_workers=1,thread_name_prefix='company-facts')
        with store.connect() as db:
            db.executescript('CREATE TABLE IF NOT EXISTS fact_operations(id TEXT PRIMARY KEY,ids TEXT NOT NULL,job_id INTEGER NOT NULL); CREATE TABLE IF NOT EXISTS fact_cache(url TEXT PRIMARY KEY,payload TEXT NOT NULL,expires_at TEXT NOT NULL);')

    def state(self,cid):
        self.store.company(cid)
        with self.store.connect() as db:
            r=db.execute('SELECT job_id FROM fact_operations WHERE EXISTS(SELECT 1 FROM json_each(fact_operations.ids) WHERE value=?) ORDER BY rowid DESC LIMIT 1',(cid,)).fetchone()
        return {'job':self.store.job(r[0]) if r else None,'company':self.store.company(cid)}

    def start(self,payload):
        from .parser_workspace import operation_id
        if set(payload)!={'operation_id','ids','confirm_external_request'} or payload.get('confirm_external_request') is not True:raise ValueError('Подтвердите получение сведений из открытых источников')
        op=operation_id(payload['operation_id']);ids=payload['ids']
        if not isinstance(ids,list) or not 1<=len(ids)<=20 or any(type(i) is not int or i<1 for i in ids) or len(set(ids))!=len(ids):raise ValueError('Выберите до 20 разных компаний для одного дополнения')
        encoded=json.dumps(sorted(ids))
        with self.lock:
            if self.closed:raise ValueError('Программа закрывается')
            with self.store.connect() as db:
                db.execute('BEGIN IMMEDIATE')
                old=db.execute('SELECT * FROM fact_operations WHERE id=?',(op,)).fetchone()
                if old:
                    if old['ids']!=encoded:raise ValueError('ID дополнения уже использован с другим выбором')
                    return {'job_id':old['job_id'],'replayed':True}
                if db.execute("SELECT 1 FROM jobs WHERE kind='facts-enrichment' AND status IN ('queued','running','stopping')").fetchone():raise ValueError('Дополнение уже выполняется. Дождитесь завершения или остановите его')
                for cid in ids:
                    row=db.execute('SELECT payload FROM companies WHERE id=?',(cid,)).fetchone()
                    if not row:raise LookupError('Компания не найдена')
                    if json.loads(row[0]).get('is_demo'):raise ValueError('DEMO не дополняется из внешних источников')
                ts=stamp();details={'ids':ids,'operation_id':op,'processed':0,'total':len(ids),'results':[],'events':['Дополнение принято'],'external_network_requested':False,'cost':0}
                job=db.execute('INSERT INTO jobs(kind,title,status,payload,created_at,updated_at) VALUES (?,?,?,?,?,?)',('facts-enrichment','Дополнение сведений компаний','queued',json.dumps(details,ensure_ascii=False),ts,ts)).lastrowid
                db.execute('INSERT INTO fact_operations VALUES (?,?,?)',(op,encoded,job))
            self.stop.clear();self.executor.submit(self.work,job,ids,details)
        return {'job_id':job,'replayed':False}

    def cancel(self,job):
        with self.lock:
            with self.store.connect() as db:
                db.execute('BEGIN IMMEDIATE');r=db.execute('SELECT kind,status FROM jobs WHERE id=?',(job,)).fetchone()
                if not r or r['kind']!='facts-enrichment':raise LookupError('Дополнение не найдено')
                if r['status'] not in ('queued','running','stopping'):return {'status':r['status']}
                self.stop.set();db.execute("UPDATE jobs SET status='stopping',updated_at=? WHERE id=?",(stamp(),job))
        return {'status':'stopping'}

    def fetch(self,url,fetcher,details):
        with self.store.connect() as db:
            cached=db.execute('SELECT payload FROM fact_cache WHERE url=? AND expires_at>?',(url,stamp())).fetchone()
        if cached:return json.loads(cached[0])
        if self.stop.wait(1.1):raise InterruptedError()
        details['external_network_requested']=True
        # Every redirect is independently SSRF checked, max 2. No cookies/JS/auth.
        original=url
        for _ in range(3):
            if self.stop.is_set():raise InterruptedError()
            status,headers,body=fetcher.fetch(url,headers={'User-Agent':'LeadHunter/0.41.2 (+https://github.com/vladburletov31-oss/project-efanova)','Accept':'application/json,text/html'})
            if status in (301,302,303,307,308):
                location=headers.get('location','')
                if not location:raise ValueError('Источник вернул перенаправление без адреса')
                next_url=urljoin(url,location)
                # Do not follow a public page into login/captcha or a downgrade.
                if any(x in next_url.lower() for x in ('captcha','/login','/auth','/signin')) or url.startswith('https:') and not next_url.startswith('https:'):raise ValueError('Страница требует вход или проверку; обход не выполнялся')
                url=next_url;continue
            if status!=200:raise ValueError('Источник вернул HTTP '+str(status))
            content=headers.get('content-type','').lower()
            if 'json' in content:
                value={'kind':'json','value':json.loads(body)}
            elif 'xml' in content and urlsplit(url).hostname=='www.bing.com':
                value={'kind':'xml','value':body.decode('utf-8',errors='replace')}
            elif 'html' in content:
                value={'kind':'html','value':decode_page(body,content)}
            else:raise ValueError('Неподдерживаемый формат источника')
            value['url']=url;value['fetched_at']=stamp()
            with self.store.connect() as db:
                expiry=(datetime.now(timezone.utc)+timedelta(hours=24)).isoformat(timespec='seconds')
                encoded=json.dumps(value,ensure_ascii=False)
                if value['kind']=='json' and len(encoded.encode('utf-8'))<=600_000:
                    db.execute('INSERT OR REPLACE INTO fact_cache VALUES (?,?,?)',(original,encoded,expiry))
                db.execute('DELETE FROM fact_cache WHERE expires_at<=?',(stamp(),))
                db.execute('DELETE FROM fact_cache WHERE rowid NOT IN (SELECT rowid FROM fact_cache ORDER BY rowid DESC LIMIT 24)')
            return value
        raise ValueError('Слишком много перенаправлений')

    def collect(self,c,details):
        from .parser_workspace import CITIES
        fetcher=self.fetcher_factory(max_requests=8,max_bytes=5_000_000,seconds=45)
        updates=[];issues=[];ts=stamp();url=(c.get('parser_source') or {}).get('url','')
        point=c.get('coordinates');fresh=copy.deepcopy(c)
        def add(f,source,method,fetched_at=None):
            updates.append({'fields':f,'url':source,'method':method,'fetched_at':fetched_at or ts})
            for k in FIELDS:
                if not fresh.get(k) and f.get(k):fresh[k]=f[k]
            fresh['parser_data']=merge_contact_data(fresh.get('parser_data') or {},f.get('parser_data',{}))
        match=re.fullmatch(r'https://www\.openstreetmap\.org/(node|way|relation)/([1-9][0-9]{0,15})',url)
        if match and not details.get('site_only'):
            try:
                result=self.fetch('https://api.openstreetmap.org/api/0.6/'+match[1]+'/'+match[2]+'.json',fetcher,details)
                elements=result['value'].get('elements',[])
                element=next((e for e in elements if str(e.get('id'))==match[2] and e.get('type')==match[1]),None)
                if element:
                    add(tag_facts(element.get('tags',{})),url,'Теги исходного объекта OSM',result.get('fetched_at'))
                    if element.get('type')=='node':point={k:element[k] for k in ('lat','lon')}
            except InterruptedError:raise
            except Exception as e:issues.append(str(e) if isinstance(e,(ValueError,NetworkDenied)) else 'Исходный объект OSM недоступен')
        gis=bool(re.fullmatch(r'https://2gis\.ru/firm/[1-9][0-9]{0,19}',url))
        crosscheck=gis and not details.get('site_only') and details.get('crosscheck_osm',True)
        targeted=details.get('first_site_only') and classify(fresh)['presence'] in ('SITE_CANDIDATE','OWN_SITE_VERIFIED')
        if crosscheck and not targeted and not point:details['crosscheck_status']='no_coordinates'
        if crosscheck and not targeted and point:
            try:
                lat,lon=point['lat'],point['lon']
                if not all(type(v) in (int,float) and math.isfinite(v) for v in (lat,lon)) or abs(lat)>85 or abs(lon)>179.99:raise ValueError('Координаты вне поддерживаемой области дополнения')
                # A small public OSM map around the given point, never a name search across a city.
                map_url=f'https://api.openstreetmap.org/api/0.6/map.json?bbox={lon-.001:.6f},{lat-.001:.6f},{lon+.001:.6f},{lat+.001:.6f}'
                result=self.fetch(map_url,fetcher,details)
                found=matching_osm_business(result['value'].get('elements',[]),c['name'],point,include_without_contacts=True)
                details['crosscheck_status']='matched' if found else 'no_match'
                if found:
                    add(found[0],found[1],'Контакты одного совпавшего по названию и месту объекта OSM; принадлежность требует проверки',result.get('fetched_at'))
                else:issues.append('В открытых данных OSM не найдено однозначного совпадения с контактами')
            except InterruptedError:raise
            except Exception as e:
                details['crosscheck_status']='unavailable'
                issues.append(str(e) if isinstance(e,(ValueError,NetworkDenied)) else 'Локальные объекты OSM недоступны')
        context=country_context(c['city'],point)
        if not fresh.get('country') and context:add({'country':context},url,'Контекст выбранного центра поиска, не тег организации')
        if not fresh.get('address') and point and match and not details.get('site_only'):
            try:
                lat,lon=point['lat'],point['lon']
                if not all(type(x) in (float,int) and math.isfinite(x) for x in (lat,lon)) or abs(lat)>85 or abs(lon)>179.99:raise ValueError('Координаты вне поддерживаемой области дополнения')
                # One small local map, not an entire city or reverse-geocoding grid.
                south=math.floor(lat*1000)/1000-.001;north=south+.003
                west=math.floor(lon*1000)/1000-.002;east=west+.005
                map_url=f'https://api.openstreetmap.org/api/0.6/map.json?bbox={west:.6f},{south:.6f},{east:.6f},{north:.6f}'
                result=self.fetch(map_url,fetcher,details)
                found=building_facts(result['value'].get('elements',[]),point)
                if found:add(found[0],found[1],'Адрес здания, геометрически содержащего точку организации; помещение не подтверждено',result.get('fetched_at'))
                else:issues.append('Адресное здание, однозначно содержащее точку, не найдено')
            except InterruptedError:raise
            except Exception as e:issues.append(str(e) if isinstance(e,(ValueError,NetworkDenied)) else 'Адресные объекты OSM недоступны')
        # No documented web-search provider has been authorized for this pilot.
        # Places is not a general page-search API; inspect only explicit links.
        discovered_site=''
        if not fresh.get('website'):
            if not details.get('discover_site'):
                issues.append('В связанных источниках адрес сайта не получен.')
        # Only linked pages; no guessed domains from the business name.
        links=[fresh.get('website','')]+[l.get('url','') for l in fresh.get('parser_data',{}).get('contacts',[]) if l.get('kind') in DOMAINS]
        for page in ([] if targeted else list(dict.fromkeys(x for x in links if x and x!=discovered_site))[:2]):
            try:
                result=self.fetch(page,fetcher,details)
                if result['kind']=='html':add(page_facts(result['value'],c['name']),result['url'],'Явные контакты связанной страницы; принадлежность не подтверждена',result.get('fetched_at'))
            except InterruptedError:raise
            except Exception as e:issues.append(str(e) if isinstance(e,(ValueError,NetworkDenied)) else 'Связанная страница недоступна')
        return updates,issues

    def apply(self,cid,updates,issues,expected_contacts=None):
        added=[]
        with self.lock:
            if self.stop.is_set():raise InterruptedError()
            with self.store.connect() as db:
                db.execute('BEGIN IMMEDIATE');row=db.execute('SELECT payload FROM companies WHERE id=?',(cid,)).fetchone()
                if not row:raise LookupError('Компания больше не доступна')
                c=json.loads(row[0]);sources=c.setdefault('fact_sources',{})
                contacts_changed=expected_contacts is not None and contact_revision(c)!=expected_contacts
                if contacts_changed:issues=[*issues,'Контакты изменены во время проверки; новые контактные сведения не применены']
                for update in updates:
                    for key,value in update['fields'].items():
                        if contacts_changed and key in ('phone','website'):continue
                        if key in FIELDS and value and not c.get(key):c[key]=value;added.append(key);sources[key]={k:v for k,v in update.items() if k!='fields'}
                        if key=='parser_data':
                            target=c.setdefault('parser_data',{})
                            allowed={k:v for k,v in value.items() if not contacts_changed or k not in ('contacts','email','phones')}
                            merged=merge_contact_data(target,allowed)
                            evidence={a:b for a,b in update.items() if a!='fields'}
                            before={'parser_data':target,'country':c.get('country','')}
                            after={'parser_data':merged,'country':c.get('country','')}
                            old_urls={item['url'] for item in contact_methods(before)}
                            for item in contact_methods(after):
                                if item['url'] not in old_urls:sources['contact:'+item['url']]=evidence
                            for k,v in merged.items():
                                if v and target.get(k)!=v:
                                    if 'parser_data.'+k not in added:added.append('parser_data.'+k)
                                    sources.setdefault('parser_data.'+k,evidence)
                            c['parser_data']=merged
                c['fact_check']={'checked_at':stamp(),'added':list(dict.fromkeys(added)),'issues':issues[:8]}
                c.update(classify(c))
                # Stable identity key: enrichment must not turn an existing lead into a duplicate.
                db.execute('UPDATE companies SET payload=?,updated_at=? WHERE id=?',(json.dumps(c,ensure_ascii=False,sort_keys=True),stamp(),cid))
        return added

    def work(self,job,ids,details):
        final='completed'
        try:
            for cid in ids:
                if self.stop.is_set():raise InterruptedError()
                details['events']=['Дополняем компанию '+str(cid)];self.store.finish_job(job,'running',details)
                try:
                    c=self.store.company(cid);expected=contact_revision(c);updates,issues=self.collect(c,details);added=self.apply(cid,updates,issues,expected)
                    details['results'].append({'company_id':cid,'added':added,'issues':issues})
                except InterruptedError:raise
                except Exception:
                    details['results'].append({'company_id':cid,'added':[],'issues':['Дополнение не завершено; прежние сведения сохранены']})
                details['processed']+=1
            if any(r['issues'] for r in details['results']):details['events']=['Дополнение завершено. Доступные поля сохранены; недоступные сведения отмечены в карточках.']
            else:details['events']=['Доступные сведения сохранены']
        except InterruptedError:final='cancelled';details['events']=['Дополнение остановлено. Уже сохранённые сведения доступны.']
        except Exception:final='failed';details['events']=['Дополнение не завершено; прежние сведения сохранены']
        finally:
            with self.lock:
                if self.stop.is_set():final='cancelled'
                self.store.finish_job(job,final,details)

    def close(self):
        with self.lock:self.closed=True;self.stop.set()
        self.executor.shutdown(wait=True)
