"""One bounded live Places check, reading the protected local key without printing it."""
import json
import sqlite3
import threading
from pathlib import Path

from platform_app.gis_places import fetch
from platform_app.gis_secret import reveal
from platform_app.parser_workspace import CITIES, normalize_gis


def main():
    path=Path(__file__).resolve().parents[1] / 'data' / 'platform.sqlite3'
    with sqlite3.connect(path) as db:
        row=db.execute("SELECT payload FROM preferences WHERE key='gis_credentials'").fetchone()
    if not row or not json.loads(row[0]).get('key'):
        raise SystemExit('Ключ 2ГИС не сохранён в этом рабочем пространстве')
    key=reveal(json.loads(row[0])['key'])
    city=CITIES[0]
    items=fetch(key,city,'Пекарня',1500,10,threading.Event())
    cards=normalize_gis(items,city,'bakery','live-check')
    print(f'2ГИС ответил: {len(items)} объектов, {len(cards)} карточек; ключ не выводился')
    print('Группы контактов присутствуют у '+str(sum('contact_groups' in item for item in items))+' объектов')
    print('Статус доступа к контактам: '+(cards[0]['company']['parser_data']['contact_access'] if cards else 'нет карточек'))
    if cards:
        print('Поля первой карточки: '+', '.join(k for k in ('name','address','phone','website') if cards[0]['company'].get(k)))


if __name__=='__main__':main()
