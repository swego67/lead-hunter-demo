"""Optional, bounded legacy browser collector. No API keys or CAPTCHA bypass."""
import re
import json
import time
import math
from urllib.parse import urlsplit
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from app.collectors.twogis import TwoGisCollector
from app.collectors.base import CollectorBlocked,CollectorNoResults,CollectorUnrecognizedResults,CollectorTransientError
from app.config import Settings
from .contacts import email_values
from .company_facts import page_facts,ContactHTML


class BrowserSearchError(ValueError):pass


def structured_contacts(html,name):
    # The directory shell can contain its own support email/social links.
    # Only named organization JSON-LD may supplement legacy card fields.
    parser=ContactHTML();parser.feed(html[:2_000_000])
    structured=''.join('<script type="application/ld+json">'+block+'</script>' for block in parser.blocks[:20])
    return page_facts(structured,name)


def structured_point(html,name):
    """Use GeoCoordinates only on the organization identified on this card."""
    parser=ContactHTML()
    parser.feed(html[:2_000_000])
    points=set()
    wanted=name.strip().casefold()

    def visit(value,depth=0):
        if depth>12:return
        if isinstance(value,list):
            for item in value[:100]:visit(item,depth+1)
        elif isinstance(value,dict):
            geo=value.get('geo')
            if wanted and str(value.get('name','')).strip().casefold()==wanted and isinstance(geo,dict):
                try:
                    lat=float(geo['latitude']);lon=float(geo['longitude'])
                    if math.isfinite(lat) and math.isfinite(lon) and abs(lat)<=90 and abs(lon)<=180:
                        points.add((lat,lon))
                except (KeyError,ValueError,TypeError):pass
            for item in value.values():
                if isinstance(item,(dict,list)):visit(item,depth+1)
    for block in parser.blocks[:20]:
        try:visit(json.loads(block))
        except (ValueError,RecursionError):pass
    if len(points)==1:
        lat,lon=points.pop()
        return {'lat':lat,'lon':lon}
    return None


def structured_reviews(html, name):
    """Only a matching organization's JSON-LD may supply a map rating."""
    parser=ContactHTML();parser.feed(html[:2_000_000])
    def visit(value):
        if isinstance(value,list):
            for child in value:
                found=visit(child)
                if found:return found
        if isinstance(value,dict):
            if str(value.get('name','')).strip().casefold()==name.strip().casefold():
                rating=value.get('aggregateRating')
                if isinstance(rating,dict):
                    try:
                        score=float(rating['ratingValue'])
                        count=rating.get('reviewCount',rating.get('ratingCount'))
                        if 0<=score<=5:return score,int(count) if count is not None and int(count)>=0 else None
                    except (ValueError,TypeError,KeyError,OverflowError):pass
            for child in value.values():
                if isinstance(child,(dict,list)):
                    found=visit(child)
                    if found:return found
        return None
    for block in parser.blocks[:20]:
        try:
            found=visit(json.loads(block))
            if found:return found
        except (ValueError,TypeError):pass
    return None


def visible_reviews(name,title,content,labels=()):
    """Use only the rendered detail of the exact company, never nearby results."""
    normalize=lambda x:re.sub(r'\s+',' ',str(x or '')).strip().casefold()
    if not name or normalize(name)!=normalize(title):return None
    body='\n'.join([str(x) for x in labels[:40]]+[content[:20000]])
    # Prefer textual reviews; a map may separately show rating-only votes.
    count=re.search(r'(\d[\d \u00a0\u202f]{0,12})\s*(?:отзыв(?:ов|а)?|reviews?)\b',body,re.I)
    votes=re.search(r'(\d[\d \u00a0\u202f]{0,12})\s*(?:оцен(?:ок|ки|ка)|ratings?)\b',body,re.I)
    score=re.search(r'(?:рейтинг|rating)\s*[:—]?\s*([0-5][.,]\d)(?!\d)',body,re.I)
    if not score and (count or votes):score=re.search(r'(?:^|\n)\s*([0-5][.,]\d)\s*(?:\n|$)',body)
    if not score:return None
    number=float(score[1].replace(',','.'))
    if not 0<=number<=5:return None
    matched=count or votes
    total=int(re.sub(r'\D','',matched[1])) if matched else None
    return {'rating':number,'reviews_count':total if count else None,'ratings_count':total if not count else (int(re.sub(r'\D','',votes[1])) if votes else None)}


