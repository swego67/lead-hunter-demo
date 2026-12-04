"""Record current UI on isolated fictional fixtures. AI responses are saved examples."""
import argparse,sys,threading,time,json,uuid
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from platform_app.server import create_server
from platform_app import location,weather
from playwright.sync_api import sync_playwright,expect
args=argparse.ArgumentParser();args.add_argument('--long',action='store_true');opt=args.parse_args()
OUT=ROOT/'.runtime/defense-final';mode='full' if opt.long else 'short';work=OUT/('record-'+mode);work.mkdir(parents=True,exist_ok=True);screens=OUT/'screens';screens.mkdir(exist_ok=True)
location.fetch=lambda *a,**k:{'success':True,'city':'Краснодар','latitude':45.04,'longitude':38.98,'address':{'city':'Краснодар'},'results':[]}
weather.current_weather=lambda *a,**k:{'ok':False,'error':'Офлайн-показ'}
server=create_server(work/('platform-'+uuid.uuid4().hex+'.sqlite3'));w=server.workspace;thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
if not w.store.companies():
 w.import_records({'records':[{'name':name,'city':'Краснодар','category':'Салон красоты','telegram':'https://t.me/lead_hunter_fixture_'+str(i),'source_note':'ДЕМОНСТРАЦИОННЫЕ ДАННЫЕ. Вымышленная организация и контакт; не результат поиска в картах.'} for i,name in enumerate(['Учебный салон «Аврора»','Учебный салон «Линия»'])]})
 for c in w.store.companies():w.store.save_tags(c['id'],['Демонстрационные данные'])
 w.store.preferences({'theme':'dark','service':'Небольшой сайт с записью','monthly_budget':0})
 names={c['id']:c['name'] for c in w.store.companies()}
 class SavedAI:
  def __init__(self):self.operations={}
  def status(self):return {'available':True}
  def read(self,cid,key):
   if key not in self.operations:raise LookupError()
   return self.operations[key]
  def start(self,cid,p):
   self.operations[p['operation_id']]={'status':'completed','error':'','body':'Здравствуйте! Я занимаюсь разработкой сайтов. Подскажите, актуален ли для '+names.get(cid,'вашей компании')+' небольшой сайт с направлениями услуг и формой заявки? Могу показать пример и обсудить задачу.'}
 w.outreach.cloud=SavedAI()
 cid=min(names)
 w.store.save_demo(cid,'Пример сайта салона','Неофициальная учебная концепция без реальных цен и контактов.',{'template':'care'},base_version=0)
 base=w.base_url;errors=[];blocked=[];chapters=[]
