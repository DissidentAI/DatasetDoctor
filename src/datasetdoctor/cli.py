"""Command line: `datasetdoctor owner/name` prints a Markdown report."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys

from .audit import AuditError, run_audit
from .export_md import to_markdown
from .hub import HubClient
from .i18n import LANGS, localize
from .ids import InvalidDatasetRef, parse_dataset_ref


async def _audit(args: argparse.Namespace) -> dict:
    client = HubClient()
    try:
        return await run_audit(client, parse_dataset_ref(args.dataset, args.config, args.split))
    finally:
        await client.aclose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="datasetdoctor", description="Check your dataset before you train.")
    parser.add_argument("dataset", help="owner/name or a huggingface.co/datasets URL, or 'serve' to start the web app")
    parser.add_argument("--config")
    parser.add_argument("--split")
    parser.add_argument("--lang", choices=LANGS, default="en")
    parser.add_argument("--format", choices=("md", "json", "png"), default="md")
    parser.add_argument("-o", "--output", help="write to this file instead of the terminal")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=7860)
    args = parser.parse_args(argv)

    if args.dataset == "serve":
        import uvicorn
        uvicorn.run("datasetdoctor.api:app", host=args.host, port=args.port)
        return 0
    if args.format == "png" and not args.output:
        parser.error("--format png needs --output")
    try:
        report = localize(asyncio.run(_audit(args)), args.lang)
    except (AuditError, InvalidDatasetRef) as error:
        print(f"datasetdoctor: {error.code}", file=sys.stderr)
        return 2
    if args.format == "png":
        from .card import render_card
        data = render_card(report)
    else:
        text = to_markdown(report) if args.format == "md" else json.dumps(report, indent=2, ensure_ascii=False) + "\n"
        data = text.encode("utf-8")
    if args.output:
        with open(args.output, "wb") as file:
            file.write(data)
    else:
        sys.stdout.buffer.write(data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