def structured_review_date(markup,name):
    from datetime import datetime,timezone
    parser=ContactHTML();parser.feed(markup[:2_000_000]);dates=[]
    def visit(value):
        if isinstance(value,list):
            for v in value[:100]:visit(v)
        elif isinstance(value,dict):
            if str(value.get('name','')).strip().casefold()==name.strip().casefold():
                reviews=value.get('review',[]);reviews=reviews if isinstance(reviews,list) else [reviews]
                for review in reviews[:100]:
                    if not isinstance(review,dict):continue
                    try:
                        date=datetime.fromisoformat(str(review.get('datePublished','')).replace('Z','+00:00'))
                        if date.tzinfo is None:date=date.replace(tzinfo=timezone.utc)
                        if date<=datetime.now(timezone.utc):dates.append(date)
                    except (ValueError,TypeError):pass
            for child in value.values():
                if isinstance(child,(list,dict)):visit(child)
    for block in parser.blocks[:20]:
        try:visit(json.loads(block))
        except (ValueError,TypeError):pass
    return max(dates).isoformat() if dates else None


def wait_for_manual(page,stop,check,on_wait=None,seconds=180,portal=None):
    """Only a person may complete the challenge in this same visible session."""
    deadline=time.monotonic()+seconds
    if on_wait:on_wait(True)
    try:
        if portal:portal.begin()
        else:page.bring_to_front()
        while time.monotonic()<deadline:
            if stop.is_set():raise InterruptedError()
            if time.monotonic()>deadline:raise BrowserSearchError('Достигнут предел времени браузерного источника (180 секунд). Сохранённые карточки доступны; охват частичный.')
            if page.is_closed():raise BrowserSearchError('Окно ручной проверки закрыто; полученные карточки сохранены')
            host=urlsplit(page.url).hostname
            if host not in ('2gis.ru','captcha.2gis.ru'):raise BrowserSearchError('Окно проверки покинуло сайт 2ГИС; сбор остановлен')
            if portal:portal.pump(page)
            try:check(page);return
            except CollectorBlocked as exc:
                if exc.reason!='captcha':raise
            page.wait_for_timeout(250)
        raise BrowserSearchError('Время ручной проверки CAPTCHA истекло (3 минуты). Уже полученные карточки сохранены.')
    finally:
        if portal:portal.clear()
        if on_wait:on_wait(False)


