#!/usr/bin/env python3
"""コンテンツのディレクトリとstatic/から、公開するサイトを組み立てる

使い方:
  python3 scripts/build.py --content <コンテンツのディレクトリ> [--out _site] [--skip-og]

コンテンツの形式はREADME.mdを参照
"""

import argparse
import html
import json
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATIC_DIR = ROOT / "static"
OG_SCRIPT = ROOT / "scripts" / "generate-og.mjs"
CNAME = (ROOT / "CNAME").read_text(encoding="utf-8").strip()
SITE_URL = f"https://{CNAME}"
PDF_NAME = "slide.pdf"
THUMB_NAME = "thumb.png"
THUMB_WIDTH = 1200
OG_IMAGE_NAME = "ogp.png"
POST_BODY_NAME = "body.html"
PDFJS_VERSION = "6.5.438"
SLUG_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
SITE_NAME = "Yuma Satake"
BLOG_TITLE = "Yuma Satake Blog"
BLOG_DESCRIPTION = "Yuma Satakeのブログ。日々のことを書き残しています"
SLIDES_TITLE = "Yuma Satake Slides"
SLIDES_DESCRIPTION = "Yuma Satake | 佐竹 友真 の登壇スライド一覧"
OG_SIZE = (1200, 630)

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

FOOTER = """<footer>
<p>&copy; 2026 Yuma Satake</p>
</footer>"""


def esc(value: str) -> str:
    return html.escape(value, quote=True)


def fail(message: str) -> None:
    sys.exit(f"ビルドに失敗しました: {message}")


def load_json(path: Path):
    if not path.is_file():
        fail(f"{path} がありません")
    return json.loads(path.read_text(encoding="utf-8"))


def by_date_desc(items: list[dict]) -> list[dict]:
    return sorted(items, key=lambda item: item["date"], reverse=True)


def format_date(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.year}年{d.month}月{d.day}日"


def validate_entries(items: list[dict], kind: str, required: list[str]) -> None:
    slugs = set()
    for item in items:
        missing = [key for key in required if not item.get(key)]
        if missing:
            fail(f"{kind}の項目 {', '.join(missing)} がありません: {item}")
        if not SLUG_PATTERN.match(item["slug"]):
            fail(f"{kind}のslug「{item['slug']}」は英小文字・数字・ハイフンのみで指定してください")
        if item["slug"] in slugs:
            fail(f"{kind}のslug「{item['slug']}」が重複しています")
        slugs.add(item["slug"])
        try:
            date.fromisoformat(item["date"])
        except ValueError:
            fail(f"{kind}「{item['slug']}」のdateはYYYY-MM-DD形式で指定してください")


def make_thumbnail(pdf: Path, out: Path) -> None:
    if shutil.which("pdftoppm"):
        command = ["pdftoppm", "-png", "-singlefile", "-f", "1", "-l", "1", "-scale-to-x", str(THUMB_WIDTH), "-scale-to-y", "-1", str(pdf), str(out.with_suffix(""))]
    elif shutil.which("sips"):
        # sipsはPDFの1ページ目だけを画像化する
        command = ["sips", "-s", "format", "png", "--resampleWidth", str(THUMB_WIDTH), str(pdf), "--out", str(out)]
    else:
        fail("サムネイルの生成にpdftoppm（poppler）かsipsが必要です")
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0 or not out.exists():
        fail(f"サムネイルの生成に失敗しました: {result.stderr.strip()}")


def png_size(path: Path) -> tuple[int, int]:
    # PNGのIHDRチャンクは先頭16バイト目から幅・高さを持つ
    return struct.unpack(">II", path.read_bytes()[16:24])


def generate_og_image(page: Path, avatar: Path, label: str, lines: list[str]) -> None:
    result = subprocess.run(["node", str(OG_SCRIPT), str(page), str(avatar), label, *lines], capture_output=True, text=True)
    if result.returncode != 0:
        fail(f"OGP画像の生成に失敗しました（{page}）: {result.stderr.strip()}")


