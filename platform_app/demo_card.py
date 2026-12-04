"""Local, private share-card projection of one confirmed external demo revision."""
from functools import lru_cache
from html import escape
import base64
import hashlib
import io
import json

import segno

from .external_demos import public_demo_url
from .publications import PublicationConflict, positive


@lru_cache(maxsize=32)
def qr_for(url):
    if len(url.encode('utf-8'))>1800:
        raise ValueError('Адрес слишком длинный для QR-карточки. Укажите короткий постоянный адрес у своего хостинга.')
    qr=segno.make_qr(url,error='m',encoding='utf-8',eci=True,boost_error=False)
    stream=io.BytesIO();qr.save(stream,kind='png',scale=6,border=4,dark='#000',light='#fff')
    return stream.getvalue(),len(qr.matrix)+8


def demo_card(store,cid,revision):
    if not positive(cid):raise ValueError('Укажите компанию')
    if not positive(revision):raise ValueError('Укажите ревизию сохранённого внешнего адреса')
    with store.connect() as db:
        db.execute('BEGIN')
        if not db.execute('SELECT id FROM companies WHERE id=?',(cid,)).fetchone():raise LookupError('Компания не найдена')
        head=db.execute('SELECT * FROM external_demo_heads WHERE company_id=?',(cid,)).fetchone()
        life=db.execute('SELECT lifecycle FROM company_workspace WHERE company_id=?',(cid,)).fetchone()
        if not head or not head['url'] or life and life[0]!='active':
            raise PublicationConflict('Внешний адрес недоступен. Перечитайте состояние демо.')
        if head['revision']!=revision:
            raise PublicationConflict('Внешний адрес изменился. Перечитайте его перед созданием карточки.')
        version=db.execute('SELECT payload,html FROM demo_versions WHERE company_id=? AND version=?',(cid,head['version'])).fetchone()
        if not version or hashlib.sha256(version['html'].encode('utf-8')).hexdigest()!=head['html_sha256']:
            raise PublicationConflict('Не удалось подтвердить сохранённую версию демо. Карточка не создана.')
        saved=json.loads(version['payload']);company=saved['company'];config=saved['config']
        url=public_demo_url(head['url'])
        card={'company_id':cid,'external_revision':revision,'url':url,'version':head['version'],
              'html_sha256':head['html_sha256'],'confirmed_at':head['confirmed_at'],
              'company':{'name':company['name'],'city':company.get('city','')},'title':config['title']}
    png,modules=qr_for(url)
    return {**card,'qr_png':'data:image/png;base64,'+base64.b64encode(png).decode('ascii'),'qr_modules':modules}


def card_html(card):
    name=escape(card['company']['name']);city=escape(card['company']['city']);title=escape(card['title'])
    url=escape(card['url'],quote=True);png=card['qr_png'];version=card['version'];revision=card['external_revision']
    # Only this server-generated PNG may enter img-src. No arbitrary HTML/assets.
    if not png.startswith('data:image/png;base64,'):raise ValueError('QR не создан')
    mm=max(50,min(90,card['qr_modules']*.5))
    return f'''<!doctype html><html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Демо для {name}</title><style>
*{{box-sizing:border-box}}body{{margin:0;background:#edf3f1;color:#142c32;font:16px/1.6 system-ui,sans-serif}}
main{{max-width:760px;margin:36px auto;padding:44px;background:#fff;border:1px solid #cfddd7;border-radius:24px}}
.eyebrow{{letter-spacing:.14em;font-size:12px;text-transform:uppercase;color:#366c5e}}h1{{font-size:34px;line-height:1.2;overflow-wrap:anywhere}}
h2{{font-size:21px;overflow-wrap:anywhere}}.qr{{display:block;width:{mm}mm;max-width:100%;height:auto;margin:26px auto;image-rendering:pixelated}}
.url{{display:block;overflow-wrap:anywhere;font-size:15px;color:#126b5a}}.note{{font-size:12px;color:#506a63}}.screen{{text-align:center;font-size:13px}}
@page{{size:A4;margin:16mm}}@media print{{body{{background:white}}main{{max-width:none;border:0;margin:0;padding:0;border-radius:0}}.screen{{display:none}}a{{text-decoration:none}}.qr{{break-inside:avoid}}}}
</style></head><body><main><p class="eyebrow">Lead Hunter · Демо для обсуждения</p>
<h1>{name}</h1><p>{city}</p><h2>{title}</h2><img class="qr" src="{png}" alt="QR-код внешнего адреса демо">
<a class="url" href="{url}">{url}</a><p class="note">Версия {version} · адрес, подтверждённый пользователем. Ревизия {revision}.</p>
<p class="note">Это демонстрация возможного сайта. QR содержит указанный адрес; доступность внешней копии отдельно не проверялась.
Изменение или удаление адреса в Lead Hunter не отзывает уже напечатанные карточки.</p>
<p class="screen">Для печати в браузере используйте Ctrl+P. На телефоне отсканируйте QR камерой.</p></main></body></html>'''
