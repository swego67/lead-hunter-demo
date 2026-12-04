
import {useEffect,useRef,useState} from 'react';
import {record,request} from './api';
import {messageOf,pageLink} from './navigation';
import type {CompanyDetail} from './types';
import {blankDemo,demoConfig} from './demoTypes';
import type {DemoConfig} from './demoTypes';

type Work={id:string;title:string;kind:string;filename:string;size:number;archived:number};
const native=(work:Work)=>work.filename.toLowerCase().endsWith('.lh.json');
const supported=(work:Work)=>/\.(html?|json)$/i.test(work.filename)&&work.size<=(native(work)?600000:170000);
const escape=(text:string)=>text.replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]!));
const sample='<!doctype html><html lang="ru"><head><style>body{background:#f5f2e9;color:#202e27}main{max-width:980px;margin:auto;padding:clamp(20px,7vw,80px)}section{margin-bottom:20px;padding:clamp(20px,5vw,54px);border-radius:24px;background:#fff}section:first-child{background:#244c3c;color:white}h1{font-size:clamp(28px,6vw,65px);margin:0}h2{font-size:24px;margin-top:0}p{line-height:1.55}small{opacity:.83}</style></head><body><main><section><small>{{category}} · {{city}}</small><h1>{{name}}</h1><p>Узнайте об услугах и свяжитесь с командой.</p></section><section><h2>Услуги</h2><p>Добавьте сюда услуги и преимущества компании.</p></section><section><h2>Контакты</h2><p>{{address}}</p><p>{{phone}}</p></section></main></body></html>';

