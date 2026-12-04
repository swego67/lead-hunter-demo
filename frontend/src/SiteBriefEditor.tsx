import {writeClipboard} from './clipboard';
import { useEffect, useRef, useState } from 'react';
import { request } from './api';
import { messageOf } from './navigation';
import type { DemoConfig, SiteBrief } from './demoTypes';

const directions=[
  {id:'editorial',title:'Редакционный',description:'Крупный заголовок, асимметрия и свободное поле.'},
  {id:'spatial',title:'Пространственный',description:'Один объёмный акцент и выразительная глубина.'},
  {id:'minimal',title:'Спокойный',description:'Чистая композиция с вниманием к содержанию.'},
] as const;
type Materials=Pick<DemoConfig,'title'|'description'|'about'|'eyebrow'|'services'>;

export function SiteBriefEditor({company,materials,value,onChange,disabled}:{
  company:{id:number;name:string;city:string;category:string};materials:Materials;value:SiteBrief;
  onChange:(value:SiteBrief)=>void;disabled:boolean;
}){
  const signature=JSON.stringify({company,materials,value}),current=useRef(signature);current.current=signature;
  const [result,setResult]=useState<{prompt:string;signature:string}|null>(null),[busy,setBusy]=useState(false),[error,setError]=useState(''),[message,setMessage]=useState('');
  const pending=useRef<AbortController|null>(null),locked=useRef(false),alive=useRef(false),output=useRef<HTMLTextAreaElement>(null),errorNode=useRef<HTMLParagraphElement>(null);
  useEffect(()=>{alive.current=true;return()=>{alive.current=false;pending.current?.abort();};},[]);
  useEffect(()=>{if(error&&errorNode.current?.getClientRects().length)errorNode.current.focus();},[error]);
  const stale=Boolean(result&&result.signature!==signature);
  function edit<K extends keyof SiteBrief>(key:K,next:SiteBrief[K]){onChange({...value,[key]:next});setMessage('');setError('');}
  async function prepare(){
    if(disabled||locked.current)return;
    if(!value.goal.trim()){setError('Укажите цель персонального сайта. Бриф сохранён в редакторе.');return;}
    locked.current=true;setBusy(true);setError('');setMessage('');
    const snapshot=signature,controller=new AbortController();pending.current=controller;
    try{
      const response=await request(`/api/companies/${company.id}/demo-design-prompt`,{...materials,design_brief:value},controller.signal);
      if(response.version!=='site-brief-v1'||response.ai_called!==false||typeof response.prompt!=='string'||!response.prompt.trim()||response.prompt.length>15000)throw new Error('Не удалось проверить подготовленное задание.');
      if(alive.current){
        if(current.current!==snapshot){setMessage('Материалы изменились во время подготовки. Соберите задание заново; прежний результат оставлен.');return;}
        setResult({prompt:response.prompt,signature:snapshot});setMessage('Задание подготовлено локально. Модель не вызывалась; сайт ещё не создавался.');
      }
    }catch(e){if(alive.current&&!controller.signal.aborted)setError(messageOf(e));}
    finally{locked.current=false;if(alive.current)setBusy(false);}
  }
  async function copy(){
    if(!result||stale)return;
    try{await writeClipboard(result.prompt);if(alive.current)setMessage('Задание скопировано. Перед передачей модели проверьте данные.');}
    catch{if(alive.current){output.current?.focus();output.current?.select();setMessage('Буфер недоступен. Текст выделен — скопируйте его вручную.');}}
  }
  return <section className="react-site-brief" aria-label="Персональный сайт по брифу">
    <div className="react-site-brief-heading"><div><p className="eyebrow">За пределами шаблона</p><h3>Сначала — характер.<br/>Затем — сайт.</h3><p>Если готовое оформление не подходит, соберите задание под конкретного клиента.</p></div><span className="react-site-brief-stage">01 / Бриф</span></div>
    <p className="react-site-brief-note">Сейчас доступна подготовка задания без ИИ. Персональная генерация появится после проверки модели. Предпросмотр ниже показывает выбранное оформление.</p>
    <fieldset disabled={disabled} className="react-site-brief-fields"><legend>Что важно клиенту</legend>
      <div className="react-site-brief-pair"><label>Цель сайта<input name="site_goal" aria-label="Цель сайта" autoComplete="off" value={value.goal} maxLength={300} placeholder="Например, получить заявки на дизайн интерьера" onChange={e=>edit('goal',e.target.value)}/></label><label>Аудитория<input name="site_audience" aria-label="Аудитория сайта" autoComplete="off" value={value.audience} maxLength={300} placeholder="Для кого создаём сайт" onChange={e=>edit('audience',e.target.value)}/></label></div>
      <div className="react-site-brief-pair"><label>Пожелания к новому сайту<textarea name="site_wishes" aria-label="Пожелания к новому сайту" rows={3} maxLength={1500} value={value.wishes} placeholder="Настроение, акценты, необходимые разделы" onChange={e=>edit('wishes',e.target.value)}/></label><label>Что не подошло в прежнем варианте<textarea name="site_avoid" aria-label="Что не подошло в прежнем варианте" rows={3} maxLength={800} value={value.avoid} placeholder="Что нужно изменить или исключить" onChange={e=>edit('avoid',e.target.value)}/></label></div>
      <fieldset className="react-site-directions"><legend>Направление композиции</legend><div>{directions.map(d=><label key={d.id} className={`react-site-direction ${value.direction===d.id?'selected':''}`}><input type="radio" name={`site_direction_${company.id}`} value={d.id} checked={value.direction===d.id} onChange={()=>edit('direction',d.id)}/><span className={`react-site-direction-art ${d.id}`} aria-hidden="true"><i/><i/><i/></span><strong>{d.title}</strong><span>{d.description}</span></label>)}</div></fieldset>
      <label className="react-site-motion">Движение<select name="site_motion" aria-label="Движение на персональном сайте" value={value.motion} onChange={e=>edit('motion',e.target.value as SiteBrief['motion'])}><option value="soft">Мягкое, с поддержкой уменьшения анимации</option><option value="none">Без анимации</option></select></label>
    </fieldset>
    <div className="form-actions"><button className="button primary" disabled={disabled||busy} onClick={()=>void prepare()}>{busy?'Подготавливаем…':'Подготовить задание для сайта'}</button><span className="caption">Бриф сохранится вместе с новой версией демо.</span></div>
    {error?<p className="react-error" role="alert" ref={errorNode} tabIndex={-1}>{error}</p>:null}
    <p className="react-feedback" role="status">{stale?'Задание устарело после изменения материалов. Подготовьте его заново.':message}</p>
    {result?<div className="react-site-prompt"><div className="form-actions"><h4>Задание для генератора</h4><button className="button secondary" disabled={stale} onClick={()=>void copy()}>Скопировать задание</button></div><p className="caption">Включены название, город, категория и тексты демо. Контакты, фотографии и CRM автоматически не добавляются.</p><textarea ref={output} readOnly aria-label="Задание для генератора" value={result.prompt} rows={12} spellCheck={false}/></div>:null}
  </section>;
}
