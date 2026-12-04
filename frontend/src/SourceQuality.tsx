import {record} from './api';
export type SourceQuality={total:number;with_contact:number;demo:number;fields:Record<string,number>};
const labels:Record<string,string>={address:'Адрес',country:'Страна',coordinates:'Точка на карте',phone:'Телефон',website:'Сайт',social:'Соцсеть',messenger:'Мессенджер',email:'Почта',opening_hours:'Расписание'};
export function validQuality(value:unknown):value is SourceQuality {
  return record(value)&&['total','with_contact','demo'].every(k=>Number.isSafeInteger(value[k])&&Number(value[k])>=0)
    &&Number(value.with_contact)<=Number(value.total)&&Number(value.demo)<=Number(value.total)
    &&record(value.fields)&&Object.keys(labels).every(k=>record(value.fields)&&Number.isSafeInteger(value.fields[k])&&Number(value.fields[k])>=0&&Number(value.fields[k])<=Number(value.total));
}
export function SourceQualityPanel({value,partial}:{value:SourceQuality;partial:boolean}){
  return <details className="surface source-quality"><summary>Полнота сведений · канал связи у {value.with_contact} из {value.total}</summary>
    <p className="caption">{value.demo?'Включены учебные DEMO-записи. ':''}{partial?'Поиск не завершён полностью. Показаны только полученные записи. ':''}Считаем доступные поля записи, включая страну из контекста поиска. Это не подтверждение контактов и не оценка бизнеса.</p>
    <dl className="quality-grid">{Object.entries(labels).map(([key,label])=><div key={key}><dt>{label}</dt><dd>{value.fields[key]} <span>из {value.total}</span></dd></div>)}</dl>
    <p className="caption">Недостающие сведения можно дополнить после добавления в базу. Если источник не публикует поле, оно останется неизвестным.</p>
  </details>;
}
