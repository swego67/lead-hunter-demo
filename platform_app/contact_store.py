"""Manual contact corrections in the existing company payload, with CAS/replay."""
import hashlib
import json
import re
from datetime import datetime, timezone
from .contacts import social_link, phone_values, email_values, contact_methods
from .domain import classify
from .sales_workspace import operation_id, SalesConflict

SCHEMA='''CREATE TABLE IF NOT EXISTS contact_operations (
 operation_id TEXT PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id),
 payload TEXT NOT NULL, created_at TEXT NOT NULL);'''


def fields(company):
    data=company.get('parser_data') or {}
    return {'links':data.get('contacts') or [],'email':data.get('email',''),
            'phones':company.get('phone',''),'extra_phones':data.get('phones') or [],
            'manual_revision':company.get('contact_edit_revision',0)}


def revision(company):
    return hashlib.sha256(json.dumps(fields(company),ensure_ascii=False,sort_keys=True).encode()).hexdigest()


class ContactStore:
    def save_contacts(self,cid,payload):
        if not isinstance(payload,dict) or set(payload)!={'operation_id','revision','links','email','phones'}:raise ValueError('Неверные поля контактов')
        op=operation_id(payload['operation_id'])
        if not isinstance(payload['revision'],str) or len(payload['revision'])!=64:raise ValueError('Перечитайте контакты перед сохранением')
        if not isinstance(payload['links'],list) or len(payload['links'])>40:raise ValueError('Допустимо до 40 контактных ссылок')
        links=[]
        for item in payload['links']:
            if not isinstance(item,dict) or set(item)!={'kind','url'}:raise ValueError('Проверьте контактную ссылку')
            link=social_link(item['kind'],item['url'])
            if not link:raise ValueError('Контакт должен содержать явную публичную ссылку выбранной сети')
            if link not in links:links.append(link)
        raw_email=payload['email'];raw_phone=payload['phones']
        if not isinstance(raw_email,str) or len(raw_email)>1000 or not isinstance(raw_phone,str) or len(raw_phone)>100:raise ValueError('Проверьте длину почты и телефонов')
        emails=email_values(raw_email);phones=phone_values(raw_phone)
        if raw_email.strip() and len(emails)!=len(set(v.strip() for v in re.split(r'[;,]',raw_email) if v.strip())):raise ValueError('Проверьте почту; несколько адресов разделяйте точкой с запятой')
        if raw_phone.strip() and len(phones)!=len(set(v.strip() for v in re.split(r'[;,]',raw_phone) if v.strip())):raise ValueError('Проверьте телефон; несколько номеров разделяйте точкой с запятой')
        canonical=json.dumps(payload,ensure_ascii=False,sort_keys=True)
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            old=db.execute('SELECT company_id,payload FROM contact_operations WHERE operation_id=?',(op,)).fetchone()
            if old:
                if old['company_id']!=cid or old['payload']!=canonical:raise SalesConflict('ID операции уже использован для других контактов')
                return {'replayed':True}
            row=db.execute('SELECT payload FROM companies WHERE id=?',(cid,)).fetchone()
            if not row:raise LookupError('Компания не найдена')
            company=json.loads(row[0])
            if revision(company)!=payload['revision']:raise SalesConflict('Контакты изменились. Перечитайте сохранённые сведения и сравните с вашим вводом.')
            data=company.setdefault('parser_data',{})
            company['phone']='; '.join(phones);data.update(contacts=links,email='; '.join(emails),phones=phones)
            company['contact_edit_revision']=company.get('contact_edit_revision',0)+1
            ts=datetime.now(timezone.utc).isoformat(timespec='seconds')
            # Explicit manual corrections are distinguishable from extracted facts.
            source={'url':'','method':'Указано пользователем; принадлежность не подтверждена','fetched_at':ts}
            evidence=company.setdefault('fact_sources',{})
            for key in list(evidence):
                if key.startswith('contact:'):evidence.pop(key)
            for key in ('phone','parser_data.contacts','parser_data.email','parser_data.phones'):evidence[key]=source
            for item in contact_methods(company):
                if item['kind']!='website':evidence['contact:'+item['url']]=source
            company.update(classify(company))
            db.execute('UPDATE companies SET payload=?,updated_at=? WHERE id=?',(json.dumps(company,ensure_ascii=False,sort_keys=True),ts,cid))
            db.execute('INSERT INTO contact_operations VALUES (?,?,?,?)',(op,cid,canonical,ts))
        return {'replayed':False}