def og_tags(title: str, description: str, url: str, image: str, og_type: str, image_size: tuple[int, int] = OG_SIZE, image_alt: str | None = None) -> str:
    alt = esc(image_alt or title)
    return f"""<meta property="og:type" content="{og_type}">
<meta property="og:site_name" content="{SITE_NAME}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:url" content="{esc(url)}">
<meta property="og:image" content="{esc(image)}">
<meta property="og:image:width" content="{image_size[0]}">
<meta property="og:image:height" content="{image_size[1]}">
<meta property="og:image:alt" content="{alt}">
<meta property="og:locale" content="ja_JP">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(title)}">
<meta name="twitter:description" content="{esc(description)}">
<meta name="twitter:image" content="{esc(image)}">
<meta name="twitter:image:alt" content="{alt}">
<meta name="twitter:site" content="@yuma_satake22">"""


def json_ld(data: dict) -> str:
    body = json.dumps(data, ensure_ascii=False, indent=2).replace("</", "<\\/")
    return f'<script type="application/ld+json">\n{body}\n</script>'


def render_document(head: str, body: str, body_class: str | None = None) -> str:
    body_attr = f' class="{body_class}"' if body_class else ""
    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
{HEAD_COMMON}
{head}
</head>
<body{body_attr}>

{body}

</body>
</html>
"""


def render_sidebar_page(profile: dict, head: str, main: str, link_avatar: bool = True) -> str:
    body = f"""<div class="layout">

{render_nav(profile, link_avatar)}

<main>

{main}

{FOOTER}

</main>

</div>"""
    return render_document(head, body)


def render_nav(profile: dict, link_avatar: bool) -> str:
    avatar = f'<img src="/profile.jpg" alt="{esc(profile["name"])}" class="avatar">'
    if link_avatar:
        avatar = f'<a href="/">{avatar}</a>'
    links = "\n".join(
        f'<li><a href="{esc(link["url"])}"><img class="icon" src="/icons/{esc(link["icon"])}.svg" alt="">{esc(link["label"])}</a></li>'
        for link in profile["links"]
    )
    return f"""<nav>
{avatar}
<h1>{esc(profile["name"])}<br><span lang="ja">{esc(profile["name_ja"])}</span></h1>
<p class="tagline">{esc(profile["job_title"])}</p>
<p class="nav-label">LINKS</p>
<ul>
{links}
</ul>
<p class="nav-label">CONTENTS</p>
<ul>
<li><a href="/blog/"><img class="icon" src="/icons/blog.svg" alt="">Blog</a></li>
<li><a href="/slides/"><img class="icon" src="/icons/slides.svg" alt="">Slides</a></li>
</ul>
</nav>"""


def render_entries(items: list[dict]) -> str:
    blocks = []
    for item in items:
        dt = f'<dt>{esc(item["name"])} <span class="role">&mdash; {esc(item["role"])}</span></dt>'
        parts = []
        if item.get("description"):
            parts.append(esc(item["description"]))
        if item.get("links"):
            parts.append(" / ".join(f'<a href="{esc(link["url"])}">{esc(link["label"])}</a>' for link in item["links"]))
        if not parts:
            blocks.append(dt)
        elif len(parts) == 1 and not item.get("links"):
            blocks.append(f"{dt}\n<dd>{parts[0]}</dd>")
        else:
            body = "<br>\n".join(parts)
            blocks.append(f"{dt}\n<dd>\n{body}\n</dd>")
    return "<dl>\n" + "\n\n".join(blocks) + "\n</dl>"


def render_career(career: dict) -> str:
    companies = []
    for company in career["companies"]:
        projects = "\n".join(
            f"""<details{" open" if project.get("open") else ""}>
<summary>{esc(project["title"])}</summary>
<div class="detail">
<h3>業務内容</h3>
<p>{esc(project["description"])}</p>
<h3>使用技術</h3>
<p>{esc(" / ".join(project["technologies"]))}</p>
</div>
</details>"""
            for project in company["projects"]
        )
        companies.append(f"""<dt>{esc(company["name"])} <span class="role">&mdash; {esc(company["role"])}</span></dt>
