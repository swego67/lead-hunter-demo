"""Fictional examples. No source requests, ratings or fabricated score measurements."""
from .domain import prepare_company


def companies():
    examples = [
        ("Линия чистоты", "Клининг", "Алматы", "Казахстан", "", "Тестовый каталог: контактная карточка, сайт не указан."),
        ("Тихий дом", "Клининг", "Алматы", "Казахстан", "https://instagram.com/lead_hunter_demo", ""),
        ("Мастерская пространства", "Клининг", "Алматы", "Казахстан", "https://workshop.example", ""),
        ("Светлая сторона", "Клининг", "Алматы", "Казахстан", "https://taplink.cc/lead_hunter_demo", ""),
        ("Форма и цвет", "Дизайн интерьера", "Алматы", "Казахстан", "https://form.example", ""),
        ("Чистый лист", "Клининг", "Алматы", "Казахстан", "", ""),
        ("Северная мастерская", "Дизайн интерьера", "Краснодар", "Россия", "https://north.example", ""),
        ("Порядок вещей", "Клининг", "Краснодар", "Россия", "", "Тестовая страница контактов: поле сайта пусто."),
    ]
    result = []
    for index, (name, category, city, country, website, checked) in enumerate(examples):
        record = dict(name=name, city=city, country=country, category=category, website=website,
                      address="Вымышленный адрес · учебная запись", phone="",
                      source_note="Встроенный вымышленный набор Lead Hunter. Не данные карт и не реальные организации.",
                      checked_sources=checked)
        if index in (4, 6):
            record["ownership_evidence"] = "Принадлежность задана условиями вымышленного тестового сценария, не проверкой реального сайта."
        result.append(prepare_company(record, demo=True))
    return result
