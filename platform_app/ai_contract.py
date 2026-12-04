"""Provider-neutral generation contract. No network, storage, or automatic writes.

This is a foundation for AI-01, not a connected AI provider or a cost ledger.
Only explicitly selected facts and user-supplied reply text enter the request.
"""
from dataclasses import dataclass
import re
from typing import Mapping, Protocol

from .domain import text


SAFE_INTEGER = 9007199254740991
TASKS = ('first_message', 'reply')
LANGUAGES = ('ru', 'en')
TONES = ('neutral', 'formal', 'friendly')
FACT_LIMITS = {'company_name': 200, 'city': 120, 'category': 160}
ERRORS = {
    'invalid_key': 'Подключение модели отклонено. Проверьте настройку ключа.',
    'quota': 'Провайдер отклонил запрос по квоте. Автоматического повтора нет.',
    'timeout': 'Ответ не получен вовремя. Исход запроса неизвестен; не повторяйте его вслепую.',
    'unavailable': 'Провайдер недоступен. Проверьте состояние операции перед повтором.',
    'invalid_response': 'Ответ модели не подтверждён. Исход и расход нужно проверить.',
    'unknown': 'Исход генерации неизвестен. Сохранённый черновик не изменён.',
}


@dataclass(frozen=True)
class Fact:
    key: str
    value: str
    source: str


@dataclass(frozen=True)
class GenerationRequest:
    operation_id: str
    company_id: int
    draft_revision: int
    task: str
    facts: tuple[Fact, ...]
    service: str
    language: str
    tone: str
    incoming_text: str
    max_output_chars: int = 6000
    instruction_version: str = 'message-v1'


@dataclass(frozen=True)
class ProviderInfo:
    name: str
    model: str
    synthetic: bool


@dataclass(frozen=True)
class ProviderReply:
    body: str
    fact_keys: tuple[str, ...]
    input_tokens: int | None = None
    output_tokens: int | None = None
    cost_minor: int | None = None
    cost_currency: str | None = None


@dataclass(frozen=True)
class GenerationOutcome:
    operation_id: str
    company_id: int
    draft_revision: int
    provider: ProviderInfo
    state: str
    reply: ProviderReply | None
    error_code: str | None
    message: str
    cost_minor: int | None
    cost_currency: str | None


class Provider(Protocol):
    info: ProviderInfo

    def generate(self, request: GenerationRequest) -> ProviderReply: ...


class ProviderFailure(Exception):
    """Adapter classification only; raw provider details must not reach the UI."""

    def __init__(self, code: str):
        self.code = code if code in ERRORS else 'unknown'
        super().__init__(self.code)


def integer(value, minimum=0):
    return type(value) is int and minimum <= value <= SAFE_INTEGER


def validate_request(request):
    if not isinstance(request, GenerationRequest):
        raise ValueError('Неподдерживаемый запрос генерации')
    if not isinstance(request.operation_id, str) or not re.fullmatch(r'[a-f0-9]{32}', request.operation_id):
        raise ValueError('Неверный идентификатор генерации')
    if not integer(request.company_id, 1) or not integer(request.draft_revision):
        raise ValueError('Неверная компания или ревизия черновика')
    if request.task not in TASKS or request.language not in LANGUAGES or request.tone not in TONES:
        raise ValueError('Неподдерживаемая задача, язык или тон')
    if not integer(request.max_output_chars, 1) or request.max_output_chars > 6000 or request.instruction_version != 'message-v1':
        raise ValueError('Неверный предел или версия запроса')
    if text(request.service, 'Услуга', 120, True) != request.service:
        raise ValueError('Проверьте услугу')
    incoming = text(request.incoming_text, 'Текст для ответа', 6000, request.task == 'reply')
    if incoming != request.incoming_text or request.task == 'first_message' and incoming:
        raise ValueError('Текст переписки разрешён только для подготовки ответа')
    if not isinstance(request.facts, tuple) or not 2 <= len(request.facts) <= 3:
        raise ValueError('Неверный набор фактов')
    keys = []
    for fact in request.facts:
        if not isinstance(fact, Fact) or not isinstance(fact.key, str) or fact.key not in FACT_LIMITS or fact.source not in ('demo', 'user_record'):
            raise ValueError('Неподдерживаемый факт генерации')
        if text(fact.value, 'Факт', FACT_LIMITS[fact.key], True) != fact.value:
            raise ValueError('Проверьте факт генерации')
        keys.append(fact.key)
    if len(set(keys)) != len(keys) or not {'company_name', 'city'} <= set(keys):
        raise ValueError('Неполный или повторяющийся набор фактов')


