#!/usr/bin/env python3
from datetime import datetime
from pathlib import Path
import argparse
import re
import subprocess
import sys
import tempfile

VAULT = Path.home() / "Library/Mobile Documents/9CR7T2DMDG~com~ngocluu~onewriter/Documents"
DEFAULT_DAYS = 180
DEFAULT_OUTPUT = "obsidian-recent.epub"
DEFAULT_MAX_SIZE_KB = 100
EXCLUDED_DIRS = {".obsidian", ".git", ".trash"}

OBSIDIAN_IMAGE_RE = re.compile(r"!\[\[[^\]]*\]\]")
MARKDOWN_IMAGE_RE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
ATX_HEADING_RE = re.compile(r"^([ \t]{0,3})(#{1,6})([ \t].*|[ \t]*)$")
FENCE_RE = re.compile(r"^[ \t]{0,3}(```+|~~~+)")


def parse_args():
    parser = argparse.ArgumentParser(
        description="Generate an EPUB from recently modified Obsidian Markdown notes."
    )
    parser.add_argument(
        "days",
        nargs="?",
        type=int,
        default=DEFAULT_DAYS,
        help=f"include notes modified in the last N days (default: {DEFAULT_DAYS})",
    )
    parser.add_argument(
        "output",
        nargs="?",
        default=DEFAULT_OUTPUT,
        help=f"output EPUB filename (default: {DEFAULT_OUTPUT})",
    )
    parser.add_argument(
        "--max-size-kb",
        type=int,
        default=DEFAULT_MAX_SIZE_KB,
        help=f"skip notes larger than this many KB (default: {DEFAULT_MAX_SIZE_KB})",
    )
    parser.add_argument(
        "--vault",
        type=Path,
        default=VAULT,
        help=f"Obsidian vault path (default: {VAULT})",
    )
    return parser.parse_args()


def is_excluded(path, vault):
    rel_parts = path.relative_to(vault).parts
    return any(part in EXCLUDED_DIRS for part in rel_parts)


def recent_notes(vault, cutoff, max_size_bytes):
    included = []
    skipped_large = []

    for path in vault.rglob("*.md"):
        if is_excluded(path, vault):
            continue

        try:
            stat = path.stat()
        except OSError as exc:
            print(f"Warning: could not stat {path}: {exc}", file=sys.stderr)
            continue

        if stat.st_mtime < cutoff:
            continue

        if stat.st_size > max_size_bytes:
            skipped_large.append((path, stat.st_size))
            continue

        included.append((path, stat.st_mtime))

    included.sort(key=lambda item: item[1], reverse=True)
    skipped_large.sort(key=lambda item: str(item[0]).casefold())
    return [path for path, _ in included], skipped_large


def strip_image_embeds(markdown):
    markdown, obsidian_count = OBSIDIAN_IMAGE_RE.subn("", markdown)
    markdown, markdown_count = MARKDOWN_IMAGE_RE.subn("", markdown)
    return markdown, obsidian_count + markdown_count


def demote_headings(markdown):
    lines = []
    in_fence = False

    for line in markdown.splitlines(keepends=True):
        if FENCE_RE.match(line):
            in_fence = not in_fence
            lines.append(line)
            continue

        if not in_fence:
            match = ATX_HEADING_RE.match(line.rstrip("\r\n"))
            if match:
                indent, hashes, rest = match.groups()
                hashes = "#" * min(len(hashes) + 1, 6)
                newline = line[len(line.rstrip("\r\n")) :]
                line = f"{indent}{hashes}{rest}{newline}"

        lines.append(line)

    return "".join(lines)


def note_title(src, vault):
    rel = src.relative_to(vault).with_suffix("")
    return " / ".join(rel.parts)


def write_clean_note(src, dest, vault):
    content = src.read_text(encoding="utf-8", errors="replace")
    content, stripped_count = strip_image_embeds(content)
    content = demote_headings(content)
    dest.write_text(f"# {note_title(src, vault)}\n\n{content}", encoding="utf-8")
    return stripped_count


def main():
    args = parse_args()
    vault = args.vault.expanduser()

    if not vault.exists():
        print(f"Vault not found: {vault}", file=sys.stderr)
        return 1

    if args.days < 1:
        print("Days must be at least 1.", file=sys.stderr)
        return 1

    if args.max_size_kb < 1:
        print("--max-size-kb must be at least 1.", file=sys.stderr)
        return 1

    cutoff = datetime.now().timestamp() - args.days * 86400
    max_size_bytes = args.max_size_kb * 1024
    files, skipped_large = recent_notes(vault, cutoff, max_size_bytes)

    print(f"Included notes: {len(files)}", file=sys.stderr)
    print(f"Skipped for size: {len(skipped_large)}", file=sys.stderr)

    if skipped_large:
        print(f"Large-note limit: {args.max_size_kb} KB", file=sys.stderr)
        for path, size in skipped_large:
            print(f"  {path.relative_to(vault)} ({size / 1024:.0f} KB)", file=sys.stderr)

    if not files:
        print(f"No notes modified in last {args.days} days.", file=sys.stderr)
        return 1

    with tempfile.TemporaryDirectory(prefix="obsidian-recent-epub-") as tmp:
        tmpdir = Path(tmp)
        temp_files = []
        stripped_total = 0

        for index, src in enumerate(files, start=1):
            dest = tmpdir / f"{index:05d}.md"
            stripped_total += write_clean_note(src, dest, vault)
            temp_files.append(dest)

        print(f"Image embeds stripped: {stripped_total}", file=sys.stderr)
        print(f"Output: {args.output}", file=sys.stderr)
        print(f"Building EPUB from cleaned temp files...", file=sys.stderr)

        subprocess.run(
            [
                "pandoc",
                "--from",
                "markdown-yaml_metadata_block",
                "--toc",
                "--toc-depth=1",
                "--file-scope",
                "--metadata",
                f"title=Obsidian Notes: Last {args.days} Days",
                "-o",
                args.output,
                *map(str, temp_files),
            ],
            check=True,
        )

    print(f"Done: {args.output}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
