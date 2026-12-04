import {DemoLinkForMessage} from './DemoLinkForMessage';
import {CloudComposer} from './CloudComposer';
import {writeClipboard} from './clipboard';
import { useEffect, useRef, useState } from 'react';
import type { FormEvent, RefObject } from 'react';
import { companyDetail, request, RequestError } from './api';
import type { CompanyDetail } from './types';
import type { EditorActivity } from './navigation';
import type { Mutation } from './navigation';
import { messageOf } from './navigation';
import { formatTime } from './formatting';

export function MessageEditor({company:c,workspaceBusy,mutate,onUpdate,activity,onBusy,onHistory,visible=true}:{visible?:boolean;company:CompanyDetail;workspaceBusy:boolean;mutate:Mutation;onUpdate:(c:CompanyDetail)=>void;activity:RefObject<EditorActivity>;onBusy:(busy:boolean)=>void;onHistory:()=>void}){
  const [body,setBody]=useState(c.draft?.body??''),base=useRef(body),revision=useRef(c.draft?.revision??0);
  const [busy,setBusy]=useState(false),[error,setError]=useState(''),[message,setMessage]=useState(''),[uncertain,setUncertain]=useState(false),[conflict,setConflict]=useState(false);
  const [observed,setObserved]=useState<CompanyDetail|null>(null);
  const input=useRef<HTMLTextAreaElement>(null),errorNode=useRef<HTMLParagraphElement>(null),locked=useRef(false),alive=useRef(false),controller=useRef<AbortController|null>(null);
  const dirty=body!==base.current,blocked=uncertain||conflict,dirtyNow=useRef(dirty),uncertainNow=useRef(blocked);
  dirtyNow.current=dirty;uncertainNow.current=blocked;
  useEffect(()=>{activity.current={dirty:dirty||blocked,busy};return()=>{activity.current={dirty:false,busy:false};};},[activity,dirty,blocked,busy]);
  useEffect(()=>{alive.current=true;return()=>{alive.current=false;controller.current?.abort();};},[]);
  useEffect(()=>{if(error)errorNode.current?.focus();},[error]);
  useEffect(()=>{
    const incoming=c.draft?.revision??0;
    // A facts/contact GET may finish after a successful save. Its older DTO
    // must never roll the editor or its CAS precondition back.
    if(incoming<revision.current||locked.current||dirtyNow.current||uncertainNow.current)return;
    const value=c.draft?.body??'';base.current=value;revision.current=incoming;setBody(value);
  },[c.draft]);
  function edit(value:string){
    // Protect the keystroke immediately, before effects/background responses
    // can observe the next render. Keep the navigation guard in the same state.
    dirtyNow.current=value!==base.current;
    activity.current={dirty:dirtyNow.current||uncertainNow.current,busy:locked.current};
    setBody(value);setMessage('');
  }
  function start(){if(locked.current||workspaceBusy)return false;locked.current=true;activity.current={dirty:dirty||blocked,busy:true};setBusy(true);onBusy(true);setError('');setMessage('');return true;}
  function finish(){locked.current=false;activity.current={dirty:dirtyNow.current||uncertainNow.current,busy:false};if(alive.current){setBusy(false);onBusy(false);}}
  async function write(generate:boolean){
    if(blocked||locked.current||workspaceBusy)return;
    if(generate&&(c.draft||body)&&!confirm('Подготовить и сохранить новый шаблон вместо существующего текста? Текущий текст будет заменён.'))return;
    if(!generate&&(!body.trim()||Array.from(body.trim()).length>6000)){setError('Введите непустое сообщение до 6000 символов. Текст оставлен в поле.');return;}
    if(!start())return;
    const expected=revision.current;
    try{
      const next=companyDetail(await mutate(`/api/companies/${c.id}/draft`,generate?{expected_revision:expected}:{body,expected_revision:expected}),c.id);
      if(!next.draft||next.draft.revision!==expected+1||!generate&&next.draft.body!==body.trim())throw new Error('Запись черновика не подтверждена.');
      if(!alive.current)return;
      base.current=next.draft.body;revision.current=next.draft.revision;setBody(next.draft.body);setObserved(null);setConflict(false);onUpdate(next);
      setMessage(generate?'Шаблон подготовлен и сохранён. Проверьте сведения перед использованием.':'Черновик сохранён. Сообщение не отправлялось.');
    }catch(e){
      if(!alive.current)return;
      if(e instanceof RequestError&&e.status===409){setConflict(true);setError('Черновик изменился в другом окне. Ваш ввод оставлен. Нажмите «Проверить сохранённый текст» и сравните варианты.');}
      else if(!(e instanceof RequestError)||e.uncertain){setUncertain(true);setError('Исход сохранения неизвестен. Текст оставлен в поле. Проверьте сохранённый текст перед повтором.');}
      else setError(messageOf(e));
    }finally{finish();}
  }
  async function check(){
    if(!start())return;
    controller.current?.abort();const pending=new AbortController();controller.current=pending;
    try{
      const next=companyDetail(await request(`/api/companies/${c.id}`,undefined,pending.signal),c.id);
      if(!alive.current||pending.signal.aborted)return;
      setObserved(next);setMessage('Сохранённый текст прочитан. Ваш ввод оставлен в поле. Сравните тексты и выберите действие.');
    }catch(e){if(alive.current&&!pending.signal.aborted)setError('Не удалось проверить сохранённый текст. '+messageOf(e));}finally{finish();}
  }
  function loadObserved(){if(!observed)return;if(dirty&&!confirm('Заменить введённый текст сохранённым? Несохранённые правки будут потеряны.'))return;const value=observed.draft?.body??'';base.current=value;revision.current=observed.draft?.revision??0;setBody(value);setUncertain(false);setConflict(false);onUpdate(observed);setObserved(null);setError('');setMessage('Загружен сохранённый текст.');}
  function keepInput(){if(!observed)return;base.current=observed.draft?.body??'';revision.current=observed.draft?.revision??0;setUncertain(false);setConflict(false);onUpdate(observed);setObserved(null);setError('');setMessage('Введённый текст сохранён в поле. При необходимости сохраните его отдельным действием.');}
  async function copy(){if(locked.current)return;try{await writeClipboard(body);if(alive.current)setMessage('Текст скопирован. Ничего не отправлено.');}catch{if(alive.current){input.current?.focus();input.current?.select();setMessage('Буфер обмена недоступен. Скопируйте выделенный текст вручную.');}}}
  function submit(e:FormEvent){e.preventDefault();void write(false);}
  const disabled=busy||workspaceBusy;
  return <section className="react-message-editor" aria-label="Черновик сообщения">
    <p className="react-local-badge">Сообщение клиенту. Проверьте сведения перед использованием. Отправка выполняется вами вручную.</p>
    {!c.draft?<p className="caption">Черновик ещё не сохранён. Подготовьте шаблон или напишите свой текст.</p>:<p className="caption">Последнее сохранение: <time dateTime={c.draft.updated_at}>{formatTime(c.draft.updated_at)}</time></p>}
    <p className="react-feedback" role="status">{dirty?'Есть несохранённые изменения. ':''}{message}</p>
    {error?<p className="react-error" ref={errorNode} tabIndex={-1} role="alert">{error}</p>:null}
    <form className="react-crm-form" onSubmit={submit} noValidate>
      <label>Черновик<textarea ref={input} aria-label="Черновик" name="body" autoComplete="off" rows={11} value={body} disabled={disabled} onChange={e=>edit(e.target.value)} aria-describedby="draft-limit"/></label>
      <p className="caption" id="draft-limit">{new Intl.NumberFormat('ru-RU').format(Array.from(body.trim()).length)} / 6000 символов. Один актуальный черновик на компанию.</p>
      <div className="form-actions"><button className="button primary" type="submit" disabled={disabled||blocked}>{busy?'Обрабатываем…':'Сохранить черновик'}</button><button className="button secondary" type="button" disabled={disabled||!body} onClick={()=>void copy()}>Скопировать</button></div>
    </form>
    <DemoLinkForMessage companyId={c.id} visible={visible} disabled={disabled||blocked} apply={url=>{if(body.includes(url)){setMessage('Эта ссылка уже есть в тексте.');return;}edit(body.trim()+'\n\nКонцепт сайта: '+url);setMessage('Ссылка добавлена в поле. Проверьте текст и сохраните черновик.');}}/>
    {!c.is_demo?<CloudComposer companyId={c.id} visible={visible} disabled={disabled||blocked} begin={start} finish={finish} apply={value=>{if(body.trim()&&!confirm('Заменить текст в поле предложением ИИ? Сохранённая версия останется прежней до сохранения.'))return;edit(value);setMessage('Вариант перенесён в поле. Проверьте и сохраните черновик.');}}/>:null}
    <div className="form-actions"><button className="button secondary" disabled={disabled||blocked} onClick={()=>void write(true)}>{c.draft?'Подготовить новый шаблон':'Подготовить черновик'}</button><button className="text-link" disabled={disabled} onClick={()=>void check()}>Проверить сохранённый текст</button></div>
    {observed?<div className="react-message-observed"><h3>Сейчас сохранено на сервере</h3><p className="react-message-text">{observed.draft?.body??'Сохранённого черновика нет.'}</p><div className="form-actions"><button className="button secondary" disabled={disabled} onClick={loadObserved}>Загрузить сохранённый текст</button><button className="button secondary" disabled={disabled} onClick={keepInput}>Оставить мой ввод</button></div></div>:null}
    <p className="caption">Сохранение проверяет исходную ревизию. Если текст изменён в другом окне, сначала прочитайте сохранённый вариант и выберите действие.</p>
    <button className="text-link" disabled={disabled} onClick={onHistory}>Записать результат вручную в истории</button>
  </section>;
}
