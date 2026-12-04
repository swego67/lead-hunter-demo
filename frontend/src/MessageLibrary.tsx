import {cloudDraft} from './cloudDraft';
import {useEffect, useRef, useState} from 'react';
import type {RefObject} from 'react';
import {companyDetail, record, request, RequestError} from './api';
import {writeClipboard} from './clipboard';
import {messageOf} from './navigation';
import type {Company} from './types';

type Template = {id:string; title:string; body:string; group:'first'|'followup'|'idea'};
type Library = {revision:number; sender_name:string; templates:Template[]};
const variables=['name','category','city','demo_link','my_name'];

function readLibrary(value:unknown):Library{
  if(!record(value)||!Number.isSafeInteger(value.revision)||typeof value.sender_name!=='string'||
    !Array.isArray(value.templates)||!value.templates.every(item=>record(item)&&
      typeof item.id==='string'&&typeof item.title==='string'&&typeof item.body==='string'&&
      (item.group==='first'||item.group==='followup'||item.group==='idea'))){
    throw new Error('Не удалось прочитать шаблоны.');
  }
  return value as unknown as Library;
}

export function MessageLibrary({companies,guard,onSaved}:{
  companies:Company[];
  guard:RefObject<()=>boolean>;
  onSaved:()=>void;
}){
  const [showAI,setShowAI]=useState(false);
  const [library,setLibrary]=useState<Library|null>(null);
  const [selected,setSelected]=useState('');
  const [title,setTitle]=useState('');
  const [body,setBody]=useState('');
  const [offer,setOffer]=useState('');
  const [companyId,setCompanyId]=useState('');
  const [personal,setPersonal]=useState<string|null>(null);
  const [personalBase,setPersonalBase]=useState<string|null>(null);
  const cloudOperations=useRef(new Map<number,{id:string;service:string}>());
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  const [notice,setNotice]=useState('');
  const [conflict,setConflict]=useState(false);
  const locked=useRef(false);
  const newId=useRef<string|null>(null);
  const aiOperation=useRef<{offer:string;id:string}|null>(null);
  const picked=library?.templates.find(item=>item.id===selected);
  const company=companies.find(item=>String(item.id)===companyId);
  const templateDirty=title!==(picked?.title??'')||body!==(picked?.body??'');
  const personalDirty=personal!==personalBase;
  const dirty=templateDirty||personalDirty;
  const templates=library?.templates.filter(item=>item.group!=='followup')??[];
  const valid=!!title.trim()&&!!body.trim();
  const filled = personal ?? (company ? body.replace(/\{\{([^{}]+)\}\}/g,(token,key:string)=>{
    const values:Record<string,string>={name:company.name,city:company.city,category:company.category,
      my_name:library?.sender_name??'',demo_link:''};
    return values[key] || token;
  }) : body);

  function select(template?:Template){
    newId.current=null;
    setSelected(template?.id??'');
    setTitle(template?.title??'');
    setBody(template?.body??'');
    setOffer('');
    aiOperation.current=null;
    setError('');
    setNotice('');
  }

  useEffect(()=>{
    let current=true;
    void request('/api/sales').then(response=>{
      if(!current)return;
      const next=readLibrary(response.settings);
      setLibrary(next);
      select(next.templates.find(item=>item.group==='first'));
    }).catch(issue=>{if(current)setError(messageOf(issue));});
    return()=>{current=false;};
  },[]);

  const canLeave=()=>!locked.current&&(!dirty||confirm('Закрыть несохранённые изменения?'));
  useEffect(()=>{
    guard.current=canLeave;
    const beforeUnload=(event:BeforeUnloadEvent)=>{if(locked.current||dirty)event.preventDefault();};
    window.addEventListener('beforeunload',beforeUnload);
    return()=>{
      guard.current=()=>true;
      window.removeEventListener('beforeunload',beforeUnload);
    };
  },[dirty,guard]);

  async function action(run:()=>Promise<void>){
    if(locked.current)return;
    locked.current=true;
    setBusy(true);
    setError('');
    setNotice('');
    try{await run();}
    catch(issue){setError(messageOf(issue));}
    finally{locked.current=false;setBusy(false);}
  }

  async function save(){
    if(!library||!valid||conflict||(!selected&&library.templates.length>=30))return;
    const template:Template={id:selected||(newId.current??=crypto.randomUUID().replaceAll('-','')),title:title.trim(),body:body.trim(),group:'first'};
    const next=selected?library.templates.map(item=>item.id===selected?template:item):[...library.templates,template];
    try{
      const response=await request('/api/sales/settings',{revision:library.revision,templates:next});
      const saved=readLibrary(response.settings);
      setLibrary(saved);
      select(saved.templates.find(item=>item.id===template.id));
      setNotice('Шаблон сохранён.');
    }catch(issue){
      if(issue instanceof RequestError&&issue.status===409)setConflict(true);
      throw issue;
    }
  }

  async function generate(mode:'template'|'company'){
    const value=offer.trim();
    if(!value)return;
    if(mode==='company'&&company){
      if(company.is_demo||personalDirty&&!confirm('Заменить изменения новым черновиком от ИИ?'))return;
      if(!confirm('Передать публичные сведения о компании общему ИИ для подготовки черновика?'))return;
      const draft=await cloudDraft(cloudOperations.current,company.id,value);
      setPersonal(draft);
      cloudOperations.current.delete(company.id);
      setNotice('Черновик для '+company.name+' готов.');
      return;
    }
    if(body.trim()&&!confirm('Заменить текст в редакторе вариантом от ИИ?'))return;
    aiOperation.current=aiOperation.current?.offer===value
      ? aiOperation.current : {offer:value,id:crypto.randomUUID().replaceAll('-','')};
    try{
      const response=await request('/api/cloud-ai/template',{service:value,operation_id:aiOperation.current.id});
      if(typeof response.body!=='string'||!response.body.trim())throw new Error('Не удалось прочитать ответ ИИ.');
      setBody(response.body);
      if(!title.trim())setTitle(value.slice(0,80));
      aiOperation.current=null;
      setNotice('Вариант от ИИ готов.');
    }catch(issue){
      if(issue instanceof RequestError&&!issue.uncertain)aiOperation.current=null;
      throw issue;
    }
  }

  async function saveCompanyDraft(){
    if(!company||!filled.trim())return;
    const path=`/api/companies/${company.id}`;
    const current=companyDetail(await request(path),company.id);
    if(current.draft&&!confirm('Заменить черновик этой компании?'))return;
    const result=companyDetail(await request(`${path}/draft`,{body:filled,expected_revision:current.draft?.revision??0}),company.id);
    if(!result.draft)throw new Error('Сохранение черновика не подтверждено.');
    setPersonal(result.draft.body);
    setPersonalBase(result.draft.body);
    onSaved();
    setNotice('Черновик компании сохранён.');
  }

  return <section className="message-library" aria-label="Шаблоны сообщений">
    <h2>Шаблоны сообщений</h2>
    {error&&<p className="react-error" role="alert">{error}</p>}
    {notice&&<p className="react-feedback" role="status">{notice}</p>}
    {library&&<div className="message-library-grid">
      <aside className="surface message-template-list" aria-label="Готовые шаблоны">
        {templates.map(template=><button type="button" className={selected===template.id?'selected':''}
          aria-pressed={selected===template.id} disabled={busy} key={template.id}
          onClick={()=>{if(selected!==template.id&&canLeave())select(template);}}>
          <strong>{template.title}</strong><span>{template.body.slice(0,85)}</span>
        </button>)}
        <button type="button" className="button secondary" disabled={busy||library.templates.length>=30}
          onClick={()=>{if(canLeave()){select();setShowAI(false);}}}>Новый шаблон</button>
        <button type="button" className="button secondary" disabled={busy||library.templates.length>=30}
          onClick={()=>{if(canLeave()){select();setShowAI(true);}}}>Новый шаблон с ИИ</button>
      </aside>
      <section className="surface template-editor" aria-label="Редактор шаблона">
        <label>Название шаблона<input value={title} maxLength={80} disabled={busy}
          onChange={event=>setTitle(event.target.value)}/></label>
        {showAI?<section className="message-ai-template" aria-label="Создание шаблона с ИИ">
          <label>Что предлагаете<input value={offer} maxLength={300} disabled={busy} onChange={event=>setOffer(event.target.value)}/></label>
          <button type="button" className="button secondary" disabled={busy||!offer.trim()} onClick={()=>void action(()=>generate('template'))}>Создать с ИИ</button>
        </section>:null}
        <label>Компания для черновика<select value={companyId} disabled={busy} onChange={e=>{
          if(personalDirty&&!confirm('Выбрать другую компанию? Изменения черновика будут потеряны.'))return;
          setCompanyId(e.target.value);
          setPersonal(null);
          setPersonalBase(null);
          setNotice('');
          setError('');
        }}>
          <option value="">Без компании · общий шаблон</option>
          {companies.map(item=><option key={item.id} value={item.id}>{item.name} · {item.city}{item.has_draft?' · Есть черновик':''}</option>)}
        </select></label>
        <label>Текст шаблона<textarea rows={8} maxLength={6000} disabled={busy}
          value={body} onChange={event=>setBody(event.target.value)}/></label>
        <div className="message-variables">{variables.map(variable=><button key={variable}
          className="button secondary" disabled={busy} onClick={()=>setBody(value=>(value+' {{'+variable+'}}').slice(0,6000))}>
          {'{{'+variable+'}}'}
        </button>)}</div>
        <div className="form-actions">
          <button className="button primary" disabled={busy||!valid||!templateDirty||conflict}
            onClick={()=>void action(save)}>Сохранить шаблон</button>
          <button className="button secondary" disabled={busy||!body.trim()}
            onClick={()=>void action(async()=>{await writeClipboard(body);setNotice('Текст скопирован.');})}>Копировать текст</button>
          {conflict&&<button className="button secondary" disabled={busy}
            onClick={()=>void action(async()=>{
              const updated=readLibrary((await request('/api/sales')).settings);
              setLibrary(updated);
              if(!updated.templates.some(item=>item.id===selected))setSelected('');
              setConflict(false);
            })}>Обновить библиотеку</button>}
        </div>
        {company?<section className="company-message-draft" aria-label="Черновик компании">
          <label>Черновик для {company.name}<textarea rows={4} maxLength={6000} aria-label="Предпросмотр черновика" value={filled} disabled={busy} onChange={event=>setPersonal(event.target.value)}/></label>
          <label>Предложение для компании<input value={offer} maxLength={300} disabled={busy} onChange={event=>setOffer(event.target.value)}/></label>
          <div className="form-actions">
            <button className="button secondary" disabled={busy||!offer.trim()||company.is_demo} onClick={()=>void action(()=>generate('company'))}>Подготовить черновик с ИИ</button>
            <button className="button primary" disabled={busy||!filled.trim()||filled.length>6000} onClick={()=>void action(saveCompanyDraft)}>Сохранить как черновик</button>
            <button className="button secondary" disabled={busy||!filled.trim()} onClick={()=>void action(async()=>{await writeClipboard(filled);setNotice('Черновик скопирован.');})}>Копировать черновик</button>
            {company.has_draft?<button className="button secondary" disabled={busy} onClick={()=>void action(async()=>{
              if(personalDirty&&!confirm('Загрузить сохранённый черновик поверх изменений?'))return;
              const current=companyDetail(await request('/api/companies/'+company.id),company.id);
              if(!current.draft)throw Error('Черновик компании не найден.');
              setPersonal(current.draft.body);
              setPersonalBase(current.draft.body);
            })}>Открыть сохранённый черновик</button>:null}
            {personal!==null?<button className="button secondary" disabled={busy} onClick={()=>{if(!personalDirty||confirm('Подставить шаблон в черновик?'))setPersonal(null);}}>Вставить шаблон</button>:null}
          </div>
        </section>:null}
      </section>
    </div>}
  </section>;
}
