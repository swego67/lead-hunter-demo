"""The help screen and cloud assistant share the shipped product reference."""
import json
from pathlib import Path


def categories():
    return json.loads(Path(__file__).with_name('static').joinpath('help.json').read_text(encoding='utf-8'))


def knowledge():
    return '\n'.join(question+' '+answer for category in categories() for question,answer in category['items'])