def fetch(city,category,count,stop,on_item=None,known_ids=None,visible=False,on_wait=None,portal=None):
    deadline=time.monotonic()+180
    class Collector(TwoGisCollector):
        def _check_block(self,page):
            try:super()._check_block(page)
            except CollectorBlocked as exc:
                if not visible or exc.reason!='captcha':raise
                wait_for_manual(page,stop,super()._check_block,on_wait,portal=portal)

        def _goto_with_retry(self,page,url):
            if stop.is_set():raise InterruptedError()
            if time.monotonic()>deadline:raise BrowserSearchError('Достигнут предел времени браузерного источника (180 секунд). Сохранённые карточки доступны; охват частичный.')
            p=urlsplit(url)
            if p.scheme!='https' or p.hostname!='2gis.ru':raise BrowserSearchError('Неожиданный адрес карточки 2ГИС; переход отменён')
            response=page.goto(url,wait_until='domcontentloaded',timeout=self.settings.timeout_ms)
            self.stats.update(network_requested=True,http_status=response.status if response else None,final_url=page.url)
            self._check_http_response(response,page)
            self._check_block(page)
            if '/search/' in urlsplit(page.url).path:
                try:page.locator("a[href*='/firm/']").first.wait_for(state='attached',timeout=5000)
                except PlaywrightTimeoutError:self._check_block(page)
            return response

        def _load_more(self,page,processed):
            if stop.is_set():raise InterruptedError()
            if time.monotonic()>deadline:raise BrowserSearchError('Достигнут предел времени браузерного источника (180 секунд). Сохранённые карточки доступны; охват частичный.')
            return super()._load_more(page,processed)

        def _extract_detail(self,page,item):
            if stop.is_set():raise InterruptedError()
            if time.monotonic()>deadline:raise BrowserSearchError('Достигнут предел времени браузерного источника (180 секунд). Сохранённые карточки доступны; охват частичный.')
            item=super()._extract_detail(page,item)
            # Explicit rendered links only; never call internal card APIs.
            markup=page.content();facts=structured_contacts(markup,item.name or '')
            item._public_point=structured_point(markup,item.name or '')
            item._latest_review_at=structured_review_date(markup,item.name or '')
            item._public_contacts=facts['parser_data']
            reviews=structured_reviews(markup,item.name or '')
            if reviews:item.rating,item.reviews_count=reviews
            else:
                visible=page.evaluate(r"""name=>{
                    const clean=s=>(s||'').replace(/\s+/g,' ').trim().toLowerCase();
                    const heading=[...document.querySelectorAll('h1')].find(h=>clean(h.textContent)===clean(name));
                    if(!heading)return null;
                    const scope=heading.closest('main,[role="main"]')||heading.parentElement?.parentElement?.parentElement;
                    if(!scope)return null;
                    return {title:heading.textContent,text:(scope.innerText||'').slice(0,20000),labels:[...scope.querySelectorAll('[aria-label]')].map(e=>e.getAttribute('aria-label')).filter(Boolean).slice(0,40)};
                }""",item.name or '')
                if visible:
                    found=visible_reviews(item.name,visible['title'],visible['text'],visible['labels'])
                    if found:
                        item.rating=found['rating'];item.reviews_count=found['reviews_count'];item._ratings_count=found['ratings_count']
            if not item.phone:item.phone=facts['phone']
            return item

    slugs={'Санкт-Петербург':'spb','Нижний Новгород':'n_novgorod','Ростов-на-Дону':'rostov'}
    slug=slugs.get(city['name'],city.get('id',''))
    collector=Collector(Settings(timeout_ms=15000,request_delay=1.5,headless=bool(portal) or not visible,
                                  city_slugs={city['name']:slug} if slug and slug!='custom' else {}))
    results=[]
    try:
        for item in collector.collect(city['name'],category,min(count,200),known_keys={'2gis:id:'+str(i).split('/')[-1] for i in (known_ids or [])}):
            if stop.is_set():break
            if not re.fullmatch(r'[1-9][0-9]{0,19}',item.source_id or ''):continue
            results.append(item)
            if on_item:on_item(item)
    except InterruptedError:pass
    except CollectorNoResults:return results
    except CollectorBlocked as exc:raise BrowserSearchError('2ГИС остановил браузерный поиск: '+('CAPTCHA' if exc.reason=='captcha' else 'HTTP '+exc.reason.removeprefix('http_'))+'. Обход не выполнялся.') from exc
    except (CollectorUnrecognizedResults,CollectorTransientError) as exc:raise BrowserSearchError('Браузерный 2ГИС не отдал распознаваемые результаты; это не пустая выдача. '+str(exc)[:200]) from exc
    except BrowserSearchError:raise
    except Exception as exc:
        if not stop.is_set():raise BrowserSearchError('Не удалось выполнить браузерный поиск 2ГИС. Проверьте доступность сайта и установленный Chromium; это не означает отсутствия компаний.') from exc
    return results


def as_places(items):
    """Adapt to shared preview identity; keep browser provenance at the caller."""
    out=[]
    for item in items:
        data=getattr(item,'_public_contacts',{})
        contacts=[]
        for phone in [item.phone or '',*(data.get('phones') or [])]:
            if phone:contacts.append({'type':'phone','value':phone})
        for email in email_values(data.get('email','')):contacts.append({'type':'email','value':email})
        if item.website:contacts.append({'type':'website','value':item.website})
        for link in data.get('contacts',[]):contacts.append({'type':link['kind'],'value':link['url']})
        out.append({'id':item.source_id,'type':'branch','name':item.name,'address_name':item.address or '',
                    'point':getattr(item,'_public_point',None),'latest_review_at':getattr(item,'_latest_review_at',None),'reviews':{'general_rating':item.rating,'general_review_count':item.reviews_count,'general_rating_count':getattr(item,'_ratings_count',None)},**({'contact_groups':[{'contacts':contacts}]} if contacts else {})})
    return out
