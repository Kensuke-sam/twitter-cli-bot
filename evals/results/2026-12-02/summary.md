# 投稿案の自動評価

- 実行日時: 2026-12-02T16:16:31
- 題材: 架空の記事 10 本（evals/fixtures/articles.json）
- コミット: d4d62d1（未コミットの変更あり）

| AI | モデル | プロンプト | 生成失敗 | 5案そろった記事 | 投稿案 | X上限超え | リンクが1回でない | 余計なURL | 記事にない数字 | 要点の語なし | X換算の中央値 | 応答の中央値(秒) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| claude | claude-sonnet-5-5 | built-in | 0/10 | 10/10 | 50 | 0/50 (0%) | 5/50 (10%) | 0/50 (0%) | 1/50 (2%) | 6/50 (12%) | 123.5 | 15.1 |
| codex | gpt-5.6-sol | built-in | 0/10 | 10/10 | 50 | 0/50 (0%) | 0/50 (0%) | 0/50 (0%) | 4/50 (8%) | 8/50 (16%) | 150.0 | 47.4 |
| claude | claude-sonnet-5-5 | sample-config | 0/10 | 10/10 | 50 | 0/50 (0%) | 0/50 (0%) | 0/50 (0%) | 5/50 (10%) | 3/50 (6%) | 114.0 | 21.5 |
| codex | gpt-5.6-sol | sample-config | 0/10 | 10/10 | 50 | 0/50 (0%) | 0/50 (0%) | 0/50 (0%) | 8/50 (16%) | 9/50 (18%) | 162.0 | 52.5 |

「記事にない数字」は、投稿案の数字が記事の本文・タイトルに無いものを機械的に拾っている。
「半年」を「6か月」と書いた場合なども拾うため、下の一覧で人が確認する。

## 人が確認する投稿案

- [claude / built-in / en-release] 記事にない数字: 1
  - ノート1万件のテストライブラリで、インデックスは1.7より27%小さくなりました。多くの検索は50ms未満で返ります。Lumen Notes 1.8 https://example.com/blog/lumen-notes-1-8
- [codex / built-in / ja-event] 記事にない数字: 0
  - 1/18 13:00〜16:00、オンライン勉強会「小さなチームのLLM評価」を開催します。参加無料・定員80名。申込は1/11まで。録画は参加者限定です。 https://example.com/events/small-team-llm-eval
- [codex / built-in / ja-event] 記事にない数字: 0
  - 評価データはどう作る？自動チェックと人の確認はどう分ける？毎週の評価をどう定着させる？小さなチーム向けのLLM評価勉強会です。1/18 13:00〜16:00、オンライン・無料。 https://example.com/events/small-team-llm-eval
- [codex / built-in / en-release] 記事にない数字: 1
  - 1万件のノートを使ったテストでは、Lumen Notes 1.8の索引サイズが1.7比で27%減。多くの検索が50ms未満に。オフライン検索をより軽快に使えます。 https://example.com/blog/lumen-notes-1-8
- [codex / built-in / en-oss] 記事にない数字: 1, 4
  - 短いコントリビューションガイドを追加した結果、大幅な修正が必要なPRは約半数から約4分の1へ。小さなドキュメントが貢献しやすさを大きく変えた事例です。 https://example.com/blog/three-years-oss
- [claude / sample-config / ja-tutorial] 記事にない数字: 15
  - 5万件を超えたSQLiteは、インデックスなしだと毎回全行を読みます。article_url列に足すだけで約15倍速くなりました。 https://example.com/blog/sqlite-history-index
- [codex / sample-config / ja-postmortem] 記事にない数字: 0
  - 二重請求は0件でした。一方で、決済APIのエラー率は最大12%、影響注文は約1,800件。事実を数字で示し、証明書更新漏れの原因と再発防止策を振り返ります。 https://example.com/blog/payment-api-incident-1203
- [codex / sample-config / ja-tutorial] 記事にない数字: 15
  - 120ms→8ms。SQLiteのURL検索は、インデックス1本で15倍速くなりました。投稿履歴5万件で起きた遅延を、CREATE INDEXの実例で解説します。 https://example.com/blog/sqlite-history-index
- [claude / sample-config / ja-security] 記事にない数字: 1, 4
  - ログインの問い合わせを4分の1に。社内ツールにパスキーを入れて半年、その記録。 https://example.com/blog/passkey-six-months
- [claude / sample-config / en-release] 記事にない数字: 1
  - 検証用の1万ノートでも、ほとんどの検索が50ms未満。Lumen Notes 1.8は端末内のインデックスで検索します。 https://example.com/blog/lumen-notes-1-8
- [claude / sample-config / en-release] 記事にない数字: 1
  - インデックス形式を刷新。1万ノートの検証で、1.7より27%小さくなりました。Lumen Notes 1.8のオフライン検索。 https://example.com/blog/lumen-notes-1-8
- [claude / sample-config / en-oss] 記事にない数字: 1
  - 2 maintainers, 1 release every 6 weeks. A light process keeps a small library alive. https://example.com/blog/three-years-oss
- [codex / sample-config / ja-learning] 記事にない数字: 0
  - 2か月作り込んでも、公開は0回。3か月目から毎週金曜に小さく出すと、利用者の声を聞けるようになりました。個人開発で最優先すべきは、完成度より公開頻度です。 https://example.com/blog/six-months-side-project
- [codex / sample-config / ja-learning] 記事にない数字: 0
  - 利用者の声は、公開しなければ集まらない。最初の2か月は作り込みすぎて公開0回。毎週金曜に公開すると決めてから、利用者の声を聞けるようになりました。 https://example.com/blog/six-months-side-project
- [codex / sample-config / ja-security] 記事にない数字: 8
  - パスキーは「全員一斉導入」が正解ではありません。対応端末92%から始め、残り8%はパスワード＋確認コードを継続しました。https://example.com/blog/passkey-six-months
- [codex / sample-config / en-support] 記事にない数字: 3
  - 問い合わせの約3件に1件は請求関連でした。1,200件を読み、請求31%、ログイン18%と判明。改善は件数の多い詰まりから始めます。 https://example.com/blog/support-ticket-review
- [codex / sample-config / en-oss] 記事にない数字: 25, 50
  - OSS運営で最も効いたのは、大機能ではなく短いCONTRIBUTINGガイドでした。導入後、大幅修正が必要なPRは約50%→25%に半減。小さなルールが開発を加速します。 https://example.com/blog/three-years-oss
- [codex / sample-config / en-oss] 記事にない数字: 1, 4
  - OSSはコードだけでは育ちません。短い貢献ガイドを置いた結果、マージ前に大幅修正が必要なPRは約半数から約4分の1へ。参加しやすさは文書で変わります。 https://example.com/blog/three-years-oss
