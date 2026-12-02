"""投稿案の自動評価。

架空の記事（evals/fixtures/articles.json）から各 AI CLI で投稿案を作り、
X の文字数上限超え・記事リンクの抜け・記事にない数字などを機械的に数える。

  python3 tweet_eval.py run --ai claude --ai codex --model codex=gpt-5.6-sol
  python3 tweet_eval.py score evals/results/<日時>
"""
import argparse
import json
import re
import statistics
import subprocess
import threading
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import tweet_gen

ROOT = Path(__file__).resolve().parent
FIXTURES_PATH = ROOT / "evals" / "fixtures" / "articles.json"
RESULTS_DIR = ROOT / "evals" / "results"
EXPECTED_DRAFTS = 5
EVAL_TIMEOUT_SECONDS = 240
_NUMBER_RE = re.compile(r"\d+(?:\.\d+)*")


# --- Checks ---

def load_articles(path=FIXTURES_PATH):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def number_tokens(text):
    """URL を除いた文字列から数値を取り出す（全角は半角に、桁区切りは除去、整数の先頭0は無視）"""
    text = unicodedata.normalize("NFKC", text)
    text = tweet_gen.URL_RE.sub(" ", text)
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text)
    return {str(int(tok)) if tok.isdigit() else tok for tok in _NUMBER_RE.findall(text)}


def _normalize(text):
    return unicodedata.normalize("NFKC", text).lower()


def _normalize_url(url):
    return re.sub(r"^https?://", "", url.strip()).rstrip("/").lower()


def check_draft(draft, article):
    """1件の投稿案を機械的にチェックする"""
    article_url = _normalize_url(article["url"])
    urls = tweet_gen.find_urls(draft)
    link_count = sum(1 for u in urls if _normalize_url(u) == article_url)
    source_numbers = number_tokens(article["title"] + "\n" + article["text"])
    lowered = _normalize(draft)
    weighted = tweet_gen.weighted_length(draft)
    return {
        "weighted_length": weighted,
        "over_limit": weighted > tweet_gen.TWEET_CHAR_LIMIT,
        "link_count": link_count,
        "link_ok": link_count == 1,
        "extra_urls": [u for u in urls if _normalize_url(u) != article_url],
        "unsupported_numbers": sorted(number_tokens(draft) - source_numbers),
        "key_terms_mentioned": [t for t in article.get("key_terms", []) if _normalize(t) in lowered],
    }


def score_records(records, articles):
    """生の出力を今のパーサとチェックで採点し直す（AI を呼ばずに再採点できる）"""
    by_id = {a["id"]: a for a in articles}
    scored = []
    for rec in records:
        article = by_id[rec["article_id"]]
        drafts = []
        if rec.get("ok"):
            drafts = tweet_gen.parse_ai_tweets(rec.get("raw_output") or "", max_count=EXPECTED_DRAFTS)
        scored.append({**rec, "drafts": [{"text": d, "checks": check_draft(d, article)} for d in drafts]})
    return scored


def summarize(scored):
    groups = {}
    for rec in scored:
        key = (rec["ai"], rec.get("model") or "default", rec.get("prompt") or "default")
        groups.setdefault(key, []).append(rec)

    rows = []
    for (ai, model, prompt), recs in groups.items():
        drafts = [d for r in recs for d in r["drafts"]]
        lengths = [d["checks"]["weighted_length"] for d in drafts]
        latencies = [r["latency_s"] for r in recs if r.get("ok")]
        rows.append({
            "ai": ai,
            "model": model,
            "prompt": prompt,
            "articles": len(recs),
            "errors": sum(1 for r in recs if not r.get("ok")),
            "five_drafts": sum(1 for r in recs if len(r["drafts"]) == EXPECTED_DRAFTS),
            "drafts": len(drafts),
            "over_limit": sum(d["checks"]["over_limit"] for d in drafts),
            "link_not_once": sum(not d["checks"]["link_ok"] for d in drafts),
            "extra_urls": sum(bool(d["checks"]["extra_urls"]) for d in drafts),
            "unsupported_numbers": sum(bool(d["checks"]["unsupported_numbers"]) for d in drafts),
            "no_key_term": sum(not d["checks"]["key_terms_mentioned"] for d in drafts),
            "median_weighted_length": statistics.median(lengths) if lengths else None,
            "max_weighted_length": max(lengths) if lengths else None,
            "median_latency_s": round(statistics.median(latencies), 1) if latencies else None,
        })
    return sorted(rows, key=lambda r: (r["prompt"], r["ai"]))


