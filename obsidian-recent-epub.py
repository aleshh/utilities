#!/usr/bin/env python3
from pathlib import Path
from datetime import datetime, timedelta
import subprocess
import sys

VAULT = Path.home() / "Library/Mobile Documents/9CR7T2DMDG~com~ngocluu~onewriter/Documents"

days = int(sys.argv[1]) if len(sys.argv) > 1 else 180
output = sys.argv[2] if len(sys.argv) > 2 else "obsidian-recent.epub"
cutoff = datetime.now().timestamp() - days * 86400

excluded = {".obsidian", ".git", ".trash"}

files = [
    p for p in VAULT.rglob("*.md")
    if not any(part in excluded for part in p.parts)
    and p.stat().st_mtime >= cutoff
    and p.stat().st_size <= 100 * 1024
]

files.sort(key=lambda p: p.stat().st_mtime, reverse=True)

if not files:
    print(f"No notes modified in last {days} days.", file=sys.stderr)
    sys.exit(1)

skipped = [
    p for p in VAULT.rglob("*.md")
    if not any(part in excluded for part in p.parts)
    and p.stat().st_mtime >= cutoff
    and p.stat().st_size > 100 * 1024
]

if skipped:
    print(f"Skipping {len(skipped)} large notes (>100 KB):", file=sys.stderr)
    for p in sorted(skipped):
        print(f"  {p.relative_to(VAULT)} ({p.stat().st_size / 1024:.0f} KB)", file=sys.stderr)

print(f"Building {output} from {len(files)} notes...", file=sys.stderr)

subprocess.run([
    "pandoc",
    "--from", "markdown-yaml_metadata_block",
    "--toc",
    "--file-scope",
    "--metadata", f"title=Obsidian Notes: Last {days} Days",
    "-o", output,
    *map(str, files),
], check=True)

print(f"Done: {output}", file=sys.stderr)
