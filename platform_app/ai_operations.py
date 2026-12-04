"""Durable synthetic proposals in the existing Store's SQLite, never in drafts.

There is no external adapter, HTTP endpoint, background worker or paid budget.
Explicit initialization creates its table; lazy mode leaves reads without DDL.
In lazy mode the first valid enqueue creates schema and record atomically.
"""
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
import hashlib
import json
import re
import secrets

from .ai_contract import (
    ERRORS, Fact, GenerationRequest, SyntheticProvider, generate_once,
    integer, prepare_request, validate_request,
)


DAILY_LIMIT = 100
SCHEMA = """
CREATE TABLE IF NOT EXISTS ai_operations (
    operation_id TEXT PRIMARY KEY CHECK(length(operation_id)=32),
    company_id INTEGER NOT NULL REFERENCES companies(id),
    request_json TEXT NOT NULL,
    request_hash TEXT NOT NULL,
    scenario TEXT NOT NULL CHECK(scenario IN
        ('success','invalid_key','quota','timeout','unavailable','malformed')),
    state TEXT NOT NULL CHECK(state IN
        ('queued','running','ready','failed','unknown','cancelled')),
    claim_token TEXT,
    proposal_json TEXT,
    error_code TEXT,
    message TEXT NOT NULL,
    captured_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    acknowledged_at TEXT,
    mode TEXT NOT NULL DEFAULT 'synthetic' CHECK(mode='synthetic'),
    cost_minor INTEGER NOT NULL DEFAULT 0 CHECK(cost_minor=0),
    cost_currency TEXT NOT NULL DEFAULT 'RUB' CHECK(cost_currency='RUB'),
    CHECK((state='running' AND claim_token IS NOT NULL) OR
          (state!='running' AND claim_token IS NULL)),
    CHECK((state='ready' AND proposal_json IS NOT NULL) OR
          (state!='ready' AND proposal_json IS NULL)),
    CHECK(acknowledged_at IS NULL OR state='unknown')
);
CREATE INDEX IF NOT EXISTS ai_company_time ON ai_operations(company_id,captured_at);
CREATE INDEX IF NOT EXISTS ai_created_time ON ai_operations(captured_at);
CREATE UNIQUE INDEX IF NOT EXISTS ai_company_active ON ai_operations(company_id)
    WHERE state IN ('queued','running');
"""


class AIOperationConflict(ValueError):
    """The ID, input revision, or operation state does not permit this action."""


class AILimitReached(ValueError):
    """A persistent daily or concurrency limit prevents a new attempt."""


def utc_now():
    return datetime.now(timezone.utc)


def timestamp():
    return utc_now().isoformat(timespec='microseconds')


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def identifiers(company_id, operation_id):
    if not integer(company_id, 1) or not isinstance(operation_id, str) or not re.fullmatch(r'[a-f0-9]{32}', operation_id):
        raise ValueError('Неверная компания или идентификатор операции')


def decode_request(value):
    data = json.loads(value)
    data['facts'] = tuple(Fact(**fact) for fact in data['facts'])
    request = GenerationRequest(**data)
    validate_request(request)
    return request


