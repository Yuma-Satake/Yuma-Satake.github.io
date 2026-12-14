#!/usr/bin/env bash
# コンテンツのリポジトリがActionsの成果物として渡したコンテンツを取得して展開する
# 使い方: CONTENT_REPOSITORY=<owner/repo> CONTENT_ARTIFACT=<成果物名> [CONTENT_RUN_ID=<実行ID>] scripts/fetch-content.sh <展開先>
# CONTENT_RUN_IDを省略すると、期限切れでない最新の成果物を使う。GH_TOKENにはコンテンツのリポジトリのActionsを読める権限が必要
set -euo pipefail

if [[ $# -ne 1 ]]; then
  echo "使い方: $0 <展開先>" >&2
  exit 1
fi
: "${CONTENT_REPOSITORY:?CONTENT_REPOSITORYを指定してください}"
: "${CONTENT_ARTIFACT:?CONTENT_ARTIFACTを指定してください}"
dest="$1"

if [[ -n "${CONTENT_RUN_ID:-}" ]]; then
  endpoint="repos/$CONTENT_REPOSITORY/actions/runs/$CONTENT_RUN_ID/artifacts?name=$CONTENT_ARTIFACT"
else
  endpoint="repos/$CONTENT_REPOSITORY/actions/artifacts?name=$CONTENT_ARTIFACT&per_page=100"
fi

artifact_id="$(gh api "$endpoint" --jq '[.artifacts[]? | select(.expired | not)] | sort_by(.created_at) | last | .id // empty')"
if [[ -z "$artifact_id" ]]; then
  echo "$CONTENT_REPOSITORY に有効な成果物 $CONTENT_ARTIFACT がありません。コンテンツ側のワークフローを再実行してください" >&2
  exit 1
fi

archive="$(mktemp)"
trap 'rm -f "$archive"' EXIT
gh api "repos/$CONTENT_REPOSITORY/actions/artifacts/$artifact_id/zip" > "$archive"

rm -rf "$dest"
mkdir -p "$dest"
unzip -q "$archive" -d "$dest"
echo "成果物 $artifact_id を $dest に展開しました"