try:
 with sync_playwright() as p:
  browser=p.chromium.launch();context=browser.new_context(viewport={'width':1440,'height':1000},reduced_motion='reduce',record_video_dir=str(work/'video'),record_video_size={'width':1440,'height':1000})
  context.add_init_script("""document.addEventListener('DOMContentLoaded',()=>{let b=document.createElement('div');b.textContent='ДЕМОНСТРАЦИОННЫЕ ДАННЫЕ · ИИ-ОТВЕТЫ СОХРАНЕНЫ ЗАРАНЕЕ';b.style='position:fixed;right:18px;bottom:12px;z-index:2147483647;padding:8px 12px;border-radius:8px;background:#d66b22;color:white;font:700 12px Arial;pointer-events:none';document.body.append(b);let c=document.createElement('div');c.id='record-chapter';c.style='position:fixed;right:18px;top:12px;z-index:2147483647;padding:8px 12px;background:#1a110eee;color:white;border:1px solid #a3542a;border-radius:8px;font:700 13px Arial;pointer-events:none';document.body.append(c);let dot=document.createElement('div');dot.style='position:fixed;width:16px;height:16px;border:2px solid white;border-radius:50%;background:#df692088;z-index:2147483646;pointer-events:none';document.body.append(dot);document.addEventListener('mousemove',e=>{dot.style.left=e.clientX+'px';dot.style.top=e.clientY+'px'})})""")
  context.route('**/*',lambda route:route.continue_() if route.request.url.startswith(base) else (blocked.append(route.request.url),route.abort())[-1])
  page=context.new_page();page.set_default_timeout(12000);page.on('pageerror',lambda e:errors.append(str(e)));start=time.monotonic()
  def pause(s):page.wait_for_timeout(s*1000)
  def chapter(text):
   chapters.append({'seconds':round(time.monotonic()-start,1),'title':text});page.evaluate('(s)=>{const n=document.getElementById("record-chapter");if(n)n.textContent=s}',text)
  def click(x):
   x.scroll_into_view_if_needed();box=x.bounding_box();page.mouse.move(box['x']+box['width']/2,box['y']+box['height']/2,steps=10);pause(.2);x.click()
  def route(fragment,title):page.goto(base+'/react/#page='+fragment);pause(.5);chapter(title)
  def shot(name):page.screenshot(path=str(screens/(name+'.png')))
  route('overview','От ИИ-подписки к первому предложению');page.locator('.hunter-overview').wait_for();shot('overview');pause(8 if opt.long else 4)
  route('research','1. Поиск компаний по городу и сфере');click(page.get_by_role('button',name='Начать поиск компаний'));criteria=page.get_by_role('dialog',name='Где искать клиентов',exact=True);criteria.get_by_label('Источник',exact=True).select_option('demo');criteria.get_by_label('Найти категорию',exact=True).fill('Салон красоты');criteria.get_by_role('checkbox',name='Салон красоты',exact=True).check();shot('search');pause(8 if opt.long else 2);click(criteria.get_by_role('button',name='Найти клиентов',exact=True));first=page.locator('.parser-candidate').first;first.wait_for();pause(4);click(first.get_by_role('button',name='В базу',exact=True));expect(first.get_by_role('link',name='Открыть в базе',exact=True)).to_be_visible();pause(7 if opt.long else 2)
  route('companies','2. База и карточка компании');page.locator('.company-grid').wait_for();shot('companies');pause(5 if opt.long else 1);click(page.get_by_role('link',name='Открыть карточку '+names[cid],exact=True));dialog=page.get_by_role('dialog',name=names[cid],exact=True);dialog.wait_for();dialog.locator('.company-provenance summary').click();shot('company');pause(9 if opt.long else 3)
  if opt.long:
   dialog.get_by_label('Теги через запятую').fill('Демонстрационные данные, Проверить предложение');click(dialog.get_by_role('button',name='Сохранить теги',exact=True));pause(3)
   click(dialog.get_by_role('button',name='Контакты',exact=True));pause(7)
  click(dialog.get_by_role('button',name='История',exact=True));dialog.get_by_label('Комментарий',exact=True).fill('Уточнить, интересен ли небольшой сайт с записью.');click(dialog.get_by_role('button',name='Сохранить в истории',exact=True));pause(5 if opt.long else 1);click(dialog.get_by_role('button',name='Закрыть карточку',exact=True))
  route('pipeline','3. Следующий шаг в воронке');page.locator('.sales-board').wait_for();shot('pipeline');pause(10 if opt.long else 4)
  route('messages','4. Выбор организаций и персональные предложения');page.get_by_label('Найти организацию в базе').fill('Учебный салон');page.get_by_role('button',name='Выбрать найденные · до 10',exact=True).click();pause(5 if opt.long else 1)
  panel=page.get_by_role('region',name='ИИ-подготовка по отрасли',exact=True);panel.get_by_label('Отрасль для ИИ',exact=True).select_option(label='Салон красоты');panel.get_by_role('checkbox').check();click(panel.get_by_role('button',name='Подготовить ИИ-сообщения для отрасли',exact=True));expect(panel.get_by_role('status')).to_have_text('Сохранено: 2 из 2');panel.scroll_into_view_if_needed();shot('ai');pause(10 if opt.long else 3);click(panel.get_by_role('button',name='Проверить тексты и открыть Telegram · 2',exact=True));composer=page.locator('.telegram-composer');text=composer.get_by_label('Текст для '+names[cid],exact=True);expect(text).to_be_enabled(timeout=20000);text.scroll_into_view_if_needed();shot('messages');pause(10 if opt.long else 4)
  if opt.long:
   text.fill(text.input_value()+' Удобно обсудить это здесь?');click(composer.locator('.telegram-recipient').filter(has_text=names[cid]).get_by_role('button',name='Сохранить черновик',exact=True));pause(5)
   composer.locator('.telegram-recipient').filter(has_text=names[cid]).get_by_role('checkbox',name='Я проверил получателя и текст',exact=True).check();chapter('Текст проверен; отправка подтверждается в самом Telegram');pause(8)
  click(composer.get_by_role('button',name='Закрыть',exact=True))
  route('portfolio','5. Мои проекты: демо, готовые работы и файлы');panel=page.get_by_role('region',name='Мои проекты',exact=True);click(panel.get_by_role('button',name='Открыть папку Демо',exact=True));page.locator('.explorer-demo-background iframe').wait_for();pause(3);shot('projects-demo');click(panel.get_by_role('button',name='На уровень выше',exact=True));click(panel.get_by_role('button',name='Открыть папку Готовые работы',exact=True));click(panel.get_by_role('button',name='Новая папка',exact=True));panel.get_by_label('Название папки').fill('Первый проект');click(panel.get_by_role('button',name='Создать папку',exact=True));click(panel.get_by_role('button',name='Открыть папку Первый проект',exact=True));panel.get_by_label('Добавить файлы в папку').set_input_files({'name':'Пример_сайта.html','mimeType':'text/html','buffer':'<!doctype html><meta charset="utf-8"><h1>Учебный сайт</h1><p>Демонстрационный файл проекта.</p>'.encode()});expect(panel.get_by_text('Пример_сайта.html',exact=True)).to_be_visible();shot('projects');pause(9 if opt.long else 3)
  if opt.long:
   with page.expect_download() as downloaded:click(panel.get_by_role('link',name='Скачать',exact=True))
   downloaded.value.save_as(work/'project.html');pause(4)
  route('settings','6. Настройки и сохранность данных');nav=page.get_by_role('navigation',name='Разделы настроек');click(nav.get_by_role('button',name='Оформление',exact=True));shot('settings');pause(9 if opt.long else 3)
  if opt.long:
   click(nav.get_by_role('button',name='Интеграции',exact=True));pause(8);click(nav.get_by_role('button',name='Данные',exact=True));pause(5);shot('data')
   backup=page.get_by_role('region',name='Резервная копия',exact=True);click(backup.get_by_role('button',name='Создать резервную копию',exact=True))
   with page.expect_download() as downloaded:click(backup.get_by_role('link',name='Скачать ZIP',exact=True))
   downloaded.value.save_as(work/'backup.zip');pause(5)
   route('appearance','Оформление рабочего пространства');page.get_by_role('region',name='Студия оформления').wait_for();pause(8)
   route('help','Помощь по работе с приложением');pause(8);shot('help')
  route('overview','Компания → предложение → первый разговор');pause(max(3,(240 if opt.long else 85)-(time.monotonic()-start)))
  assert not errors,errors
  video=page.video;page.close();context.close();video.save_as(str(OUT/'output'/('Lead_Hunter_полный_обзор.webm' if opt.long else 'Lead_Hunter_демонстрация.webm')));browser.close()
  report={'seconds':round(time.monotonic()-start,1),'synthetic_data':True,'ai_saved_examples':True,'real_messages_sent':0,'external_attempts_blocked':len(blocked),'ui_errors':errors,'chapters':chapters}
  (work/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(report,ensure_ascii=False))
finally:server.shutdown();server.server_close();w.close()