<dd>
{projects}
</dd>""")
    summary = "<br/>\n".join(esc(line) for line in career["summary"])
    return f"""<p>
{summary}
</p>
<dl>
{chr(10).join(companies)}
</dl>"""


def render_contact(contacts: list[dict]) -> str:
    items = "\n".join(
        f'<dt><a href="{esc(c["url"])}">{esc(c["label"])}</a></dt>\n<dd>{esc(c["description"])}</dd>' for c in contacts
    )
    return f"<dl>\n{items}\n</dl>"


def render_top(profile: dict) -> str:
    title = profile["page_title"]
    description = profile["description"]
    url = f"{SITE_URL}/"
    person = {
        "@context": "https://schema.org",
        "@type": "Person",
        "name": profile["name"],
        "alternateName": profile["name_ja"],
        "jobTitle": profile["job_title"],
        "url": url,
        "image": f"{SITE_URL}/profile.jpg",
        "worksFor": {"@type": "Organization", "name": profile["works_for"]},
        "sameAs": profile["same_as"],
    }
    about = "<br/>\n".join(esc(line) for line in profile["about"])
    head = f"""<title>{esc(title)}</title>
<meta name="description" content="{esc(f"{title} | {description}")}">
<link rel="canonical" href="{esc(url)}">
{og_tags(title, description, url, f"{SITE_URL}/{OG_IMAGE_NAME}", "profile")}
{json_ld(person)}"""
    main = f"""<section id="about">
<h2>About</h2>
<p>
{about}
</p>
</section>

<section id="affiliation">
<h2>職歴</h2>
{render_career(profile["career"])}
</section>

<section id="education">
<h2>学歴</h2>
{render_entries(profile["education"])}
</section>

<section id="activities">
<h2>活動</h2>
{render_entries(profile["activities"])}
</section>

<section id="achievements">
<h2>実績</h2>
{render_entries(profile["achievements"])}
</section>

<section id="contact">
<h2>連絡先</h2>
{render_contact(profile["contact"])}
</section>"""
    return render_sidebar_page(profile, head, main, link_avatar=False)


def render_list_page(profile: dict, section: str, title: str, description: str, cards: list[dict], empty_text: str) -> str:
    """スライド・ブログなどの一覧ページ

    cardsの各要素はhref・image・title・meta（HTML）を持ち、new_tabがtrueなら別タブで開く
    """
    url = f"{SITE_URL}/{section}/"
    if cards:
        items = "\n".join(
            f"""<li class="card">
<a href="{esc(c["href"])}"{' target="_blank" rel="noopener"' if c.get("new_tab") else ""}>
<img src="{esc(c["image"])}" alt="" loading="lazy" width="{OG_SIZE[0]}">
<span class="card-title">{esc(c["title"])}</span>
</a>
<p class="card-meta">{c["meta"]}</p>
</li>"""
            for c in cards
        )
        body = f'<ul class="card-list">\n{items}\n</ul>'
    else:
        body = f"<p>{esc(empty_text)}</p>"
    heading = section.capitalize()
    head = f"""<title>{esc(heading)} | Yuma Satake</title>
<meta name="description" content="{esc(description)}">
<link rel="canonical" href="{esc(url)}">
{og_tags(title, description, url, f"{url}{OG_IMAGE_NAME}", "website")}"""
    main = f"""<section id="{esc(section)}">
