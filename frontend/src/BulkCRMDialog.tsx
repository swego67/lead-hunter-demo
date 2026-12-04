import {useEffect,useRef,useState} from 'react';
import type {RefObject} from 'react';
import type {Company} from './types';
import type {Mutation} from './navigation';
import {messageOf} from './navigation';
import {request,record,RequestError,workspace} from './api';
import {salesStages as stages} from './crmTypes';

type Item={id:number;revision:string};
type Changes={stage?:string;tags_add?:string[];tags_remove?:string[];next_contact?:string};
type Command={operation_id:string;items:Item[];changes:Changes};
const splitTags=(raw:string)=>raw.split(',').map(x=>x.trim()).filter(Boolean);
function readResult(value:unknown):{changed:number;selected:number}{
  if(!record(value)||!Number.isSafeInteger(value.changed)||!Number.isSafeInteger(value.selected)||Number(value.changed)<0||Number(value.changed)>Number(value.selected))throw new Error('Не удалось прочитать подтверждение. Проверьте исход операции.');
  return {changed:Number(value.changed),selected:Number(value.selected)};
}

export function BulkCRMDialog({companies,mutate,refresh,onClose,guard}:{companies:Company[];mutate:Mutation;refresh:()=>Promise<void>;onClose:()=>void;guard:RefObject<()=>boolean>}){
  const [snapshot,setSnapshot]=useState(()=>companies.map(c=>({...c}))),[stageEnabled,setStageEnabled]=useState(false),[stage,setStage]=useState<string>('Написал');
  const [add,setAdd]=useState(''),[remove,setRemove]=useState(''),[dateMode,setDateMode]=useState('keep'),[date,setDate]=useState('');
  const [busy,setBusy]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState(''),[done,setDone]=useState(false),[conflict,setConflict]=useState(false),[uncertain,setUncertain]=useState(false),[retry,setRetry]=useState(false);
  const dialog=useRef<HTMLDialogElement>(null),errorNode=useRef<HTMLParagraphElement>(null),locked=useRef(false),alive=useRef(false),pending=useRef<Command|null>(null);
  const dirty=stageEnabled||!!add.trim()||!!remove.trim()||dateMode!=='keep';
  const changes:Changes={...(stageEnabled?{stage}:{}),...(add.trim()?{tags_add:splitTags(add)}:{}),...(remove.trim()?{tags_remove:splitTags(remove)}:{}),...(dateMode==='set'?{next_contact:date}:dateMode==='clear'?{next_contact:''}:{})};
  useEffect(()=>{const previous=document.activeElement,node=dialog.current!;alive.current=true;node.showModal();return()=>{alive.current=false;node.close();if(previous instanceof HTMLElement&&previous.isConnected)previous.focus();};},[]);
  useEffect(()=>{if(error)errorNode.current?.focus();},[error]);
  useEffect(()=>{guard.current=()=>!locked.current&&(done||!dirty&&!uncertain||confirm(uncertain?'Исход операции ещё не проверен. Покинуть форму?':'Закрыть форму без сохранения изменений?'));return()=>{guard.current=()=>true;};},[guard,dirty,done,uncertain]);
  useEffect(()=>{const prevent=(e:BeforeUnloadEvent)=>{if(locked.current||!done&&(dirty||uncertain))e.preventDefault();};window.addEventListener('beforeunload',prevent);return()=>window.removeEventListener('beforeunload',prevent);},[dirty,done,uncertain]);
  const close=()=>{if(guard.current())onClose();};
  const start=()=>{if(locked.current)return false;locked.current=true;setBusy(true);setError('');setNotice('');return true;};
  const finish=()=>{locked.current=false;if(alive.current)setBusy(false);};
  function success(value:unknown){const result=readResult(value);if(alive.current){setDone(true);setUncertain(false);setRetry(false);setNotice(`Изменено компаний: ${result.changed} из ${result.selected}. Остальные уже соответствовали выбранным условиям.`);}pending.current=null;}
  async function save(){
    if(done||conflict||uncertain&&!retry||!dirty||!start())return;
    pending.current??={operation_id:crypto.randomUUID().replaceAll('-',''),items:snapshot.map(c=>({id:c.id,revision:c.crm_revision!})),changes};
    try{success(await mutate('/api/crm/bulk',pending.current));}
    catch(e){if(alive.current){setError(messageOf(e));if(e instanceof RequestError&&!e.uncertain){pending.current=null;setUncertain(false);setRetry(false);setConflict(e.status===409);}else{setUncertain(true);setRetry(false);}}}
    finally{finish();}
  }
  async function check(){
    if(!pending.current||!start())return;
    try{const result=await request('/api/crm/operations/'+pending.current.operation_id);if(result.operation!==null){success(result.operation);await refresh();}else if(alive.current){setRetry(true);setNotice('Сохранённая операция пока не найдена. Можно повторить тот же запрос: его ID и состав сохранены.');}}
    catch(e){if(alive.current)setError(messageOf(e));}finally{finish();}
  }
  async function reload(){
    if(uncertain||!start())return;
    try{const current=workspace(await request('/api/state')),ids=new Set(snapshot.map(c=>c.id)),next=current.companies.filter(c=>ids.has(c.id));
      if(next.length!==snapshot.length||next.some(c=>c.lifecycle!=='active'||!c.crm_revision))throw new Error('Часть выбора недоступна или перемещена в архив. Закройте форму и выберите активные компании заново.');
      if(alive.current){setSnapshot(next);setConflict(false);setNotice('Выбранные карточки перечитаны. Ваш ввод сохранён; проверьте изменения перед сохранением.');}
    }catch(e){if(alive.current)setError(messageOf(e));}finally{finish();}
  }
  const readonly=busy||done||uncertain;
  return <dialog ref={dialog} className="bulk-crm-dialog" aria-labelledby="bulk-crm-title" onCancel={e=>{e.preventDefault();close();}}>
    <div className="react-dialog"><div className="react-dialog-heading"><div><p className="eyebrow">Выбранные компании · {snapshot.length}</p><h2 id="bulk-crm-title">Изменить CRM</h2></div><button className="icon-button" aria-label="Закрыть пакетную CRM" disabled={busy} onClick={close}>×</button></div>
    <p className="caption">Все изменения сохраняются вместе. Если карточка изменилась в другом окне, операция остановится и сохранит ваш ввод.</p>
    <form onSubmit={e=>{e.preventDefault();void save();}}>
      <div className="bulk-crm-scroll">
      <fieldset disabled={readonly} className="bulk-crm-fields"><legend>Что изменить</legend>
        <label className="select-all"><input type="checkbox" checked={stageEnabled} onChange={e=>setStageEnabled(e.target.checked)}/>Изменить этап воронки</label>
        {stageEnabled?<label>Новый этап<select aria-label="Новый этап" value={stage} onChange={e=>setStage(e.target.value)}>{stages.map(s=><option key={s}>{s}</option>)}</select></label>:null}
        <div className="form-grid"><label>Добавить теги<input value={add} onChange={e=>setAdd(e.target.value)} maxLength={330} placeholder="Например: Пилот, Связаться"/></label><label>Убрать теги<input value={remove} onChange={e=>setRemove(e.target.value)} maxLength={330} placeholder="Через запятую"/></label></div>
        <label>Следующий контакт<select aria-label="Следующий контакт" value={dateMode} onChange={e=>setDateMode(e.target.value)}><option value="keep">Оставить текущие даты</option><option value="set">Назначить дату всем</option><option value="clear">Убрать даты у выбранных</option></select></label>
        {dateMode==='set'?<label>Дата следующего контакта<input type="date" required value={date} onChange={e=>setDate(e.target.value)}/></label>:null}
      </fieldset>
      <details className="bulk-crm-preview" open><summary>Проверить выбор · {snapshot.length}</summary><ul>{snapshot.map(c=><li key={c.id}><strong>{c.name}</strong><span>{c.pipeline?.stage??'Новый'}{stageEnabled?` → ${stage}`:''}</span><small>Теги: {c.tags.join(', ')||'нет'} · Контакт: {c.next_contact||'не назначен'}</small></li>)}</ul></details>
      {dirty&&!done?<p className="caption">{stageEnabled?`Этап: ${stage}. `:''}{add.trim()?`Добавить: ${add}. `:''}{remove.trim()?`Убрать: ${remove}. `:''}{dateMode==='set'?`Следующий контакт: ${date||'выберите дату'}.`:dateMode==='clear'?'Даты следующего контакта будут удалены.':''} Личные заметки и контакты компаний сохраняются.</p>:null}
      {error?<p className="react-error" role="alert" ref={errorNode} tabIndex={-1}>{error}</p>:null}<p role="status" aria-live="polite">{notice}</p>
      </div><div className="form-actions">{done?<button type="button" className="button primary" onClick={close}>Готово</button>:<>
        <button className="button primary" disabled={busy||conflict||!dirty||uncertain&&!retry} type="submit">{busy?'Сохраняем…':uncertain?'Повторить ту же операцию':'Сохранить изменения'}</button>
        {uncertain?<button type="button" className="button secondary" disabled={busy} onClick={()=>void check()}>Проверить исход операции</button>:<button type="button" className="button secondary" disabled={busy} onClick={()=>void reload()}>Перечитать выбранные</button>}
      </>}</div>
    </form>
  </div></dialog>;
}
