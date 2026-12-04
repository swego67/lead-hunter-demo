"""Capture the real local UI, with synthetic records and no external network."""
import sys,threading,time,json,uuid
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from platform_app.server import create_server
from platform_app import location,weather
from playwright.sync_api import sync_playwright,expect
OUT=ROOT/'.runtime/v4-defense';(OUT/'screens').mkdir(parents=True,exist_ok=True)
location.fetch=lambda *a,**k:{'success':True,'city':'Краснодар','latitude':45.04,'longitude':38.98,'address':{'city':'Краснодар'},'results':[]}
weather.current_weather=lambda *a,**k:{'ok':False,'error':'Офлайн-демонстрация'}
server=create_server(OUT/'capture-workspace.sqlite3');thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
if not server.workspace.store.companies():
 server.workspace.import_records({'records':[{'name':name,'city':'Краснодар','category':'Веб-студия','address':'Учебный адрес','source_note':'Демонстрационные данные. Организация вымышлена.'} for name in ['Учебная студия «Контур»','Учебная мастерская','Учебный салон','Учебное ателье','Учебная кофейня','Учебный сервис']]})
server.workspace.store.preferences({'theme':'dark','service':'Разработка сайтов','monthly_budget':0})
cid=server.workspace.store.companies()[0]['id']
server.workspace.store.save_draft(cid,'Здравствуйте! Я начинающий веб-разработчик. Хотел бы уточнить, нужен ли вашей студии отдельный сайт. Могу обсудить задачу и подготовить вариант для просмотра. Это учебный черновик, он не отправлялся.')
base=server.workspace.base_url
try:
 with sync_playwright() as p:
  browser=p.chromium.launch();context=browser.new_context(viewport={'width':1440,'height':1000},reduced_motion='reduce')
  context.add_init_script("""document.addEventListener('DOMContentLoaded',()=>{const n=document.createElement('div');n.textContent='ДЕМОНСТРАЦИОННЫЕ ДАННЫЕ';n.style='position:fixed;right:16px;bottom:12px;z-index:2147483647;background:#f27a24;color:#17100a;font:700 13px Arial;padding:9px 14px;border-radius:8px;pointer-events:none';document.body.append(n)});""")
  blocked=[]
  context.route('**/*',lambda route:route.continue_() if route.request.url.startswith(base) else (blocked.append(route.request.url),route.abort())[-1])
  page=context.new_page();page.set_default_timeout(12000)
  for name,fragment,selector in [('overview','overview','.hunter-overview'),('companies','companies','.company-grid'),('pipeline','pipeline','.sales-board'),('settings','settings','.settings-section-nav')]:
   page.goto(base+'/react/#page='+fragment);page.locator(selector).wait_for();page.wait_for_timeout(500)
   if name=='settings':page.get_by_role('navigation',name='Разделы настроек').get_by_role('button',name='Оформление',exact=True).click()
   assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
   page.screenshot(path=str(OUT/'screens'/f'{name}.png'))
  page.goto(base+f'/react/#page=companies&company={cid}&tab=message');page.get_by_label('Черновик',exact=True).wait_for();page.wait_for_timeout(400);page.screenshot(path=str(OUT/'screens/message.png'))
  page.goto(base+f'/react/#page=companies&company={cid}&tab=contacts');page.wait_for_timeout(600);page.screenshot(path=str(OUT/'screens/company.png'))
  page.goto(base+'/react/#page=research');page.get_by_role('button',name='Начать поиск компаний').click();page.get_by_label('Источник',exact=True).select_option('demo');page.get_by_label('Найти категорию',exact=True).fill('Салоны');page.wait_for_timeout(300);page.screenshot(path=str(OUT/'screens/search.png'))
  print(json.dumps({'screens':7,'version':'0.42.0','external_attempts_blocked':len(blocked),'synthetic_data':True,'company_id':cid}))
  browser.close()
finally:server.shutdown();server.server_close();server.workspace.close()

