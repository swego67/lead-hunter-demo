/** Common date display. Stored ISO values are never rewritten for presentation. */
export function formatTime(value?:string|null){
 if(!value)return 'Дата не указана';
 const date=new Date(value);
 return Number.isNaN(date.valueOf())?value:date.toLocaleString('ru-RU');
}