<h2>{esc(heading)}</h2>
{body}
</section>"""
    return render_sidebar_page(profile, head, main)


def render_slide_list(profile: dict, slides: list[dict]) -> str:
    cards = [
        {
            "href": f"{s['slug']}/",
            "image": f"{s['slug']}/{THUMB_NAME}",
            "title": s["title"],
            "meta": f'{esc(s["event"])}<br><time datetime="{esc(s["date"])}">{format_date(s["date"])}</time>',
            "new_tab": True,
        }
        for s in by_date_desc(slides)
    ]
    return render_list_page(profile, "slides", SLIDES_TITLE, SLIDES_DESCRIPTION, cards, "まだスライドはありません")


def render_slide_detail(s: dict, thumb_size: tuple[int, int]) -> str:
    url = f"{SITE_URL}/slides/{s['slug']}/"
    page_title = f"{s['title']} | Yuma Satake"
    description = s.get("description") or f"{s['event']}での登壇スライド"
    event = esc(s["event"])
    if s.get("event_url"):
        event = f'<a href="{esc(s["event_url"])}">{event}</a>'
    head = f"""<title>{esc(page_title)}</title>
<meta name="description" content="{esc(description)}">
<link rel="canonical" href="{esc(url)}">
{og_tags(page_title, description, url, f"{url}{THUMB_NAME}", "article", image_size=thumb_size, image_alt=s["title"])}
<script type="module" src="/slides/viewer.js"></script>"""
    body = f"""<main class="viewer" data-pdf="{PDF_NAME}" data-pdfjs-version="{PDFJS_VERSION}">
<div class="viewer-stage">
<img class="viewer-placeholder" src="{THUMB_NAME}" alt="{esc(s["title"])}">
<canvas class="viewer-canvas" hidden></canvas>
<button type="button" class="viewer-nav viewer-prev" aria-label="前のページ">&lsaquo;</button>
<button type="button" class="viewer-nav viewer-next" aria-label="次のページ">&rsaquo;</button>
</div>
<div class="viewer-progress"><div class="viewer-progress-bar"></div></div>
<div class="viewer-toolbar">
<span class="viewer-counter" aria-live="polite"></span>
<div class="viewer-info">
<h1 class="viewer-title">{esc(s["title"])}</h1>
<span class="viewer-meta">{event} / <time datetime="{esc(s["date"])}">{format_date(s["date"])}</time></span>
</div>
<span class="viewer-actions">
<a class="viewer-button" href="{PDF_NAME}" download aria-label="PDFをダウンロード" title="PDFをダウンロード">{ICON_DOWNLOAD}</a>
<button type="button" class="viewer-button viewer-fullscreen" aria-label="全画面表示" title="全画面表示">{ICON_ENTER_FULLSCREEN}{ICON_EXIT_FULLSCREEN}</button>
</span>
</div>
</main>"""
    return render_document(head, body, body_class="viewer-page")


def render_blog_list(profile: dict, posts: list[dict]) -> str:
    cards = [
        {
            "href": f"{p['slug']}/",
            "image": f"{p['slug']}/{OG_IMAGE_NAME}",
            "title": p["title"],
            "meta": f'<time datetime="{esc(p["date"])}">{format_date(p["date"])}</time>',
        }
        for p in by_date_desc(posts)
    ]
    return render_list_page(profile, "blog", BLOG_TITLE, BLOG_DESCRIPTION, cards, "まだ記事はありません")


def render_blog_post(profile: dict, post: dict, body: str) -> str:
    url = f"{SITE_URL}/blog/{post['slug']}/"
    image = f"{url}{OG_IMAGE_NAME}"
    article = {
        "@context": "https://schema.org",
        "@type": "BlogPosting",
        "headline": post["title"],
        "description": post["description"],
        "datePublished": post["date"],
        "url": url,
        "image": image,
        "author": {"@type": "Person", "name": profile["name"], "alternateName": profile["name_ja"], "url": f"{SITE_URL}/"},
    }
    head = f"""<title>{esc(post["title"])} | Yuma Satake</title>
<meta name="description" content="{esc(post["description"])}">
<link rel="canonical" href="{esc(url)}">
{og_tags(post["title"], post["description"], url, image, "article")}
<meta property="article:published_time" content="{esc(post["date"])}">
{json_ld(article)}"""
    main = f"""<article class="post">
<h2>{esc(post["title"])}</h2>
<p class="post-date"><time datetime="{esc(post["date"])}">{esc(post["date"])}</time></p>