export function PortfolioDemoPicker({company,config,visible,disabled,refreshKey,onApply,onBusy}:{company:CompanyDetail;config:DemoConfig;visible:boolean;disabled:boolean;refreshKey:number;onApply:(config:DemoConfig)=>void;onBusy:(busy:boolean)=>void}){
  const [works,setWorks]=useState<Work[]>([]),[selected,setSelected]=useState(''),[loading,setLoading]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState(''),[attempt,setAttempt]=useState(0);
  const exampleId=useRef<string|null>(null);
  const lock=useRef(false),alive=useRef(true),controller=useRef<AbortController|null>(null);
  useEffect(()=>{alive.current=true;return()=>{alive.current=false;controller.current?.abort();};},[]);
  useEffect(()=>{
    if(!visible)return;
    const pending=new AbortController();setLoading(true);setError('');
    void request('/api/portfolio',undefined,pending.signal).then(result=>{
      if(!Array.isArray(result.items)||!result.items.every(w=>record(w)&&typeof w.id==='string'&&/^[a-f0-9]{32}$/.test(w.id)&&['title','kind','filename'].every(k=>typeof w[k]==='string')&&typeof w.size==='number'&&[0,1].includes(Number(w.archived))))throw Error('Не удалось прочитать макеты.');
      if(!pending.signal.aborted)setWorks((result.items as Work[]).filter(w=>!w.archived&&supported(w)));
    }).catch(e=>{if(!pending.signal.aborted)setError(messageOf(e));}).finally(()=>{if(!pending.signal.aborted)setLoading(false);});
    return()=>pending.abort();
  },[visible,attempt,refreshKey]);

  const chosen=works.find(work=>work.id===selected);

  async function addExample(){
    if(disabled||lock.current)return;
    const id=exampleId.current??=crypto.randomUUID().replaceAll('-','');
    lock.current=true;setBusy(true);onBusy(true);setError('');
    try{
      const data=btoa(String.fromCharCode(...new TextEncoder().encode(sample)));
      await request('/api/portfolio',{id,title:'Пример лендинга',kind:'Макет',description:'',url:'',filename:'example-landing.html',content:data,folder_id:'layouts'});
      exampleId.current=null;
      if(alive.current){setSelected(id);setAttempt(n=>n+1);}
    }catch(e){if(alive.current)setError(messageOf(e));}
    finally{lock.current=false;if(alive.current){setBusy(false);onBusy(false);}}
  }

  async function parse(raw:string,isHtml:boolean,signal:AbortSignal):Promise<Partial<DemoConfig>>{
    if(isHtml)raw=raw.replace(/\{\{(name|city|phone|address|category)\}\}/g,(_,key:keyof CompanyDetail)=>escape(String(company[key]??'')));
    const result=await request('/api/companies/'+company.id+'/demo-ai-response',{response:raw},signal);
    if(result.format==='html'&&typeof result.custom_html==='string')return {content_mode:'html',custom_html:result.custom_html};
    if(result.format==='json'&&record(result.materials)&&typeof result.materials.title==='string'&&typeof result.materials.description==='string')
      return {...result.materials,content_mode:'template',custom_html:''};
    throw Error('Неподдерживаемый формат макета.');
  }

  async function apply(){
    if(disabled||lock.current||!chosen)return;
    if((config.custom_html||company.demo)&&!confirm('Заменить макет в редакторе?'))return;
    lock.current=true;setBusy(true);onBusy(true);setError('');setNotice('');
    const pending=new AbortController();controller.current=pending;
    const timer=setTimeout(()=>pending.abort(),20000);
    try{
      const response=await fetch('/api/portfolio/'+chosen.id+'/file',{signal:pending.signal});
      if(!response.ok)throw Error('Файл недоступен. Обновите список макетов.');
      const bytes=await response.arrayBuffer();
      if(bytes.byteLength>(native(chosen)?600000:170000))throw Error('Файл макета превышает допустимый размер.');
      const raw=new TextDecoder('utf-8',{fatal:true}).decode(bytes);
      let patch:Partial<DemoConfig>;
      if(native(chosen)){
        const layout=JSON.parse(raw);
        if(!record(layout)||layout.format!=='lead-hunter-layout-v1')throw Error('Не удалось прочитать сохранённый макет.');
        const style=demoConfig({...blankDemo,template:layout.template,demo_theme:layout.demo_theme,demo_accent:layout.demo_accent,language:layout.language,image_style:'none'});
        patch=typeof layout.html==='string'?{...style,...await parse(layout.html,true,pending.signal)}:style;
      }else patch=await parse(raw,/\.(html?)$/i.test(chosen.filename),pending.signal);
      if(alive.current){
        onApply({...blankDemo,...patch,title:patch.title||company.name,
          description:patch.description||'Услуги и контакты компании.',
          phone:company.phone,address:company.address,
          design_brief:{...blankDemo.design_brief,goal:('Адаптировать макет «'+chosen.title+'» для '+company.name).slice(0,300)}});
        setNotice('Макет применён.');
      }
    }catch(e){if(alive.current)setError(pending.signal.aborted?'Импорт занял слишком много времени.':messageOf(e));}
    finally{clearTimeout(timer);lock.current=false;if(alive.current){setBusy(false);onBusy(false);}}
  }

  return <section className="surface portfolio-demo-picker" aria-label="Макет из портфолио">
    <div className="portfolio-demo-heading"><h3>Макет из портфолио</h3><a className="text-link" href={pageLink('portfolio')+'&folder=layouts'}>Открыть портфолио</a></div>
    {loading?<p role="status">Загружаем макеты…</p>:works.length?<div className="portfolio-layout-selection">
      <label>Файл макета<select value={selected} disabled={disabled||busy} onChange={e=>{setSelected(e.target.value);setNotice('');}}>
        <option value="">Выберите макет</option>{works.map(work=><option key={work.id} value={work.id}>{work.title}</option>)}
      </select></label>
      <button className="button primary" disabled={disabled||busy||!chosen} onClick={()=>void apply()}>{busy?'Загружаем…':'Применить макет'}</button>
    </div>:!error?<div className="form-actions"><button className="button secondary" disabled={disabled||busy} onClick={()=>void addExample()}>Добавить пример</button><small className="caption">Или загрузите свою работу в портфолио.</small></div>:null}
    {error?<><p className="react-error" role="alert">{error}</p><button className="text-link" disabled={busy||loading} onClick={()=>setAttempt(n=>n+1)}>Обновить список</button></>:null}
    {notice?<p className="react-feedback" role="status">{notice}</p>:null}
  </section>;
}
