# Yuma-Satake.github.io

https://yuma-satake.com のビルドとホスティングの仕組み。経歴・スライド・ブログ記事などのコンテンツはこのリポジトリに置かず、コンテンツのリポジトリ（private）から受け取る。

## デプロイの流れ

1. コンテンツのリポジトリのワークフローが、コンテンツを下記の形式にまとめて `site-content` という名前のActionsの成果物にし、このリポジトリの `deploy.yml` を `content_run_id` 付きで起動する
2. `deploy.yml` が `scripts/fetch-content.sh` で成果物を取得し、`scripts/build.py` でサイトを組み立ててGitHub Pagesにデプロイする
3. このリポジトリのmainにpushした場合は、期限切れでない最新の成果物を使ってデプロイする

- コンテンツのリポジトリ名と成果物名は `deploy.yml` の `env` で定義している
- secret `SITE_DEPLOY_TOKEN` は、両リポジトリのActionsをRead and writeできるfine-grained PAT。同じ値をコンテンツのリポジトリにも登録する
- GitHub Pagesのビルド方式は「GitHub Actions」。カスタムドメインはPagesの設定が持ち、`CNAME` はURLの組み立てと出力への同梱に使う

## コンテンツの形式

コンテンツのリポジトリはこの形式に合わせてまとめる。中のディレクトリ構成は自由に変えてよい。

```
profile.json                  # トップページの経歴
profile.jpg                   # アイコン（ファビコン・ブログのOGP画像にも使う）
ogp.png                       # トップページのOGP画像
slides/slides.json            # スライドの一覧
slides/<slug>/slide.pdf       # スライドのPDF（サムネイルは1ページ目から生成する）
blog/posts.json               # ブログ記事の一覧
blog/<slug>/body.html         # 記事の本文（HTML）。同じディレクトリの他のファイルは記事と一緒に配信する
```

- `profile.json` の項目は `scripts/build.py` の `render_top` とその呼び出し先が読むキーを参照
- `slides.json` の各要素: `slug`・`title`・`event`・`date`（`YYYY-MM-DD`）、任意で `event_url`・`description`
- `posts.json` の各要素: `slug`・`title`・`date`・`description`、任意で `og_title_lines`（OGP画像でタイトルを改行する位置。連結するとタイトルと一致する文字列の配列）
- slugは英小文字・数字・ハイフンのみ

## ファイル

| パス | 内容 |
| --- | --- |
| `static/` | そのまま配信するCSS・アイコン・スライドビューワー |
| `scripts/build.py` | コンテンツと `static/` からサイトを `_site/` に組み立てる |
| `scripts/generate-og.mjs` | ブログ・スライド一覧のOGP画像をpuppeteerで描画する（`build.py` から呼ばれる）。スライドのページは1ページ目のサムネイルをOGP画像にする |
| `scripts/fetch-content.sh` | コンテンツの成果物を取得して展開する |
| `.github/workflows/deploy.yml` | 取得・ビルド・デプロイ |

## 手元でのビルド

```bash
pnpm install
# コンテンツのリポジトリでまとめたディレクトリを渡す
python3 scripts/build.py --content <コンテンツのディレクトリ>
python3 -m http.server -d _site
```

- スライドのサムネイルには `pdftoppm`（poppler）を使い、無ければmacOSの `sips` を使う
- Node.jsを使わずに表示だけ確認する場合は `--skip-og` でOGP画像の生成を省く
- GitHub上の最新の成果物を使う場合は、`CONTENT_REPOSITORY=Yuma-Satake/coke CONTENT_ARTIFACT=site-content scripts/fetch-content.sh content` で `content/` に展開してから `--content content` を渡す
