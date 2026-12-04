from app.collectors.base import BaseCollector, CollectorNotImplemented


class YandexMapsCollector(BaseCollector):
    source = "yandex"

    def collect(self, city, query, limit, trace=None, known_keys=None):
        raise CollectorNotImplemented(
            "Источник «Яндекс Карты» пока не реализован. "
            "Сбор из Яндекс Карт отложен до следующего этапа."
        )
