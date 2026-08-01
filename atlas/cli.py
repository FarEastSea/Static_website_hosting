from __future__ import annotations

import argparse
import json
from pathlib import Path

from atlas.core.config import get_settings
from atlas.core.logging import configure_logging
from atlas.migration import migrate_legacy


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="atlas", description="Atlas 管理命令")
    commands = parser.add_subparsers(dest="command", required=True)
    migrate = commands.add_parser("migrate", help="从 Atlas v1 迁移数据")
    migrate.add_argument("--legacy-data", type=Path, required=True, help="v1 data 目录")
    migrate.add_argument("--dry-run", action="store_true", help="只检查并输出报告")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    settings = get_settings()
    configure_logging(settings.log_level)
    if args.command == "migrate":
        report = migrate_legacy(settings, args.legacy_data, dry_run=args.dry_run)
        print(json.dumps(report.as_dict(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
