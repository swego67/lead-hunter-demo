"""Isolated worker. Read input only after the parent attached its process limits."""
import json
import sys


def main():
    # Frozen Windows Python may use the console code page despite PYTHONUTF8.
    # The parent decodes this process protocol as UTF-8, including Russian text.
    sys.stdout.reconfigure(encoding='utf-8')
    payload = json.loads(sys.stdin.read(16_384))
    from .site_analysis import measure_site,measure_fixture
    result = (measure_fixture if payload.get('fixture') is True else measure_site)(payload["url"],payload["directory"])
    print(json.dumps(result,ensure_ascii=False),flush=True)


if __name__=="__main__":
    main()