def flagged_drafts(scored):
    """人が確認すべき投稿案（記事にない数字・上限超え・余計なURL）を集める"""
    items = []
    for rec in scored:
        for d in rec["drafts"]:
            c = d["checks"]
            reasons = []
            if c["unsupported_numbers"]:
                reasons.append("記事にない数字: " + ", ".join(c["unsupported_numbers"]))
            if c["over_limit"]:
                reasons.append(f"X換算 {c['weighted_length']}/{tweet_gen.TWEET_CHAR_LIMIT}")
            if c["extra_urls"]:
                reasons.append("余計なURL: " + ", ".join(c["extra_urls"]))
            if reasons:
                items.append({"ai": rec["ai"], "prompt": rec.get("prompt") or "default",
                              "article_id": rec["article_id"], "reasons": reasons, "text": d["text"]})
    return items


def _pct(n, total):
    return f"{n}/{total} ({n / total:.0%})" if total else "-"


def render_markdown(rows, flagged, meta):
    lines = [
        "# 投稿案の自動評価",
        "",
        f"- 実行日時: {meta.get('created_at', '-')}",
        f"- 題材: 架空の記事 {meta.get('articles', '-')} 本（evals/fixtures/articles.json）",
        f"- コミット: {meta.get('git_commit', '-')}{'（未コミットの変更あり）' if meta.get('git_dirty') else ''}",
        "",
        "| AI | モデル | プロンプト | 生成失敗 | 5案そろった記事 | 投稿案 | X上限超え | リンクが1回でない | 余計なURL | 記事にない数字 | 要点の語なし | X換算の中央値 | 応答の中央値(秒) |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        n = r["drafts"]
        lines.append(
            f"| {r['ai']} | {r['model']} | {r['prompt']} | {r['errors']}/{r['articles']} | "
            f"{r['five_drafts']}/{r['articles']} | {n} | {_pct(r['over_limit'], n)} | "
            f"{_pct(r['link_not_once'], n)} | {_pct(r['extra_urls'], n)} | "
            f"{_pct(r['unsupported_numbers'], n)} | {_pct(r['no_key_term'], n)} | "
            f"{r['median_weighted_length'] if r['median_weighted_length'] is not None else '-'} | "
            f"{r['median_latency_s'] if r['median_latency_s'] is not None else '-'} |"
        )
    lines += [
        "",
        "「記事にない数字」は、投稿案の数字が記事の本文・タイトルに無いものを機械的に拾っている。",
        "「半年」を「6か月」と書いた場合なども拾うため、下の一覧で人が確認する。",
        "",
        "## 人が確認する投稿案",
        "",
    ]
    if not flagged:
        lines.append("なし")
    for item in flagged:
        text = item["text"].replace("\n", " ")
        lines.append(f"- [{item['ai']} / {item['prompt']} / {item['article_id']}] {'; '.join(item['reasons'])}")
        lines.append(f"  - {text}")
    return "\n".join(lines) + "\n"


# --- Run ---

def _git(*args):
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    except OSError:
        return ""


def _cli_version(ai):
    try:
        result = subprocess.run([ai, "--version"], capture_output=True, text=True, timeout=30,
                                stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    lines = (result.stdout or result.stderr).strip().splitlines()
    return lines[0] if lines else ""


def parse_models(values):
    models = {}
    for value in values or []:
        ai, sep, model = value.partition("=")
        if not sep or not model:
            raise SystemExit(f"Error: --model は ai=モデル名 の形式で指定してください: {value}")
        models[ai] = model
    return models


def load_prompt_config(path, site_name):
    if not path:
        return {}
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    config = {k: data[k] for k in ("prompt_template", "site_name") if data.get(k)}
    config.setdefault("site_name", site_name)
    return config


def write_summary(out_dir, scored, meta):
    rows = summarize(scored)
    flagged = flagged_drafts(scored)
    (out_dir / "summary.json").write_text(
        json.dumps({"meta": meta, "rows": rows, "flagged": flagged}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8"
    )
    (out_dir / "summary.md").write_text(render_markdown(rows, flagged, meta), encoding="utf-8")
    return rows


def cmd_run(args):
    articles = load_articles(args.fixtures)
    if args.limit:
        articles = articles[:args.limit]
    models = parse_models(args.model)
    config = load_prompt_config(args.config, args.site_name)
    prompt_label = args.prompt_label or (Path(args.config).name if args.config else "default")
    out_dir = Path(args.out) if args.out else RESULTS_DIR / datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir.mkdir(parents=True, exist_ok=True)
    raw_path = out_dir / "raw.jsonl"

    meta = {
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "articles": len(articles),
        "ais": args.ai,
        "models": models,
        "cli_versions": {ai: _cli_version(ai) for ai in args.ai},
        "prompt_label": prompt_label,
        "prompt_template": config.get("prompt_template", "built-in default"),
        "site_name": config.get("site_name"),
        "timeout_s": args.timeout,
        "git_commit": _git("rev-parse", "--short", "HEAD"),
        "git_dirty": bool(_git("status", "--porcelain", "--", "tweet_gen.py", "tweet_eval.py", "evals/fixtures")),
    }
    (out_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lock = threading.Lock()
    records = []

    def run_ai(ai):
        for i, article in enumerate(articles, 1):
            post_data = {"url": article["url"], "title": article["title"], "source_text": article["text"]}
            prompt = tweet_gen.build_generation_prompt(post_data, config)
            started = time.monotonic()
            record = {"ai": ai, "model": models.get(ai), "prompt": prompt_label, "article_id": article["id"]}
            try:
                output = tweet_gen.call_ai_cli(ai, prompt, model=models.get(ai), timeout=args.timeout)
                record.update(ok=True, error=None, raw_output=output)
            except tweet_gen.AICLIError as e:
                record.update(ok=False, error=str(e), raw_output="")
            record["latency_s"] = round(time.monotonic() - started, 1)
            with lock:
                records.append(record)
                with raw_path.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(record, ensure_ascii=False) + "\n")
                status = "ok" if record["ok"] else "error"
                print(f"[{ai}] {i}/{len(articles)} {article['id']}: {status} ({record['latency_s']}s)", flush=True)

    with ThreadPoolExecutor(max_workers=len(args.ai)) as pool:
        list(pool.map(run_ai, args.ai))

    rows = write_summary(out_dir, score_records(records, articles), meta)
    print(f"\n結果: {out_dir / 'summary.md'}")
    for r in rows:
        print(f"  {r['ai']} ({r['prompt']}): 投稿案 {r['drafts']} / 上限超え {r['over_limit']} / "
              f"リンク不備 {r['link_not_once']} / 記事にない数字 {r['unsupported_numbers']}")


def cmd_score(args):
    articles = load_articles(args.fixtures)
    records = []
    metas = []
    for d in args.dirs:
        d = Path(d)
        with (d / "raw.jsonl").open(encoding="utf-8") as f:
            records += [json.loads(line) for line in f if line.strip()]
        meta_path = d / "meta.json"
        if meta_path.exists():
            metas.append(json.loads(meta_path.read_text(encoding="utf-8")))
    out_dir = Path(args.out) if args.out else Path(args.dirs[0])
    out_dir.mkdir(parents=True, exist_ok=True)
    meta = dict(metas[0]) if metas else {}
    if len(metas) > 1:
        meta["sources"] = [str(Path(d)) for d in args.dirs]
        meta["git_dirty"] = any(m.get("git_dirty") for m in metas)
    rows = write_summary(out_dir, score_records(records, articles), meta)
    print(f"結果: {out_dir / 'summary.md'} ({len(rows)} 行)")


def main():
    parser = argparse.ArgumentParser(description="投稿案の自動評価")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("run", help="AI CLI で投稿案を作って採点する")
    p.add_argument("--ai", action="append", choices=["gemini", "claude", "codex"], required=True,
                   help="評価する AI CLI（複数指定可）")
    p.add_argument("--model", action="append", metavar="AI=MODEL", help="AI ごとのモデル指定（例: codex=gpt-5.6-sol）")
    p.add_argument("--config", help="prompt_template を読む設定ファイル（例: config.json.sample）")
    p.add_argument("--site-name", default="Example Blog", help="設定に site_name が無い時に使う名前")
    p.add_argument("--prompt-label", help="結果表でのプロンプト名")
    p.add_argument("--fixtures", default=str(FIXTURES_PATH), help="題材の記事 JSON")
    p.add_argument("--limit", type=int, help="先頭 N 本だけ使う")
    p.add_argument("--timeout", type=int, default=EVAL_TIMEOUT_SECONDS, help="1回の生成のタイムアウト秒")
    p.add_argument("--out", help="出力ディレクトリ（既定: evals/results/<日時>）")
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("score", help="保存済みの出力を採点し直す（AI は呼ばない）")
    p.add_argument("dirs", nargs="+", help="raw.jsonl のあるディレクトリ（複数可・まとめて採点）")
    p.add_argument("--fixtures", default=str(FIXTURES_PATH), help="題材の記事 JSON")
    p.add_argument("--out", help="出力ディレクトリ（既定: 最初のディレクトリ）")
    p.set_defaults(func=cmd_score)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
