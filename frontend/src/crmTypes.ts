import type {Company} from './types';
export const salesStages=['Новый','Демо готово','Написал','Ответил','Созвон/встреча','Сделка','Отказ'] as const;
export const stageOf=(c:Company)=>c.pipeline?.stage??(c.has_demo?'Демо готово':'Новый');
