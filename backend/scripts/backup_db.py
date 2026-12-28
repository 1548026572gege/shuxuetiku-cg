"""备份 SQLite 业务库，并清理超出保留份数的旧备份。

用 sqlite3 的在线备份 API（`Connection.backup`），服务运行中也能得到一致快照，
不必停服；备份文件默认落在 `backend/backups/`，按时间戳命名。

用法：
    python scripts/backup_db.py                 # 备份并保留最近 10 份
    python scripts/backup_db.py --keep 30
    python scripts/backup_db.py --out-dir D:/backup/shuxuetiku
"""

from __future__ import annotations

import argparse
import sqlite3
from datetime import datetime
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
DB_PATH = BACKEND_DIR / "data" / "shuxuetiku.db"
BACKUP_DIR = BACKEND_DIR / "backups"


def main() -> int:
    parser = argparse.ArgumentParser(description="备份 SQLite 业务库")
    parser.add_argument("--keep", type=int, default=10, help="保留最近几份，0 表示不清理")
    parser.add_argument("--out-dir", default="", help="备份目录，默认 backend/backups")
    args = parser.parse_args()

    if not DB_PATH.exists():
        print(f"找不到数据库：{DB_PATH}")
        return 1

    target_dir = Path(args.out_dir) if args.out_dir else BACKUP_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / f"shuxuetiku-{datetime.now():%Y%m%d-%H%M%S}.db"

    source = sqlite3.connect(f"file:{DB_PATH.as_posix()}?mode=ro", uri=True)
    try:
        with sqlite3.connect(target) as dest:
            source.backup(dest)
            dest.execute("pragma integrity_check")
    finally:
        source.close()

    size_mb = target.stat().st_size / 1024 / 1024
    print(f"已备份：{target}（{size_mb:.1f} MB）")

    if args.keep > 0:
        backups = sorted(target_dir.glob("shuxuetiku-*.db"))
        for old in backups[: -args.keep]:
            old.unlink()
            print(f"已清理旧备份：{old.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
