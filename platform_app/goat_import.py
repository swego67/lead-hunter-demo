"""Independent compatibility adapter for GOAT Parser 1.1.4 CSV exports.

No GOAT code, executable, database, API key or search service is used here.
"""
from .domain import website_url


GOAT_HEADERS = (
    'Название', 'Категория', 'Город', 'Район', 'Адрес', 'Телефоны', 'Сайт',
    'Статус сайта', 'Telegram', 'WhatsApp', 'MAX', 'Instagram', 'VK',
    'Рейтинг', 'Отзывов', 'Lead Score', 'Статус', 'Демо', 'Просмотры демо',
)
EMPTY_SITES = {'', '-', '—', 'нет', 'нет сайта', 'не найден', 'не указан'}


def is_goat_export(headers):
    if not headers:
        return False
    if tuple(headers) == GOAT_HEADERS:
        return True
    if headers[0] == 'Название' or 'Статус сайта' in headers and 'Lead Score' in headers:
        raise ValueError('Неподдерживаемые колонки GOAT. Экспортируйте исходный CSV из GOAT Parser 1.1.4 без изменения заголовка.')
    return False


def goat_record(row):
    """Map data only; prepare_company applies normal validation and identity."""
    if set(row) != set(GOAT_HEADERS) or any(not isinstance(value, str) for value in row.values()):
        raise ValueError('Строка GOAT должна содержать все колонки исходного CSV')
    website = row['Сайт'].strip()
    if website.casefold() in EMPTY_SITES:
        website = ''
    notes = ['GOAT Parser 1.1.4 · импорт CSV; сведения требуют проверки в Lead Hunter.']
    for key in ('Район', 'Статус сайта', 'Telegram', 'WhatsApp', 'MAX', 'Instagram', 'VK'):
        value = row[key].strip()
        if value:
            # Strip query strings/fragments from links, just as normal import does.
            if '://' in value:
                value = website_url(value)
            notes.append(f'{key} в источнике: {value}')
    return {'name': row['Название'], 'city': row['Город'], 'category': row['Категория'],
            'address': row['Адрес'], 'phone': row['Телефоны'], 'website': website,
            'source_note': '\n'.join(notes),**{kind:row[header] for kind,header in
                [('telegram','Telegram'),('whatsapp','WhatsApp'),('max','MAX'),('instagram','Instagram'),('vk','VK')]}}
