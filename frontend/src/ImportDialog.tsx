import { useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import {request,record} from './api';

export function ImportDialog({mode,onClose,onSubmit}:{mode:'add'|'csv';onClose:()=>void;onSubmit:(payload:unknown)=>Promise<void>}) {
  const dialog=useRef<HTMLDialogElement>(null),mounted=useRef(false),saving=useRef(false);
  const errorNode=useRef<HTMLParagraphElement>(null);
  const [csv,setCsv]=useState(''),[xlsx,setXlsx]=useState(''),[filename,setFilename]=useState(''),[preview,setPreview]=useState<{total:number;sample:{name:string;city:string;contacts:number;is_demo:boolean}[]}|null>(null);
  const file=useRef<HTMLInputElement>(null);
  const [error,setError]=useState(''),[busy,setBusy]=useState(false),[dirty,setDirty]=useState(false);
  useEffect(()=>{const previous=document.activeElement;const node=dialog.current!;mounted.current=true;node.showModal();return()=>{mounted.current=false;node.close();queueMicrotask(()=>{if(document.querySelector('dialog[open]'))return;if(previous instanceof HTMLElement&&previous.isConnected)previous.focus();else document.getElementById('main')?.focus();});};},[]);
  useEffect(()=>{if(error)errorNode.current?.focus();},[error]);
  useEffect(()=>{if(!dirty&&!busy)return;const prevent=(e:BeforeUnloadEvent)=>{e.preventDefault();};window.addEventListener('beforeunload',prevent);return()=>window.removeEventListener('beforeunload',prevent);},[dirty,busy]);
  function close(){if(!saving.current && (!dirty || confirm('Закрыть форму без сохранения?')))onClose();}
  async function submit(event:FormEvent<HTMLFormElement>){
    event.preventDefault();if(saving.current)return;saving.current=true;setBusy(true);setError('');
    const values=Object.fromEntries(new FormData(event.currentTarget));
    try {await onSubmit(mode==='csv'?(xlsx?{xlsx_base64:xlsx}:{csv_text:csv}):{records:[values]});onClose();}
    catch(e){setError(e instanceof Error?e.message:'Не удалось сохранить данные');}
    finally{saving.current=false;if(mounted.current)setBusy(false);}
  }
  async function chooseFile(value:File|undefined){
    if(!value||saving.current)return;saving.current=true;setBusy(true);setError('');
    try{
      if(value.size>5_000_000||!value.size)throw new Error('Выберите CSV или XLSX до 5 МБ');
      let data:Record<string,string>;
      if(/\.xlsx$/i.test(value.name)){
        const encoded=await new Promise<string>((resolve,reject)=>{const r=new FileReader();r.onload=()=>typeof r.result==='string'?resolve(r.result.split(',')[1]??''):reject(new Error('Файл не прочитан'));r.onerror=()=>reject(new Error('Файл не прочитан'));r.readAsDataURL(value);});data={xlsx_base64:encoded};
      }else if(/\.csv$/i.test(value.name)){
        const text=await value.text();if(text.includes('\uFFFD'))throw new Error('Сохраните CSV в кодировке UTF-8');data={csv_text:text};
      }else throw new Error('Поддерживаются CSV и XLSX; XLS/XLSM сохраните как XLSX со значениями');
      const result=await request('/api/import-preview',data);
      if(!Number.isInteger(result.total)||Number(result.total)<1||!Array.isArray(result.sample)||!result.sample.every(v=>record(v)&&typeof v.name==='string'&&typeof v.city==='string'&&typeof v.contacts==='number'&&typeof v.is_demo==='boolean'))throw new Error('Предпросмотр файла не прочитан');
      if(mounted.current){setXlsx(data.xlsx_base64??'');setCsv(data.csv_text??'');setFilename(value.name);setPreview(result as unknown as typeof preview);setDirty(true);}
    }catch(e){if(mounted.current)setError((e instanceof Error?e.message:'Файл не прочитан')+'. Прежний ввод оставлен.');}finally{saving.current=false;if(file.current)file.current.value='';if(mounted.current)setBusy(false);}
  }
  return <dialog ref={dialog} aria-labelledby="import-title" onKeyDown={event=>{if(event.key==='Escape'){event.preventDefault();event.stopPropagation();close();}}} onCancel={event=>{event.preventDefault();close();}} onClose={event=>{const node=event.currentTarget;if(mounted.current&&node.isConnected&&!node.open)node.showModal();}}><div className="react-dialog"><div className="react-dialog-heading"><h2 id="import-title">{mode==='add'?'Добавить компанию':'Импорт компаний'}</h2><button className="icon-button" aria-label="Закрыть форму" disabled={busy} onClick={close}>×</button></div><p className="caption">Собственные сведения. Импортированная ссылка остаётся кандидатом, пока вы не подтвердите связь сайта с компанией.</p><form onSubmit={submit} onChange={()=>setDirty(true)}>
    {mode==='csv'?<><label>Файл CSV / XLSX<input ref={file} type="file" aria-label="Файл компаний CSV или XLSX" accept=".csv,.xlsx" disabled={busy} onChange={e=>void chooseFile(e.target.files?.[0])}/></label>{preview?<div className="evidence-box" aria-label="Предпросмотр импорта"><strong>{filename} · компаний: {preview.total}</strong><p className="caption">Файл проверен локально. В базу ещё ничего не добавлено.</p><ul>{preview.sample.map((c,i)=><li key={i}>{c.is_demo?'DEMO · ':''}{c.name} · {c.city} · контактов {c.contacts}</li>)}</ul><button type="button" className="text-link" disabled={busy} onClick={()=>{setXlsx('');setCsv('');setPreview(null);setFilename('');}}>Убрать файл</button></div>:null}<label>Данные CSV<textarea name="csv_text" aria-label="Данные CSV" aria-describedby="csv-format-help" required={!xlsx} disabled={busy||!!xlsx} value={csv} onChange={e=>{setCsv(e.target.value);setPreview(null);setFilename('');}} maxLength={900000} rows={10} placeholder={'name,city,category\nСтудия,Москва,Дизайн интерьера'} autoComplete="off"/><small id="csv-format-help">CSV UTF-8 до 900 000 символов или первый лист XLSX до 5 МБ, до 5000 компаний. Экспорт GOAT Parser 1.1.4 принимается с исходными заголовками: контакты переносятся, оценки/статусы/макеты GOAT не присваиваются нашим данным. XLSX с формулами сохраните как значения. Для полного переноса своей базы используйте резервную копию.</small></label></>:<>{[['name','Название',200,true],['city','Город',120,true],['country','Страна',120,false],['category','Категория',160,false],['phone','Телефон',100,false],['website','Сайт',1500,false]].map(([name,label,length,required])=><label key={String(name)}>{String(label)}<input name={String(name)} aria-label={String(label)} maxLength={Number(length)} required={Boolean(required)} type={name==='website'?'url':name==='phone'?'tel':'text'} autoComplete={name==='phone'?'tel':'off'} placeholder={name==='website'?'https://example.com…':undefined}/></label>)}</>}
    {error?<p ref={errorNode} tabIndex={-1} className="react-error" role="alert">{error}</p>:null}<div className="form-actions"><button type="button" className="button secondary" onClick={close} disabled={busy}>Отмена</button><button type="submit" className="button primary" disabled={busy}>{busy?'Сохраняем…':mode==='add'?'Добавить компанию':'Импортировать'}</button></div></form></div></dialog>;
}