class AIOperations:
    """Explicit local-only executor; it cannot be configured with a provider/key."""

    def __init__(self, store, *, initialize=True):
        self.store = store
        if initialize:
            with store.connect() as db:
                db.executescript(SCHEMA)

    @staticmethod
    def _exists(db):
        return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='ai_operations'").fetchone() is not None

    @staticmethod
    def policy():
        return {'mode': 'synthetic', 'external_enabled': False,
                'daily_limit': DAILY_LIMIT, 'max_running': 1,
                'cost_minor': 0, 'cost_currency': 'RUB'}

    @staticmethod
    def _row(db, company_id, operation_id):
        if not AIOperations._exists(db):
            raise LookupError('Операция не найдена для этой компании')
        row = db.execute('SELECT * FROM ai_operations WHERE company_id=? AND operation_id=?',
                         (company_id, operation_id)).fetchone()
        if row is None:
            raise LookupError('Операция не найдена для этой компании')
        return row

    @staticmethod
    def _view(row):
        # claim_token and hashes are internal; only allowlisted snapshots leave here.
        return {**{key: row[key] for key in ('operation_id', 'company_id', 'state', 'scenario',
                'error_code', 'message', 'captured_at', 'updated_at', 'acknowledged_at',
                'mode', 'cost_minor', 'cost_currency')},
                'provider': asdict(SyntheticProvider.info),
                'request': json.loads(row['request_json']),
                'proposal': json.loads(row['proposal_json']) if row['proposal_json'] else None}

    @staticmethod
    def _company(db, company_id):
        row = db.execute('SELECT payload FROM companies WHERE id=?', (company_id,)).fetchone()
        if row is None:
            raise LookupError('Компания не найдена')
        company = json.loads(row['payload'])
        company['id'] = company_id
        draft = db.execute('SELECT revision FROM drafts WHERE company_id=?', (company_id,)).fetchone()
        company['draft'] = dict(draft) if draft else None
        lifecycle = db.execute('SELECT lifecycle FROM company_workspace WHERE company_id=?', (company_id,)).fetchone()
        company['lifecycle'] = lifecycle['lifecycle'] if lifecycle else 'active'
        return company

    def get(self, company_id, operation_id):
        identifiers(company_id, operation_id)
        with self.store.connect() as db:
            return self._view(self._row(db, company_id, operation_id))

    def recent(self, company_id):
        """Read at most 20 full proposals and a continuation flag, without DDL."""
        if not integer(company_id, 1):
            raise ValueError('Неверная компания')
        with self.store.connect() as db:
            self._company(db, company_id)
            rows = db.execute('SELECT * FROM ai_operations WHERE company_id=? '
                              'ORDER BY captured_at DESC,operation_id DESC LIMIT 21',
                              (company_id,)).fetchall() if self._exists(db) else []
            return {'operations': [self._view(row) for row in rows[:20]],
                    'limit': 20, 'has_more': len(rows) > 20}

    def enqueue(self, request, *, scenario='success', confirm_synthetic=False):
        """Persist a confirmed snapshot once. Reusing an ID never makes an attempt."""
        validate_request(request)
        if confirm_synthetic is not True or scenario not in SyntheticProvider.scenarios:
            raise ValueError('Подтвердите локальный синтетический режим и его сценарий')
        encoded = canonical(asdict(request))
        fingerprint = hashlib.sha256(canonical({'request': asdict(request), 'scenario': scenario,
                                                'mode': 'synthetic'}).encode('utf-8')).hexdigest()
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            exists = self._exists(db)
            previous = db.execute('SELECT * FROM ai_operations WHERE operation_id=?', (request.operation_id,)).fetchone() if exists else None
            if previous:
                if previous['company_id'] != request.company_id or previous['request_hash'] != fingerprint:
                    raise AIOperationConflict('ID операции уже использован с другими данными')
                return self._view(previous)
            company = self._company(db, request.company_id)
            if company['lifecycle'] != 'active':
                raise ValueError('Сначала верните компанию в работу')
            current = prepare_request(company, operation_id=request.operation_id, service=request.service,
                                      task=request.task, language=request.language, tone=request.tone,
                                      incoming_text=request.incoming_text, confirm_data=True)
            if current != request:
                raise AIOperationConflict('Данные или черновик изменились. Прочитайте их перед новой операцией.')
            pending = db.execute("SELECT 1 FROM ai_operations WHERE company_id=? AND "
                                 "(state IN ('queued','running') OR (state='unknown' AND acknowledged_at IS NULL))",
                                 (request.company_id,)).fetchone() if exists else None
            if pending:
                raise AIOperationConflict('Сначала проверьте предыдущую незавершённую операцию этой компании')
            at = utc_now()
            start = at.replace(hour=0, minute=0, second=0, microsecond=0)
            count = db.execute('SELECT COUNT(*) FROM ai_operations WHERE captured_at>=? AND captured_at<?',
                               (start.isoformat(timespec='microseconds'),
                                (start + timedelta(days=1)).isoformat(timespec='microseconds'))).fetchone()[0] if exists else 0
            if count >= DAILY_LIMIT:
                raise AILimitReached('Дневной лимит синтетических операций исчерпан. Автоматического повтора нет.')
            if not exists:
                # execute(), not executescript(): DDL and the first INSERT commit together.
                for statement in SCHEMA.split(';'):
                    if statement.strip():
                        db.execute(statement)
            when = at.isoformat(timespec='microseconds')
            db.execute('''INSERT INTO ai_operations(operation_id,company_id,request_json,request_hash,
                          scenario,state,message,captured_at,updated_at)
                          VALUES (?,?,?,?,?,'queued',?,?,?)''',
                       (request.operation_id, request.company_id, encoded, fingerprint, scenario,
                        'Ожидает явного запуска. Синтетический тест, не ИИ.', when, when))
            return self._view(self._row(db, request.company_id, request.operation_id))

    @staticmethod
    def _terminal(db, row, state, code, message, proposal=None):
        db.execute('''UPDATE ai_operations SET state=?,claim_token=NULL,error_code=?,message=?,
                      proposal_json=?,updated_at=? WHERE operation_id=?''',
                   (state, code, message, canonical(proposal) if proposal is not None else None,
                    timestamp(), row['operation_id']))

    def run_synthetic(self, company_id, operation_id):
        """Claim once under SQLite lock, call outside it, persist only that claim."""
        identifiers(company_id, operation_id)
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = self._row(db, company_id, operation_id)
            if row['state'] != 'queued':
                return self._view(row)
            company = self._company(db, company_id)
            request = decode_request(row['request_json'])
            if company['lifecycle'] != 'active' or (company['draft']['revision'] if company['draft'] else 0) != request.draft_revision:
                self._terminal(db, row, 'cancelled', 'input_changed',
                               'Компания или ревизия черновика изменились до запуска. Вызова не было.')
                return self._view(self._row(db, company_id, operation_id))
            if db.execute("SELECT 1 FROM ai_operations WHERE state='running'").fetchone():
                raise AILimitReached('Другая синтетическая операция выполняется. Автоматического повтора нет.')
            claim = secrets.token_hex(16)
            db.execute("UPDATE ai_operations SET state='running',claim_token=?,updated_at=?,message=? WHERE operation_id=?",
                       (claim, timestamp(), 'Выполняется локальный синтетический тест.', operation_id))
            scenario = row['scenario']
        outcome = generate_once(SyntheticProvider(scenario), request)
        return self._finish(company_id, operation_id, claim, outcome)

    def _finish(self, company_id, operation_id, claim, outcome):
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = self._row(db, company_id, operation_id)
            if row['state'] != 'running' or row['claim_token'] != claim:
                return self._view(row)  # Explicit interruption invalidated this response.
            # The only caller constructs the built-in SyntheticProvider above.
            self._terminal(db, row, outcome.state, outcome.error_code, outcome.message,
                           asdict(outcome.reply) if outcome.reply is not None else None)
            return self._view(self._row(db, company_id, operation_id))

    def cancel_queued(self, company_id, operation_id, *, confirm=False):
        identifiers(company_id, operation_id)
        if confirm is not True:
            raise ValueError('Подтвердите отмену ожидающей операции')
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = self._row(db, company_id, operation_id)
            if row['state'] == 'cancelled':
                return self._view(row)
            if row['state'] != 'queued':
                raise AIOperationConflict('Операция уже запущена или завершена; отмена не подтверждена')
            self._terminal(db, row, 'cancelled', None, 'Отменено до запуска. Вызова не было.')
            return self._view(self._row(db, company_id, operation_id))

    def mark_interrupted(self, company_id, operation_id, *, confirm=False):
        """Explicitly abandon a running claim; no claim that a provider was cancelled."""
        identifiers(company_id, operation_id)
        if confirm is not True:
            raise ValueError('Подтвердите прерывание и неопределённость исхода операции')
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = self._row(db, company_id, operation_id)
            if row['state'] == 'unknown':
                return self._view(row)
            if row['state'] != 'running':
                raise AIOperationConflict('Операция не выполняется')
            self._terminal(db, row, 'unknown', 'unknown', ERRORS['unknown'])
            return self._view(self._row(db, company_id, operation_id))

    def acknowledge_unknown(self, company_id, operation_id, *, confirm=False):
        """Record an explicit decision before a separate new ID may be enqueued."""
        identifiers(company_id, operation_id)
        if confirm is not True:
            raise ValueError('Подтвердите, что прочитали неопределённый исход; повтор не выполняется')
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = self._row(db, company_id, operation_id)
            if row['state'] != 'unknown':
                raise AIOperationConflict('Операция не имеет неопределённого исхода')
            if row['acknowledged_at'] is None:
                when = timestamp()
                db.execute('UPDATE ai_operations SET acknowledged_at=?,updated_at=? WHERE operation_id=?',
                           (when, when, operation_id))
            return self._view(self._row(db, company_id, operation_id))
