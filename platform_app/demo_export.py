"""Portable static site from one immutable demo version; no hosting account/API."""
import hashlib
import io
import json
import zipfile

HEADERS='''/*
  Content-Security-Policy: default-src 'none'; img-src data:; style-src 'unsafe-inline'; font-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'
  X-Content-Type-Options: nosniff
  Referrer-Policy: no-referrer
  X-Robots-Tag: noindex, nofollow
  Cache-Control: no-store
'''

GUIDE='''LEAD HUNTER — ВЫГРУЗКА ДЕМО

index.html — точная сохранённая версия, с фотографиями внутри файла.
_headers — защитные HTTP-заголовки для площадок, поддерживающих этот формат.
site-manifest.json — версия, размер и SHA256 HTML для сверки файла.

Перед размещением откройте index.html и проверьте содержание, контакты и права
на все материалы. В макете остаётся маркировка неофициальной демонстрации.
Заявки, оплата и бронирование не подключены. Здесь нет базы, истории работы,
внутренних заметок или API-ключей. Скачивание не публикует сайт.

Как разместить:
1. Создайте аккаунт у выбранного провайдера и проверьте условия/квоты тарифа.
2. Для Netlify manual deploy распакуйте ZIP и загрузите эту папку с index.html
   через https://app.netlify.com/drop (или раздел Deploys вашего проекта).
3. Для Cloudflare Pages Direct Upload загрузите папку/ZIP через панель.
   https://developers.cloudflare.com/pages/get-started/direct-upload/
4. Откройте полученную HTTPS-ссылку на другом устройстве и без своего VPN.
   Проверьте доступность именно для ваших получателей. Затем передайте ссылку
   вручную; Lead Hunter не проверяет владельца хостинга и не отправляет сообщения.

Vercel также может обслуживать статический сайт, но Hobby разрешён только для
личного некоммерческого использования: https://vercel.com/docs/plans/hobby
У Netlify и Cloudflare есть бесплатные варианты со своими квотами/условиями.
Доступность Cloudflare из России может быть ограничена провайдерами.

Публичный сайт — отдельная копия. Отключение/истечение локальной ссылки,
архивирование компании или новая версия в Lead Hunter НЕ удаляют эту копию.
Обновление/удаление делайте в панели провайдера. Полученные посетителями копии
отозвать невозможно. Домен и сервер Lead Hunter этим архивом не создаются.
'''


def static_package(store,cid,version):
    if type(version) is not int or version<1:raise ValueError('Выберите сохранённую версию демо')
    content=store.demo_html(cid,version).encode('utf-8')
    if len(content)>10_000_000:raise ValueError('Демо слишком велико для переносной выгрузки')
    manifest={'format':'lead-hunter-static-demo','format_version':1,'demo_version':version,
        'html_sha256':hashlib.sha256(content).hexdigest(),'html_bytes':len(content),
        'published':False,'local_expiry_applies':False}
    output=io.BytesIO()
    with zipfile.ZipFile(output,'w',compression=zipfile.ZIP_DEFLATED) as archive:
        for name,data in [('index.html',content),('_headers',HEADERS.encode()),
            ('site-manifest.json',json.dumps(manifest,ensure_ascii=False,indent=2).encode()),('DEPLOYMENT.txt',GUIDE.encode('utf-8'))]:
            archive.writestr(name,data)
    return output.getvalue()
