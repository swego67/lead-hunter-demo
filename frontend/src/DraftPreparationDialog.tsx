import {useEffect, useRef, useState} from 'react';
import type {FormEvent} from 'react';
import {companyDetail, request} from './api';
import {cloudDraft} from './cloudDraft';
import {messageOf} from './navigation';
import type {Company} from './types';

interface Props {
  companies: Company[];
  initialService?: string;
  onClose: () => void;
  onSaved: () => void;
}

export function DraftPreparationDialog({companies, initialService, onClose, onSaved}: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const processing = useRef(false);
  const operations = useRef(new Map<number, {id: string; service: string}>());
  const [service, setService] = useState(initialService || 'Небольшой сайт для бизнеса');
  const [useTemplate, setUseTemplate] = useState(true);
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    dialog.current?.showModal();
  }, []);


  async function prepare(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const offer = service.trim();
    if (processing.current || !offer) return;
    if (!useTemplate && !confirm('Использовать сведения выбранных компаний для подготовки черновиков с ИИ?')) return;

    processing.current = true;
    setBusy(true);
    setError('');
    setStatus('');
    let saved = 0;
    let existing = 0;
    let name = '';
    try {
      for (const company of companies) {
        name = company.name;
        const path = `/api/companies/${company.id}`;
        const current = companyDetail(await request(path), company.id);
        if (current.draft?.body) {
          existing++;
          continue;
        }
        const body = useTemplate || company.is_demo
          ? `Здравствуйте! У меня есть предложение для «${company.name}»: ${offer}. Если вам актуально, могу показать пример и обсудить задачу.`
          : await cloudDraft(operations.current,company.id,offer);
        const result = companyDetail(await request(`${path}/draft`, {
          body,
          expected_revision: current.draft?.revision ?? 0,
        }), company.id);
        if (!result.draft) throw new Error('Сохранение черновика не подтверждено.');
        operations.current.delete(company.id);
        saved++;
      }
    } catch (issue) {
      setError(`${name}: ${messageOf(issue)}`);
    } finally {
      if (saved || existing) setStatus(`Сохранено: ${saved}${existing ? ` · Уже есть: ${existing}` : ''}`);
      if (saved) onSaved();
      processing.current = false;
      setBusy(false);
    }
  }

  return <dialog ref={dialog} className="draft-preparation-dialog" aria-label="Написать"
    onCancel={event => {event.preventDefault(); if (!processing.current) onClose();}}>
    <form onSubmit={prepare}>
      <div className="draft-preparation-heading">
        <h2>Написать</h2>
        <button type="button" className="icon-button" aria-label="Закрыть" disabled={busy} onClick={onClose}>×</button>
      </div>
      <label>Что предлагаете
        <input value={service} maxLength={200} required disabled={busy} onChange={event => setService(event.target.value)}/>
      </label>
      <label className="select-all">
        <input type="checkbox" checked={useTemplate} disabled={busy} onChange={event => setUseTemplate(event.target.checked)}/>
        Использовать шаблон
      </label>
      <button type="submit" className="button primary" disabled={busy || !service.trim()}>
        {busy ? 'Подготовка…' : 'Подготовить черновик'}
      </button>
      {status && <p role="status">{status}</p>}
      {error && <p role="alert" className="react-error">{error}</p>}
    </form>
  </dialog>;
}
