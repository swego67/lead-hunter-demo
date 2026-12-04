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
  browser=p.chromium.launch();context=browser.new_context(viewport={'width':1440,'height':1000},reduced_motion='reduce',record_video_dir=str(OUT/'recording'),record_video_size={'width':1440,'height':1000})
  context.add_init_script("""document.addEventListener('DOMContentLoaded',()=>{const n=document.createElement('div');n.textContent='ДЕМОНСТРАЦИОННЫЕ ДАННЫЕ';n.style='position:fixed;right:16px;bottom:12px;z-index:2147483647;background:#f27a24;color:#17100a;font:700 13px Arial;padding:9px 14px;border-radius:8px;pointer-events:none';document.body.append(n)});""")
  blocked=[]
  context.route('**/*',lambda route:route.continue_() if route.request.url.startswith(base) else (blocked.append(route.request.url),route.abort())[-1])
  page=context.new_page();page.set_default_timeout(12000)
  started=time.monotonic()
  page.add_init_script("""document.addEventListener('DOMContentLoaded',()=>{let p=document.createElement('span');p.style='position:fixed;left:300px;top:200px;width:18px;height:18px;border:2px solid #fff;background:#e66a1a99;border-radius:50%;z-index:2147483646;pointer-events:none';document.body.append(p);document.addEventListener('mousemove',e=>{p.style.left=e.clientX+'px';p.style.top=e.clientY+'px'})})""")
  def pause(seconds=5):page.wait_for_timeout(seconds*1000)
  def click(locator):
   locator.scroll_into_view_if_needed();box=locator.bounding_box();page.mouse.move(box['x']+box['width']/2,box['y']+box['height']/2,steps=14);pause(.4);locator.click()
  page.goto(base+'/react/');page.locator('.hunter-overview').wait_for();pause(7)
  click(page.locator('.sidebar [data-page=research]'));pause(3)
  click(page.get_by_role('button',name='Начать поиск компаний'));pause(2)
  page.get_by_label('Источник',exact=True).select_option('demo');pause(3)
  page.get_by_label('Найти категорию',exact=True).fill('Салоны');pause(1)
  checkbox=page.get_by_role('checkbox',name='Салоны красоты',exact=True)
  if checkbox.count():click(checkbox)
  else:
   page.get_by_label('Своя категория',exact=True).fill('Веб-студии');click(page.get_by_role('button',name='Добавить категорию',exact=True))
  pause(3);click(page.get_by_role('button',name='Найти клиентов',exact=True));pause(4)
  click(page.get_by_role('button',name='В базу',exact=True).first);pause(1)
  cid=max(c['id'] for c in server.workspace.store.companies())
  page.goto(base+f'/react/#page=companies&company={cid}&tab=contacts');pause(8)
  page.goto(base+'/react/#page=pipeline');page.locator('.sales-board').wait_for();pause(7)
  page.goto(base+f'/react/#page=companies&company={cid}&tab=message');page.get_by_label('Черновик',exact=True).wait_for();click(page.get_by_role('button',name='Подготовить черновик',exact=True));pause(8)
  click(page.get_by_role('button',name='Проверить сохранённый текст',exact=True));pause(4)
  page.goto(base+'/react/#page=settings');page.get_by_role('navigation',name='Разделы настроек').wait_for();click(page.get_by_role('navigation',name='Разделы настроек').get_by_role('button',name='Оформление',exact=True));pause(7)
  page.goto(base+'/react/');page.locator('.hunter-overview').wait_for();pause(max(3,80-(time.monotonic()-started)))
  video=page.video;page.close();context.close();video.save_as(str(OUT/'output/Lead_Hunter_0.42.0_demo.webm'))
  print(json.dumps({'recorded_seconds':round(time.monotonic()-started,1),'external_attempts_blocked':len(blocked),'synthetic_data':True,'format':'webm'}))
  browser.close()
finally:server.shutdown();server.server_close();server.workspace.close()

