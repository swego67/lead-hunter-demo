import {useEffect,useRef,useState} from 'react';
import {record,request} from './api';
import {messageOf} from './navigation';
import {publicDemoUrl} from './externalDemoTypes';

type Card={company_id:number;external_revision:number;version:number;url:string;company:{name:string;city:string};title:string;qr_png:string;qr_modules:number};
export function DemoShareCard({id,revision,version,url,disabled}:{id:number;revision:number;version:number;url:string;disabled:boolean}){
  const [card,setCard]=useState<Card|null>(null),[busy,setBusy]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState('');
  const pending=useRef<AbortController|null>(null),alive=useRef(false),lock=useRef(false);
  useEffect(()=>{alive.current=true;return()=>{alive.current=false;pending.current?.abort();};},[]);
  useEffect(()=>{pending.current?.abort();setCard(null);setError('');setNotice('');setBusy(false);},[id,revision,url,disabled]);
  async function prepare(){
    if(disabled||lock.current)return;pending.current?.abort();const controller=new AbortController();pending.current=controller;setBusy(true);setError('');setCard(null);
    try{const v=await request(`/api/companies/${id}/demo-card?revision=${revision}`,undefined,controller.signal),c=v.card;
      if(v.ok!==true||!record(c)||c.company_id!==id||c.external_revision!==revision||c.version!==version||c.url!==url||!publicDemoUrl(c.url as string)||!record(c.company)||typeof c.company.name!=='string'||typeof c.company.city!=='string'||typeof c.title!=='string'||typeof c.qr_png!=='string'||c.qr_png.length>180000||!/^data:image\/png;base64,[A-Za-z0-9+/]+=*$/.test(c.qr_png)||!Number.isInteger(c.qr_modules)||Number(c.qr_modules)<29||Number(c.qr_modules)>185)throw new Error('Карточка не подтверждена. Перечитайте внешний адрес.');
      if(!controller.signal.aborted&&alive.current)setCard(c as unknown as Card);
    }catch(e){if(!controller.signal.aborted&&alive.current)setError(messageOf(e));}
    finally{if(!controller.signal.aborted&&alive.current)setBusy(false);}
  }
  async function print(){
    if(!card||disabled||lock.current)return;lock.current=true;setBusy(true);setError('');
    try{const result=await window.leadHunterDesktop!.printDemoCard!({companyId:id,revision});if(alive.current)setNotice(result.status==='submitted'?'Карточка передана системе печати.':'Печать отменена.');}
    catch(e){if(alive.current){setCard(null);setError(messageOf(e));}}
    finally{lock.current=false;if(alive.current)setBusy(false);}
  }
  return <section className="demo-share-card" aria-label="QR-карточка демо"><h4>Демо с собой</h4><p className="caption">QR содержит сохранённый внешний адрес версии {version}. Создаётся на этом компьютере.</p>
    <div className="form-actions"><button className="button secondary" disabled={disabled||busy} onClick={()=>void prepare()}>{busy?'Подготавливаем…':card?'Обновить QR-карточку':'Создать QR-карточку'}</button></div>
    {error?<p role="alert" className="react-error">{error}</p>:null}{notice?<p role="status">{notice}</p>:null}
    {card&&!disabled?<div className="demo-share-preview"><img width="220" height="220" src={card.qr_png} alt="QR-код внешнего адреса демо"/><div><strong>{card.company.name}</strong><p>{card.company.city}</p><p>{card.title}</p><a className="text-link" href={card.url} target="_blank" rel="noreferrer">{card.url}</a><p className="caption">Версия {card.version} · ревизия адреса {revision}</p><div className="form-actions"><a className="button secondary" href={`/demo-qr/${id}?revision=${revision}`} download>Скачать QR PNG</a>{window.leadHunterDesktop?.printDemoCard?<button className="button secondary" disabled={busy} onClick={()=>void print()}>Напечатать карточку</button>:<a className="button secondary" href={`/demo-card/${id}?revision=${revision}`} target="_blank" rel="noreferrer">Открыть карточку для печати</a>}</div></div></div>:null}
    <p className="caption">Доступность сайта не проверяется созданием QR. Смена адреса не отзывает скачанные и напечатанные копии.</p>
  </section>;
}
