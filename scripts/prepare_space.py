"""Assemble a folder ready to push to a Hugging Face Docker Space. Publishes nothing.

    python scripts/prepare_space.py            # writes dist-space/
"""

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "dist-space"
SKIP = shutil.ignore_patterns("node_modules", "dist", "__pycache__", "*.tmp.mjs")


def main() -> None:
    if TARGET.exists():
        shutil.rmtree(TARGET)
    TARGET.mkdir()
    for name in ("Dockerfile", ".dockerignore", "requirements.txt", "LICENSE"):
        shutil.copy2(ROOT / name, TARGET / name)
    for name in ("src", "web"):
        shutil.copytree(ROOT / name, TARGET / name, ignore=SKIP)
    shutil.copy2(ROOT / "deploy" / "huggingface" / "README.md", TARGET / "README.md")
    files = [f for f in TARGET.rglob("*") if f.is_file()]
    print(f"{TARGET}: {len(files)} files, {sum(f.stat().st_size for f in files) / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
