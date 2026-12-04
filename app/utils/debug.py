import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

logger = logging.getLogger(__name__)


class DebugTrace:
    def __init__(self, enabled: bool, root: str | Path = "data/debug"):
        self.enabled = enabled
        self.run_id = datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid4().hex[:6]
        self.directory = Path(root) / self.run_id
        self.sequence = 0
        if enabled:
            self.directory.mkdir(parents=True, exist_ok=True)
            self.path = self.directory / "trace.jsonl"

    def event(self, stage: str, status: str = "ok", **data):
        self.sequence += 1
        payload = {
            "sequence": self.sequence,
            "time": datetime.now(timezone.utc).isoformat(),
            "stage": stage,
            "status": status,
            **data,
        }
        message = "[DEBUG:%03d] %-22s %-10s %s"
        logger.info(
            message,
            self.sequence,
            stage,
            status,
            json.dumps(data, ensure_ascii=False, default=str),
        )
        if self.enabled:
            with self.path.open("a", encoding="utf-8") as output:
                output.write(json.dumps(payload, ensure_ascii=False, default=str) + "\n")

    def capture_page(self, page, name: str):
        if not self.enabled or page is None:
            return
        safe_name = "".join(character if character.isalnum() or character in "-_" else "_" for character in name)
        try:
            (self.directory / f"{safe_name}.html").write_text(page.content(), encoding="utf-8")
            page.screenshot(path=self.directory / f"{safe_name}.png", full_page=True)
            self.event("artifact.capture", name=safe_name)
        except Exception as exc:
            self.event("artifact.capture", "failed", name=safe_name, error=str(exc))


class NullTrace(DebugTrace):
    def __init__(self):
        super().__init__(False)

    def event(self, stage: str, status: str = "ok", **data):
        return None

    def capture_page(self, page, name: str):
        return None
