"""CLI utility to create a new pluggable Reflex studio under `apps/<studio_id>`."""

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.studio_registry import scaffold_studio


def main() -> None:
    parser = argparse.ArgumentParser(description="Create a new Reflex studio from templates/starter_studio.")
    parser.add_argument("studio_id", help="Lowercase snake_case folder name under apps/, e.g. support_copilot")
    parser.add_argument("--title", required=True, help="Human-readable studio title")
    parser.add_argument("--subtitle", default="Modular Reflex AI Studio", help="Short subtitle")
    parser.add_argument("--port", type=int, default=8510, help="Frontend port (backend uses port + 1)")
    args = parser.parse_args()

    dest = scaffold_studio(
        studio_id=args.studio_id,
        title=args.title,
        subtitle=args.subtitle,
        frontend_port=args.port,
    )
    print(f"Created studio at: {dest}")
    print(f"Run with: cd {dest} && ..\\..\\.venv\\Scripts\\reflex.exe run")


if __name__ == "__main__":
    main()
