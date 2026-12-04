
import {useRef,useState} from 'react';
import {request,RequestError} from './api';
import {writeClipboard} from './clipboard';
import {blankDemo} from './demoTypes';
import type {DemoConfig} from './demoTypes';
import {messageOf} from './navigation';
import type {CompanyDetail} from './types';

const providers=[
  ['Codex','https://chatgpt.com/codex/'],
  ['Claude','https://claude.ai/'],
  ['ГигаЧат','https://giga.chat/'],
  ['Lovable','https://lovable.dev/'],
  ['v0','https://v0.app/'],
  ['DeepSeek','https://chat.deepseek.com/'],
];

export function LandingPrompt({company,config,disabled,onApply,onBusy,onDraftChange}:{
  company:CompanyDetail;config:DemoConfig;disabled:boolean;onApply:(next:DemoConfig)=>void;
  onBusy:(busy:boolean)=>void;onDraftChange:(dirty:boolean)=>void;
}){
  const [wishes,setWishes]=useState(''),[contacts,setContacts]=useState(false),[prompt,setPrompt]=useState('');
  const [raw,setRaw]=useState(''),[error,setError]=useState(''),[status,setStatus]=useState(''),[busy,setBusy]=useState(false);
  const [aiFailed,setAIFailed]=useState(false);
  const operation=useRef<string|null>(null);
  const input=useRef<HTMLTextAreaElement>(null),fileInput=useRef<HTMLInputElement>(null),lock=useRef(false);

  async function action(run:()=>Promise<void>){
    if(lock.current||disabled)return;
    lock.current=true;setBusy(true);onBusy(true);setError('');setStatus('');
    try{await run();}
    catch(error){setError(messageOf(error));}
    finally{lock.current=false;setBusy(false);onBusy(false);}
  }
  async function build(useAI:boolean){
    const options={
      mode:'html',language:'ru',include_contacts:contacts,
      brief:{...blankDemo.design_brief,goal:'Первый лендинг для малого бизнеса',wishes:wishes.trim()},
      materials:{title:company.name,description:'',about:'',eyebrow:'',services:[],template:config.template},
    };
    try{
      const payload=useAI?{...options,operation_id:operation.current??=crypto.randomUUID().replaceAll('-','')}:options;
      const result=await request('/api/companies/'+company.id+(useAI?'/demo-master-prompt':'/demo-ai-prompt'),payload);
      if(typeof result.prompt!=='string'||result.ai_called!==useAI)throw Error('Не удалось получить промпт.');
      setPrompt(result.prompt);
      setAIFailed(false);
      if(useAI)operation.current=null;
    }catch(error){
      if(useAI){
        setAIFailed(true);
        if(error instanceof RequestError&&!error.uncertain)operation.current=null;
      }
      throw error;
    }
  }
  function resetPrompt(){setPrompt('');setAIFailed(false);operation.current=null;}
  async function copy(){
    try{await writeClipboard(prompt);setStatus('Промпт скопирован.');}
    catch{input.current?.focus();input.current?.select();setStatus('Промпт выделен. Скопируйте его сочетанием Ctrl+C.');}
  }
  function changeHTML(value:string){
    setRaw(value);
    onDraftChange(!!value.trim());
    setError('');
  }
  async function importFile(file?:File){
    if(!file)return;
    if(file.size>600_000)throw Error('Выберите HTML-файл до 600 КБ.');
    const text=await file.text();
    if(text.length>170_000)throw Error('HTML должен содержать до 170 000 символов.');
    changeHTML(text);
  }
  async function apply(){
    if(config.title&&(config.custom_html||company.demo)&&!confirm('Заменить макет в редакторе?'))return;
    const result=await request('/api/companies/'+company.id+'/demo-ai-response',{response:raw.trim()});
    if(result.format!=='html'||typeof result.custom_html!=='string')throw Error('Нужен готовый HTML. Попросите ИИ подготовить один файл index.html.');
    onApply({...blankDemo,template:config.template,content_mode:'html',custom_html:result.custom_html,
      title:company.name,description:'Услуги и контакты компании.',phone:company.phone,address:company.address});
    changeHTML('');
    setStatus('Лендинг открыт в редакторе.');
  }

  return <details className="surface landing-prompt">
    <summary>Мастер-промпт для лендинга</summary>
    <div className="landing-prompt-fields">
      <label>Пожелания к сайту<textarea rows={2} maxLength={1500} value={wishes}
        disabled={disabled||busy} placeholder="Например, показать услуги и оставить кнопку звонка"
        onChange={event=>{setWishes(event.target.value);resetPrompt();}}/></label>
      <label className="select-all"><input type="checkbox" checked={contacts} disabled={disabled||busy}
        onChange={event=>{setContacts(event.target.checked);resetPrompt();}}/>Добавить телефон и адрес из карточки</label>
      <div className="form-actions"><button type="button" className="button primary" disabled={disabled||busy} onClick={()=>void action(()=>build(true))}>Собрать мастер-промпт с ИИ</button>
        {aiFailed?<button type="button" className="button secondary" disabled={disabled||busy} onClick={()=>void action(()=>build(false))}>Собрать без ИИ</button>:null}
        <small className="caption">ИИ получает сферу и ваши пожелания.</small>
      </div>
      {prompt?<><label>Готовый промпт<textarea ref={input} rows={5} readOnly value={prompt}/></label>
        <div className="form-actions"><button type="button" className="button primary" onClick={()=>void copy()}>Скопировать промпт</button>
          {providers.map(([name,url])=><a key={url} className="button secondary" href={url} target="_blank" rel="noopener noreferrer">{name} ↗</a>)}
        </div></>:null}
      <label>HTML из ответа ИИ<textarea value={raw} disabled={disabled||busy} onChange={event=>changeHTML(event.target.value)}
        rows={4} maxLength={170000} placeholder="Вставьте HTML или выберите файл index.html"/></label>
      <div className="form-actions">
        <input ref={fileInput} type="file" accept=".html,.htm" hidden aria-label="HTML-файл лендинга" onChange={event=>{
          const selected=event.currentTarget.files?.[0];event.currentTarget.value='';void action(()=>importFile(selected));
        }}/>
        <button type="button" className="button secondary" disabled={disabled||busy} onClick={()=>fileInput.current?.click()}>Выбрать HTML-файл</button>
        <button type="button" className="button primary" disabled={disabled||busy||!raw.trim()} onClick={()=>void action(apply)}>Открыть в редакторе</button>
      </div>
      {error?<p role="alert" className="react-error">{error}</p>:null}
      {status?<p role="status">{status}</p>:null}
    </div>
  </details>;
}

