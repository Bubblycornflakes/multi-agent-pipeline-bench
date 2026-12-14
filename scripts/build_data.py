"""Write data/tasks.jsonl from the generator. `--check` fails if the committed file differs."""
import json
import sys
from pathlib import Path

from pipebench.data import build_tasks

PATH = Path(__file__).resolve().parent.parent / "data" / "tasks.jsonl"


def main(check=False):
    text = "".join(json.dumps(t) + "\n" for t in build_tasks())
    if check:
        if not PATH.exists() or PATH.read_text() != text:
            print("data/tasks.jsonl is out of date. Run: uv run python scripts/build_data.py")
            sys.exit(1)
        print("data/tasks.jsonl matches the generator")
        return
    PATH.write_text(text)
    print("wrote", PATH.name)


if __name__ == "__main__":
    main("--check" in sys.argv)
