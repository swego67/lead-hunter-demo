import {Icon} from './Icon';
import {writeClipboard} from './clipboard';
import {useState} from 'react';

export const contactLabels:Record<string,string>={vk:'ВКонтакте',max:'MAX',telegram:'Telegram',whatsapp:'WhatsApp',instagram:'Instagram',ok:'Одноклассники',facebook:'Facebook',youtube:'YouTube',tiktok:'TikTok',viber:'Viber',email:'Почта',phone:'Телефон',website:'Сайт / страница'};
const hosts:Record<string,string[]>={vk:['vk.com','vk.ru'],max:['max.ru'],telegram:['t.me','telegram.me'],whatsapp:['wa.me','api.whatsapp.com'],instagram:['instagram.com'],ok:['ok.ru'],facebook:['facebook.com'],youtube:['youtube.com','youtu.be'],tiktok:['tiktok.com'],viber:['vb.me']};
export const socialKinds=Object.keys(hosts);
export type ContactMethod={kind:string;url:string;value?:string;label?:string;source?:{url?:string;method?:string;fetched_at?:string}};
export type ContactCompany={country?:string;phone?:string;website?:string;is_demo?:boolean;contact_methods?:ContactMethod[];parser_source?:{url?:string};parser_data?:{contacts?:{kind:string;url:string}[];email?:string;phones?:string[];contact_access?:'available'|'restricted'}};
function safe(item:ContactMethod):boolean{
  if(!item||!contactLabels[item.kind]||typeof item.url!=='string'||/[\x00-\x20\x7f\\]/.test(item.url))return false;
  if(item.kind==='phone')return /^tel:\+?\d{7,15}$/.test(item.url);
  if(item.kind==='email'){try{const raw=item.url.slice(7);return item.url.startsWith('mailto:')&&!/[?#\s]/.test(raw)&&/^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,20}$/.test(decodeURIComponent(raw));}catch{return false;}}
  try{const u=new URL(item.url),host=u.hostname.replace(/^www\./,'').replace(/^m\./,'');return ['http:','https:'].includes(u.protocol)&&!u.username&&!u.password&&!u.port&&(item.kind==='website'?!!host.includes('.'):!!hosts[item.kind]?.includes(host)&&u.pathname!=='/');}catch{return false;}
}
export function contactsOf(c:ContactCompany):ContactMethod[]{
  const items:ContactMethod[]=[...(c.contact_methods??[]),...(c.parser_data?.contacts??[])];
  for(const email of (c.parser_data?.email??'').split(/[;,]/).map(s=>s.trim()).filter(Boolean))items.push({kind:'email',url:'mailto:'+encodeURIComponent(email).replace(/%40/g,'@').replace(/%2B/g,'+'),value:email});
  for(const phone of [...(c.parser_data?.phones??[]),...(c.phone??'').split(/[;,]/)].map(s=>s.trim()).filter(Boolean)){
    if(/^[+\d ().-]{7,40}$/.test(phone)){const digits=phone.replace(/\D/g,''),national=['Россия','RU'].includes(c.country??'')&&digits.length===11&&digits.startsWith('8');items.push({kind:'phone',url:national?'tel:+7'+digits.slice(1):'tel:'+(phone.startsWith('+')?'+':'')+digits,value:phone});}
  }
  if(c.website){const social=socialKinds.find(kind=>safe({kind,url:c.website!}));items.push({kind:social??'website',url:c.website,value:c.website});}
  return items.filter((v,i,a)=>safe(v)&&a.findIndex(x=>x.kind===v.kind&&x.url===v.url)===i);
}
const signs:Record<string,string>={vk:'VK',max:'M',telegram:'↗',whatsapp:'W',instagram:'◎',ok:'OK',facebook:'f',youtube:'▶',tiktok:'♪',viber:'V',email:'@',phone:'☎',website:'↗'};
export function ContactLinks({company,expanded=false,card=false}:{company:ContactCompany;expanded?:boolean;card?:boolean}){
  const [notice,setNotice]=useState('');
  const methods=contactsOf(company);
  const list=card?methods.filter(item=>item.kind!=='website'):methods;
  const website=card?methods.find(item=>item.kind==='website'&&item.url===company.website)??methods.find(item=>item.kind==='website'):undefined;
  const gisUrl=/^https:\/\/2gis\.ru\/firm\/\d+$/.test(company.parser_source?.url??'')?company.parser_source!.url:'';
  async function copy(item:ContactMethod){try{await writeClipboard(item.value??item.url);setNotice(`${contactLabels[item.kind]}: контакт скопирован`);}catch{setNotice('Буфер недоступен. Выделите и скопируйте контакт вручную.');}}
  const links = <div className="contact-links" aria-label="Доступные контакты">{list.map((item,i)=><div className="contact-item" key={item.kind+item.url}>
      {company.is_demo?<span className={`contact-link contact-${item.kind} contact-disabled`} title="DEMO: контакт вымышленный" aria-label={`${contactLabels[item.kind]} · DEMO`}><b aria-hidden="true">{signs[item.kind]}</b></span>:<a className={`contact-link contact-${item.kind}`} href={item.url} target="_blank" rel="noreferrer" aria-label={`${contactLabels[item.kind]}${list.filter(x=>x.kind===item.kind).length>1?' '+(i+1):''}: ${item.value??item.url}`} title={`${contactLabels[item.kind]} · ${item.value??item.url}`}><b aria-hidden="true">{signs[item.kind]}</b>{(expanded||card)?<span>{contactLabels[item.kind]}<small>{item.value??item.url}</small></span>:null}</a>}
      {expanded?<button className="contact-copy" disabled={company.is_demo} aria-label={`Копировать ${contactLabels[item.kind]}: ${item.value??item.url}`} onClick={()=>void copy(item)}>⧉</button>:null}

    </div>)}</div>;
  return <div className={`contact-block${expanded?' contact-expanded':''}`}>
    {card
      ? list.length>0&&<details className="card-contacts">
          <summary>Контакты · {list.length}</summary>
          {links}
        </details>
      : links}
    {!list.length&&card?<span className="contact-missing"><Icon name="contact-missing"/>Контакты не найдены</span>:null}
    {website&&(company.is_demo?<span className="card-website">Сайт · DEMO</span>:<a className="text-link card-website" href={website.url} target="_blank" rel="noreferrer">Сайт · {new URL(website.url).hostname}</a>)}
    {!list.length&&!card?<p className="caption">{company.parser_data?.contact_access==='restricted'||gisUrl?<>Ключ 2ГИС не предоставил контакты этой организации. Для дополнения нужен сайт компании или совпадение в открытых данных. {gisUrl?<a href={gisUrl} target="_blank" rel="noreferrer">Открыть карточку 2ГИС</a>:null}</>:'Контакты не указаны в доступном источнике.'}</p>:null}
    {expanded&&list.length?<details className="contact-evidence"><summary>Подробнее</summary><p className="caption">{company.is_demo?'DEMO: контакты вымышлены.':'Принадлежность требует проверки'}</p>{list.map(item=><p className="caption" key={item.kind+item.url}>{contactLabels[item.kind]} · {item.source?.method??'Источник не указан'}{item.source?.fetched_at?' · '+new Date(item.source.fetched_at).toLocaleDateString('ru-RU'):''}{item.source?.url&&safe({kind:'website',url:item.source.url})&&!company.is_demo?<> · <a href={item.source.url} target="_blank" rel="noreferrer">Источник контакта</a></>:null}</p>)}</details>:null}
    {expanded&&notice?<p className="react-feedback" role="status">{notice}</p>:null}
  </div>;
}

export function contactMatches(c:ContactCompany,filter:string){const items=contactsOf(c).filter(x=>x.kind!=='website');return !filter||(filter==='available'?items.length>0:filter==='missing'?items.length===0:items.some(x=>x.kind===filter));}
export const contactOptions=[['','Все контакты'],['available','Есть контакт'],['missing','Контакт не найден'],['phone','Есть телефон'],['email','Есть почта'],['vk','Есть ВКонтакте'],['max','Есть MAX'],['telegram','Есть Telegram'],['instagram','Есть Instagram'],['whatsapp','Есть WhatsApp']];

/** Keep the chosen sort within each group and put reachable companies first. */
export function contactsFirst<T>(rows:T[],companyOf:(row:T)=>ContactCompany):T[]{
  const reachable:T[]=[],missing:T[]=[];
  for(const row of rows)(contactMatches(companyOf(row),'available')?reachable:missing).push(row);
  return [...reachable,...missing];
}
