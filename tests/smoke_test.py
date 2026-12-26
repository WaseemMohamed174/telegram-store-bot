"""Imports the whole bot and creates a fresh database. No network access needed."""
import json
import os
import runpy
import shutil
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
store = Path(tempfile.mkdtemp())
config = json.loads((ROOT / "stores/example/config.example.json").read_text(encoding="utf-8"))
config["bot_token"] = "123456789:" + "A" * 35  # well-formed, not a real token
(store / "config.json").write_text(json.dumps(config), encoding="utf-8")

os.chdir(store)
try:
    runpy.run_path(str(ROOT / "core/main.py"), run_name="smoke")
    from database import init_db

    init_db()
    assert (store / "shop.db").is_file()
    print("Smoke test passed")
finally:
    os.chdir(ROOT)
    shutil.rmtree(store, ignore_errors=True)
