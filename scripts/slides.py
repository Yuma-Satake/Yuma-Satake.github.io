#!/usr/bin/env python3
"""登壇スライドの追加と、slides/配下のページ生成を行う

使い方:
  python3 scripts/slides.py add <PDFのパス> --slug <slug> --title <タイトル> --event <イベント名> --date <YYYY-MM-DD> [--event-url <URL>] [--description <説明>]
  python3 scripts/slides.py build
"""

import argparse
import html
import json
import re
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SLIDES_DIR = ROOT / "slides"
MANIFEST = SLIDES_DIR / "slides.json"
SITE_URL = f"https://{(ROOT / 'CNAME').read_text(encoding='utf-8').strip()}"
PDF_NAME = "slide.pdf"
THUMB_NAME = "thumb.png"
THUMB_WIDTH = 1200
PDFJS_VERSION = "6.5.438"
SLUG_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

SVG_ATTRS = 'xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"'
ICON_DOWNLOAD = f'<svg {SVG_ATTRS}><path d="M12 4v11M7 10l5 5 5-5M5 20h14"/></svg>'
ICON_ENTER_FULLSCREEN = f'<svg class="icon-enter-fullscreen" {SVG_ATTRS}><path d="M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5"/></svg>'
ICON_EXIT_FULLSCREEN = f'<svg class="icon-exit-fullscreen" {SVG_ATTRS}><path d="M9 4v5H4M20 9h-5V4M15 20v-5h5M4 15h5v5"/></svg>'

HEAD_COMMON = """<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<!-- Google tag (gtag.js) -->
<script async src="https://www.googletagmanager.com/gtag/js?id=G-SLXEY51D61"></script>
<script>
  window.dataLayer = window.dataLayer || [];
  function gtag(){dataLayer.push(arguments);}
  gtag('js', new Date());

  gtag('config', 'G-SLXEY51D61');
</script>
<link rel="icon" href="/profile.jpg">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Noto+Sans+JP:wght@400;500;700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/style.css">"""


def esc(value: str) -> str:
    return html.escape(value, quote=True)


def load_manifest() -> list[dict]:
    if not MANIFEST.exists():
        return []
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


