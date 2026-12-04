"""Independent sales workflow on the existing SQLite connection, never an inbox."""
import json
import re
from datetime import datetime, timezone
from urllib.parse import urlencode, urlsplit

from .domain import text, website_url

STAGES = ('Новый', 'Демо готово', 'Написал', 'Ответил', 'Созвон/встреча', 'Сделка', 'Отказ')
SCHEMA = '''
CREATE TABLE IF NOT EXISTS sales_pipeline (
 company_id INTEGER PRIMARY KEY REFERENCES companies(id), stage TEXT NOT NULL,
 revision INTEGER NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sales_events (
 operation_id TEXT PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id),
 kind TEXT NOT NULL, payload TEXT NOT NULL, created_at TEXT NOT NULL);
'''
VARIABLES = ('name', 'category', 'city', 'demo_link', 'my_name')
TEMPLATES = [
 {'id':'friendly','title':'Дружелюбный','group':'first','body':'Здравствуйте! Обращаюсь к команде «{{name}}» из {{city}}. Меня зовут {{my_name}}, занимаюсь сайтами для бизнеса. Если вам актуален такой вопрос, могу обсудить задачи и показать вариант: {{demo_link}}. Если неактуально, больше не побеспокою.'},
 {'id':'business','title':'Деловой','group':'first','body':'Добрый день! {{my_name}} на связи. Предлагаю обсудить, нужен ли компании «{{name}}» сайт или обновление текущего. Подготовленный вариант: {{demo_link}}. Подскажите, с кем удобно обсудить задачу?'},
 {'id':'short','title':'Коротко','group':'first','body':'Здравствуйте! Я {{my_name}}. Могу помочь с сайтом для «{{name}}». Вариант для обсуждения: {{demo_link}}. Было бы вам интересно?'},
 {'id':'followup','title':'Повторно — мягко','group':'followup','body':'Здравствуйте! {{my_name}}, ранее обращался к команде «{{name}}» по поводу сайта. Подскажите, удалось ли посмотреть предложение? {{demo_link}}. Если вопрос неактуален, сообщите, пожалуйста.'},
 {'id':'benefit','title':'Повторно — уточнение','group':'followup','body':'Добрый день! Хотел уточнить, какие задачи компании «{{name}}» мог бы решить сайт. Готов обсудить приоритеты без обязательств. {{my_name}}.'},
]
STYLE_DEFAULTS = {'theme':'inherit','accent':'orange','background':'solid','radius':20,'columns':4,
                  'density':'comfortable','motion':100,'font':'manrope','glow':20,
                  'border':50,'blur':0,'opacity':100,'colored_contacts':True}
STYLE_ENUMS = {'theme':('inherit','light','dark'),'accent':('mint','violet','blue','rose','lime','orange'),
               'background':('solid','gradient','aurora','grain','stripes'),
               'density':('compact','comfortable','large'),'font':('manrope','system')}
STYLE_RANGES = {'radius':(4,28),'columns':(1,4),'motion':(0,100),'glow':(0,100),
                'border':(20,100),'blur':(0,20),'opacity':(85,100)}


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


class SalesConflict(ValueError):
    pass


def operation_id(value):
    if not isinstance(value,str) or not re.fullmatch(r'[a-f0-9]{32}',value):
        raise ValueError('Передайте уникальный ID операции')
    return value


def validate_style(value):
    if not isinstance(value,dict) or set(value)-set(STYLE_DEFAULTS):
        raise ValueError('Неподдерживаемые параметры оформления')
    result={**STYLE_DEFAULTS,**value}
    for key, choices in STYLE_ENUMS.items():
        if result[key] not in choices and not (key=='accent' and isinstance(result[key],str) and re.fullmatch(r'#[0-9a-fA-F]{6}',result[key])):raise ValueError('Недопустимый вариант оформления: '+key)
    for key,(low,high) in STYLE_RANGES.items():
        if type(result[key]) is not int or not low<=result[key]<=high:
            raise ValueError('Недопустимое значение оформления: '+key)
    if type(result['colored_contacts']) is not bool:raise ValueError('Проверьте цветные контакты')
    return result


