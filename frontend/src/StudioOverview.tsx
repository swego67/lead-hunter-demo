import {pageLink} from './navigation';
import type {WorkspaceState} from './types';
import {HunterMark} from './HunterMark';
export function StudioOverview({data,visible}:{data:WorkspaceState;visible:boolean}){
 const companies=data.companies.filter(c=>c.lifecycle==='active'&&!c.is_demo);
 return <section className="hunter-overview" aria-label="Обзор Lead Hunter">
 <div className="hunter-title-row">
   <h1>Найдите, кому предложить <br/><em>первый сайт</em></h1>
   <a className="button secondary" href={pageLink('profile')}>Профиль</a>
 </div>
 <div className="hunter-hero"><div className="hunter-copy"><p className="hunter-intro">Примените свою ИИ-подписку к реальной задаче: найдите бизнес, изучите его данные и подготовьте первое предложение.</p><div className="form-actions"><a className="button primary" href={pageLink('research')}>Найти компании</a><a className="button secondary" href={pageLink('companies')}>Открыть базу · {companies.length}</a></div></div>
 <div className="hunter-art"><button className="hunter-mascot" data-motion={visible?'on':'off'} aria-label="Начать охоту за клиентами" onClick={()=>{location.hash='page=research';}}><span className="mascot-orbit"/><span className="mascot-l">L</span><span className="mascot-kick"/><span className="mascot-lens"><HunterMark/></span><span className="mascot-lens-shadow"/><span className="mascot-shadow"/></button><span className="mascot-caption">Нажмите, чтобы начать охотиться</span></div></div>
 <div className="hunter-facts">{[{value:companies.length,label:'Компаний в базе',page:'companies' as const},{value:companies.filter(c=>c.has_demo).length,label:'Готовых демо',page:'demos' as const},{value:companies.filter(c=>c.has_draft).length,label:'Черновиков сообщений',page:'messages' as const}].map(s=><a href={pageLink(s.page)} key={s.page}><strong>{s.value}</strong><span>{s.label}</span></a>)}</div>
 <section className="hunter-path"><p className="eyebrow">ОТ ПОИСКА К ПРЕДЛОЖЕНИЮ</p><h2>Всё начинается с одной компании.</h2><div>{[{title:'Найдите',text:'Город и сфера → подходящие компании.',page:'research' as const},{title:'Изучите',text:'Проверьте контакты и подберите идею первого сайта.',page:'companies' as const},{title:'Предложите',text:'Личное предложение → следующий шаг в воронке.',page:'messages' as const}].map(s=><a key={s.page} href={pageLink(s.page)}><h3>{s.title}</h3><p>{s.text}</p></a>)}</div></section>
 </section>;
}