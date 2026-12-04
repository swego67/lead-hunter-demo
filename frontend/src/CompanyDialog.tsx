import {ServerPublicationPanel} from './ServerPublicationPanel';
import {serverMode} from './serverSession';
import {PriorityScore,PriorityDetails} from './PriorityScore';
import {CompanyFacts} from './CompanyFacts';
import {ContactEditor} from './ContactEditor';
import { useEffect, useRef, useState } from 'react';
import type { FormEvent, KeyboardEvent, RefObject } from 'react';
import { companyDetail, request } from './api';
import type { CompanyDetail } from './types';
import type { EditorActivity } from './navigation';
import { MessageEditor } from './MessageEditor';
import { DemoEditor } from './DemoEditor';
import { PublicationPanel } from './PublicationPanel';
import type { DemoTemplate } from './demoTypes';

type Guard = RefObject<()=>boolean>;
type Mutation = (path:string,payload:unknown)=>Promise<Record<string,unknown>>;
const errorText=(e:unknown)=>e instanceof Error?e.message:'Не удалось выполнить действие';
const timestamp=(value:string)=>{const d=new Date(value);return Number.isNaN(d.valueOf())?value:d.toLocaleString('ru-RU');};

export function CompanyDialog({id,statuses,templates,guard,onClose,mutate,rememberRoute,workspaceBusy,onLinksChanged}:{id:number;statuses:string[];templates:DemoTemplate[];guard:Guard;onClose:()=>void;mutate:Mutation;rememberRoute:()=>void;workspaceBusy:boolean;onLinksChanged:()=>void}){
  const [demoView,setDemoView]=useState(false);
  const dialog=useRef<HTMLDialogElement>(null),errorNode=useRef<HTMLParagraphElement>(null),mounted=useRef(false);
  const [company,setCompany]=useState<CompanyDetail|null>(null),[error,setError]=useState(''),[attempt,setAttempt]=useState(0);
  useEffect(()=>{if(!company)document.title=`${error?'Компания недоступна':'Карточка компании'} · Lead Hunter`;},[company,error,id]);
  useEffect(()=>{const previous=document.activeElement,node=dialog.current!;mounted.current=true;node.showModal();document.body.classList.add('react-detail-open');return()=>{
    mounted.current=false;node.close();document.body.classList.remove('react-detail-open');guard.current=()=>true;
    // Restore only after the closing modal has left the DOM and released inert.
    queueMicrotask(()=>{if(document.querySelector('dialog[open]'))return;if(previous instanceof HTMLElement&&previous.isConnected)previous.focus();else document.getElementById('main')?.focus();});
  };},[guard]);
  useEffect(()=>{const controller=new AbortController();setCompany(null);setError('');void request(`/api/companies/${id}`,undefined,controller.signal).then(result=>{if(!controller.signal.aborted)setCompany(companyDetail(result,id));}).catch(e=>{if(!controller.signal.aborted)setError(errorText(e));});return()=>controller.abort();},[id,attempt]);
  useEffect(()=>{if(error)errorNode.current?.focus();},[error]);
  function keys(event:KeyboardEvent<HTMLDialogElement>){
    // Repeated native Escape cancellation can become non-cancelable in Chromium.
    // Handle the key before CloseWatcher so the form guard stays authoritative.
    if(event.key==='Escape'){event.preventDefault();event.stopPropagation();onClose();return;}
    if(event.key!=='Tab')return;
    const nodes=[...event.currentTarget.querySelectorAll<HTMLElement>('button:not([disabled]),a[href],input:not([disabled]),textarea:not([disabled]),select:not([disabled])')].filter(node=>node.getClientRects().length);
    const first=nodes[0],last=nodes.at(-1);
    if(event.shiftKey && document.activeElement===first){event.preventDefault();last?.focus();}
    else if(!event.shiftKey && document.activeElement===last){event.preventDefault();first?.focus();}
  }
  return <dialog ref={dialog} className={`react-company-dialog ${demoView?'demo-view':''}`} aria-labelledby="company-title" onKeyDown={keys} onCancel={e=>{e.preventDefault();onClose();}} onClose={e=>{
    // Escape inside an opaque preview cannot reach our key handler. Chromium can
    // issue a non-cancelable native close there. If the guarded parent kept this
    // card mounted, restore the modal instead of hiding its unsaved forms.
    const node=e.currentTarget;if(mounted.current&&node.isConnected&&!node.open){node.showModal();node.querySelector<HTMLButtonElement>('[aria-label="Закрыть карточку"]')?.focus();}
  }}>
    <header className="react-detail-header"><div><p className="caption">{company?.is_demo?'DEMO · учебная компания':'Карточка компании'}</p><h2 id="company-title">{company?.name??'Компания'}</h2>{company?<p className="caption">{company.city} · {company.category||'Без категории'}</p>:null}</div><button className="icon-button" autoFocus aria-label="Закрыть карточку" disabled={workspaceBusy} onClick={onClose}>×</button></header>
    {error?<div className="react-detail-content"><p ref={errorNode} tabIndex={-1} className="react-error" role="alert">{error}</p><button className="button secondary" onClick={()=>setAttempt(n=>n+1)}>Повторить загрузку карточки</button></div>:company?<CompanyEditor initial={company} statuses={statuses} templates={templates} onDemoView={setDemoView} guard={guard} mutate={mutate} reload={()=>setAttempt(n=>n+1)} rememberRoute={rememberRoute} workspaceBusy={workspaceBusy} onLinksChanged={onLinksChanged}/>:<p className="react-detail-content" role="status">Загружаем сведения…</p>}
  </dialog>;
}

