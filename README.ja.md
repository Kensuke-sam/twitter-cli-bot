# twitter-cli-bot

**記事URLからAIがツイートを自動生成 — Twitter APIキー不要。**

Gemini・Claude・Codex CLIを使ってツイート案を生成し、[twitter-cli](https://github.com/jackwener/twitter-cli)経由で対話的または自動的に投稿できます。

> ブログを書く開発者が、CLIだけでX（Twitter）への発信を完結させるために作りました。

> **警告 — 使う前に必ず読んでください。** このツールは公式のX APIではなく、**非公式のブラウザCookieベースの自動化**（[twitter-cli](https://github.com/jackwener/twitter-cli)）でX（Twitter）の読み取り・投稿を行います。これはXの利用規約に違反する可能性があり、アカウントが**レート制限・凍結・永久BAN**される恐れがあります。本ツールは無保証で、教育・個人利用を目的に現状のまま提供されます。使用前に[免責事項](#免責事項)を必ず確認してください。

---

## 免責事項

本プロジェクトは公式のX APIを使用していません。[twitter-cli](https://github.com/jackwener/twitter-cli)をラップしており、twitter-cliは**ブラウザのセッションCookie**（`auth_token`・`ct0`）で認証し、ログイン済みブラウザと同じようにX（Twitter）へアクセスします。

**利用規約について。** 公式API以外の自動的な手段によるXへのアクセス（自動読み取り・スクレイピング・自動投稿）は、[Xの利用規約](https://x.com/ja/tos)、[X Developer Agreement and Policy](https://developer.x.com/en/developer-terms/agreement-and-policy)、[Xの自動化に関するルール](https://help.x.com/ja/rules-and-policies/x-automation)に違反する可能性があります。

**アカウントのリスク。** `--auto`・`generate-batch`・`engage`（自動いいね）・`recycle`・cronによる定期投稿といった自動・大量の操作は、Xのスパム対策・自動化ルールが制限している行為そのものです。これらの機能を使うとアカウントが**レート制限・凍結・永久BAN**される可能性があり、Xは予告なく措置を取ることがあります。また非公式のCookieベースの仕組みは、Xの内部仕様変更により予告なく動作しなくなる可能性があります。

**利用者の責任。**

- **自分自身が所有するアカウントでのみ**使用してください。管理権限のないアカウントには絶対に使用しないでください。
- **投稿された内容（AIが生成したテキストを含む）の責任はすべて利用者にあります。** 投稿前に必ず内容を確認し、完全自動モード（`--auto`・`chain`・cron）の利用には特に注意してください。
- スパム、大量フォロー、大量エンゲージメント、その他Xが禁止する行為に使用しないでください。
- 記事からツイートを生成する際は、引用元の著作権を尊重し、本文の丸写しを避け、要約と出典明記を行ってください。

**無保証。** 本ソフトウェアは「現状のまま」提供され、いかなる保証もありません。作者は、本ツールの使用により生じたアカウント凍結・データ消失・その他一切の損害について**責任を負いません**。**自己責任でご利用ください。** 規約に準拠した方法が必要な場合は、[公式のX API](https://developer.x.com/en/docs/x-api)を使用してください。

---

## なぜ作ったか

開発者がSNSを管理するのは手間がかかります。このツールは既存のCLIワークフローに組み込めます：

1. 記事を書く
2. URLをこのツールに渡す
3. AIがツイート案を5つ生成する
4. 1つ選ぶ（または自動投稿）

ブラウザも、ダッシュボードも、Twitter APIの課金も不要。

---

## このツールでできること

- 記事URLまたはslugを入力として受け取る
- Gemini / Claude / Codex CLIを呼び出してツイート案を5つ生成
- 対話的に選んで投稿、またはcron用に自動投稿
- twitter-cliの全機能をラップ：タイムライン・ブックマーク・検索・いいね・フォローなど

---

## デモ

```
$ ./tweet.sh generate https://example.com/my-article --ai gemini --tone technical

Generating tweets using gemini CLI...
Tone: technical

--- Generated Tweets for: https://example.com/my-article ---

[1]
多くの開発者はX（Twitter）での発信を後回しにしている。
CLIから自動化する方法がある。
https://example.com/my-article
--------------------
[2]
記事を書いた。あとはツイートを自動化するだけ。
CLIファーストなコンテンツ配信の話。
https://example.com/my-article
--------------------
[3]
ブログのURLを手でTwitterに貼り付けるのをやめた。
シェルスクリプトがやってくれる。
https://example.com/my-article
--------------------

番号で選択 (1-3), 'e数字' で編集 (例: e1), 'q' で中止: 2

Successfully posted!
```

---

## 特徴

- 任意の記事URLからツイート案を生成
- **フリーフォーム生成** (`--topic`) — URL不要で自由なテーマからツイート生成
- Gemini・Claude Code・Codex CLIに対応
- 対話的な選択または完全自動投稿
- **スレッド生成** — 記事または自由なテーマから複数ツイートのスレッドを生成・投稿
- **トーンプリセット** (`--tone`) — professional / casual / provocative / technical / humorous
- **投稿履歴** (SQLite) — 重複検出、`history`・`stats` サブコマンド
- **スマート auto** — `--auto` で投稿済み記事を自動スキップ
- **バッチ生成** (`generate-batch`) — 未投稿記事を一括処理
- **AI改善** (`improve`) — 下書きテキストをAIでツイート向けにブラッシュアップ
- **AIリプライ提案** (`reply-suggest`) — 特定ツイートへのリプライ案をAI生成
- **タイムライン要約** (`digest`) — タイムラインをAIで要約
- **自動エンゲージ** (`engage`) — キーワードにマッチするツイートに自動いいね
- **リサイクル** (`recycle`) — 過去の投稿をAIでリフレーズして再投稿
- **ユーザー分析** (`analyze`) — 特定ユーザーの投稿傾向をAI分析
- **翻訳** (`translate`) — ツイートを多言語翻訳してクロスポスト（en, ja, zh, ko, es, fr, de, pt）
- **トレンド分析** (`trending`) — キーワードのトレンドをAIで分析
- **チェーンワークフロー** (`chain`) — 生成→改善→投稿/スケジュールを一気通貫で実行
- **下書き管理** (`draft-save/list/edit/post/delete`) — ローカルに下書きをSQLite管理
- **スケジュール投稿** (`schedule-add/list/run/remove`) — 予約キューでcron投稿
- **二重投稿の防止** — 送信前に試行を記録し、結果が分からない投稿（タイムアウト、ツイートIDなし）は自動で再送しない（`attempts`・`attempts-resolve`）
- **文字数カウント** — ツイートごとにXの換算文字数を表示（日本語は2、URLは23で数える）。280を超える案は送信しない
- **リンク抜けの防止** — 記事から作った案に記事のリンクが無ければ、送信も予約もしない
- **生成の評価** (`tweet_eval.py`) — 決まった記事で各AIに案を作らせ、長すぎる案、リンクが抜けた案、記事にない数字を含む案を数える
- **ドライラン** (`--dry-run`) — 投稿せずプレビュー
- **クリップボード** (`--clipboard`) — 投稿せずクリップボードにコピー
- **投稿前編集** — 生成結果をインラインまたは `$EDITOR` で修正可能
- **config バリデーション** — 設定ミスを分かりやすく報告
- cronによるスケジュール投稿に対応
- twitter-cliの全機能をラップ：`feed`・`search`・`bookmarks`・`like`・`follow`など
- Twitter APIキー不要 — twitter-cli経由でブラウザCookieを使用
- 最小構成は`twitter_cli_path`だけ

---

## ユースケース

- ブログ記事をXでシェアしたい開発者
- CLIファーストなコンテンツ自動化ワークフロー
- AIを活用したSNS投稿
- cronによる定期的なコンテンツ配信

---

## 必要なもの

- Python 3.8+
- [uv](https://github.com/astral-sh/uv)
- [twitter-cli](https://github.com/jackwener/twitter-cli)（ローカルにクローン済み）
- いずれか1つのAI CLI：`gemini` / `codex` / `claude`

---

## インストール

```bash
git clone https://github.com/Kensuke-sam/twitter-cli-bot
cd twitter-cli-bot
cp config.json.sample config.json
```

`config.json`を編集したあと、twitter-cliで認証します：

```bash
cd /path/to/twitter-cli
uv run twitter whoami
```

詳細は[twitter-cliのドキュメント](https://github.com/jackwener/twitter-cli)を参照してください。

---

## 設定

最小構成：

```json
{
  "twitter_cli_path": "/path/to/twitter-cli"
}
```

全項目の設定例：

```json
{
  "twitter_cli_path": "/path/to/twitter-cli",

  "site_name": "自分のブログ",
  "base_url": "https://your-domain.com",
  "posts_file_path": "/path/to/posts.ts",
  "prompt_template": "以下の記事についてツイートを5つ作ってください...\n\nURL: {url}\nタイトル: {title}",

  "twitter_auth_token": "",
  "twitter_ct0": ""
}
```

| キー | 必須 | 説明 |
|------|------|------|
| `twitter_cli_path` | 必須 | ローカルにクローンしたtwitter-cliのパス |
| `site_name` | `generate`（postsファイルモード）のみ | AIプロンプト内で使用するサイト名 |
| `base_url` | `generate`（postsファイルモード）のみ | サイトのルートURL |
| `posts_file_path` | `generate`（postsファイルモード）のみ | 記事データファイルのパス（`.ts`/`.js`/`.json`） |
| `prompt_template` | 任意 | カスタムプロンプト。省略時はデフォルトを使用 |
| `twitter_auth_token` / `twitter_ct0` | 任意 | 省略時はtwitter-cliがブラウザCookieを自動取得 |

> **補足：** `generate`はURLを直接渡せる（`./tweet.sh generate https://...`）ので、ローカルのpostsファイルから記事を引きたい場合以外はサイト関連の設定は不要です。

---

## 使い方

### ツイート生成・投稿

```bash
# URLを直接渡す
./tweet.sh generate https://example.com/my-article --ai gemini

# postsファイルのslugを指定
./tweet.sh generate my-article-slug --ai claude

# 自動投稿（cron向け）
./tweet.sh generate https://example.com/my-article --auto --ai codex

# postsファイルからランダムに記事を選んで自動投稿
./tweet.sh generate --auto

# プレビューのみ（投稿しない）
./tweet.sh generate https://example.com/my-article --dry-run

# トーン指定
./tweet.sh generate https://example.com/my-article --tone provocative

# 重複無視して強制投稿
./tweet.sh generate https://example.com/my-article --force

# フリーフォーム: URLなしで自由なテーマから生成
./tweet.sh generate --topic "RustとGoのCLI開発比較"
./tweet.sh generate "今日学んだWebAssemblyの話" --tone casual

# クリップボードにコピー（投稿しない）
./tweet.sh generate https://example.com/my-article --clipboard
```

### スレッド生成・投稿

```bash
# 4ツイートのスレッド生成（デフォルト）
./tweet.sh generate-thread https://example.com/my-article --ai gemini

# 6ツイート、カジュアルなトーンで
./tweet.sh generate-thread https://example.com/my-article --count 6 --tone casual

# フリーフォーム: URLなしで自由なテーマからスレッド生成
./tweet.sh generate-thread --topic "CLIツールの進化"

# プレビューのみ
./tweet.sh generate-thread https://example.com/my-article --dry-run
```

### 投稿履歴

```bash
# 最近の投稿履歴
./tweet.sh history

# 直近50件
./tweet.sh history --max 50

# 履歴をクリア
./tweet.sh history-clear

# 投稿統計を表示
./tweet.sh stats

# 履歴をJSONでエクスポート
./tweet.sh history --json
./tweet.sh history --json -o history.json
```

### バッチ生成

```bash
# 未投稿記事をすべてプレビュー
./tweet.sh generate-batch --dry-run --ai gemini

# 未投稿記事をすべて投稿
./tweet.sh generate-batch --ai gemini --tone professional

# 未投稿記事を最大5件まで投稿
./tweet.sh generate-batch --max 5 --ai gemini
```

### AI支援操作

```bash
# 下書きテキストをAIで改善
./tweet.sh improve "CLIツールを作った話" --ai gemini --tone professional

# 改善案のプレビューのみ（投稿しない）
./tweet.sh improve "CLIツールを作った話" --dry-run

# ツイートへのリプライ案をAI生成
./tweet.sh reply-suggest 1234567890 --ai gemini --tone casual

# リプライ案のプレビューのみ（投稿しない）
./tweet.sh reply-suggest 1234567890 --dry-run

# タイムラインをAIで要約
./tweet.sh digest --ai gemini --max 30

# キーワードにマッチするツイートに自動いいね
./tweet.sh engage "Rust CLI" "開発者ツール" --max 5
./tweet.sh engage "AIエージェント" --dry-run

# 過去の投稿をAIでリフレーズして再投稿
./tweet.sh recycle --ai gemini --tone humorous
./tweet.sh recycle --dry-run
```

### ユーザー分析・トレンド

```bash
# ユーザーの投稿傾向を分析
./tweet.sh analyze username --ai gemini --max 30

# キーワードのトレンドをAI分析
./tweet.sh trending "AIエージェント" --ai gemini --max 30
```

### 翻訳・クロスポスト

```bash
# 英語に翻訳
./tweet.sh translate "CLIからTwitterを自動化する話" --lang en --ai gemini

# 韓国語に翻訳
./tweet.sh translate "Built a CLI tool for Twitter" --lang ko

# プレビューのみ
./tweet.sh translate "テスト" --lang en --dry-run
```

### 下書き管理

```bash
# 下書きを保存
./tweet.sh draft-save "書きかけのツイート" --tone casual

# 下書き一覧
./tweet.sh draft-list

# 下書きを編集
./tweet.sh draft-edit 1

# 下書きを投稿
./tweet.sh draft-post 1

# 下書きを削除
./tweet.sh draft-delete 1
```

### チェーンワークフロー（生成→改善→投稿）

```bash
# フルワークフロー: 生成、改善、投稿
./tweet.sh chain https://example.com/my-article --ai gemini --tone professional

# スケジュール付きチェーン
./tweet.sh chain --topic "RustとGo比較" --ai gemini --at "2026-04-06T18:00"

# ドライラン
./tweet.sh chain https://example.com/my-article --dry-run
```

### スケジュール投稿

```bash
# ツイートを予約キューに追加
./tweet.sh schedule-add "予約ツイートのテキスト" --at "2026-04-06T18:00"

# 予約キューを一覧表示
./tweet.sh schedule-list

# 予約時刻を過ぎたツイートを投稿
./tweet.sh schedule-run

# プレビューのみ
./tweet.sh schedule-run --dry-run

# 予約キューから削除
./tweet.sh schedule-remove 3
```

cronで自動投稿する場合：

```cron
*/5 * * * * cd ~/twitter-cli-bot && ./tweet.sh schedule-run >> bot.log 2>&1
```

予約投稿の結果が分からなかった場合、その予約は「結果未確認」になり、次の実行でも再送しません。`attempts-resolve` で結果を記録するまで、`schedule-list` に別枠で表示されます。送信が途中で止まった予約と、結果未確認の投稿と同じ文面の予約は、「予約中」のまま残ります。その試行を記録するまで、実行のたびにエラーを出して飛ばします。

### 二重投稿の防止

投稿はtwitter-cli経由で行うため、投稿できたかどうかをこのツールが判断できないことがあります。タイムアウトした場合や、応答にツイートIDが無い場合でも、投稿自体は済んでいることがあります。ここで再送すると二重投稿になります。

そのため、送信前に試行を`history.db`へ記録し、送信後に次のどれかの状態を付けます。

| 状態 | 付く条件 | 次回の扱い |
|---|---|---|
| `posted` | twitter-cliが終了コード0でツイートIDを返した | 同じ宛先への同じ文面は送信しない |
| `failed` | 送信されていないとtwitter-cliが返した（`not_authenticated`・`invalid_input`・`rate_limited`） | 再送できる |
| `unknown` | それ以外（タイムアウト、ツイートIDなし、出力を解析できない） | 結果を記録するまで送信しない |
| `sending` | 送信中にプロセスが止まった（クラッシュ、強制終了） | `unknown` と同じ。送信中の記録を上書きしないよう、`attempts-resolve` で記録できるのは4分たってから |

- 記事から生成した投稿は、記事URL単位でも止めます。AIの文面は毎回変わるためです。`--auto` と `generate-batch` はその記事を飛ばし、`--force` を付けても送信しません。
- `generate-batch` とスレッドは、`unknown` が出た時点で止まります。
- 確認と記録はSQLiteの1つのトランザクション（`BEGIN IMMEDIATE`）で行います。cronが重なっても、同じ文面を両方が送ることはありません。
- Xの換算で280を超える案は、送信前に止めます。

結果の確認と記録：

```bash
# 結果未確認の試行を一覧表示
./tweet.sh attempts --unresolved

# Xで投稿を確認できた
./tweet.sh attempts-resolve 12 --posted --tweet-id 1234567890123456789

# Xに投稿が無いことを確認した（再送できるようになる。実行前に確認あり）
./tweet.sh attempts-resolve 12 --not-posted
```

twitter-cli自体が、一部の代替経路でリクエストを再試行することがあります。これはこのツールより下の層で起きるため、ここでは防げません。

### リンク抜けの防止

記事から作った案に記事のリンクが入っていなければ、送信も予約もしません。`https://` の有無と末尾の `/` は区別しません。

- `generate --auto` と `generate-batch` は、リンクが入った案だけから選びます。1つも無ければ、その記事は投稿しません。
- `generate` の一覧では、リンクが無い案の番号を表示します。その案は選んでも送信されないため、`e数字` で編集してリンクを入れてから選びます。
- スレッドはどれか1つのツイートにリンクがあれば投稿できます。
- `chain` で予約する時（`--at`）は、改善後の案にリンクが無ければ予約しません。
- `prompt_template` に `{url}` が無いと、記事から作った案はすべて止まります。この場合、`generate`・`generate-batch`・`chain` の実行時に警告を出します。

### 読み取り操作

```bash
./tweet.sh feed                            # ホームタイムライン
./tweet.sh feed -t following --max 30      # フォロー中タイムライン
./tweet.sh bookmarks --max 20              # ブックマーク
./tweet.sh search "AIエージェント" -t Latest  # ツイート検索
./tweet.sh tweet 1234567890                # ツイート詳細
./tweet.sh user-posts username --max 20    # ユーザーのツイート一覧
./tweet.sh likes username                  # ユーザーのいいね
./tweet.sh followers username --max 50     # フォロワー一覧
./tweet.sh following username              # フォロー中一覧
./tweet.sh user username                   # ユーザープロフィール
./tweet.sh whoami                          # 認証中のユーザー確認
./tweet.sh status                          # 認証状態確認
```

### 書き込み操作

```bash
./tweet.sh post "投稿テキスト"
./tweet.sh reply 1234567890 "返信テキスト"
./tweet.sh quote 1234567890 "コメント"
./tweet.sh like 1234567890
./tweet.sh retweet 1234567890
./tweet.sh bookmark 1234567890
./tweet.sh follow username
./tweet.sh delete 1234567890
```

### 出力形式

ほとんどの読み取りコマンドで`--yaml`・`--json`・`-c`（コンパクト）・`-o FILE`が使えます：

```bash
./tweet.sh feed --json | jq '.[0].text'
./tweet.sh search "rust" --max 10 -c
./tweet.sh bookmarks --yaml -o bookmarks.yaml
```

---

## 自動化（cron）

1日3回、ランダムな記事から自動投稿する例：

```cron
0 9,12,18 * * * cd ~/twitter-cli-bot && ./tweet.sh generate --auto >> bot.log 2>&1
```

`--auto` は、投稿済みの記事と、前回の投稿結果が未確認の記事を飛ばします。cronが重なったり再実行されたりしても、同じ記事を二重に投稿しません。未確認のものは `./tweet.sh attempts --unresolved` で確認できます（[二重投稿の防止](#二重投稿の防止)）。

---

## 生成の評価

`tweet_eval.py` は、決まった10本の記事で各AIに投稿案を作らせ、すべての案を自動でチェックします。投稿はしません。

```bash
# 組み込みのプロンプトで、ClaudeとCodexを比べる
python3 tweet_eval.py run --ai claude --ai codex --model codex=gpt-5.6-sol

# 設定ファイルのprompt_templateを使い、別のラベルで記録する
python3 tweet_eval.py run --ai claude --config config.json.sample --prompt-label sample-config

# 保存済みの出力を、AIを呼ばずに採点し直す（複数の実行をまとめられる）
python3 tweet_eval.py score evals/results/<run1> evals/results/<run2> --out evals/results/<combined>
```

実行ごとに `raw.jsonl`（AIの出力そのもの）、`meta.json`（CLIのバージョン、プロンプト、gitのコミット）、`summary.json`、`summary.md` を書き出します。

### チェックする項目

| 項目 | 数えるもの |
|---|---|
| 5案そろった記事 | 出力から5案を取り出せた記事 |
| X上限超え | Xの換算文字数が280を超える案 |
| リンクが1回でない | 記事URLが0回、または2回以上ある案（`https://` なしのURLも数える） |
| 余計なURL | 記事以外のURLがある案 |
| 記事にない数字 | 記事のタイトルと本文に無い数字がある案（全角数字、カンマ、先頭の0は揃えてから比べる） |
| 要点の語なし | 記事の要点の語（`key_terms`）が1つも無い案 |

換算文字数はtwitter-text 3.1.0と105個の文字列で比べ、103個が一致しました。一致しない2個は絵文字の組み合わせ（ZWJ、肌の色）で、このツールの方が多く数えます。

### 結果（2026-12-02）

Claude（`claude-sonnet-5-5`、Claude Code 2.1.334）とCodex（`gpt-5.6-sol`、codex-cli 0.164.0）に、10本の記事それぞれで5案ずつ作らせました。プロンプトは、組み込みのもの（直す前の `built-in` と、直した後の `built-in-v2`）と、`config.json.sample` の `prompt_template` です。

| AI | プロンプト | 5案そろった記事 | X上限超え | リンクが1回でない | 余計なURL | 記事にない数字 | 要点の語なし | X換算の中央値 | 応答の中央値(秒) |
|---|---|---|---|---|---|---|---|---|---|
| claude | built-in | 10/10 | 0/50 | 5/50 | 0/50 | 1/50 | 6/50 | 123.5 | 15.1 |
| codex | built-in | 10/10 | 0/50 | 0/50 | 0/50 | 4/50 | 8/50 | 150 | 47.4 |
| claude | built-in-v2 | 10/10 | 0/50 | 0/50 | 0/50 | 2/50 | 9/50 | 124.5 | 13.8 |
| codex | built-in-v2 | 10/10 | 0/50 | 0/50 | 0/50 | 2/50 | 8/50 | 151.5 | 48.8 |
| claude | sample-config | 10/10 | 0/50 | 0/50 | 0/50 | 5/50 | 3/50 | 114 | 21.5 |
| codex | sample-config | 10/10 | 0/50 | 0/50 | 0/50 | 8/50 | 9/50 | 162 | 52.5 |

- 組み込みのプロンプトでは、Claudeが1本の記事（`ja-tutorial`）で5案ともリンクを付けませんでした。サンプル設定のプロンプトでは、リンクが抜けた案はありませんでした。これを受けて、リンクが無い案は送信しないようにしました（[リンク抜けの防止](#リンク抜けの防止)）。組み込みのプロンプトにも、どの案にもURLを必ず1回だけ入れる指示を足しました。直した後（`built-in-v2`）は、リンクが1回でない案がClaude・Codexとも0/50でした。実行は1回だけです。
- 「記事にない数字」に引っかかった22案を、1件ずつ記事と照らしました。記事に無い数字を作った案はありませんでした。17案は同じ値の書き換え（10,000を1万、「ありませんでした」を0件、about a quarterを4分の1）です。残り5案は記事の数字から計算した値（約120ミリ秒→約8ミリ秒を「15倍」、92%から「残り8%」、31%を「約3件に1件」）でした。計算は合っていますが、記事には書かれていないため、使ってよいかは人が判断します。

表の全体と、引っかかった案の一覧：[`evals/results/2026-12-02/summary.md`](evals/results/2026-12-02/summary.md)（`built-in` と `sample-config`）、[`evals/results/2026-12-02-built-in-v2/summary.md`](evals/results/2026-12-02-built-in-v2/summary.md)（`built-in-v2`）

### 限界

- 題材の記事は、この評価のために作った架空の記事です（`evals/fixtures/articles.json`）。10本では、プロンプトの不具合は見つけられても、モデルの順位までは決められません。
- 評価ではAIに記事の本文を渡します。`generate` コマンドはURLしか渡さないため、実際の結果は、AIのCLIがそのページを読めるかどうかにも左右されます。
- AIのCLIは、それぞれの全体設定や指示（例：`~/.claude/CLAUDE.md`）も読むため、出力が変わることがあります。
- 数字のチェックは厳しめです。「半年」を「6か月」と書いても引っかかります。引っかかった案は `summary.md` に一覧で出るので、人が読んで判断します。チェックは候補を出すだけで、良し悪しは決めません。
- 実行したマシンでGemini CLIにサインインしていなかったため、Geminiは結果に含めていません。

---

## セキュリティについて

- **`config.json`は絶対にコミットしない** — デフォルトでgitignore済みですが、変更しないでください
- **ブラウザCookieを共有しない** — `twitter_auth_token`と`twitter_ct0`はセッション認証情報です
- **自分のアカウントのみで使用する** — 他人のアカウントへの使用は禁止です
- **Twitter/Xの仕様変更に注意** — 非公式のCookieベース認証は予告なく動作しなくなる可能性があります

---

## ファイル構成

```
twitter-cli-bot/
├── tweet.sh            # エントリポイント
├── tweet_gen.py        # サブコマンドのロジック
├── tweet_eval.py       # 生成の評価（投稿はしない）
├── test_tweet_gen.py   # tweet_gen.py のテスト
├── test_tweet_eval.py  # tweet_eval.py のテスト
├── evals/
│   ├── fixtures/       # 評価に使う架空の記事
│   └── results/        # 評価の出力
├── config.json.sample  # 設定テンプレート
├── config.json         # ローカル設定（gitignore済み）
└── history.db          # 投稿履歴と送信の試行記録（gitignore済み、自動生成）
```

---

## コントリビューション

1. リポジトリをフォーク
2. ブランチを作成：`git checkout -b feature/your-feature`
3. 変更をコミット
4. プルリクエストを作成

バグ報告や機能要望は[Issues](https://github.com/Kensuke-sam/twitter-cli-bot/issues)からどうぞ。

---

## 次のプロジェクト

このCLIラッパーは実行レイヤーの土台です。

この発想を発展させた次世代プロジェクトは次です。
- [twitter-ai-agent](https://github.com/Kensuke-sam/twitter-ai-agent): history・score・autopilotを備えた軽量CLI-first AI投稿エンジン

---

## 関連

- [twitter-cli](https://github.com/jackwener/twitter-cli) — このbotがラップしているTwitter/X CLIツール
