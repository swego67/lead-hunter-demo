"""Bounded contact enrichment of search previews; never creates CRM records."""
import copy
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit, urldefrag
from urllib.robotparser import RobotFileParser

from .company_facts import FactEnricher, FIELDS, page_facts, stamp, candidate_identity
from .contacts import contact_methods, merge_contact_data
from .domain import classify, stamp_site_evidence


def merge_facts(company, updates, issues, *, crosscheck_status=None):
    """Add explicit facts and per-contact evidence without replacing source facts."""
    c=copy.deepcopy(company);sources=c.setdefault('fact_sources',{});added=[]
    for update in updates:
        evidence={k:v for k,v in update.items() if k!='fields'}
        before={item['url'] for item in contact_methods(c)}
        for key,value in update['fields'].items():
            standalone_from_osm=(key=='website' and value and update['url'].startswith('https://www.openstreetmap.org/')
                                 and classify({'website':value})['presence']=='SITE_CANDIDATE'
                                 and classify(c)['presence'] in ('SOCIAL_ONLY_OBSERVED','SERVICE_PAGE_OBSERVED'))
            if key in FIELDS and value and (not c.get(key) or standalone_from_osm):
                if standalone_from_osm:
                    old_links=[{'kind':m['kind'],'url':m['url']} for m in contact_methods(c) if m['kind'] not in ('phone','email','website')]
                    c['parser_data']=merge_contact_data(c.get('parser_data') or {},{'contacts':old_links})
                c[key]=value;sources[key]=evidence;added.append(key)
            elif key=='parser_data':
                previous=c.get(key) or {};merged=merge_contact_data(previous,value)
                for field,v in merged.items():
                    if v and previous.get(field)!=v:
                        added.append('parser_data.'+field)
                        sources.setdefault('parser_data.'+field,evidence)
                c[key]=merged
        for item in contact_methods(c):
            if item['url'] not in before:sources['contact:'+item['url']]=evidence
    c['fact_check']={'checked_at':stamp(),'added':list(dict.fromkeys(added)),'issues':issues[:8]}
    stamp_site_evidence(c,crosscheck_status)
    c.update(classify(c))
    return c


class ContactPages(HTMLParser):
    def __init__(self,base):super().__init__();self.base=base;self.links=[]
    def handle_starttag(self,tag,attrs):
        if tag!='a':return
        raw=dict(attrs).get('href','')
        url=urldefrag(urljoin(self.base,raw))[0];p=urlsplit(url);base=urlsplit(self.base)
        if (p.scheme,p.netloc)!=(base.scheme,base.netloc) or p.query or p.username:return
        if any(word in p.path.casefold() for word in ('contact','kontakt','контакт','about','filial')):
            if url not in self.links:self.links.append(url)


class CandidateCrawler(FactEnricher):
    def __init__(self,store,stop,fetcher_factory=None):
        # Reuse bounded fact extraction/cache, but not the manual enrichment queue.
        self.store=store;self.stop=stop
        if fetcher_factory is None:
            from .outbound import PublicFetcher
            fetcher_factory=PublicFetcher
        def create(**kwargs):
            self.transport=fetcher_factory(**kwargs)
            return self.transport
        self.fetcher_factory=create;self.robots={};self.pages=[]

    def check_robots(self,url,fetcher,details):
        p=urlsplit(url);origin=p.scheme+'://'+p.netloc
        if origin not in self.robots:
            if self.stop.wait(1.1):raise InterruptedError()
            details['external_network_requested']=True
            status,headers,body=fetcher.fetch(origin+'/robots.txt',headers={'User-Agent':'LeadHunter/0.41.2','Accept':'text/plain'})
            if status in (404,410):self.robots[origin]=None
            elif status==200:
                if len(body)>500_000:raise ValueError('robots.txt превышает лимит; обход не выполнялся')
                robot=RobotFileParser();robot.parse(body.decode('utf-8',errors='replace').splitlines());self.robots[origin]=robot
            else:raise ValueError('Не удалось проверить robots.txt (HTTP '+str(status)+'); сайт не запрашивался')
        robot=self.robots[origin]
        if robot is not None and not robot.can_fetch('LeadHunter',url):
            if p.hostname=='www.bing.com':
                raise ValueError('Bing запрещает автоматический поиск сайта. Сайт компании ещё не проверен; укажите его адрес для проверки контактов.')
            raise ValueError('Сайт '+(p.hostname or '')+' запрещает проверку этой страницы в robots.txt; контакты на ней не проверены')
        delay=robot.crawl_delay('LeadHunter') if robot else None
        if delay and delay>10:raise ValueError('Задержка robots.txt превышает бюджет проверки')
        if delay and self.stop.wait(delay):raise InterruptedError()

    def fetch(self,url,fetcher,details):
        # The OSM API has its own bounded API policy; web pages use robots.
        owner=self
        class CheckedFetcher:
            def fetch(self,target,headers):
                if urlsplit(target).hostname!='api.openstreetmap.org':owner.check_robots(target,fetcher,details)
                return fetcher.fetch(target,headers=headers)
        result=super().fetch(url,CheckedFetcher(),details)
        if result['kind']=='html':self.pages.append(result)
        return result

    def collect(self,company,details):
        self.pages=[];details['discover_site']=True
        updates,issues=super().collect(company,details)
        visited={p['url'] for p in self.pages};links=[]
        known={urlsplit(company.get('website','')).netloc}
        known.update(urlsplit(u['fields'].get('website','')).netloc for u in updates)
        for page in list(self.pages):
            if urlsplit(page['url']).netloc not in known and not candidate_identity(page['value'],company['name'],company['city']):continue
            parser=ContactPages(page['url']);parser.feed(page['value'][:500_000])
            links.extend(parser.links)
        for url in list(dict.fromkeys(links))[:2]:
            if url in visited:continue
            if self.stop.is_set():raise InterruptedError()
            try:
                page=self.fetch(url,self.transport,details)
                # A redirected contact page must remain on the same origin.
                if urlsplit(page['url']).netloc!=urlsplit(url).netloc:
                    issues.append('Контактная страница перенаправила на другой сайт; сведения не приняты');continue
                if page['kind']=='html':
                    facts=page_facts(page['value'],company['name'])
                    if not any((facts.get('phone'),facts['parser_data'].get('email'),facts['parser_data'].get('contacts'))):continue
                    facts['website']=url
                    updates.append({'fields':facts,
                    'url':page['url'],'method':'Явные контакты связанной страницы сайта; принадлежность требует проверки',
                    'fetched_at':page['fetched_at']})
            except InterruptedError:raise
            except Exception as exc:
                issues.append(str(exc) if isinstance(exc,ValueError) else 'Контактная страница недоступна')
        return updates,issues
