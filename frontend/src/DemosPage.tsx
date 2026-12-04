import { useEffect, useState } from 'react';
import type { Company } from './types';
import { companyLink } from './types';
import type { DemoTemplate } from './demoTypes';
import { DemoPreview } from './DemoPreview';
import { pageLink } from './navigation';
import atelierPreview from './assets/demo-atelier-preview.jpg';
import carePreview from './assets/demo-care-preview.jpg';
import bistroPreview from './assets/demo-bistro-preview.jpg';

const templateImages={atelier:atelierPreview,care:carePreview,bistro:bistroPreview};

export function DemosPage({companies,templates,visible}:{companies:Company[];templates:DemoTemplate[];visible:boolean}){
  const active=companies.filter(c=>c.lifecycle==='active'&&!c.is_demo),saved=active.filter(c=>c.has_demo);
  const [catalogFilter,setCatalogFilter]=useState('all');
  const [sample,setSample]=useState<DemoTemplate|null>(null),[id,setId]=useState(''),[briefId,setBriefId]=useState('');
  useEffect(()=>{if(sample&&visible)document.getElementById('demo-sample')?.scrollIntoView({behavior:'smooth',block:'start'});},[sample,visible]);
  return <section className="react-demos-page" aria-label="Демо-студия">
    <div className="page-heading"><div><p className="eyebrow">Предложение в деталях</p><h1>Демо-студия</h1><p className="page-subtitle">Выберите оформление, добавьте проверенные материалы и сохраните версию.</p></div></div>
    <p className="react-local-badge">Локальные демо. Просмотр и сохранение не публикуют сайт и не отправляют предложение компании.</p>
    <section className="react-personal-site-entry" aria-label="Индивидуальный подход"><div><p className="eyebrow">Не подошёл шаблон?</p><h2>Начните с характера<br/>вашего клиента.</h2><p>Цель, аудитория и пожелания превращаются в подробное задание для персонального сайта.</p><p className="caption">Выберите любой ИИ-сервис, перенесите промпт и ответ вручную. Либо соберите сайт без ИИ.</p></div><div className="react-personal-site-action">{active.length?<><label>Компания для персонального сайта<select aria-label="Компания для персонального сайта" name="personal_site_company" autoComplete="off" value={active.some(c=>String(c.id)===briefId)?briefId:''} onChange={e=>setBriefId(e.target.value)}><option value="">Выберите компанию</option>{active.map(c=><option key={c.id} value={c.id}>{c.name} · {c.city}{c.is_demo?' · DEMO':''}</option>)}</select></label>{briefId&&active.some(c=>String(c.id)===briefId)?<a className="button primary" href={companyLink(Number(briefId))+'&tab=demo'}>Открыть мастер сайта →</a>:<p className="caption">Выберите компанию, чтобы открыть её бриф.</p>}</>:<a className="button primary" href={pageLink('companies')}>Добавить компанию</a>}</div></section>
    <h2>Коллекция оформлений</h2><p className="caption">Образцы содержат вымышленные данные. При выборе компании её материалы сохраняются до явного редактирования.</p>
    <label className="catalog-filter">Коллекция<select aria-label="Коллекция оформлений" value={catalogFilter} onChange={e=>setCatalogFilter(e.target.value)}><option value="all">Все оформления</option><option value="industry">Отраслевые направления</option><option value="composition">Авторские композиции</option></select></label><div className="react-demo-catalog">{templates.filter(t=>catalogFilter==='all'||(catalogFilter==='industry'?t.family:!t.family)).map(t=><article key={t.id} className="react-demo-template">{t.family?<div className="industry-card-art" style={{borderColor:t.color}}><span className="industry-card-kicker">{t.name} · КОНЦЕПТ</span><span className="industry-card-title">{t.headline}</span><img className="industry-card-illustration" src={t.image_url} alt="Декоративная иллюстрация отрасли" loading="lazy"/><span className="industry-card-caption">Тёмный · Крем · Яркий</span></div>:<img src={templateImages[t.id as keyof typeof templateImages]} alt={`Первый экран оформления ${t.name}`} width="1440" height="1000" loading="lazy"/>}<div><p className="eyebrow">{t.category}</p><h3>{t.name}</h3><p>{t.description}</p><button className="button secondary" aria-pressed={sample?.id===t.id} onClick={()=>setSample(t)}>Посмотреть {t.name}</button></div></article>)}</div>
    {sample?<section id="demo-sample" className="react-demo-sample" aria-label="Образец оформления"><div className="form-actions"><h3>{sample.name} · вымышленный образец</h3><button className="text-link" onClick={()=>setSample(null)}>Закрыть образец</button></div>{visible?<DemoPreview url={sample.preview_url} title={`Образец ${sample.name}`}/>:null}
      {active.length?<div className="react-crm-form"><label>Компания для оформления<select aria-label="Компания для оформления" name="demo_company" autoComplete="off" value={active.some(c=>String(c.id)===id)?id:''} onChange={e=>setId(e.target.value)}><option value="">Выберите компанию</option>{active.map(c=><option key={c.id} value={c.id}>{c.name} · {c.city}{c.is_demo?' · DEMO':''}</option>)}</select></label>{id&&active.some(c=>String(c.id)===id)?<a className="button primary" href={companyLink(Number(id))+`&tab=demo&demo_template=${sample.id}&demo_step=4`}>Открыть редактор</a>:null}</div>:<a className="button secondary" href={pageLink('companies')}>Добавить компанию</a>}
    </section>:null}
    <h2>Сохранённые демо</h2>{saved.length?<div className="react-demo-projects">{saved.map(c=><a className="react-demo-project" key={c.id} href={companyLink(c.id)+'&tab=demo'}><span className={`source-badge ${c.is_demo?'':'own'}`}>{c.is_demo?'DEMO':'Свои данные'}</span><strong>{c.name}</strong><span>{c.city}</span><span className="text-link">Открыть демо →</span></a>)}</div>:<div className="empty-state"><h3>Сохранённых демо пока нет</h3><p>Откройте компанию и подготовьте первое демо на вкладке «Демо».</p><a className="button secondary" href={pageLink('companies')}>К компаниям</a></div>}
    <p className="caption">Здесь компании в работе. Демо из архива и корзины доступны в их карточках.</p>
  </section>;
}
