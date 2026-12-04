import {request} from './api';

export async function cloudDraft(operations:Map<number,{id:string;service:string}>,companyId:number,offer:string) {
    const base = `/api/companies/${companyId}/cloud-message`;
    let operation = operations.get(companyId);
    if (!operation || operation.service !== offer) {
      operation = {id: crypto.randomUUID().replaceAll('-', ''), service: offer};
      operations.set(companyId, operation);
    }
    await request(base, {operation_id: operation.id, service: offer, tone: 'friendly', confirm: true});

    for (let attempt = 0; attempt < 80; attempt++) {
      const result = await request(`${base}/${operation.id}`);
      if (result.status === 'completed' && typeof result.body === 'string') return result.body;
      if (!['queued', 'running'].includes(String(result.status))) {
        operations.delete(companyId);
        throw new Error(typeof result.error === 'string' ? result.error : 'Не удалось подготовить черновик.');
      }
      await new Promise(resolve => setTimeout(resolve, 1200));
    }
    throw new Error('ИИ ещё готовит текст. Повторное нажатие проверит тот же запрос.');
  }

