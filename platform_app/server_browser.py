"""Human CAPTCHA interaction only, bound to one tenant's 2GIS search page."""
import base64
from collections import deque
import math
import secrets
import threading
from urllib.parse import urlsplit

class BrowserPortal:
    def __init__(self):
        self.lock=threading.Lock();self.commands=deque();self.frame=None;self.epoch=None
    def begin(self):
        with self.lock:self.epoch=secrets.token_hex(16);self.frame=None;self.commands.clear()
    def clear(self):
        with self.lock:self.epoch=None;self.frame=None;self.commands.clear()
    def read(self):
        with self.lock:return {'ok':True,'active':bool(self.epoch),'epoch':self.epoch,**(self.frame or {})}
    def command(self,payload):
        if not isinstance(payload,dict) or set(payload)-{'epoch','action','x','y','to_x','to_y','text','key'}:raise ValueError('Неверная команда проверки')
        action=payload.get('action')
        if action=='click':
            if set(payload)!={'epoch','action','x','y'} or any(type(payload[k]) not in (int,float) or not math.isfinite(payload[k]) for k in ('x','y')):raise ValueError('Неверные координаты')
        elif action=='drag':
            if set(payload)!={'epoch','action','x','y','to_x','to_y'} or any(type(payload[k]) not in (int,float) or not math.isfinite(payload[k]) for k in ('x','y','to_x','to_y')):raise ValueError('Неверное перемещение')
        elif action=='text':
            text=payload.get('text')
            if set(payload)!={'epoch','action','text'} or not isinstance(text,str) or not 1<=len(text)<=80 or any(ord(c)<32 for c in text):raise ValueError('Введите до 80 символов')
        elif action=='key':
            if set(payload)!={'epoch','action','key'} or payload['key'] not in ('Enter','Backspace','Tab','ArrowLeft','ArrowRight','ArrowUp','ArrowDown','Space'):raise ValueError('Эта клавиша недоступна')
        else:raise ValueError('Эта команда недоступна')
        with self.lock:
            if not self.epoch or payload.get('epoch')!=self.epoch or not self.frame:raise ValueError('Проверка уже завершилась. Обновите состояние.')
            if action in ('click','drag') and not (0<=payload['x']<self.frame['width'] and 0<=payload['y']<self.frame['height']):raise ValueError('Клик вне окна')
            if action=='drag' and not (0<=payload['to_x']<self.frame['width'] and 0<=payload['to_y']<self.frame['height']):raise ValueError('Перемещение вне окна')
            if len(self.commands)>=8:raise ValueError('Дождитесь выполнения предыдущих действий')
            self.commands.append(dict(payload))
    def pump(self,page):
        url=urlsplit(page.url)
        if url.scheme!='https' or url.hostname not in ('2gis.ru','captcha.2gis.ru'):
            self.clear();raise ValueError('Окно проверки покинуло разрешённый сайт')
        with self.lock:
            if not self.epoch:return
            commands=list(self.commands);self.commands.clear()
        for item in commands:
            if item['action']=='click':page.mouse.click(item['x'],item['y'])
            elif item['action']=='drag':
                page.mouse.move(item['x'],item['y']);page.mouse.down()
                try:page.mouse.move(item['to_x'],item['to_y'],steps=20)
                finally:page.mouse.up()
            elif item['action']=='text':page.keyboard.insert_text(item['text'])
            elif item['action']=='key':page.keyboard.press(item['key'])
        size=page.viewport_size or {'width':1280,'height':720}
        image=page.screenshot(type='jpeg',quality=65,timeout=3000)
        if len(image)>2_000_000:raise ValueError('Слишком большой кадр проверки')
        with self.lock:
            if self.epoch:self.frame={'image':base64.b64encode(image).decode(),'width':size['width'],'height':size['height']}