{body.strip()}
</article>"""
    return render_sidebar_page(profile, head, main)


def copy_files(src: Path, dest: Path, exclude: set[str]) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    for path in src.iterdir():
        if path.is_file() and path.name not in exclude:
            shutil.copyfile(path, dest / path.name)


def build(content: Path, out: Path, skip_og: bool) -> None:
    profile = load_json(content / "profile.json")
    slides = load_json(content / "slides" / "slides.json")
    posts = load_json(content / "blog" / "posts.json")
    validate_entries(slides, "スライド", ["slug", "title", "event", "date"])
    validate_entries(posts, "ブログ記事", ["slug", "title", "date", "description"])
    avatar = content / "profile.jpg"
    for required in [avatar, content / OG_IMAGE_NAME]:
        if not required.is_file():
            fail(f"{required} がありません")

    # 途中で失敗したときに前回の出力を壊さないよう、一時ディレクトリで組み立ててから入れ替える
    out.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix="site-", dir=out.parent))
    try:
        shutil.copytree(STATIC_DIR, staging, dirs_exist_ok=True)
        (staging / "CNAME").write_text(CNAME + "\n", encoding="utf-8")
        shutil.copyfile(avatar, staging / "profile.jpg")
        shutil.copyfile(content / OG_IMAGE_NAME, staging / OG_IMAGE_NAME)
        (staging / "index.html").write_text(render_top(profile), encoding="utf-8")

        slides_dir = staging / "slides"
        slides_dir.mkdir(exist_ok=True)
        for s in slides:
            pdf = content / "slides" / s["slug"] / PDF_NAME
            if not pdf.is_file() or pdf.read_bytes()[:5] != b"%PDF-":
                fail(f"{pdf} がPDFファイルではありません")
            dest = slides_dir / s["slug"]
            copy_files(pdf.parent, dest, exclude=set())
            make_thumbnail(dest / PDF_NAME, dest / THUMB_NAME)
            (dest / "index.html").write_text(render_slide_detail(s, png_size(dest / THUMB_NAME)), encoding="utf-8")
        (slides_dir / "index.html").write_text(render_slide_list(profile, slides), encoding="utf-8")

        blog_dir = staging / "blog"
        blog_dir.mkdir(exist_ok=True)
        (blog_dir / "index.html").write_text(render_blog_list(profile, posts), encoding="utf-8")
        for post in posts:
            src = content / "blog" / post["slug"]
            body = src / POST_BODY_NAME
            if not body.is_file():
                fail(f"{body} がありません")
            dest = blog_dir / post["slug"]
            copy_files(src, dest, exclude={POST_BODY_NAME})
            (dest / "index.html").write_text(render_blog_post(profile, post, body.read_text(encoding="utf-8")), encoding="utf-8")

        if not skip_og:
            generate_og_image(slides_dir / "index.html", avatar, SLIDES_TITLE, [])
            generate_og_image(blog_dir / "index.html", avatar, BLOG_TITLE, [])
            for post in posts:
                generate_og_image(blog_dir / post["slug"] / "index.html", avatar, BLOG_TITLE, post.get("og_title_lines", []))

        if out.exists():
            shutil.rmtree(out)
        staging.rename(out)
    finally:
        if staging.exists():
            shutil.rmtree(staging)

    print(f"{out} にサイトを出力しました（スライド{len(slides)}件、ブログ記事{len(posts)}件）")


def main() -> None:
    parser = argparse.ArgumentParser(description="個人サイトのビルド")
    parser.add_argument("--content", required=True, help="コンテンツのディレクトリ")
    parser.add_argument("--out", default=str(ROOT / "_site"), help="出力先のディレクトリ")
    parser.add_argument("--skip-og", action="store_true", help="OGP画像を生成しない（Node.jsが無い環境での表示確認用）")
    args = parser.parse_args()
    build(Path(args.content).expanduser().resolve(), Path(args.out).expanduser().resolve(), args.skip_og)


if __name__ == "__main__":
    main()