def prepare_request(company: Mapping, *, operation_id: str, service: str,
                    task='first_message', language='ru', tone='neutral',
                    incoming_text='', confirm_data=False) -> GenerationRequest:
    """Copy an allowlist into an immutable request; never include the full record."""
    if confirm_data is not True or not isinstance(company, Mapping):
        raise ValueError('Подтвердите выбранные данные для генерации')
    draft = company.get('draft')
    if draft is not None and (not isinstance(draft, Mapping) or not integer(draft.get('revision'), 1)):
        raise ValueError('Сначала прочитайте актуальную ревизию черновика')
    source = 'demo' if company.get('is_demo') is True else 'user_record'
    facts = tuple(Fact(key, text(company.get(field), 'Факт', FACT_LIMITS[key], True), source)
                  for key, field in (('company_name', 'name'), ('city', 'city'), ('category', 'category'))
                  if key != 'category' or company.get(field))
    request = GenerationRequest(operation_id, company.get('id'), draft['revision'] if draft else 0,
                                task, facts, text(service, 'Услуга', 120, True), language, tone,
                                text(incoming_text, 'Текст для ответа', 6000, task == 'reply'))
    validate_request(request)
    return request


def validate_reply(reply, request, info):
    if not isinstance(reply, ProviderReply) or not isinstance(reply.body, str) or not reply.body.strip() or len(reply.body) > request.max_output_chars:
        raise ProviderFailure('invalid_response')
    if not isinstance(reply.fact_keys, tuple) or len(reply.fact_keys) > len(request.facts) or any(not isinstance(key, str) for key in reply.fact_keys):
        raise ProviderFailure('invalid_response')
    if len(set(reply.fact_keys)) != len(reply.fact_keys) or not set(reply.fact_keys) <= {fact.key for fact in request.facts}:
        raise ProviderFailure('invalid_response')
    if any(value is not None and not integer(value) for value in (reply.input_tokens, reply.output_tokens, reply.cost_minor)):
        raise ProviderFailure('invalid_response')
    if (reply.cost_minor is None and reply.cost_currency is not None or
            reply.cost_minor is not None and reply.cost_currency not in ('RUB', 'USD', 'EUR')):
        raise ProviderFailure('invalid_response')
    if info.synthetic and (reply.cost_minor != 0 or not reply.body.startswith('СИНТЕТИЧЕСКИЙ ТЕСТ')):
        raise ProviderFailure('invalid_response')


def generate_once(provider: Provider, request: GenerationRequest) -> GenerationOutcome:
    """One attempt, no retry/cache/ledger. The caller must persist operation state."""
    validate_request(request)
    info = provider.info
    if not isinstance(info, ProviderInfo) or type(info.synthetic) is not bool or any(
        not isinstance(label, str) or not re.fullmatch(r'[a-zA-Z0-9_.:/-]{1,80}', label)
        for label in (info.name, info.model)
    ):
        raise ValueError('Неподдерживаемый адаптер генерации')
    try:
        reply = provider.generate(request)
        validate_reply(reply, request, info)
    except Exception as exc:
        code = exc.code if isinstance(exc, ProviderFailure) and isinstance(exc.code, str) and exc.code in ERRORS else 'unknown'
        state = 'failed' if code in ('invalid_key', 'quota') else 'unknown'
        return GenerationOutcome(request.operation_id, request.company_id, request.draft_revision,
                                 info, state, None, code, ERRORS[code], 0 if info.synthetic else None,
                                 'RUB' if info.synthetic else None)
    return GenerationOutcome(request.operation_id, request.company_id, request.draft_revision,
                             info, 'ready', reply, None,
                             'Синтетический результат, не ответ ИИ.' if info.synthetic else 'Результат требует проверки пользователем.',
                             reply.cost_minor, reply.cost_currency)


class SyntheticProvider:
    """Explicit local fixture, not a model, key validator, or provider integration."""

    info = ProviderInfo('synthetic', 'fixture-v1', True)
    scenarios = ('success', 'invalid_key', 'quota', 'timeout', 'unavailable', 'malformed')

    def __init__(self, scenario='success'):
        if scenario not in self.scenarios:
            raise ValueError('Неизвестный синтетический сценарий')
        self.scenario = scenario
        self.calls = 0

    def generate(self, request):
        self.calls += 1
        if self.scenario == 'malformed':
            return ProviderReply('', ())
        if self.scenario != 'success':
            raise ProviderFailure(self.scenario)
        facts = {fact.key: fact.value for fact in request.facts}
        label = 'Первое сообщение' if request.task == 'first_message' else 'Ответ на вручную предоставленный текст'
        body = (f'СИНТЕТИЧЕСКИЙ ТЕСТ · ИИ не подключён\n{label}\n'
                f'Компания: {facts["company_name"]}, {facts["city"]}.\n'
                f'Услуга: {request.service}. Проверьте текст перед использованием.')
        return ProviderReply(body, ('company_name', 'city'), cost_minor=0, cost_currency='RUB')