class SalesStore:
    def sales_settings(self):
        with self.connect() as db:
            row=db.execute("SELECT payload FROM preferences WHERE key='sales'").fetchone()
        return json.loads(row[0]) if row else json.loads(json.dumps({'revision':0,'sender_name':'','clock':False,'templates':TEMPLATES,'style':STYLE_DEFAULTS,'themes':[]}))

    def save_sales_settings(self, payload):
        if set(payload)-{'revision','sender_name','clock','templates','style','themes'}:
            raise ValueError('Неподдерживаемые настройки рабочего пространства')
        expected=payload.get('revision')
        if type(expected) is not int or not 0<=expected<9007199254740991:raise ValueError('Укажите исходную ревизию настроек')
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute("SELECT payload FROM preferences WHERE key='sales'").fetchone()
            value=json.loads(row[0]) if row else self.sales_settings()
            # An exact repeat after a lost response is safe, without incrementing again.
            patch={k:v for k,v in payload.items() if k!='revision'}
            if expected!=value['revision']:
                if expected+1==value['revision'] and all(value.get(k)==v for k,v in patch.items()):return value
                raise SalesConflict('Настройки изменились в другом окне. Ввод оставлен; перечитайте сохранённую версию.')
            value.update(patch)
            value['sender_name']=text(value['sender_name'],'Ваше имя',80)
            if type(value['clock']) is not bool:raise ValueError('Проверьте настройку часов')
            templates=value['templates']
            if not isinstance(templates,list) or not 1<=len(templates)<=30:raise ValueError('Сохраните от 1 до 30 шаблонов')
            seen=set()
            for item in templates:
                if not isinstance(item,dict) or set(item)!={'id','title','group','body'}:raise ValueError('Неверная структура шаблона')
                if not isinstance(item['id'],str) or not re.fullmatch('[a-z0-9_-]{1,40}',item['id']) or item['id'] in seen:raise ValueError('Неверный или повторный ID шаблона')
                seen.add(item['id'])
                if item['group'] not in ('first','followup','idea'):raise ValueError('Неизвестная группа шаблона')
                item['title']=text(item['title'],'Название шаблона',80,True)
                item['body']=text(item['body'],'Текст шаблона',6000,True)
                if any(v not in VARIABLES for v in re.findall(r'\{\{([^{}]+)\}\}',item['body'])):raise ValueError('Неизвестная переменная шаблона')
            value['style']=validate_style(value['style'])
            if not isinstance(value['themes'],list) or len(value['themes'])>12:raise ValueError('Можно сохранить до 12 тем')
            for theme in value['themes']:
                if not isinstance(theme,dict) or set(theme)!={'name','style'}:raise ValueError('Неверная тема')
                theme['name']=text(theme['name'],'Имя темы',50,True)
                theme['style']=validate_style(theme['style'])
            value['revision']+=1
            db.execute("INSERT INTO preferences VALUES ('sales',?) ON CONFLICT(key) DO UPDATE SET payload=excluded.payload",(json.dumps(value,ensure_ascii=False),))
        return value

    @staticmethod
    def pipeline_of(db, company):
        row=db.execute('SELECT stage,revision,updated_at FROM sales_pipeline WHERE company_id=?',(company['id'],)).fetchone()
        if row:return dict(row)
        has_demo=company.get('has_demo') if 'has_demo' in company else bool(db.execute('SELECT 1 FROM demos WHERE company_id=?',(company['id'],)).fetchone())
        stage='Демо готово' if has_demo else 'Новый'
        return {'stage':stage,'revision':0,'updated_at':''}

    def move_pipeline(self, cid, payload):
        if set(payload)!={'stage','revision','operation_id'}:raise ValueError('Неверные поля этапа сделки')
        op=operation_id(payload['operation_id']);stage=payload['stage'];revision=payload['revision']
        if stage not in STAGES or type(revision) is not int or not 0<=revision<9007199254740991:raise ValueError('Проверьте этап и ревизию')
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            old=db.execute('SELECT company_id,kind,payload FROM sales_events WHERE operation_id=?',(op,)).fetchone()
            if old:
                if old['company_id']!=cid or old['kind']!='stage' or json.loads(old['payload'])!={'stage':stage,'revision':revision}:raise SalesConflict('ID операции уже использован для другого действия')
                return {'replayed':True}
            row=db.execute('SELECT c.*,EXISTS(SELECT 1 FROM demos WHERE company_id=c.id) has_demo FROM companies c WHERE id=?',(cid,)).fetchone()
            if not row:raise LookupError('Компания не найдена')
            life=db.execute('SELECT lifecycle FROM company_workspace WHERE company_id=?',(cid,)).fetchone()
            if life and life[0]!='active':raise ValueError('Сначала восстановите компанию в работу')
            current=self.pipeline_of(db,dict(row))
            if current['revision']!=revision:raise SalesConflict('Этап изменился в другом окне. Обновите воронку перед переносом.')
            ts=stamp()
            db.execute('INSERT INTO sales_pipeline VALUES (?,?,?,?) ON CONFLICT(company_id) DO UPDATE SET stage=excluded.stage,revision=excluded.revision,updated_at=excluded.updated_at',(cid,stage,revision+1,ts))
            db.execute('INSERT INTO sales_events VALUES (?,?,?,?,?)',(op,cid,'stage',json.dumps({'stage':stage,'revision':revision},ensure_ascii=False),ts))
        return {'replayed':False}

    def chat_link(self,cid,payload):
        from .contacts import contact_methods, LABELS
        if set(payload)!={'channel','operation_id','body'}:raise ValueError('Неверные поля открытия чата')
        channel=payload['channel'];op=operation_id(payload['operation_id'])
        body=text(payload['body'],'Текст для ручной отправки',6000)
        if not isinstance(channel,str) or channel not in LABELS:raise ValueError('Выберите поддерживаемый канал')
        company=self.company(cid)
        if company['is_demo']:raise ValueError('Открытие вымышленных DEMO-контактов отключено')
        matches=[c for c in contact_methods(company) if c['kind']==channel]
        if not matches:raise ValueError('В карточке нет явного контакта выбранного канала')
        if len(matches)>1:raise ValueError('Найдено несколько контактов этого канала. Выберите адресата в карточке и перенесите текст вручную.')
        url=matches[0]['url']
        if channel=='whatsapp' and url.startswith('https://wa.me/') and urlsplit(url).path.strip('/').isdigit():url+='?'+urlencode({'text':body})
        if len(url)>23000:raise ValueError('Текст слишком длинный для ссылки WhatsApp. Сократите сообщение или скопируйте его в мессенджер вручную.')
        # The journal records intent to open, never a delivered message. Do not store body.
        event={'channel':channel}
        with self.connect() as db:
            old=db.execute('SELECT company_id,kind,payload FROM sales_events WHERE operation_id=?',(op,)).fetchone()
            if old and (old['company_id']!=cid or old['kind']!='chat' or json.loads(old['payload'])!=event):raise SalesConflict('ID операции уже использован')
            db.execute('INSERT OR IGNORE INTO sales_events VALUES (?,?,?,?,?)',(op,cid,'chat',json.dumps(event),stamp()))
        return {'url':url,'status':'open_requested','channel':channel}

    def sales_state(self):
        companies=self.companies();active=[c for c in companies if c['lifecycle']=='active']
        with self.connect() as db:
            journal=[{**dict(r),'payload':json.loads(r['payload'])} for r in db.execute("SELECT e.*,json_extract(c.payload,'$.name') name FROM sales_events e JOIN companies c ON c.id=e.company_id WHERE kind='chat' ORDER BY e.created_at DESC,e.rowid DESC LIMIT 100")]
        return {'settings':self.sales_settings(),'stages':STAGES,'journal':journal,
                'counts':{'base':len(active),'demos':sum(bool(c.get('has_demo')) for c in active),
                          'by_stage':{s:sum(c['pipeline']['stage']==s for c in active) for s in STAGES}}}
