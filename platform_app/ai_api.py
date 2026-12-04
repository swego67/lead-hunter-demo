"""Strict synthetic-only HTTP application service; no key/provider input."""
from .ai_contract import Fact, GenerationRequest, SAFE_INTEGER, integer, validate_request
from .ai_operations import AIOperations


PREPARE_FIELDS = frozenset({'operation_id', 'expected_revision', 'task', 'facts',
                            'service', 'language', 'tone', 'incoming_text',
                            'confirm_data', 'confirm_synthetic'})


class AIAPI:
    """A thin boundary over the same Store. Construction and reads do not write."""

    def __init__(self, store):
        self.operations = AIOperations(store, initialize=False)

    @staticmethod
    def policy():
        return AIOperations.policy()

    def prepare(self, company_id, payload):
        if (not isinstance(payload, dict) or set(payload) - (PREPARE_FIELDS | {'scenario'})
                or not PREPARE_FIELDS <= set(payload)):
            raise ValueError('Передайте только подтверждённые данные операции синтетического теста')
        if payload['confirm_data'] is not True or payload['confirm_synthetic'] is not True:
            raise ValueError('Подтвердите выбранные данные и локальный синтетический режим')
        revision = payload['expected_revision']
        if not integer(company_id, 1) or not integer(revision) or revision >= SAFE_INTEGER:
            raise ValueError('Неверная компания или исходная ревизия черновика')
        facts = payload['facts']
        if not isinstance(facts, list) or not 2 <= len(facts) <= 3 or any(
                not isinstance(fact, dict) or set(fact) != {'key', 'value', 'source'} for fact in facts):
            raise ValueError('Передайте показанный набор фактов: ключ, значение и источник')
        request = GenerationRequest(payload['operation_id'], company_id, revision, payload['task'],
                                    tuple(Fact(**fact) for fact in facts), payload['service'],
                                    payload['language'], payload['tone'], payload['incoming_text'])
        validate_request(request)
        return self.operations.enqueue(request, scenario=payload.get('scenario', 'success'),
                                       confirm_synthetic=True)

    def read(self, company_id, operation_id=None):
        return (self.operations.recent(company_id) if operation_id is None
                else self.operations.get(company_id, operation_id))

    def action(self, company_id, operation_id, action, payload):
        field = 'confirm_run' if action == 'run' else 'confirm'
        if not isinstance(payload, dict) or set(payload) != {field} or payload[field] is not True:
            raise ValueError('Подтвердите только выбранное действие над синтетической операцией')
        if action == 'run':
            return self.operations.run_synthetic(company_id, operation_id)
        methods = {'cancel': self.operations.cancel_queued,
                   'interrupt': self.operations.mark_interrupted,
                   'acknowledge': self.operations.acknowledge_unknown}
        if action not in methods:
            raise ValueError('Неизвестное действие операции')
        return methods[action](company_id, operation_id, confirm=True)