def save_manifest(slides: list[dict]) -> None:
    MANIFEST.write_text(json.dumps(slides, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def sorted_slides(slides: list[dict]) -> list[dict]:
    return sorted(slides, key=lambda s: s["date"], reverse=True)


def format_date(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.year}年{d.month}月{d.day}日"


def make_thumbnail(pdf: Path, out: Path) -> None:
    # sipsはPDFの1ページ目だけを画像化するため、そのままサムネイルとして使える
    result = subprocess.run(
        ["sips", "-s", "format", "png", "--resampleWidth", str(THUMB_WIDTH), str(pdf), "--out", str(out)],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0 or not out.exists():
        sys.exit(f"サムネイルの生成に失敗しました: {result.stderr.strip()}")


def og_tags(title: str, description: str, url: str, image: str, og_type: str) -> str:
    return f"""<meta property="og:type" content="{og_type}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:url" content="{esc(url)}">
<meta property="og:image" content="{esc(image)}">
<meta property="og:locale" content="ja_JP">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(title)}">
<meta name="twitter:description" content="{esc(description)}">
<meta name="twitter:image" content="{esc(image)}">
<meta name="twitter:site" content="@yuma_satake22">"""


def render_list(slides: list[dict]) -> str:
    title = "Slides | Yuma Satake"
    description = "Yuma Satake | 佐竹 友真 の登壇スライド一覧"
    url = f"{SITE_URL}/slides/"
    if slides:
        cards = "\n".join(
            f"""<li class="slide-card">
<a href="{esc(s["slug"])}/">
<img src="{esc(s["slug"])}/{THUMB_NAME}" alt="" loading="lazy" width="{THUMB_WIDTH}">
<span class="slide-card-title">{esc(s["title"])}</span>
</a>
<p class="slide-card-meta">{esc(s["event"])}<br><time datetime="{esc(s["date"])}">{format_date(s["date"])}</time></p>
</li>"""
            for s in sorted_slides(slides)
        )
        body = f'<ul class="slide-list">\n{cards}\n</ul>'
    else:
        body = "<p>まだスライドはありません</p>"
    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
{HEAD_COMMON}
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
<link rel="canonical" href="{esc(url)}">
{og_tags(title, description, url, f"{SITE_URL}/ogp.png", "website")}
</head>
<body>
<div class="slides-page">
<header class="slides-header"><a href="/">&larr; Yuma Satake</a></header>
<main>
<h2>Slides</h2>
{body}
</main>
<footer>
<p>&copy; 2026 Yuma Satake</p>
</footer>
</div>
</body>
</html>
"""


def render_detail(s: dict) -> str:
    url = f"{SITE_URL}/slides/{s['slug']}/"
    page_title = f"{s['title']} | Yuma Satake"
    description = s.get("description") or f"{s['event']}での登壇スライド"
    event = esc(s["event"])
    if s.get("event_url"):
        event = f'<a href="{esc(s["event_url"])}">{event}</a>'
    description_html = f'<p class="slide-description">{esc(s["description"])}</p>' if s.get("description") else ""
    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
{HEAD_COMMON}
<title>{esc(page_title)}</title>
<meta name="description" content="{esc(description)}">
<link rel="canonical" href="{esc(url)}">
{og_tags(page_title, description, url, f"{url}{THUMB_NAME}", "article")}
<script type="module" src="/slides/viewer.js"></script>
</head>
<body>
<div class="slides-page">
<header class="slides-header"><a href="/slides/">&larr; Slides</a></header>
<main>
<h2 class="slide-title">{esc(s["title"])}</h2>
<p class="slide-meta">{event} / <time datetime="{esc(s["date"])}">{format_date(s["date"])}</time></p>

<div class="viewer" data-pdf="{PDF_NAME}" data-pdfjs-version="{PDFJS_VERSION}">
<div class="viewer-stage">
<img class="viewer-placeholder" src="{THUMB_NAME}" alt="{esc(s["title"])}">
<canvas class="viewer-canvas" hidden></canvas>
<button type="button" class="viewer-nav viewer-prev" aria-label="前のページ">&lsaquo;</button>
<button type="button" class="viewer-nav viewer-next" aria-label="次のページ">&rsaquo;</button>
</div>
<div class="viewer-progress"><div class="viewer-progress-bar"></div></div>
<div class="viewer-toolbar">
<span class="viewer-counter" aria-live="polite"></span>
<span class="viewer-actions">
<a class="viewer-button" href="{PDF_NAME}" download aria-label="PDFをダウンロード" title="PDFをダウンロード">{ICON_DOWNLOAD}</a>
<button type="button" class="viewer-button viewer-fullscreen" aria-label="全画面表示" title="全画面表示">{ICON_ENTER_FULLSCREEN}{ICON_EXIT_FULLSCREEN}</button>
</span>
</div>
</div>

{description_html}
</main>
<footer>
<p>&copy; 2026 Yuma Satake</p>
</footer>
</div>
</body>
</html>
"""


def build() -> None:
    slides = load_manifest()
    (SLIDES_DIR / "index.html").write_text(render_list(slides), encoding="utf-8")
    for s in slides:
        (SLIDES_DIR / s["slug"] / "index.html").write_text(render_detail(s), encoding="utf-8")
    print(f"{len(slides)}件のスライドページを生成しました")


def add(args: argparse.Namespace) -> None:
    pdf = Path(args.pdf).expanduser().resolve()
    if not pdf.is_file() or pdf.read_bytes()[:5] != b"%PDF-":
        sys.exit(f"PDFファイルではありません: {pdf}")
    if not SLUG_PATTERN.match(args.slug):
        sys.exit("slugは英小文字・数字・ハイフンのみで指定してください")
    try:
        date.fromisoformat(args.date)
    except ValueError:
        sys.exit("dateはYYYY-MM-DD形式で指定してください")

    slides = load_manifest()
    if any(s["slug"] == args.slug for s in slides):
        sys.exit(f"slug「{args.slug}」は登録済みです")

    dest = SLIDES_DIR / args.slug
    dest.mkdir(parents=True)
    shutil.copyfile(pdf, dest / PDF_NAME)
    make_thumbnail(dest / PDF_NAME, dest / THUMB_NAME)

    entry = {"slug": args.slug, "title": args.title, "event": args.event, "date": args.date}
    if args.event_url:
        entry["event_url"] = args.event_url
    if args.description:
        entry["description"] = args.description
    slides.append(entry)
    save_manifest(sorted_slides(slides))
    build()
    print(f"追加しました: slides/{args.slug}/")


def main() -> None:
    parser = argparse.ArgumentParser(description="登壇スライドの管理")
    sub = parser.add_subparsers(dest="command", required=True)

    add_parser = sub.add_parser("add", help="PDFを追加してページを再生成する")
    add_parser.add_argument("pdf")
    add_parser.add_argument("--slug", required=True)
    add_parser.add_argument("--title", required=True)
    add_parser.add_argument("--event", required=True)
    add_parser.add_argument("--date", required=True)
    add_parser.add_argument("--event-url")
    add_parser.add_argument("--description")

    sub.add_parser("build", help="slides.jsonからページを再生成する")

    args = parser.parse_args()
    if args.command == "add":
        add(args)
    else:
        build()


if __name__ == "__main__":
    main()