function CompanyEditor({initial,statuses,templates,onDemoView,guard,mutate,reload,rememberRoute,workspaceBusy,onLinksChanged}:{initial:CompanyDetail;statuses:string[];templates:DemoTemplate[];onDemoView:(value:boolean)=>void;guard:Guard;mutate:Mutation;reload:()=>void;rememberRoute:()=>void;workspaceBusy:boolean;onLinksChanged:()=>void}){
  const AccessPanel=serverMode()?ServerPublicationPanel:PublicationPanel;
  const [c,setCompany]=useState(initial),[tab,setTab]=useState<'info'|'contacts'|'history'|'message'|'demo'>(()=>{const value=new URLSearchParams(location.hash.slice(1)).get('tab');return value==='publication'?'demo':value==='contacts'||value==='history'||value==='message'||value==='demo'?value:'info';});
  const destinationTabs=useRef<Partial<Record<'demo'|'history',HTMLButtonElement|null>>>({});
  function changeTab(next:'info'|'contacts'|'history'|'message'|'demo',focus=false){setTab(next);const query=new URLSearchParams(location.hash.slice(1));if(next!=='info')query.set('tab',next);else query.delete('tab');history.replaceState(null,'',location.pathname+'#'+query);rememberRoute();if(focus&&next in destinationTabs.current)destinationTabs.current[next as 'demo'|'history']?.focus();}
  useEffect(()=>{onDemoView(tab==='demo');},[tab,onDemoView]);
  useEffect(()=>{const labels={info:'Сведения',contacts:'Контакты',history:'История',message:'Сообщение',demo:'Макет сайта'};document.title=`${c.name} — ${labels[tab]} · Lead Hunter`;},[c.name,tab]);
  const [tags,setTags]=useState(c.tags.join(', ')),[status,setStatus]=useState(c.status),[note,setNote]=useState(''),[date,setDate]=useState(c.next_contact);
  const [ownBusy,setBusy]=useState(false),[error,setError]=useState(''),[message,setMessage]=useState('');
  const [messageBusy,setMessageBusy]=useState(false),[demoBusy,setDemoBusy]=useState(false),[publicationBusy,setPublicationBusy]=useState(false),[contactsBusy,setContactsBusy]=useState(false);
  const busy=ownBusy||workspaceBusy||messageBusy||demoBusy||publicationBusy||contactsBusy;
  const saving=useRef(false),leaving=useRef(false),errorNode=useRef<HTMLParagraphElement>(null);
  const tagBase=useRef(tags),contactBase=useRef({status,date}),contactsActivity=useRef<EditorActivity>({dirty:false,busy:false});
  const messageActivity=useRef<EditorActivity>({dirty:false,busy:false}),demoActivity=useRef<EditorActivity>({dirty:false,busy:false});
  const publicationActivity=useRef<EditorActivity>({dirty:false,busy:false});
  const [demoDirty,setDemoDirty]=useState(false);
  const links=useRef<HTMLDivElement>(null),editorStart=useRef<HTMLDivElement>(null);
  function focusSection(element:HTMLDivElement|null){
    element?.focus({preventScroll:true});
    element?.scrollIntoView({block:'start'});
  }
  useEffect(()=>{
    if(new URLSearchParams(location.hash.slice(1)).get('tab')==='publication')focusSection(links.current);
  },[]);
  const dirtyTags=tags!==tagBase.current,dirtyContact=status!==contactBase.current.status||note!==''||date!==contactBase.current.date,dirty=dirtyTags||dirtyContact;
  const drafts=useRef({tags:dirtyTags,contact:dirtyContact});drafts.current={tags:dirtyTags,contact:dirtyContact};
  function accept(next:CompanyDetail,saved?:'tags'|'contact'){
    if(saved==='tags'||!drafts.current.tags){const value=next.tags.join(', ');tagBase.current=value;setTags(value);}
    if(saved==='contact'||!drafts.current.contact){contactBase.current={status:next.status,date:next.next_contact};setStatus(next.status);setDate(next.next_contact);if(saved==='contact')setNote('');}
    setCompany(current=>{
      // Facts/contact reads can carry snapshots taken before another form's
      // confirmed save. Keep independent versioned results monotonic.
      const olderDraft=(next.draft?.revision??0)<(current.draft?.revision??0);
      const olderDemo=(next.demo?.version??0)<(current.demo?.version??0);
      return {...next,draft:olderDraft?current.draft:next.draft,
        demo:olderDemo?current.demo:next.demo,
        demo_versions:olderDemo?current.demo_versions:next.demo_versions,
        screenshot_storage:next.screenshot_storage??current.screenshot_storage};
    });
  }
  useEffect(()=>{guard.current=()=>!saving.current&&!workspaceBusy&&!messageBusy&&!contactsActivity.current.busy&&!messageActivity.current.busy&&!demoActivity.current.busy&&!publicationActivity.current.busy && (!(dirty||contactsActivity.current.dirty||messageActivity.current.dirty||demoActivity.current.dirty||publicationActivity.current.dirty) || confirm('Есть несохранённые изменения в карточке. Закрыть без сохранения?'));return()=>{guard.current=()=>true;};},[dirty,guard,workspaceBusy,messageBusy,demoBusy,publicationBusy,contactsBusy]);
  useEffect(()=>{const prevent=(e:BeforeUnloadEvent)=>{if(!leaving.current && (dirty||saving.current||contactsActivity.current.dirty||contactsActivity.current.busy||messageActivity.current.dirty||demoActivity.current.dirty||messageActivity.current.busy||demoActivity.current.busy||publicationActivity.current.dirty||publicationActivity.current.busy))e.preventDefault();};const returned=()=>{leaving.current=false;};window.addEventListener('beforeunload',prevent);window.addEventListener('pageshow',returned);return()=>{window.removeEventListener('beforeunload',prevent);window.removeEventListener('pageshow',returned);};},[dirty]);
  useEffect(()=>{if(error)errorNode.current?.focus();},[error]);
  async function save(kind:'tags'|'contact',event:FormEvent){
    event.preventDefault();if(saving.current||messageActivity.current.busy||demoActivity.current.busy||contactsActivity.current.busy||publicationActivity.current.busy||workspaceBusy)return;saving.current=true;setBusy(true);setError('');setMessage('');
    try{
      const payload=kind==='tags'?{tags:tags.split(',').map(t=>t.trim()).filter(Boolean)}:{status,note,next_contact:date};
      const result=companyDetail(await mutate(`/api/companies/${c.id}/${kind==='tags'?'metadata':'contact'}`,payload),c.id);
      accept(result,kind);
      setMessage(kind==='tags'?'Теги сохранены.':'Запись добавлена в историю. Сообщение не отправлялось.');
    }catch(e){setError(errorText(e));}finally{saving.current=false;setBusy(false);}
  }
  async function clearHistory(){
    if(saving.current||busy||workspaceBusy||contactsActivity.current.busy||messageActivity.current.busy||demoActivity.current.busy||publicationActivity.current.busy||!c.history.length)return;
    if(!confirm('Очистить историю взаимодействий и комментарии? Текущий статус, напоминание, сообщения и демо сохранятся.'))return;
    saving.current=true;setBusy(true);setError('');
    try{const next=companyDetail(await mutate(`/api/companies/${c.id}/clear-history`,{ids:c.history.map(h=>h.id),confirm:true}),c.id);accept(next);setMessage('История очищена. Статус и напоминание сохранены.');}
    catch(e){setError(errorText(e));}finally{saving.current=false;setBusy(false);}
  }
  async function move(action:string){
    if(saving.current||workspaceBusy||contactsActivity.current.busy||messageActivity.current.busy||demoActivity.current.busy||publicationActivity.current.busy || ((dirty||contactsActivity.current.dirty||messageActivity.current.dirty||demoActivity.current.dirty||publicationActivity.current.dirty) && !confirm('Переместить компанию и закрыть несохранённые правки?')))return;
    saving.current=true;setBusy(true);setError('');setMessage('');
    try{await mutate('/api/companies/bulk',{ids:[c.id],action});reload();}catch(e){setError(errorText(e));}finally{saving.current=false;setBusy(false);}
  }
  return <>
    <nav className="react-detail-navigation" aria-label="Раздел карточки"><button className="button secondary" aria-pressed={tab==='info'} onClick={()=>changeTab('info')}>Сведения</button><button className="button secondary" aria-pressed={tab==='contacts'} onClick={()=>changeTab('contacts')}>Контакты</button><button ref={el=>{destinationTabs.current.history=el;}} className="button secondary" aria-pressed={tab==='history'} onClick={()=>changeTab('history')}>История</button><button className="button secondary" aria-pressed={tab==='message'} onClick={()=>changeTab('message')}>Сообщение</button><button ref={el=>{destinationTabs.current.demo=el;}} className="button secondary" aria-pressed={tab==='demo'} onClick={()=>changeTab('demo')}>Макет сайта</button></nav>
    <div className="react-detail-content" onKeyDown={e=>{if(e.key.toLowerCase()==='d'&&!e.ctrlKey&&!e.metaKey&&!e.altKey&&!(e.target instanceof Element&&e.target.closest('input,textarea,select,button,a,[contenteditable=true]'))){e.preventDefault();changeTab('demo');}}}>
      {tab!=='demo'?<div className="react-detail-summary"><span className={`source-badge ${c.is_demo?'':'own'}`}>{c.is_demo?'DEMO':c.parser_source?.url?.includes('2gis')?'2ГИС':c.parser_source?.url?.includes('openstreetmap')?'OSM':'Свои данные'}</span><strong>{c.opportunity.label}</strong><span>{c.lifecycle==='active'?'В работе':c.lifecycle==='archive'?'В архиве':'В корзине'}</span></div>:null}
      <p className="react-feedback" role="status">{dirty?'Есть несохранённые изменения. ':''}{message}</p>
      {error?<p ref={errorNode} tabIndex={-1} className="react-error" role="alert">{error}</p>:null}
      <section hidden={tab!=='info'} aria-label="Сведения компании"><div className="next-action-box"><div><span>Следующий шаг</span><strong>{c.next_action}</strong><p>{c.next_reason}</p></div><button className="button primary" disabled={busy||workspaceBusy} onClick={()=>changeTab(c.has_demo?'message':(c.contact_methods?.some(x=>x.kind!=='website')?'demo':'contacts'),true)}>{c.has_demo?'Открыть сообщение':c.contact_methods?.some(x=>x.kind!=='website')?'Подготовить демо':'Добавить контакты'}</button></div><PriorityScore assessment={c.prospect_assessment}/><PriorityDetails assessment={c.prospect_assessment}/>{c.prospect_assessment?.activity?<section className="company-activity surface"><h3>{c.prospect_assessment.activity.label}</h3><p className="caption">{c.prospect_assessment.activity.explanation}</p><ul>{c.prospect_assessment.activity.signals.map(x=><li key={x}>{x}</li>)}</ul></section>:null}

        {c.parser_data?.opening_hours?<p>Режим работы из источника: {c.parser_data.opening_hours}</p>:null}{c.parser_data?.description?<p>{c.parser_data.description}</p>:null}<h3>Присутствие в интернете</h3><p><strong>{c.presence_label}</strong></p><p className="caption">{c.presence_reason}</p>
        <CompanyFacts company={c}/><dl className="facts">{[['Добавлено',timestamp(c.created_at)],['Статус работы',c.status]].map(([label,value])=><div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
        <details className="company-provenance"><summary>Источник и проверка сведений</summary><div className="evidence-box"><strong>{c.is_demo?'Вымышленные учебные сведения':c.parser_source?.url?.includes('2gis')?'2ГИС':c.parser_source?.url?.includes('openstreetmap')?'OpenStreetMap':'Ручной ввод / импорт'}</strong><p>{c.source_note||'Дополнительное описание источника не указано.'}</p>{c.checked_sources?<p>Проверено: {c.checked_sources}</p>:null}</div>
        <p className="caption">{c.is_demo?'Тестовая запись не является реальной организацией.':'Импортированная ссылка сама по себе не подтверждает принадлежность сайта. Контакты и источники доступны выше; актуальность уточняется у компании.'}</p></details>
        <h3>Организация работы</h3><form className="react-crm-form" onSubmit={e=>void save('tags',e)}><label>Теги через запятую<input name="tags" autoComplete="off" maxLength={318} value={tags} onChange={e=>setTags(e.target.value)} disabled={busy}/></label><p className="caption">До 10 тегов, до 30 символов каждый.</p><button className="button secondary" disabled={busy||!dirtyTags}>Сохранить теги</button></form>
        <div className="form-actions">{(c.lifecycle==='active'?[['archive','В архив'],['trash','В корзину']]:[['restore','Восстановить'],...(c.lifecycle==='archive'?[['trash','В корзину']]:[])]).map(([action,label])=><button className="button secondary" key={action} disabled={busy} onClick={()=>void move(action)}>{label}</button>)}</div><p className="caption">Перемещение сохраняет историю, тексты и версии демо. Архив и корзина снимают локальный доступ к демо-ссылкам.</p>
      </section>
      <section hidden={tab!=='contacts'} aria-label="Контактные сведения"><h3>Контакты</h3><ContactEditor company={c} locked={busy} onUpdate={accept} activity={contactsActivity} onBusy={setContactsBusy} mutate={mutate}/></section>
      <section hidden={tab!=='history'} aria-label="История работы">
        <h3>Следующее действие</h3><form className="react-crm-form" onSubmit={e=>void save('contact',e)}><label>Статус работы<select aria-label="Статус работы" name="status" autoComplete="off" value={status} disabled={busy} onChange={e=>setStatus(e.target.value)}>{statuses.map(s=><option key={s}>{s}</option>)}</select></label><label>Комментарий<textarea aria-label="Комментарий" name="note" autoComplete="off" maxLength={4000} rows={4} value={note} disabled={busy} onChange={e=>setNote(e.target.value)}/></label><label>Следующий контакт<input name="next_contact" autoComplete="off" type="date" value={date} disabled={busy} onChange={e=>setDate(e.target.value)}/></label><p className="caption">Пустая дата снимает напоминание. Для статусов «Отказ» и «Завершено» оно не показывается. Внешние уведомления и отправка не подключены.</p><button className="button primary" disabled={busy||!dirtyContact}>{busy?'Сохраняем…':'Сохранить в истории'}</button></form>
        <div className="history-heading"><h3>История взаимодействий</h3><button className="button secondary" disabled={busy||workspaceBusy||!c.history.length} onClick={()=>void clearHistory()}>Очистить историю карточки</button></div>{c.history.length?<ol className="react-crm-timeline">{c.history.map(h=><li key={h.id}><div><strong>{h.status}</strong><time dateTime={h.created_at}>{timestamp(h.created_at)}</time></div>{h.note?<p>{h.note}</p>:null}{h.next_contact?<small>Следующий контакт: {h.next_contact}</small>:null}</li>)}</ol>:<p className="caption">Пока нет записей. Сохраните первый шаг работы.</p>}
      </section>
      <section hidden={tab!=='message'}><MessageEditor company={c} visible={tab==='message'} workspaceBusy={busy||contactsActivity.current.busy} mutate={mutate} onUpdate={accept} activity={messageActivity} onBusy={setMessageBusy} onHistory={()=>changeTab('history',true)}/></section>
      <section hidden={tab!=='demo'} className="site-tab">
        <div ref={editorStart} tabIndex={-1}><DemoEditor company={c} templates={templates} visible={tab==='demo'}
          workspaceBusy={busy||contactsActivity.current.busy} mutate={mutate}
          onUpdate={next=>setCompany(current=>({...current,demo:next.demo,demo_versions:next.demo_versions}))}
          activity={demoActivity} onBusy={setDemoBusy} onDirtyChange={setDemoDirty} onAccess={()=>focusSection(links.current)}/></div>
        {c.demo?<div ref={links} tabIndex={-1}>
          {demoDirty?<small className="caption">Сохраните изменения, чтобы открыть доступ к новой версии.</small>:null}
          <AccessPanel company={c} visible={tab==='demo'} workspaceBusy={busy||contactsActivity.current.busy} draftDirty={demoDirty}
            mutate={mutate} activity={publicationActivity} onBusy={setPublicationBusy}
            onDemo={()=>focusSection(editorStart.current)} onLinksChanged={onLinksChanged}/>
        </div>:null}
      </section>
      <button className="text-link" disabled={busy||contactsActivity.current.busy} onClick={()=>{if(!(dirty||contactsActivity.current.dirty||messageActivity.current.dirty||demoActivity.current.dirty||publicationActivity.current.dirty) || confirm('Загрузить свежую карточку и сбросить несохранённые правки?'))reload();}}>Обновить карточку</button>
    </div>
  </>;
}
