from __future__ import annotations

from pathlib import Path
import os
import sys

import yaml


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "openapi_action_schema.yaml"
os.environ.setdefault("CS2_SKIP_DOTENV", "1")
sys.path.insert(0, str(ROOT))

from app.main import app


def main() -> None:
    schema = app.openapi()
    schema["servers"] = [{"url": "https://YOUR-PUBLIC-DOMAIN.example.com"}]
    OUT.write_text(yaml.safe_dump(schema, allow_unicode=True, sort_keys=False), encoding="utf-8")
    print(f"wrote {OUT.name} version={schema['info']['version']} paths={len(schema.get('paths') or {})}")


if __name__ == "__main__":
    main()
