import os
import sys
import re
import subprocess
import random
import argparse
import json
import sqlite3
import tempfile
import platform
import hashlib
import unicodedata
from datetime import datetime
from pathlib import Path


def load_config():
    config_path = Path(__file__).resolve().parent / "config.json"
    if not config_path.exists():
        print("Error: config.json not found. Please create one from config.json.sample.")
        sys.exit(1)
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            try:
                return json.load(f)
            except json.JSONDecodeError as e:
                print(f"Error: config.json is not valid JSON: {e}")
                sys.exit(1)
    except OSError as e:
        print(f"Error: config.json を読み込めません: {e}")
        sys.exit(1)


CONFIG_FREE_CMDS = (
    "history", "history-clear", "stats",
    "schedule-add", "schedule-list", "schedule-remove",
    "draft-save", "draft-list", "draft-edit", "draft-delete",
    "attempts", "attempts-resolve",
)


def validate_config(config, command):
    """コマンドに応じた設定バリデーション"""
    errors = []
    warnings = []

    # twitter_cli_path は全コマンドで必要（history 系除く）
    config_free_cmds = CONFIG_FREE_CMDS
    if command not in config_free_cmds:
        tcp = config.get("twitter_cli_path", "").strip()
        if not tcp:
            errors.append("twitter_cli_path が設定されていません。")
        elif not Path(tcp).exists():
            errors.append(f"twitter_cli_path のパスが存在しません: {tcp}")
        elif not Path(tcp).is_dir():
            errors.append(f"twitter_cli_path はディレクトリではありません: {tcp}")

    # generate 系で posts_file_path が設定されている場合のチェック
    if command in ("generate", "generate-thread"):
        pfp = config.get("posts_file_path", "").strip()
        if pfp and not Path(pfp).exists():
            warnings.append(f"posts_file_path が存在しません: {pfp}")
        bu = config.get("base_url", "").strip()
        if pfp and not bu:
            warnings.append("posts_file_path が設定されていますが base_url が空です。slug モードでは base_url が必要です。")

    # prompt_template を使うコマンドだけ確認する（スレッドは別のプロンプト）
    if command in ("generate", "generate-batch", "chain"):
        template = config.get("prompt_template")
        if template and "{url}" not in template:
            warnings.append("prompt_template に {url} がありません。記事のURLがAIに渡らないため、記事から作った案はリンクが無く、投稿も予約もされません。")

    for w in warnings:
        print(f"Warning: {w}")
    if errors:
        for e in errors:
            print(f"Error: {e}")
        sys.exit(1)


# --- Post History (SQLite) ---

def get_db_path():
    return Path(__file__).resolve().parent / "history.db"


def init_db():
    db = sqlite3.connect(get_db_path())
    db.execute("""
        CREATE TABLE IF NOT EXISTS posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tweet_text TEXT NOT NULL,
            article_url TEXT,
            tone TEXT,
            posted_at TEXT NOT NULL,
            is_thread INTEGER DEFAULT 0
        )
    """)
    db.commit()
    return db


def _insert_post(db, text, article_url=None, tone=None, is_thread=False):
    db.execute(
        "INSERT INTO posts (tweet_text, article_url, tone, posted_at, is_thread) VALUES (?, ?, ?, ?, ?)",
        (text, article_url, tone, datetime.now().isoformat(), int(is_thread))
    )


def save_post(text, article_url=None, tone=None, is_thread=False):
    db = init_db()
    _insert_post(db, text, article_url=article_url, tone=tone, is_thread=is_thread)
    db.commit()
    db.close()


def find_duplicate(article_url):
    """同じURLの過去投稿を検索。見つかれば (id, text, posted_at) を返す"""
    if not article_url:
        return None
    db = init_db()
    row = db.execute(
        "SELECT id, tweet_text, posted_at FROM posts WHERE article_url = ? ORDER BY posted_at DESC LIMIT 1",
        (article_url,)
    ).fetchone()
    db.close()
    return row


# --- Tone Presets ---

TONE_PRESETS = {
    "professional": "プロフェッショナルで信頼感のあるトーンで。データや実績に基づく表現を使い、読者に価値を感じさせる。",
    "casual": "カジュアルで親しみやすいトーンで。口語的な表現や語りかけるような文体を使う。",
    "provocative": "挑発的で注目を引くトーンで。常識を疑う切り口や、議論を呼ぶ主張を含める。",
    "technical": "技術者向けの具体的なトーンで。技術用語を適切に使い、実装の詳細やメリットを明確に伝える。",
    "humorous": "ユーモアのあるトーンで。クスッと笑える表現やウィットに富んだ比喩を使う。",
}


# --- Tweet Editing ---

def edit_tweet(tweet):
    """$EDITOR でツイートを編集する。EDITOR未設定ならインライン入力にフォールバック"""
    editor = os.environ.get("EDITOR", os.environ.get("VISUAL", ""))
    if editor:
        with tempfile.NamedTemporaryFile(
            mode='w', suffix='.txt', delete=False, encoding='utf-8'
        ) as f:
            f.write(tweet)
            tmppath = f.name
        try:
            result = subprocess.run([editor, tmppath])
            if result.returncode != 0:
                print("Warning: エディタがエラーで終了しました。元のテキストを使用します。")
                return tweet
            with open(tmppath, 'r', encoding='utf-8') as f:
                return f.read().strip()
        finally:
            os.unlink(tmppath)
    else:
        print(f"\n現在のテキスト:\n  {tweet}\n")
        new_text = input("新しいテキストを入力（空欄で変更なし）: ").strip()
        return new_text if new_text else tweet


def get_twitter_env(config):
    env = os.environ.copy()
    auth_token = config.get("twitter_auth_token", "").strip()
    ct0 = config.get("twitter_ct0", "").strip()
    if auth_token:
        env["TWITTER_AUTH_TOKEN"] = auth_token
    if ct0:
        env["TWITTER_CT0"] = ct0
    return env


def _resolve_twitter_cli_dir(config):
    """twitter_cli_path を検証して Path を返す"""
    twitter_cli_path = config.get("twitter_cli_path")
    if not twitter_cli_path:
        print("Error: config.json に twitter_cli_path が設定されていません。")
        sys.exit(1)
    twitter_cli_dir = Path(twitter_cli_path)
    if not twitter_cli_dir.exists():
        print(f"Error: twitter_cli_path が存在しません: {twitter_cli_dir}")
        sys.exit(1)
    if not twitter_cli_dir.is_dir():
        print(f"Error: twitter_cli_path はディレクトリではありません: {twitter_cli_dir}")
        sys.exit(1)
    return twitter_cli_dir


def run_twitter(config, *args):
    """twitter-cli の任意のコマンドを実行する。成功時 True、失敗時 False を返す"""
    twitter_cli_dir = _resolve_twitter_cli_dir(config)
    cmd = ["uv", "run", "twitter"] + list(args)
    env = get_twitter_env(config)
    try:
        result = subprocess.run(cmd, cwd=twitter_cli_dir, env=env)
        return result.returncode == 0
    except FileNotFoundError:
        print("Error: 'uv' コマンドが見つかりません。uv をインストールしてください。")
        sys.exit(1)


def run_twitter_capture(config, *args, quiet=False):
    """twitter-cli を実行し、stdout をキャプチャして返す（スレッド投稿用）。
    quiet=True の場合、stdout をコンソールに出力しない（JSON パース前提の呼び出し用）。
    失敗時は None を返す。"""
    twitter_cli_dir = _resolve_twitter_cli_dir(config)
    cmd = ["uv", "run", "twitter"] + list(args)
    env = get_twitter_env(config)
    try:
        result = subprocess.run(
            cmd, cwd=twitter_cli_dir, env=env,
            capture_output=True, text=True, encoding="utf-8"
        )
        if not quiet:
            print(result.stdout, end="")
        if result.stderr:
            print(result.stderr, end="", file=sys.stderr)
        if result.returncode != 0:
            return None
        return result.stdout
    except FileNotFoundError:
        print("Error: 'uv' コマンドが見つかりません。uv をインストールしてください。")
        sys.exit(1)


def extract_tweet_id(output):
    """twitter-cli の出力からツイートIDを抽出する"""
    # 一般的なパターン: URL中のstatus ID、または数字のみの行
    match = re.search(r'status/(\d+)', output)
    if match:
        return match.group(1)
    match = re.search(r'\b(\d{15,25})\b', output)
    if match:
        return match.group(1)
    return None


# --- Post Safety (attempt log) ---
#
# 投稿では「送ったか分からない」状態が起こりうる（タイムアウト、応答に投稿IDがない等）。
# その状態で自動再送すると二重投稿になるため、送信前に試行を記録し、結果を
# posted / failed / unknown に分ける。failed は「送信していない、または X が受け付けなかった」
# と言える場合だけにし、それ以外は unknown として、人が確認するまで同じ投稿を送らない。

ATTEMPTS_TABLE = "post_attempts"
POST_TIMEOUT_SECONDS = 180
# sending のままこの秒数を過ぎた試行は、送信処理が途中で止まったとみなす
SENDING_STALE_SECONDS = POST_TIMEOUT_SECONDS + 60
UNRESOLVED_STATES = ("sending", "unknown")
# twitter-cli の error.code のうち、送信していない（または X が拒否した）と判断できるもの
NOT_SENT_ERROR_CODES = ("not_authenticated", "invalid_input", "rate_limited")
TWEET_ID_RE = re.compile(r'^\d{5,25}$')


def _ensure_attempts_table(db):
    db.execute(f"""
        CREATE TABLE IF NOT EXISTS {ATTEMPTS_TABLE} (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            fingerprint TEXT NOT NULL,
            action TEXT NOT NULL,
            target_id TEXT,
            text TEXT NOT NULL,
            article_url TEXT,
            tone TEXT,
            is_thread INTEGER DEFAULT 0,
            ref TEXT,
            state TEXT NOT NULL,
            tweet_id TEXT,
            error_code TEXT,
            resolved_by TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)


def init_attempts_db():
    db = init_db()
    _ensure_attempts_table(db)
    db.commit()
    return db


def post_fingerprint(action, text, target_id=None):
    """同じ操作・同じ宛先・同じ本文を同一の投稿とみなすためのキー"""
    if action == "post" and target_id:
        action = "reply"  # post --reply-to と reply は同じ投稿になる
    raw = f"{action}\n{target_id or ''}\n{text.strip()}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _post_cli_args(action, text, target_id=None):
    """投稿系の twitter-cli 引数を組み立てる（結果判定のため常に JSON 出力）"""
    if action == "reply":
        return ["reply", "--json", target_id, text]
    if action == "quote":
        return ["quote", "--json", target_id, text]
    args = ["post", "--json", text]
    if target_id:
        args += ["--reply-to", target_id]
    return args


def _parse_cli_json(output):
    text = (output or "").strip()
    if not text:
        return None
    for candidate in (text, text[text.find("{"):text.rfind("}") + 1]):
        try:
            data = json.loads(candidate)
        except ValueError:
            continue
        if isinstance(data, dict):
            return data
    return None


def classify_post_result(returncode, output, timed_out=False):
    """twitter-cli の終了コードと出力から (state, tweet_id, error_code) を返す。

    投稿IDを確認できた時だけ posted。送信していないと判断できるエラーだけ failed。
    それ以外（タイムアウト、IDなし、原因不明のエラー、読めない出力）は unknown。
    """
    if timed_out:
        return "unknown", None, "timeout"
    payload = _parse_cli_json(output)
    if payload is not None and "ok" in payload:
        if payload.get("ok") is True:
            data = payload.get("data")
            tweet_id = str(data.get("id") or "") if isinstance(data, dict) else ""
            if returncode == 0 and TWEET_ID_RE.match(tweet_id):
                return "posted", tweet_id, None
            return "unknown", None, "no_tweet_id"
        error = payload.get("error")
        code = str(error.get("code") or "api_error") if isinstance(error, dict) else "api_error"
        if code in NOT_SENT_ERROR_CODES:
            return "failed", None, code
        return "unknown", None, code
    if returncode == 0:
        tweet_id = extract_tweet_id(output or "")
        if tweet_id:
            return "posted", tweet_id, None
    return "unknown", None, "unparsed_output"


def _run_post_command(config, cli_args):
    """投稿系の twitter-cli を1回だけ実行し (returncode, stdout, timed_out) を返す"""
    twitter_cli_dir = _resolve_twitter_cli_dir(config)
    cmd = ["uv", "run", "twitter"] + list(cli_args)
    try:
        result = subprocess.run(
            cmd, cwd=twitter_cli_dir, env=get_twitter_env(config),
            capture_output=True, text=True, encoding="utf-8",
            timeout=POST_TIMEOUT_SECONDS
        )
    except subprocess.TimeoutExpired:
        return None, "", True
    if result.stderr:
        print(result.stderr, end="", file=sys.stderr)
    return result.returncode, result.stdout, False


def _begin_attempt(fingerprint, action, text, target_id, article_url, tone, is_thread, ref):
    """送信前に試行を記録する。送ってはいけない場合は (既存の試行ID, 理由) を返す。

    確認と記録を1つのトランザクションで行うため、cron が重なって同じ投稿を
    同時に送ろうとしても、後から来た方は記録済みの試行を見て止まる。
    """
    db = sqlite3.connect(get_db_path(), timeout=30, isolation_level=None)
    try:
        _ensure_attempts_table(db)
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            f"SELECT id, state FROM {ATTEMPTS_TABLE} WHERE fingerprint = ? ORDER BY id DESC LIMIT 1",
            (fingerprint,)
        ).fetchone()
        reason = None
        if row and row[1] in UNRESOLVED_STATES:
            reason = "previous_unknown"
        elif row and row[1] == "posted":
            reason = "already_posted"
        elif article_url:
            # AI の文面は毎回変わるため、本文の一致だけでなく記事単位でも止める
            row = db.execute(
                f"SELECT id FROM {ATTEMPTS_TABLE} WHERE article_url = ? AND state IN ('sending', 'unknown') "
                "ORDER BY id DESC LIMIT 1",
                (article_url,)
            ).fetchone()
            if row:
                reason = "article_unknown"
        if reason:
            db.execute("ROLLBACK")
            return row[0], reason
        now = datetime.now().isoformat()
        cur = db.execute(
            f"INSERT INTO {ATTEMPTS_TABLE} (fingerprint, action, target_id, text, article_url, tone, "
            "is_thread, ref, state, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'sending', ?, ?)",
            (fingerprint, action, target_id, text, article_url, tone, int(is_thread), ref, now, now)
        )
        db.execute("COMMIT")
        return cur.lastrowid, None
    finally:
        db.close()


def _finish_attempt(attempt_id, state, tweet_id, error_code, post=None):
    """試行の結果を記録する。post を渡すと投稿履歴にも同じトランザクションで保存する"""
    db = init_attempts_db()
    try:
        db.execute(
            f"UPDATE {ATTEMPTS_TABLE} SET state = ?, tweet_id = ?, error_code = ?, updated_at = ? WHERE id = ?",
            (state, tweet_id, error_code, datetime.now().isoformat(), attempt_id)
        )
        if post:
            _insert_post(db, **post)
        db.commit()
    finally:
        db.close()


BLOCK_MESSAGES = {
    "previous_unknown": "同じ内容の前回の投稿（試行 #{id}）は結果が未確認です。",
    "article_unknown": "この記事の前回の投稿（試行 #{id}）は結果が未確認です。",
    "already_posted": "同じ内容は投稿済みです（試行 #{id}）。",
}


def publish(config, text, action="post", target_id=None, article_url=None,
            tone=None, is_thread=False, ref=None):
    """投稿・リプライ・引用を1回だけ実行し、結果を試行記録に残す。

    戻り値の state は posted / failed / unknown / blocked。
    unknown の投稿は attempts-resolve で確認結果を記録するまで再送しない。
    """
    text = text.strip()
    length = weighted_length(text)
    if length > TWEET_CHAR_LIMIT:
        print(f"Error: X換算 {length}/{TWEET_CHAR_LIMIT} で上限を超えています。送信していません。")
        return {"state": "blocked", "reason": "too_long"}
    # スレッドはURLを入れるツイートが1つだけなので、スレッド全体で確認する（cmd_generate_thread）
    if article_url and not is_thread and not has_article_link(text, article_url):
        print(f"Error: 記事のリンク（{article_url}）が入っていません。送信していません。")
        return {"state": "blocked", "reason": "missing_link"}
    _resolve_twitter_cli_dir(config)  # 設定の不備はここで止める（試行は記録しない）
    fingerprint = post_fingerprint(action, text, target_id)
    attempt_id, reason = _begin_attempt(
        fingerprint, action, text, target_id, article_url, tone, is_thread, ref
    )
    if reason:
        print("Error: " + BLOCK_MESSAGES[reason].format(id=attempt_id) + "二重投稿を防ぐため送信していません。")
        if reason != "already_posted":
            print(f"  Xで確認してから attempts-resolve {attempt_id} --posted または --not-posted で記録してください。")
        return {"state": "blocked", "reason": reason, "attempt_id": attempt_id}

    try:
        returncode, output, timed_out = _run_post_command(config, _post_cli_args(action, text, target_id))
    except FileNotFoundError:
        _finish_attempt(attempt_id, "failed", None, "uv_missing")
        print("Error: 'uv' コマンドが見つかりません。uv をインストールしてください。送信していません。")
        return {"state": "failed", "reason": "uv_missing", "attempt_id": attempt_id}

    state, tweet_id, error_code = classify_post_result(returncode, output, timed_out)
    post = {"text": text, "article_url": article_url, "tone": tone, "is_thread": is_thread}
    _finish_attempt(attempt_id, state, tweet_id, error_code, post=post if state == "posted" else None)
    if state == "posted":
        print(f"投稿しました: https://x.com/i/status/{tweet_id}")
    elif state == "failed":
        print(f"Error: 投稿できませんでした（{error_code}）。送信はされていません。")
    else:
        print(f"Warning: 投稿結果を確認できませんでした（{error_code}、試行 #{attempt_id}）。")
        print("  二重投稿を防ぐため、自動では再送しません。Xのプロフィールで確認し、")
        print(f"  attempts-resolve {attempt_id} --posted または --not-posted で記録してください。")
    return {"state": state, "tweet_id": tweet_id, "error_code": error_code, "attempt_id": attempt_id}


def get_unresolved_article_urls(db):
    rows = db.execute(
        f"SELECT DISTINCT article_url FROM {ATTEMPTS_TABLE} "
        "WHERE article_url IS NOT NULL AND article_url != '' AND state IN ('sending', 'unknown')"
    ).fetchall()
    return {row[0] for row in rows}


# --- AI Tweet Generation ---

def get_post_data(slug, content, config):
    pattern = rf"slug:\s*\"{re.escape(slug)}\".*?title:\s*\"(.*?)\""
    match = re.search(pattern, content, re.DOTALL)
    if not match:
        print(f"Error: Post with slug '{slug}' not found.")
        sys.exit(1)
    base_url = config.get("base_url", "")
    if not base_url:
        print("Error: config.json に base_url が設定されていません。")
        sys.exit(1)
    return {
        "title": match.group(1),
        "url": f"{base_url}/posts/{slug}"
    }


def get_posted_urls():
    """履歴にある全URLと、投稿結果が未確認の記事URLのセットを返す"""
    db = init_attempts_db()
    rows = db.execute(
        "SELECT DISTINCT article_url FROM posts WHERE article_url IS NOT NULL AND article_url != ''"
    ).fetchall()
    unresolved = get_unresolved_article_urls(db)
    db.close()
    return {row[0] for row in rows} | unresolved


def resolve_post_data(args, config):
    """URL・slug・トピック・ランダムのいずれかでpost_dataを解決する"""
    inp = args.input
    topic = getattr(args, 'topic', None)
    smart = getattr(args, 'auto', False) and not getattr(args, 'force', False)

    # --topic モード: 自由なテーマからツイート生成（URL不要）
    if topic:
        return {"url": "", "title": "", "topic": topic}

    # URLを直接渡した場合（postsファイル不要）
    if inp and inp.startswith(("http://", "https://")):
        return {"url": inp, "title": ""}

    # slug or ランダム（postsファイルが必要）
    if not config.get("posts_file_path"):
        if inp:
            # URL でも slug でもないテキスト → トピックとして扱う
            return {"url": "", "title": "", "topic": inp}
        print("Error: URL、トピック、または config.json の posts_file_path を指定してください。")
        sys.exit(1)

    posts_file = Path(config["posts_file_path"])
    if not posts_file.exists():
        print(f"Error: Posts file not found at {posts_file}")
        sys.exit(1)
    try:
        content = posts_file.read_text(encoding="utf-8")
    except OSError as e:
        print(f"Error: Posts file を読み込めません: {e}")
        sys.exit(1)
    slugs = re.findall(r'slug:\s*"(.*?)"', content)

    if not inp:
        if not slugs:
            print(f"Error: No slugs found in {posts_file}")
            sys.exit(1)

        # スマート auto: 投稿済みURLをスキップ
        if smart:
            posted_urls = get_posted_urls()
            base_url = config.get("base_url", "")
            unposted = [s for s in slugs if f"{base_url}/posts/{s}" not in posted_urls]
            if not unposted:
                print("すべての記事が投稿済みです。新しい記事を追加するか --force を使用してください。")
                return None
            slug = random.choice(unposted)
            print(f"Picked unposted article: {slug} ({len(unposted)}/{len(slugs)} remaining)")
        else:
            slug = random.choice(slugs)
            print(f"Picked random article: {slug}")
    else:
        slug = inp.rstrip("/").split("/")[-1]
        if not slug:
            print(f"Error: '{inp}' から slug を取得できませんでした。")
            sys.exit(1)

    return get_post_data(slug, content, config)


def build_generation_prompt(post_data, config, tone=None):
    """generate 用のプロンプトを組み立てる。post_data に source_text があれば記事本文を添える"""
    topic = post_data.get("topic")
    if topic:
        # フリーフォームモード: トピックからツイート生成
        prompt = (
            f"以下のテーマについて、X（Twitter）投稿（140文字以内）を5つ作ってください。"
            f"出力はツイート内容のみを1行ずつ出力してください。\n\nテーマ: {topic}"
        )
    else:
        template = config.get(
            "prompt_template",
            "以下のURLについて、X（Twitter）投稿（140文字以内）を5つ作ってください。どの投稿にも、このURLを書き換えずに必ず1回だけ入れてください。出力はツイート内容のみを1行ずつ出力してください。\n\nURL: {url}"
        )
        try:
            prompt = template.format(
                url=post_data["url"],
                title=post_data.get("title", ""),
                site_name=config.get("site_name", "")
            )
        except KeyError as e:
            print(f"Error: prompt_template に未知のプレースホルダーがあります: {e}")
            sys.exit(1)
        source_text = post_data.get("source_text")
        if source_text:
            title = post_data.get("title", "")
            if title:
                prompt += f"\n\n記事タイトル: {title}"
            prompt += f"\n\n記事本文:\n{source_text}"
    if tone and tone in TONE_PRESETS:
        prompt = f"【トーン指定】{TONE_PRESETS[tone]}\n\n{prompt}"
    return prompt


def generate_tweets_with_cli(post_data, config, ai_cli="gemini", tone=None):
    prompt = build_generation_prompt(post_data, config, tone=tone)
    print(f"Generating tweets using {ai_cli} CLI...")
    content = run_ai_cli(ai_cli, prompt)
    return parse_ai_tweets(content, max_count=5)


AI_TIMEOUT_SECONDS = 120


class AICLIError(RuntimeError):
    pass


def build_ai_cli_command(ai_cli, prompt, model=None):
    """AI CLI を非対話で1回呼ぶコマンドを組み立てる"""
    if ai_cli == "claude":
        cmd = ["claude", "-p"]
        if model:
            cmd += ["--model", model]
    elif ai_cli == "codex":
        # codex は端末がないと対話モードが動かないため exec を使う。文章を返すだけなので読み取り専用
        cmd = ["codex", "exec", "--skip-git-repo-check", "-s", "read-only"]
        if model:
            cmd += ["-m", model]
    else:
        cmd = [ai_cli]
        if model:
            cmd += ["-m", model]
    return cmd + [prompt]


def call_ai_cli(ai_cli, prompt, model=None, timeout=AI_TIMEOUT_SECONDS):
    """AI CLI を実行して stdout を返す。失敗時は AICLIError を送出する"""
    try:
        result = subprocess.run(
            build_ai_cli_command(ai_cli, prompt, model),
            capture_output=True, text=True, encoding="utf-8", check=True,
            timeout=timeout, stdin=subprocess.DEVNULL
        )
        return result.stdout
    except subprocess.TimeoutExpired as e:
        raise AICLIError(f"{ai_cli} が {timeout} 秒以内に応答しませんでした。") from e
    except subprocess.CalledProcessError as e:
        detail = (e.stderr or "").strip()[-500:]
        raise AICLIError(f"{ai_cli} がエラーで終了しました (exit {e.returncode}). {detail}") from e
    except FileNotFoundError as e:
        raise AICLIError(f"'{ai_cli}' command not found.") from e


def run_ai_cli(ai_cli, prompt):
    """AI CLI を実行して stdout を返す（タイムアウト付き、失敗時は終了）"""
    try:
        return call_ai_cli(ai_cli, prompt)
    except AICLIError as e:
        print(f"Error: {e}")
        sys.exit(1)


def parse_ai_tweets(content, max_count=5):
    """AI 出力からツイートを抽出する（Gemini/Claude/Codex の形式差を吸収）"""
    lines = content.strip().split("\n")
    tweets = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        # マークダウン装飾を除去
        if line.startswith(('#', '---', '```', '**Tweet', '- **')):
            continue
        # 番号プレフィックスを除去 (1. / 1) / 1] / 1、/ ①)
        line = re.sub(r'^\d+[\.、\)\]\:]\s*', '', line)
        line = re.sub(r'^[①②③④⑤⑥⑦⑧⑨⑩]\s*', '', line)
        # マークダウンのボールド/イタリックを除去
        line = re.sub(r'\*\*(.*?)\*\*', r'\1', line)
        line = re.sub(r'^\s*[-\*]\s+', '', line)
        # 引用符を除去（行頭は開き引用符、行末は閉じ引用符のみ）
        line = re.sub(r'^[「『"\u201c\']', '', line)
        line = re.sub(r'[」』"\u201d\']$', '', line)
        line = line.strip()
        if line and len(line) >= 10:  # 短すぎるゴミ行を除外
            tweets.append(line)
    return tweets[:max_count]


TWEET_CHAR_LIMIT = 280
URL_WEIGHT = 23
# twitter-text v3 で重み1になる範囲（それ以外の文字は重み2）
_LIGHT_RANGES = ((0, 4351), (8192, 8205), (8208, 8223), (8242, 8247))
# twitter-text と同じく、英数字や @ # $ の直後に続くものは URL とみなさない
URL_RE = re.compile(
    r"(?<![A-Za-z0-9@＠$#＃])https?://[A-Za-z0-9\-._~:/?#\[\]@!$&'()*+,;=%]+"
    r"|(?<![A-Za-z0-9@＠$#＃.\-/])(?:[A-Za-z0-9-]+\.)+(?:com|net|org|io|dev|jp|co|ai|app|me|info)\b"
    r"(?:/[A-Za-z0-9\-._~:/?#\[\]@!$&'()*+,;=%]*)?"
)
_URL_TRAILING = ".,!?:;'\")]"


def _url_spans(text):
    for match in URL_RE.finditer(text):
        url = match.group(0).rstrip(_URL_TRAILING)
        if url:
            yield match.start(), match.start() + len(url), url


def find_urls(text):
    """本文中のURL（スキームなしのドメインを含む）を出現順に返す"""
    return [url for _, _, url in _url_spans(text)]


def _normalize_url(url):
    return re.sub(r"^https?://", "", url.strip()).rstrip("/").lower()


def has_article_link(text, article_url):
    """本文に記事のURLが入っているか（https:// の有無と末尾の / は問わない）"""
    target = _normalize_url(article_url)
    return any(_normalize_url(u) == target for u in find_urls(text))


def _char_weight(ch):
    code = ord(ch)
    return 1 if any(lo <= code <= hi for lo, hi in _LIGHT_RANGES) else 2


def weighted_length(text):
    """X の重み付き文字数（twitter-text v3 の近似）。

    URL は23、日本語などは2、英数字は1として数える。絵文字の結合文字列は
    1文字ずつ数えるため、実際より多めになる（上限判定では安全側）。
    """
    text = unicodedata.normalize("NFC", text)
    total = 0
    pos = 0
    for start, end, _ in _url_spans(text):
        total += sum(_char_weight(c) for c in text[pos:start]) + URL_WEIGHT
        pos = end
    return total + sum(_char_weight(c) for c in text[pos:])


def format_tweet_display(tweet, index, total=None):
    """ツイートを文字数とX換算の長さ付きで表示用にフォーマットする"""
    char_count = len(tweet)
    weighted = weighted_length(tweet)
    warn = " [!280文字超]" if weighted > TWEET_CHAR_LIMIT else ""
    if total:
        header = f"[{index}/{total}]"
    else:
        header = f"[{index}]"
    return f"\n{header} ({char_count}文字, X換算 {weighted}/{TWEET_CHAR_LIMIT}{warn})\n{tweet}\n" + "-" * 20


def copy_to_clipboard(text):
    """テキストをクリップボードにコピーする"""
    system = platform.system()
    try:
        if system == "Darwin":
            subprocess.run(["pbcopy"], input=text, text=True, check=True)
        elif system == "Linux":
            subprocess.run(["xclip", "-selection", "clipboard"], input=text, text=True, check=True)
        else:
            print("Warning: クリップボードコピーは macOS/Linux のみ対応しています。")
            return False
        return True
    except FileNotFoundError:
        print("Warning: クリップボードコマンドが見つかりません。")
        return False


def cmd_generate(args, config):
    post_data = resolve_post_data(args, config)
    if post_data is None:
        return
    article_url = post_data.get("url") or None  # "" → None に統一
    topic = post_data.get("topic")
    tone = getattr(args, 'tone', None)
    dry_run = getattr(args, 'dry_run', False)
    force = getattr(args, 'force', False)
    clipboard = getattr(args, 'clipboard', False)

    # 重複チェック（トピックモードではスキップ）
    if not force and not topic and article_url:
        dup = find_duplicate(article_url)
        if dup:
            dup_id, dup_text, dup_date = dup
            print(f"Warning: この URL は投稿済みです ({dup_date})")
            print(f"  前回: {dup_text[:80]}...")
            if args.auto:
                print("スキップしました。強制投稿するには --force を使用してください。")
                return
            try:
                ans = input("続行しますか？ (y/N): ").strip().lower()
            except EOFError:
                return
            if ans != 'y':
                print("キャンセルしました。")
                return

    tweets = generate_tweets_with_cli(post_data, config, ai_cli=args.ai, tone=tone)

    if not tweets:
        print("Error: AI がツイートを生成できませんでした。")
        sys.exit(1)

    if tone:
        print(f"Tone: {tone}")

    if args.auto:
        candidates = [t for t in tweets if not article_url or has_article_link(t, article_url)]
        if not candidates:
            print("Error: 記事のリンクが入った案がありませんでした。投稿しません。")
            return
        tweet = random.choice(candidates)
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if dry_run:
            print(f"[{timestamp}] [dry-run] 投稿されるツイート ({len(tweet)}文字):\n{tweet}")
            return
        if clipboard:
            if copy_to_clipboard(tweet):
                print(f"[{timestamp}] クリップボードにコピーしました ({len(tweet)}文字):\n{tweet}")
            return
        print(f"[{timestamp}] Posting to Twitter ({len(tweet)}文字):\n{tweet}")
        publish(config, tweet, article_url=article_url, tone=tone)
        return

    label = topic or post_data.get('title') or post_data.get('url') or "Free-form"
    print(f"\n--- Generated Tweets for: {label} ---")
    for i, t in enumerate(tweets, 1):
        print(format_tweet_display(t, i))
    if article_url:
        missing = [str(i) for i, t in enumerate(tweets, 1) if not has_article_link(t, article_url)]
        if missing:
            print(f"\n記事のリンクが無い案: {', '.join(missing)}（編集してリンクを入れるまで投稿できません）")

    if dry_run:
        print("\n[dry-run] プレビューのみ。投稿は行われません。")
        return

    actions = f"番号で選択 (1-{len(tweets)}), 'e数字' で編集 (例: e1)"
    if clipboard:
        actions += ", 'c数字' でコピー (例: c1)"
    actions += ", 'q' で中止"

    while True:
        try:
            choice = input(f"\n{actions}: ")
        except EOFError:
            break
        choice = choice.strip()
        if choice.lower() == 'q':
            break

        # 編集モード: e1, e2, ...
        edit_match = re.match(r'^e(\d+)$', choice.lower())
        if edit_match:
            idx = int(edit_match.group(1)) - 1
            if 0 <= idx < len(tweets):
                tweets[idx] = edit_tweet(tweets[idx])
                print(format_tweet_display(tweets[idx], idx + 1) + " (編集済み)")
            else:
                print(f"  範囲外です。1〜{len(tweets)} の番号を指定してください。")
            continue

        # クリップボードコピー: c1, c2, ...
        if clipboard:
            clip_match = re.match(r'^c(\d+)$', choice.lower())
            if clip_match:
                idx = int(clip_match.group(1)) - 1
                if 0 <= idx < len(tweets):
                    if copy_to_clipboard(tweets[idx]):
                        print(f"  クリップボードにコピーしました。")
                else:
                    print(f"  範囲外です。1〜{len(tweets)} の番号を指定してください。")
                continue

        try:
            idx = int(choice) - 1
        except ValueError:
            print(f"  無効な入力です。")
            continue
        if 0 <= idx < len(tweets):
            result = publish(config, tweets[idx], article_url=article_url, tone=tone)
            if result.get("reason") == "missing_link":
                continue  # 編集してリンクを入れれば選び直せる
            break
        else:
            print(f"  範囲外です。1〜{len(tweets)} の番号を指定してください。")


# --- Thread Generation ---

def generate_thread_with_cli(post_data, config, ai_cli="gemini", tone=None, count=4):
    """記事またはトピックからスレッド用の連続ツイートを生成する"""
    output_instructions = (
        "各ツイートは140文字以内。出力はツイート内容のみを空行で区切って出力してください。\n"
        "番号は付けないでください。\n"
    )
    topic = post_data.get("topic")
    if topic:
        thread_prompt = (
            f"以下のテーマについて、X（Twitter）のスレッド（連続ツイート）を{count}件作ってください。\n"
            "1件目はフックとなる導入ツイート、中間はテーマの要点、最後はまとめにしてください。\n"
            f"{output_instructions}"
            f"\nテーマ: {topic}"
        )
    else:
        thread_prompt = (
            f"以下のURLについて、X（Twitter）のスレッド（連続ツイート）を{count}件作ってください。\n"
            "1件目はフックとなる導入ツイート、中間は記事の要点、最後はまとめとURL紹介にしてください。\n"
            f"{output_instructions}"
        )
        url = post_data["url"]
        title = post_data.get("title", "")
        thread_prompt += f"\nURL: {url}"
        if title:
            thread_prompt += f"\nタイトル: {title}"
    site_name = config.get("site_name", "")
    if site_name:
        thread_prompt += f"\nサイト名: {site_name}"

    if tone and tone in TONE_PRESETS:
        thread_prompt = f"【トーン指定】{TONE_PRESETS[tone]}\n\n{thread_prompt}"

    print(f"Generating thread ({count} tweets) using {ai_cli} CLI...")
    content = run_ai_cli(ai_cli, thread_prompt)

    # 空行で区切られたブロックを各ツイートとして扱う
    blocks = re.split(r'\n\s*\n', content.strip())
    tweets = []
    for block in blocks:
        text = block.strip()
        if text.startswith(('#', '---', '```')):
            continue
        text = re.sub(r'^\d+[\.、\)\]\:]\s*', '', text)
        text = re.sub(r'^[①②③④⑤⑥⑦⑧⑨⑩]\s*', '', text)
        text = re.sub(r'\*\*(.*?)\*\*', r'\1', text)
        text = text.strip()
        if text and len(text) >= 10:
            tweets.append(text)
    return tweets[:count]


def cmd_generate_thread(args, config):
    post_data = resolve_post_data(args, config)
    if post_data is None:
        return
    article_url = post_data.get("url") or None  # "" → None に統一
    tone = getattr(args, 'tone', None)
    dry_run = getattr(args, 'dry_run', False)
    clipboard = getattr(args, 'clipboard', False)
    count = getattr(args, 'count', 4) or 4

    tweets = generate_thread_with_cli(
        post_data, config, ai_cli=args.ai, tone=tone, count=count
    )

    if not tweets:
        print("Error: AI がスレッドを生成できませんでした。")
        sys.exit(1)

    label = post_data.get('title') or post_data.get('url') or "Free-form"
    print(f"\n--- Generated Thread for: {label} ({len(tweets)} tweets) ---")
    for i, t in enumerate(tweets, 1):
        print(format_tweet_display(t, i, total=len(tweets)))

    if dry_run:
        print("\n[dry-run] プレビューのみ。投稿は行われません。")
        return

    if clipboard:
        full_thread = "\n\n---\n\n".join(tweets)
        if copy_to_clipboard(full_thread):
            print(f"\nスレッド全体をクリップボードにコピーしました ({len(tweets)} tweets)")
        return

    if article_url and not any(has_article_link(t, article_url) for t in tweets):
        print(f"Error: どのツイートにも記事のリンク（{article_url}）が入っていません。投稿しません。")
        return

    try:
        confirm = input("\nこのスレッドを投稿しますか？ (y/N): ").strip().lower()
    except EOFError:
        return
    if confirm != 'y':
        print("キャンセルしました。")
        return

    # スレッド投稿: 最初のツイートを投稿し、以降はリプライチェーン
    print(f"\n[1/{len(tweets)}] 投稿中...")
    first = publish(config, tweets[0], article_url=article_url, tone=tone, is_thread=True)
    if first["state"] != "posted":
        print("最初のツイートを投稿できなかったため、スレッドを中断します。")
        return
    prev_id = first["tweet_id"]

    posted = 1
    for i, tweet in enumerate(tweets[1:], 2):
        print(f"[{i}/{len(tweets)}] 投稿中...")
        result = publish(config, tweet, action="reply", target_id=prev_id,
                         article_url=article_url, tone=tone, is_thread=True)
        if result["state"] == "unknown":
            print("  結果が未確認のため、スレッドの続きは投稿しません。")
            break
        if result["state"] != "posted":
            print(f"  [{i}/{len(tweets)}] は投稿されませんでした。スキップします。")
            continue
        prev_id = result["tweet_id"]
        posted += 1

    print(f"\nスレッド投稿完了 ({posted}/{len(tweets)} tweets)")


# --- Batch Generation ---

def cmd_generate_batch(args, config):
    """未投稿の記事をまとめて生成・投稿する"""
    if not config.get("posts_file_path"):
        print("Error: バッチモードには config.json に posts_file_path が必要です。")
        sys.exit(1)

    posts_file = Path(config["posts_file_path"])
    if not posts_file.exists():
        print(f"Error: Posts file not found at {posts_file}")
        sys.exit(1)
    content = posts_file.read_text(encoding="utf-8")
    slugs = re.findall(r'slug:\s*"(.*?)"', content)
    if not slugs:
        print("Error: postsファイルにslugが見つかりません。")
        sys.exit(1)

    base_url = config.get("base_url", "")
    posted_urls = get_posted_urls()
    unposted = [s for s in slugs if f"{base_url}/posts/{s}" not in posted_urls]

    if not unposted:
        print("すべての記事が投稿済みです。")
        return

    limit = getattr(args, 'max', None) or len(unposted)
    targets = unposted[:limit]
    tone = getattr(args, 'tone', None)
    dry_run = getattr(args, 'dry_run', False)
    ai_cli = args.ai

    print(f"未投稿記事: {len(unposted)} 件 (処理対象: {len(targets)} 件)")
    if not dry_run:
        try:
            confirm = input("投稿を開始しますか？ (y/N): ").strip().lower()
        except EOFError:
            return
        if confirm != 'y':
            print("キャンセルしました。")
            return

    for idx, slug in enumerate(targets, 1):
        post_data = get_post_data(slug, content, config)
        article_url = post_data["url"]
        label = post_data['title'] or slug
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        print(f"\n[{idx}/{len(targets)}] {label}")
        tweets = generate_tweets_with_cli(post_data, config, ai_cli=ai_cli, tone=tone)
        if not tweets:
            print(f"  Warning: ツイート生成失敗、スキップします。")
            continue

        candidates = [t for t in tweets if has_article_link(t, article_url)]
        if not candidates:
            print("  Warning: 記事のリンクが入った案が無いため、スキップします。")
            continue
        tweet = random.choice(candidates)
        if dry_run:
            print(f"  [{timestamp}] [dry-run] ({len(tweet)}文字): {tweet[:80]}...")
        else:
            print(f"  [{timestamp}] Posting ({len(tweet)}文字): {tweet[:80]}...")
            result = publish(config, tweet, article_url=article_url, tone=tone)
            if result["state"] == "unknown":
                print("  投稿結果が未確認のため、残りのバッチを中止します。")
                break

    status = "プレビュー" if dry_run else "投稿"
    print(f"\nバッチ{status}完了: {len(targets)} 件")


# --- History ---

def cmd_history(args, config):
    db = init_db()
    limit = getattr(args, 'max', 20) or 20
    rows = db.execute(
        "SELECT posted_at, tweet_text, article_url, tone, is_thread "
        "FROM posts ORDER BY posted_at DESC LIMIT ?",
        (limit,)
    ).fetchall()
    total = db.execute("SELECT COUNT(*) FROM posts").fetchone()[0]
    db.close()

    if not rows:
        print("投稿履歴はありません。")
        return

    # JSON エクスポート
    if getattr(args, 'json', False):
        data = [
            {
                "posted_at": r[0], "text": r[1], "url": r[2],
                "tone": r[3], "is_thread": bool(r[4])
            }
            for r in rows
        ]
        output = json.dumps(data, ensure_ascii=False, indent=2)
        out_file = getattr(args, 'output', None)
        if out_file:
            Path(out_file).write_text(output, encoding="utf-8")
            print(f"{len(data)} 件を {out_file} にエクスポートしました。")
        else:
            print(output)
        return

    for posted_at, text, url, tone, is_thread in rows:
        tags = []
        if tone:
            tags.append(f"tone:{tone}")
        if is_thread:
            tags.append("thread")
        tag_str = f" [{', '.join(tags)}]" if tags else ""
        print(f"\n{posted_at}{tag_str}")
        print(f"  {text[:120]}{'...' if len(text) > 120 else ''}")
        if url:
            print(f"  URL: {url}")

    print(f"\n表示: {len(rows)} / 全 {total} 件")


def cmd_history_clear(args, config):
    db = init_db()
    count = db.execute("SELECT COUNT(*) FROM posts").fetchone()[0]
    db.close()
    if count == 0:
        print("投稿履歴はありません。")
        return
    try:
        confirm = input(f"投稿履歴 {count} 件をすべて削除しますか？ (y/N): ").strip().lower()
    except EOFError:
        return
    if confirm != 'y':
        print("キャンセルしました。")
        return
    db = init_db()
    db.execute("DELETE FROM posts")
    db.commit()
    db.close()
    print(f"{count} 件の履歴を削除しました。")


# --- Stats ---

def cmd_stats(args, config):
    """投稿履歴の統計情報を表示する"""
    db = init_db()
    total = db.execute("SELECT COUNT(*) FROM posts").fetchone()[0]
    if total == 0:
        print("投稿履歴はありません。")
        db.close()
        return

    threads = db.execute("SELECT COUNT(*) FROM posts WHERE is_thread = 1").fetchone()[0]
    singles = total - threads
    unique_urls = db.execute(
        "SELECT COUNT(DISTINCT article_url) FROM posts WHERE article_url IS NOT NULL AND article_url != ''"
    ).fetchone()[0]
    topics = db.execute(
        "SELECT COUNT(*) FROM posts WHERE (article_url IS NULL OR article_url = '')"
    ).fetchone()[0]

    # トーン別集計
    tone_rows = db.execute(
        "SELECT tone, COUNT(*) FROM posts WHERE tone IS NOT NULL GROUP BY tone ORDER BY COUNT(*) DESC"
    ).fetchall()

    # 日別投稿数（直近7日）
    daily_rows = db.execute(
        "SELECT DATE(posted_at) as d, COUNT(*) FROM posts "
        "GROUP BY d ORDER BY d DESC LIMIT 7"
    ).fetchall()

    # 最新・最古
    oldest = db.execute("SELECT MIN(posted_at) FROM posts").fetchone()[0]
    newest = db.execute("SELECT MAX(posted_at) FROM posts").fetchone()[0]
    db.close()

    print(f"\n--- 投稿統計 ---")
    print(f"総投稿数: {total} (単発: {singles}, スレッド: {threads})")
    print(f"ユニーク記事数: {unique_urls}")
    print(f"フリーフォーム投稿: {topics}")
    print(f"期間: {oldest[:10]} 〜 {newest[:10]}")

    if tone_rows:
        print(f"\nトーン別:")
        for tone_name, cnt in tone_rows:
            print(f"  {tone_name}: {cnt}")

    if daily_rows:
        print(f"\n日別投稿数（直近7日）:")
        for day, cnt in daily_rows:
            bar = "#" * cnt
            print(f"  {day}: {bar} ({cnt})")


# --- AI-Powered Twitter Operations ---

def cmd_improve(args, config):
    """下書きテキストをAIでTwitter向けに改善する"""
    text = args.text
    tone = getattr(args, 'tone', None)
    clipboard = getattr(args, 'clipboard', False)
    ai_cli = args.ai

    prompt = (
        "以下の文章をX（Twitter）投稿として改善してください。\n"
        "改善版を3つ作ってください。それぞれ異なるアプローチで。\n"
        "出力はツイート内容のみを1行ずつ出力してください。番号は付けないでください。\n"
        f"280文字以内に収めてください。\n\n元の文章: {text}"
    )
    if tone and tone in TONE_PRESETS:
        prompt = f"【トーン指定】{TONE_PRESETS[tone]}\n\n{prompt}"

    print(f"Improving tweet using {ai_cli} CLI...")
    content = run_ai_cli(ai_cli, prompt)
    tweets = parse_ai_tweets(content, max_count=3)

    if not tweets:
        print("Error: AI が改善案を生成できませんでした。")
        sys.exit(1)

    print(f"\n--- Original ---\n{text} ({len(text)}文字)")
    print(f"\n--- Improved Versions ---")
    for i, t in enumerate(tweets, 1):
        print(format_tweet_display(t, i))

    if getattr(args, 'dry_run', False):
        return

    while True:
        try:
            actions = f"番号で投稿 (1-{len(tweets)}), 'e数字' で編集, 'c数字' でコピー, 'o' で元のまま投稿, 'q' で中止"
            choice = input(f"\n{actions}: ").strip()
        except EOFError:
            break
        if choice.lower() == 'q':
            break
        if choice.lower() == 'o':
            if clipboard:
                copy_to_clipboard(text)
                print("元のテキストをクリップボードにコピーしました。")
            else:
                publish(config, text)
            break

        edit_match = re.match(r'^e(\d+)$', choice.lower())
        if edit_match:
            idx = int(edit_match.group(1)) - 1
            if 0 <= idx < len(tweets):
                tweets[idx] = edit_tweet(tweets[idx])
                print(format_tweet_display(tweets[idx], idx + 1) + " (編集済み)")
            continue

        clip_match = re.match(r'^c(\d+)$', choice.lower())
        if clip_match:
            idx = int(clip_match.group(1)) - 1
            if 0 <= idx < len(tweets):
                if copy_to_clipboard(tweets[idx]):
                    print("  クリップボードにコピーしました。")
            continue

        try:
            idx = int(choice) - 1
        except ValueError:
            continue
        if 0 <= idx < len(tweets):
            if clipboard:
                copy_to_clipboard(tweets[idx])
                print("クリップボードにコピーしました。")
            else:
                publish(config, tweets[idx], tone=tone)
            break


def cmd_reply_suggest(args, config):
    """特定ツイートへのリプライ案をAI生成する"""
    tweet_id = args.tweet_id
    ai_cli = args.ai
    tone = getattr(args, 'tone', None)

    # ツイート内容を取得
    print(f"ツイート {tweet_id} を取得中...")
    tweet_content = run_twitter_capture(config, "tweet", tweet_id, "--json", quiet=True)
    if not tweet_content:
        print("Error: ツイートの取得に失敗しました。")
        sys.exit(1)

    # JSON パースを試みる。失敗したら生テキストを使う
    try:
        tweet_data = json.loads(tweet_content)
        if isinstance(tweet_data, list) and tweet_data:
            tweet_text = tweet_data[0].get("text", tweet_content)
            tweet_author = tweet_data[0].get("user", {}).get("screen_name", "")
        elif isinstance(tweet_data, dict):
            tweet_text = tweet_data.get("text", tweet_content)
            tweet_author = tweet_data.get("user", {}).get("screen_name", "")
        else:
            tweet_text = tweet_content
            tweet_author = ""
    except (json.JSONDecodeError, TypeError):
        tweet_text = tweet_content.strip()
        tweet_author = ""

    author_info = f" (@{tweet_author})" if tweet_author else ""
    print(f"\n--- 元のツイート{author_info} ---\n{tweet_text[:280]}")

    prompt = (
        "以下のツイートに対する自然なリプライを5つ作ってください。\n"
        "AIっぽくない、人間が書いたような自然な口調で。\n"
        "共感、質問、補足情報、ユーモアなど多様なアプローチで。\n"
        "出力はリプライ内容のみを1行ずつ出力してください。\n"
        f"\n元のツイート: {tweet_text}"
    )
    if tone and tone in TONE_PRESETS:
        prompt = f"【トーン指定】{TONE_PRESETS[tone]}\n\n{prompt}"

    print(f"\nリプライ案を生成中 ({ai_cli})...")
    content = run_ai_cli(ai_cli, prompt)
    replies = parse_ai_tweets(content, max_count=5)

    if not replies:
        print("Error: リプライ案を生成できませんでした。")
        sys.exit(1)

    print(f"\n--- Reply Suggestions ---")
    for i, r in enumerate(replies, 1):
        print(format_tweet_display(r, i))

    if getattr(args, 'dry_run', False):
        return

    while True:
        try:
            choice = input(f"\n番号でリプライ (1-{len(replies)}), 'e数字' で編集, 'q' で中止: ").strip()
        except EOFError:
            break
        if choice.lower() == 'q':
            break

        edit_match = re.match(r'^e(\d+)$', choice.lower())
        if edit_match:
            idx = int(edit_match.group(1)) - 1
            if 0 <= idx < len(replies):
                replies[idx] = edit_tweet(replies[idx])
                print(format_tweet_display(replies[idx], idx + 1) + " (編集済み)")
            continue

        try:
            idx = int(choice) - 1
        except ValueError:
            continue
        if 0 <= idx < len(replies):
            publish(config, replies[idx], action="reply", target_id=tweet_id)
            break


def cmd_digest(args, config):
    """タイムラインをAIで要約する"""
    ai_cli = args.ai
    max_tweets = getattr(args, 'max', 20) or 20
    feed_type = getattr(args, 'type', None)

    # タイムラインを取得
    extra = ["feed", "--json", "--max", str(max_tweets)]
    if feed_type:
        extra += ["-t", feed_type]

    print(f"タイムライン取得中 (最大 {max_tweets} 件)...")
    feed_output = run_twitter_capture(config, *extra, quiet=True)

    if not feed_output:
        print("Error: タイムラインの取得に失敗しました。")
        sys.exit(1)

    # ツイートテキストを抽出
    try:
        feed_data = json.loads(feed_output)
    except json.JSONDecodeError:
        # JSON パース失敗 → 生テキストを使う
        feed_data = None

    if feed_data and isinstance(feed_data, list):
        tweet_texts = []
        for item in feed_data[:max_tweets]:
            user = item.get("user", {}).get("screen_name", "?")
            text = item.get("text", "")
            if text:
                tweet_texts.append(f"@{user}: {text}")
        timeline_text = "\n".join(tweet_texts)
    else:
        timeline_text = feed_output[:5000]

    if not timeline_text.strip():
        print("タイムラインが空です。")
        return

    prompt = (
        "以下はX（Twitter）のタイムラインです。\n"
        "これを以下の形式で要約してください：\n\n"
        "1. **今日の主要トピック**（3-5個、箇条書き）\n"
        "2. **注目のツイート**（特に反応が多そうなもの1-2個を引用）\n"
        "3. **全体の雰囲気**（1文で）\n\n"
        f"タイムライン:\n{timeline_text[:4000]}"
    )

    print(f"AI で要約中 ({ai_cli})...")
    content = run_ai_cli(ai_cli, prompt)
    print(f"\n--- Timeline Digest ---\n{content.strip()}")


def cmd_engage(args, config):
    """キーワードにマッチするツイートに自動いいねする"""
    keywords = args.keywords
    max_count = getattr(args, 'max', 10) or 10
    dry_run = getattr(args, 'dry_run', False)

    for keyword in keywords:
        print(f"\n検索中: \"{keyword}\" ...")
        search_output = run_twitter_capture(config, "search", keyword, "-t", "Latest", "--max", str(max_count), "--json", quiet=True)

        if not search_output:
            print(f"  検索結果なし。")
            continue

        try:
            results = json.loads(search_output)
        except json.JSONDecodeError:
            print(f"  検索結果のパースに失敗しました。")
            continue

        if not isinstance(results, list):
            continue

        liked = 0
        for tweet in results:
            tweet_id = tweet.get("id_str") or tweet.get("id")
            text = tweet.get("text", "")[:80]
            user = tweet.get("user", {}).get("screen_name", "?")
            if not tweet_id:
                continue

            if dry_run:
                print(f"  [dry-run] Like: @{user}: {text}...")
            else:
                print(f"  Like: @{user}: {text}...")
                run_twitter(config, "like", str(tweet_id))
            liked += 1

        status = "プレビュー" if dry_run else "いいね"
        print(f"  → {liked} 件 {status}")


def cmd_recycle(args, config):
    """過去の投稿をAIでリフレーズして再投稿する"""
    ai_cli = args.ai
    tone = getattr(args, 'tone', None)
    dry_run = getattr(args, 'dry_run', False)

    db = init_db()
    rows = db.execute(
        "SELECT id, tweet_text, posted_at FROM posts WHERE is_thread = 0 ORDER BY posted_at DESC LIMIT 20"
    ).fetchall()
    db.close()

    if not rows:
        print("リサイクル可能な過去の投稿がありません。")
        return

    print("--- 過去の投稿 ---")
    for i, (pid, text, posted_at) in enumerate(rows, 1):
        print(f"\n[{i}] ({posted_at[:10]})")
        print(f"  {text[:100]}{'...' if len(text) > 100 else ''}")

    try:
        choice = input(f"\nリフレーズする投稿を選択 (1-{len(rows)}, 'q' で中止): ").strip()
    except EOFError:
        return
    if choice.lower() == 'q':
        return
    try:
        idx = int(choice) - 1
    except ValueError:
        print("無効な入力です。")
        return
    if not (0 <= idx < len(rows)):
        print("範囲外です。")
        return

    original = rows[idx][1]
    prompt = (
        "以下の過去のツイートを、同じ内容を伝えつつ全く違う言い回しでリフレーズしてください。\n"
        "コピーではなく、新鮮に聞こえるように。3つのバリエーションを作ってください。\n"
        "出力はツイート内容のみを1行ずつ出力してください。\n"
        f"\n元のツイート: {original}"
    )
    if tone and tone in TONE_PRESETS:
        prompt = f"【トーン指定】{TONE_PRESETS[tone]}\n\n{prompt}"

    print(f"\nリフレーズ中 ({ai_cli})...")
    content = run_ai_cli(ai_cli, prompt)
    tweets = parse_ai_tweets(content, max_count=3)

    if not tweets:
        print("Error: リフレーズを生成できませんでした。")
        return

    print(f"\n--- Original ---\n{original}")
    print(f"\n--- Recycled Versions ---")
    for i, t in enumerate(tweets, 1):
        print(format_tweet_display(t, i))

    if dry_run:
        return

    while True:
        try:
            choice = input(f"\n番号で投稿 (1-{len(tweets)}), 'e数字' で編集, 'q' で中止: ").strip()
        except EOFError:
            break
        if choice.lower() == 'q':
            break

        edit_match = re.match(r'^e(\d+)$', choice.lower())
        if edit_match:
            idx = int(edit_match.group(1)) - 1
            if 0 <= idx < len(tweets):
                tweets[idx] = edit_tweet(tweets[idx])
                print(format_tweet_display(tweets[idx], idx + 1) + " (編集済み)")
            continue

        try:
            idx = int(choice) - 1
        except ValueError:
            continue
        if 0 <= idx < len(tweets):
            publish(config, tweets[idx], tone=tone)
            break


# --- Schedule Queue ---

QUEUE_TABLE = "schedule_queue"


def init_queue_db():
    db = init_db()
    db.execute(f"""
        CREATE TABLE IF NOT EXISTS {QUEUE_TABLE} (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tweet_text TEXT NOT NULL,
            scheduled_at TEXT NOT NULL,
            status TEXT DEFAULT 'pending',
            created_at TEXT NOT NULL
        )
    """)
    db.commit()
    return db


def cmd_schedule_add(args, config):
    """ツイートをキューに追加する"""
    text = args.text
    scheduled_at = args.at

    # 日時パース検証
    try:
        dt = datetime.fromisoformat(scheduled_at)
    except ValueError:
        print(f"Error: 日時フォーマットが不正です: {scheduled_at}")
        print("  例: 2026-04-06T18:00 or 2026-04-06 18:00")
        sys.exit(1)

    db = init_queue_db()
    db.execute(
        f"INSERT INTO {QUEUE_TABLE} (tweet_text, scheduled_at, created_at) VALUES (?, ?, ?)",
        (text, dt.isoformat(), datetime.now().isoformat())
    )
    db.commit()
    db.close()
    print(f"キューに追加しました: {dt.strftime('%Y-%m-%d %H:%M')} → {text[:60]}...")


def cmd_schedule_list(args, config):
    """キュー内のツイートを一覧表示する"""
    db = init_queue_db()
    rows = db.execute(
        f"SELECT id, tweet_text, scheduled_at, status FROM {QUEUE_TABLE} ORDER BY scheduled_at"
    ).fetchall()
    db.close()

    if not rows:
        print("キューは空です。")
        return

    pending = [r for r in rows if r[3] == 'pending']
    posted = [r for r in rows if r[3] == 'posted']
    unknown = [r for r in rows if r[3] == 'unknown']

    if pending:
        print(f"\n--- 予約中 ({len(pending)} 件) ---")
        for qid, text, sched, status in pending:
            print(f"  [{qid}] {sched[:16]} → {text[:60]}{'...' if len(text) > 60 else ''}")

    if unknown:
        print(f"\n--- 結果未確認 ({len(unknown)} 件・attempts --unresolved で確認) ---")
        for qid, text, sched, status in unknown:
            print(f"  [{qid}] {sched[:16]} → {text[:60]}{'...' if len(text) > 60 else ''}")

    if posted:
        print(f"\n--- 投稿済み ({len(posted)} 件) ---")
        for qid, text, sched, status in posted:
            print(f"  [{qid}] {sched[:16]} → {text[:60]}{'...' if len(text) > 60 else ''}")


def cmd_schedule_run(args, config):
    """予約時刻を過ぎたキュー内のツイートを投稿する"""
    now = datetime.now().isoformat()
    db = init_queue_db()
    rows = db.execute(
        f"SELECT id, tweet_text, scheduled_at FROM {QUEUE_TABLE} WHERE status = 'pending' AND scheduled_at <= ? ORDER BY scheduled_at",
        (now,)
    ).fetchall()

    if not rows:
        print("投稿すべきツイートはありません。")
        db.close()
        return

    dry_run = getattr(args, 'dry_run', False)

    for qid, text, sched in rows:
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if dry_run:
            print(f"[{timestamp}] [dry-run] [{qid}] {text[:80]}...")
        else:
            print(f"[{timestamp}] Posting [{qid}]: {text[:80]}...")
            result = publish(config, text, ref=f"schedule:{qid}")
            if result["state"] == "posted" or result.get("reason") == "already_posted":
                new_status = "posted"
            elif result["state"] == "unknown":
                new_status = "unknown"  # 次回の schedule-run で再送しない
            else:
                new_status = None  # 送信していないので pending のまま次回に再試行
            if new_status:
                db.execute(f"UPDATE {QUEUE_TABLE} SET status = ? WHERE id = ?", (new_status, qid))
                db.commit()

    status = "プレビュー" if dry_run else "投稿"
    print(f"\n{len(rows)} 件 {status}完了")
    db.close()


def cmd_schedule_remove(args, config):
    """キューからツイートを削除する"""
    qid = args.id
    db = init_queue_db()
    row = db.execute(f"SELECT tweet_text FROM {QUEUE_TABLE} WHERE id = ? AND status = 'pending'", (qid,)).fetchone()
    if not row:
        print(f"Error: ID {qid} の予約が見つかりません（投稿済みまたは存在しない）。")
        db.close()
        return
    db.execute(f"DELETE FROM {QUEUE_TABLE} WHERE id = ?", (qid,))
    db.commit()
    db.close()
    print(f"削除しました: {row[0][:60]}...")


# --- Drafts (Local) ---

DRAFTS_TABLE = "drafts"


def init_drafts_db():
    db = init_db()
    db.execute(f"""
        CREATE TABLE IF NOT EXISTS {DRAFTS_TABLE} (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            text TEXT NOT NULL,
            tone TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)
    db.commit()
    return db


def cmd_draft_save(args, config):
    """下書きをローカルに保存する"""
    text = args.text
    tone = getattr(args, 'tone', None)
    now = datetime.now().isoformat()
    db = init_drafts_db()
    db.execute(
        f"INSERT INTO {DRAFTS_TABLE} (text, tone, created_at, updated_at) VALUES (?, ?, ?, ?)",
        (text, tone, now, now)
    )
    db.commit()
    db.close()
    print(f"下書きを保存しました: {text[:60]}{'...' if len(text) > 60 else ''}")


def cmd_draft_list(args, config):
    """下書き一覧を表示する"""
    db = init_drafts_db()
    rows = db.execute(
        f"SELECT id, text, tone, created_at FROM {DRAFTS_TABLE} ORDER BY updated_at DESC"
    ).fetchall()
    db.close()

    if not rows:
        print("下書きはありません。")
        return

    print(f"\n--- 下書き ({len(rows)} 件) ---")
    for did, text, tone, created_at in rows:
        tone_tag = f" [{tone}]" if tone else ""
        print(f"\n  [{did}]{tone_tag} ({created_at[:10]})")
        print(f"  {text[:100]}{'...' if len(text) > 100 else ''}")
        print(f"  ({len(text)}文字)")


def cmd_draft_edit(args, config):
    """下書きを編集する"""
    did = args.id
    db = init_drafts_db()
    row = db.execute(f"SELECT text FROM {DRAFTS_TABLE} WHERE id = ?", (did,)).fetchone()
    if not row:
        print(f"Error: ID {did} の下書きが見つかりません。")
        db.close()
        return
    new_text = edit_tweet(row[0])
    db.execute(
        f"UPDATE {DRAFTS_TABLE} SET text = ?, updated_at = ? WHERE id = ?",
        (new_text, datetime.now().isoformat(), did)
    )
    db.commit()
    db.close()
    print(f"下書きを更新しました ({len(new_text)}文字): {new_text[:60]}...")


def cmd_draft_post(args, config):
    """下書きを投稿する"""
    did = args.id
    dry_run = getattr(args, 'dry_run', False)
    db = init_drafts_db()
    row = db.execute(f"SELECT text, tone FROM {DRAFTS_TABLE} WHERE id = ?", (did,)).fetchone()
    if not row:
        print(f"Error: ID {did} の下書きが見つかりません。")
        db.close()
        return
    text, tone = row

    print(f"\n投稿する下書き ({len(text)}文字):\n  {text}")

    if dry_run:
        print("\n[dry-run] プレビューのみ。")
        db.close()
        return

    try:
        confirm = input("\n投稿しますか？ (y/N): ").strip().lower()
    except EOFError:
        db.close()
        return
    if confirm != 'y':
        print("キャンセルしました。")
        db.close()
        return
    db.close()

    result = publish(config, text, tone=tone, ref=f"draft:{did}")
    if result["state"] == "posted":
        db = init_drafts_db()
        db.execute(f"DELETE FROM {DRAFTS_TABLE} WHERE id = ?", (did,))
        db.commit()
        db.close()
        print("下書きを削除しました。")
    else:
        print("下書きは保持されます。")


ATTEMPT_STATE_LABELS = {
    "posted": "投稿済み",
    "failed": "未送信",
    "unknown": "結果未確認",
    "sending": "送信中または中断",
}


def cmd_attempts(args, config):
    """投稿の試行記録を表示する（結果未確認の確認用）"""
    limit = getattr(args, 'max', 20) or 20
    where = "WHERE state IN ('sending', 'unknown') " if getattr(args, 'unresolved', False) else ""
    db = init_attempts_db()
    rows = db.execute(
        f"SELECT id, created_at, state, action, text, tweet_id, error_code, ref, resolved_by "
        f"FROM {ATTEMPTS_TABLE} {where}ORDER BY id DESC LIMIT ?",
        (limit,)
    ).fetchall()
    db.close()

    if not rows:
        print("該当する試行はありません。")
        return

    for aid, created_at, state, action, text, tweet_id, error_code, ref, resolved_by in rows:
        label = ATTEMPT_STATE_LABELS.get(state, state)
        if resolved_by:
            label += "（手動で記録）"
        print(f"\n[#{aid}] {created_at[:16]} {label} ({action})")
        print(f"  {text[:100]}{'...' if len(text) > 100 else ''}")
        if tweet_id:
            print(f"  https://x.com/i/status/{tweet_id}")
        if error_code:
            print(f"  理由: {error_code}")
        if ref:
            print(f"  元: {ref}")

    if any(r[2] in UNRESOLVED_STATES for r in rows):
        print("\n結果未確認の試行は、Xで確認してから attempts-resolve ID --posted / --not-posted で記録してください。")


def cmd_attempts_resolve(args, config):
    """結果未確認の試行を、Xで確認した結果に更新する"""
    aid = args.id
    db = init_attempts_db()
    row = db.execute(
        f"SELECT state, text, article_url, tone, is_thread, ref, created_at FROM {ATTEMPTS_TABLE} WHERE id = ?",
        (aid,)
    ).fetchone()
    if not row:
        print(f"Error: 試行 #{aid} が見つかりません。")
        db.close()
        return
    state, text, article_url, tone, is_thread, ref, created_at = row
    if state not in UNRESOLVED_STATES:
        print(f"Error: 試行 #{aid} は結果未確認ではありません（{ATTEMPT_STATE_LABELS.get(state, state)}）。")
        db.close()
        return
    if state == "sending":
        elapsed = (datetime.now() - datetime.fromisoformat(created_at)).total_seconds()
        if elapsed < SENDING_STALE_SECONDS:
            print(f"Error: 試行 #{aid} はまだ送信中の可能性があります。"
                  f"{int(SENDING_STALE_SECONDS - elapsed) + 1} 秒ほど待ってから記録してください。")
            db.close()
            return

    tweet_id = getattr(args, 'tweet_id', None)
    if args.posted:
        if tweet_id and not TWEET_ID_RE.match(tweet_id):
            print(f"Error: 投稿IDの形式が正しくありません: {tweet_id}")
            db.close()
            return
        new_state = "posted"
    else:
        print(f"\n試行 #{aid}:\n  {text}")
        try:
            confirm = input(
                "Xでこの投稿が無いことを確認しましたか？ 未送信として記録すると再送できるようになります (y/N): "
            ).strip().lower()
        except EOFError:
            db.close()
            return
        if confirm != 'y':
            print("キャンセルしました。")
            db.close()
            return
        new_state = "failed"
        tweet_id = None

    # 確認中に送信処理が結果を書き込んでいたら、手動の記録で上書きしない
    cur = db.execute(
        f"UPDATE {ATTEMPTS_TABLE} SET state = ?, tweet_id = COALESCE(?, tweet_id), resolved_by = 'manual', "
        "updated_at = ? WHERE id = ? AND state = ?",
        (new_state, tweet_id, datetime.now().isoformat(), aid, state)
    )
    if cur.rowcount == 0:
        db.close()
        print(f"Error: 試行 #{aid} の状態が変わったため記録しませんでした。attempts で確認してください。")
        return
    if new_state == "posted":
        _insert_post(db, text, article_url=article_url, tone=tone, is_thread=bool(is_thread))
    db.commit()
    db.close()

    if ref and ref.startswith("schedule:"):
        queue_status = "posted" if new_state == "posted" else "pending"
        qdb = init_queue_db()
        qdb.execute(
            f"UPDATE {QUEUE_TABLE} SET status = ? WHERE id = ? AND status = 'unknown'",
            (queue_status, ref.split(":", 1)[1])
        )
        qdb.commit()
        qdb.close()

    if new_state == "posted":
        print(f"試行 #{aid} を投稿済みとして記録しました。")
    else:
        print(f"試行 #{aid} を未送信として記録しました。同じ内容をもう一度投稿できます。")


def cmd_draft_delete(args, config):
    """下書きを削除する"""
    did = args.id
    db = init_drafts_db()
    row = db.execute(f"SELECT text FROM {DRAFTS_TABLE} WHERE id = ?", (did,)).fetchone()
    if not row:
        print(f"Error: ID {did} の下書きが見つかりません。")
        db.close()
        return
    db.execute(f"DELETE FROM {DRAFTS_TABLE} WHERE id = ?", (did,))
    db.commit()
    db.close()
    print(f"下書きを削除しました: {row[0][:60]}...")


# --- Advanced AI Operations ---

def cmd_analyze(args, config):
    """特定ユーザーの投稿傾向をAI分析する"""
    username = args.username
    ai_cli = args.ai
    max_tweets = getattr(args, 'max', 20) or 20

    print(f"@{username} のツイートを取得中 (最大 {max_tweets} 件)...")
    output = run_twitter_capture(config, "user-posts", username, "--max", str(max_tweets), "--json", quiet=True)

    if not output:
        print("Error: ツイートの取得に失敗しました。")
        sys.exit(1)

    try:
        tweets_data = json.loads(output)
    except json.JSONDecodeError:
        tweets_data = None

    if tweets_data and isinstance(tweets_data, list):
        tweet_texts = [t.get("text", "") for t in tweets_data if t.get("text")]
        timeline_text = "\n---\n".join(tweet_texts)
    else:
        timeline_text = output[:5000]

    prompt = (
        f"以下は @{username} の最近のツイートです。\n"
        "このユーザーの投稿傾向を分析してください：\n\n"
        "1. **主なトピック・関心領域**（3-5個）\n"
        "2. **投稿スタイルの特徴**（口調、長さ、絵文字使用、ハッシュタグなど）\n"
        "3. **エンゲージメント戦略**（どんな投稿がウケそうか）\n"
        "4. **投稿頻度・時間帯の傾向**\n"
        "5. **このアカウントとの効果的な交流方法**\n\n"
        f"ツイート:\n{timeline_text[:4000]}"
    )

    print(f"AI で分析中 ({ai_cli})...")
    content = run_ai_cli(ai_cli, prompt)
    print(f"\n--- @{username} の投稿分析 ---\n{content.strip()}")


def cmd_translate(args, config):
    """ツイートを翻訳してクロスポストする"""
    text = args.text
    target = getattr(args, 'lang', 'en')
    ai_cli = args.ai
    dry_run = getattr(args, 'dry_run', False)
    clipboard = getattr(args, 'clipboard', False)

    lang_names = {"en": "English", "ja": "Japanese", "zh": "Chinese", "ko": "Korean",
                  "es": "Spanish", "fr": "French", "de": "German", "pt": "Portuguese"}
    lang_name = lang_names.get(target, target)

    prompt = (
        f"以下のツイートを{lang_name}に翻訳してください。\n"
        "X（Twitter）投稿として自然に読めるように意訳してOK。\n"
        "直訳ではなく、その言語のネイティブが書いたような文章にしてください。\n"
        "3つのバリエーションを作ってください。\n"
        "出力は翻訳内容のみを1行ずつ出力してください。\n"
        f"\n元のツイート: {text}"
    )

    print(f"Translating to {lang_name} using {ai_cli}...")
    content = run_ai_cli(ai_cli, prompt)
    tweets = parse_ai_tweets(content, max_count=3)

    if not tweets:
        print("Error: 翻訳を生成できませんでした。")
        sys.exit(1)

    print(f"\n--- Original ---\n{text} ({len(text)}文字)")
    print(f"\n--- {lang_name} Translations ---")
    for i, t in enumerate(tweets, 1):
        print(format_tweet_display(t, i))

    if dry_run:
        return

    while True:
        try:
            actions = f"番号で投稿 (1-{len(tweets)}), 'e数字' で編集, 'q' で中止"
            choice = input(f"\n{actions}: ").strip()
        except EOFError:
            break
        if choice.lower() == 'q':
            break

        edit_match = re.match(r'^e(\d+)$', choice.lower())
        if edit_match:
            idx = int(edit_match.group(1)) - 1
            if 0 <= idx < len(tweets):
                tweets[idx] = edit_tweet(tweets[idx])
                print(format_tweet_display(tweets[idx], idx + 1) + " (編集済み)")
            continue

        try:
            idx = int(choice) - 1
        except ValueError:
            continue
        if 0 <= idx < len(tweets):
            if clipboard:
                if copy_to_clipboard(tweets[idx]):
                    print("クリップボードにコピーしました。")
            else:
                publish(config, tweets[idx])
            break


def cmd_trending(args, config):
    """検索キーワードの最新ツイートからトレンドをAI分析する"""
    query = args.query
    ai_cli = args.ai
    max_tweets = getattr(args, 'max', 30) or 30

    print(f"\"{query}\" の最新ツイートを取得中 (最大 {max_tweets} 件)...")
    output = run_twitter_capture(
        config, "search", query, "-t", "Latest", "--max", str(max_tweets), "--json", quiet=True
    )

    if not output:
        print("Error: 検索結果の取得に失敗しました。")
        sys.exit(1)

    try:
        results = json.loads(output)
    except json.JSONDecodeError:
        results = None

    if results and isinstance(results, list):
        tweet_texts = []
        for item in results:
            user = item.get("user", {}).get("screen_name", "?")
            text = item.get("text", "")
            if text:
                tweet_texts.append(f"@{user}: {text}")
        search_text = "\n---\n".join(tweet_texts)
    else:
        search_text = output[:5000]

    prompt = (
        f"以下は「{query}」で検索した最新のツイートです。\n"
        "このトピックのトレンドを分析してください：\n\n"
        "1. **現在の主要な話題**（3-5個、箇条書き）\n"
        "2. **意見の分布**（賛成/反対/中立の傾向）\n"
        "3. **注目すべき視点やユニークな意見**\n"
        "4. **今このトピックでツイートするなら**（3つの角度を提案）\n\n"
        f"ツイート:\n{search_text[:4000]}"
    )

    print(f"AI でトレンド分析中 ({ai_cli})...")
    content = run_ai_cli(ai_cli, prompt)
    print(f"\n--- Trend Analysis: \"{query}\" ---\n{content.strip()}")


def cmd_chain(args, config):
    """generate → improve → schedule/post を一気通貫で実行するワークフロー"""
    ai_cli = args.ai
    tone = getattr(args, 'tone', None)
    schedule_at = getattr(args, 'at', None)
    dry_run = getattr(args, 'dry_run', False)

    # Step 1: テーマまたはURLからツイート生成
    post_data = resolve_post_data(args, config)
    if post_data is None:
        return

    label = post_data.get("topic") or post_data.get("title") or post_data.get("url") or "Free-form"
    print(f"\n=== Step 1: 生成 ({label}) ===")
    tweets = generate_tweets_with_cli(post_data, config, ai_cli=ai_cli, tone=tone)

    if not tweets:
        print("Error: AI がツイートを生成できませんでした。")
        sys.exit(1)

    for i, t in enumerate(tweets, 1):
        print(format_tweet_display(t, i))

    # Step 2: ベスト案を選択
    try:
        choice = input(f"\nベスト案を選択 (1-{len(tweets)}), 'q' で中止: ").strip()
    except EOFError:
        return
    if choice.lower() == 'q':
        return
    try:
        idx = int(choice) - 1
    except ValueError:
        print("無効な入力です。")
        return
    if not (0 <= idx < len(tweets)):
        print("範囲外です。")
        return

    selected = tweets[idx]

    # Step 3: AI で改善
    print(f"\n=== Step 2: AI で改善中 ===")
    article_url = post_data.get("url") or None
    link_rule = f"記事のリンク（{article_url}）は書き換えずに、そのまま1回だけ入れてください。\n" if article_url else ""
    improve_prompt = (
        "以下の文章をX（Twitter）投稿としてさらに改善してください。\n"
        "改善版を3つ作ってください。よりキャッチーに、自然に。\n"
        "出力はツイート内容のみを1行ずつ出力してください。\n"
        f"{link_rule}"
        f"280文字以内に収めてください。\n\n元の文章: {selected}"
    )
    if tone and tone in TONE_PRESETS:
        improve_prompt = f"【トーン指定】{TONE_PRESETS[tone]}\n\n{improve_prompt}"

    content = run_ai_cli(ai_cli, improve_prompt)
    improved = parse_ai_tweets(content, max_count=3)

    if not improved:
        print("改善案を生成できませんでした。元のツイートを使用します。")
        final = selected
    else:
        print(f"\n--- Original ---\n{selected}")
        print(f"\n--- Improved ---")
        for i, t in enumerate(improved, 1):
            print(format_tweet_display(t, i))

        try:
            choice2 = input(f"\n改善版を選択 (1-{len(improved)}), '0' で元のまま, 'q' で中止: ").strip()
        except EOFError:
            return
        if choice2.lower() == 'q':
            return
        if choice2 == '0':
            final = selected
        else:
            try:
                idx2 = int(choice2) - 1
            except ValueError:
                final = selected
            else:
                final = improved[idx2] if 0 <= idx2 < len(improved) else selected

    # Step 4: スケジュールまたは投稿
    if schedule_at:
        print(f"\n=== Step 3: スケジュール ===")
        try:
            dt = datetime.fromisoformat(schedule_at)
        except ValueError:
            print(f"Error: 日時フォーマットが不正です: {schedule_at}")
            return
        if dry_run:
            print(f"[dry-run] {dt.strftime('%Y-%m-%d %H:%M')} に予約: {final[:80]}...")
            return
        if article_url and not has_article_link(final, article_url):
            print(f"Error: 記事のリンク（{article_url}）が入っていません。予約しませんでした。")
            return
        db = init_queue_db()
        db.execute(
            f"INSERT INTO {QUEUE_TABLE} (tweet_text, scheduled_at, created_at) VALUES (?, ?, ?)",
            (final, dt.isoformat(), datetime.now().isoformat())
        )
        db.commit()
        db.close()
        print(f"予約しました: {dt.strftime('%Y-%m-%d %H:%M')} → {final[:60]}...")
    else:
        print(f"\n=== Step 3: 投稿 ===")
        print(f"最終テキスト ({len(final)}文字):\n  {final}")
        if dry_run:
            print("\n[dry-run] プレビューのみ。")
            return
        try:
            confirm = input("\n投稿しますか？ (y/N): ").strip().lower()
        except EOFError:
            return
        if confirm != 'y':
            print("キャンセルしました。")
            return
        publish(config, final, article_url=article_url, tone=tone)


# --- Read Operations ---

def _build_twitter_args(args, command, positional=None):
    """Read系コマンドの共通引数を組み立てるヘルパー"""
    extra = [command]
    if positional:
        extra += positional
    if getattr(args, 'compact', False):
        extra.append("-c")
    if getattr(args, 'type', None):
        extra += ["-t", args.type]
    if getattr(args, 'max', None):
        extra += ["--max", str(args.max)]
    if getattr(args, 'filter', False):
        extra += ["--filter"]
    if getattr(args, 'yaml', False):
        extra += ["--yaml"]
    if getattr(args, 'json', False):
        extra += ["--json"]
    if getattr(args, 'output', None):
        extra += ["-o", args.output]
    return extra


def cmd_feed(args, config):
    run_twitter(config, *_build_twitter_args(args, "feed"))


def cmd_bookmarks(args, config):
    run_twitter(config, *_build_twitter_args(args, "bookmarks"))


def cmd_search(args, config):
    run_twitter(config, *_build_twitter_args(args, "search", [args.query]))


def cmd_tweet(args, config):
    run_twitter(config, *_build_twitter_args(args, "tweet", [args.id_or_url]))


def cmd_list(args, config):
    run_twitter(config, *_build_twitter_args(args, "list", [args.list_id]))


def cmd_user_posts(args, config):
    run_twitter(config, *_build_twitter_args(args, "user-posts", [args.username]))


def cmd_likes(args, config):
    run_twitter(config, *_build_twitter_args(args, "likes", [args.username]))


def cmd_followers(args, config):
    run_twitter(config, *_build_twitter_args(args, "followers", [args.username]))


def cmd_following(args, config):
    run_twitter(config, *_build_twitter_args(args, "following", [args.username]))


def cmd_whoami(args, config):
    run_twitter(config, *_build_twitter_args(args, "whoami"))


def cmd_status(args, config):
    run_twitter(config, *_build_twitter_args(args, "status"))


def cmd_user(args, config):
    run_twitter(config, *_build_twitter_args(args, "user", [args.username]))


# --- Write Operations ---

def cmd_post(args, config):
    publish(config, args.text, target_id=getattr(args, 'reply_to', None))


def cmd_reply(args, config):
    publish(config, args.text, action="reply", target_id=args.tweet_id)


def cmd_quote(args, config):
    publish(config, args.text, action="quote", target_id=args.tweet_id)


def cmd_delete(args, config):
    run_twitter(config, "delete", args.tweet_id)


def cmd_like(args, config):
    run_twitter(config, "like", args.tweet_id)


def cmd_unlike(args, config):
    run_twitter(config, "unlike", args.tweet_id)


def cmd_retweet(args, config):
    run_twitter(config, "retweet", args.tweet_id)


def cmd_unretweet(args, config):
    run_twitter(config, "unretweet", args.tweet_id)


def cmd_bookmark(args, config):
    run_twitter(config, "bookmark", args.tweet_id)


def cmd_unbookmark(args, config):
    run_twitter(config, "unbookmark", args.tweet_id)


def cmd_follow(args, config):
    run_twitter(config, "follow", args.username)


def cmd_unfollow(args, config):
    run_twitter(config, "unfollow", args.username)


# --- Parser Helpers ---

def add_output_flags(p):
    p.add_argument("--yaml", action="store_true", help="YAML形式で出力")
    p.add_argument("--json", action="store_true", help="JSON形式で出力")


def add_output_file_flag(p):
    p.add_argument("-o", "--output", metavar="FILE", help="ファイルに保存")


def add_compact_flag(p):
    p.add_argument("-c", "--compact", action="store_true", help="コンパクト出力（LLM向け）")


def add_max_flag(p):
    p.add_argument("--max", type=int, metavar="N", help="取得件数の上限")


def add_tweet_id_arg(p):
    p.add_argument("tweet_id", help="ツイートID")


def add_username_arg(p):
    p.add_argument("username", help="ユーザー名（@なし）")


# --- Main ---

def main():
    parser = argparse.ArgumentParser(
        description="twitter-cli-bot: AI生成ツイート投稿 + twitter-cli 全機能ラッパー",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
サブコマンド:
  [AI生成]
    generate         AIでツイートを生成して投稿
    generate-thread  AIでスレッド（連続ツイート）を生成して投稿
    generate-batch   未投稿記事をまとめて生成・投稿

  [AI支援]
    improve          下書きテキストをAIで改善
    reply-suggest    ツイートへのリプライ案をAI生成
    digest           タイムラインをAIで要約
    engage           キーワードにマッチするツイートに自動いいね
    recycle          過去の投稿をAIでリフレーズして再投稿
    analyze          ユーザーの投稿傾向をAI分析
    translate        ツイートを翻訳してクロスポスト
    trending         キーワードのトレンドをAI分析
    chain            生成→改善→投稿の一気通貫ワークフロー

  [下書き]
    draft-save       下書きをローカルに保存
    draft-list       下書き一覧を表示
    draft-edit       下書きを編集
    draft-post       下書きを投稿
    draft-delete     下書きを削除

  [スケジュール]
    schedule-add     ツイートを予約キューに追加
    schedule-list    予約キューを一覧表示
    schedule-run     予約時刻を過ぎたツイートを投稿
    schedule-remove  予約キューからツイートを削除

  [履歴・統計]
    history          投稿履歴を表示
    history-clear    投稿履歴をすべて削除
    stats            投稿統計を表示
    attempts         投稿の試行記録を表示（結果未確認の確認用）
    attempts-resolve 結果未確認の試行を確認結果で記録

  [読み取り]
    feed        タイムライン表示
    bookmarks   ブックマーク表示
    search      キーワード検索
    tweet       ツイート詳細表示
    list        リストタイムライン
    user-posts  ユーザーのツイート一覧
    likes       ユーザーのいいね一覧
    followers   フォロワー一覧
    following   フォロー中一覧
    whoami      認証中のユーザー情報
    status      認証状態確認
    user        ユーザープロフィール

  [書き込み]
    post        ツイート投稿
    reply       返信
    quote       引用ツイート
    delete      ツイート削除
    like        いいね
    unlike      いいね解除
    retweet     リツイート
    unretweet   リツイート解除
    bookmark    ブックマーク追加
    unbookmark  ブックマーク解除
    follow      フォロー
    unfollow    フォロー解除
"""
    )
    subparsers = parser.add_subparsers(dest="command")

    # generate
    p = subparsers.add_parser("generate", help="AIでツイートを生成して投稿")
    p.add_argument("input", nargs="?", help="記事URL、slug、またはフリーテーマ")
    p.add_argument("--topic", metavar="THEME", help="自由なテーマからツイート生成（URL不要）")
    p.add_argument("--auto", action="store_true", help="自動でランダム選択して投稿")
    p.add_argument("--ai", choices=["gemini", "codex", "claude"], default="gemini", help="使用するAI CLI")
    p.add_argument("--tone", choices=list(TONE_PRESETS.keys()), help="ツイートのトーン")
    p.add_argument("--dry-run", action="store_true", help="投稿せずプレビューのみ")
    p.add_argument("--force", action="store_true", help="重複チェックをスキップ")
    p.add_argument("--clipboard", action="store_true", help="投稿せずクリップボードにコピー")
    p.set_defaults(func=cmd_generate)

    # generate-thread
    p = subparsers.add_parser("generate-thread", help="AIでスレッドを生成して投稿")
    p.add_argument("input", nargs="?", help="記事URL、slug、またはフリーテーマ")
    p.add_argument("--topic", metavar="THEME", help="自由なテーマからスレッド生成（URL不要）")
    p.add_argument("--ai", choices=["gemini", "codex", "claude"], default="gemini", help="使用するAI CLI")
    p.add_argument("--tone", choices=list(TONE_PRESETS.keys()), help="ツイートのトーン")
    p.add_argument("--dry-run", action="store_true", help="投稿せずプレビューのみ")
    p.add_argument("--clipboard", action="store_true", help="投稿せずクリップボードにコピー")
    p.add_argument("--count", type=int, default=4, metavar="N", help="スレッドのツイート数 (デフォルト: 4)")
    p.add_argument("--auto", action="store_true", help="自動でランダム選択")
    p.add_argument("--force", action="store_true", help="重複チェックをスキップ")
    p.set_defaults(func=cmd_generate_thread)

    # generate-batch
    p = subparsers.add_parser("generate-batch", help="未投稿記事をまとめて生成・投稿")
    p.add_argument("--ai", choices=["gemini", "codex", "claude"], default="gemini", help="使用するAI CLI")
    p.add_argument("--tone", choices=list(TONE_PRESETS.keys()), help="ツイートのトーン")
    p.add_argument("--dry-run", action="store_true", help="投稿せずプレビューのみ")
    add_max_flag(p)
    p.set_defaults(func=cmd_generate_batch)

    # history
    p = subparsers.add_parser("history", help="投稿履歴を表示")
    add_max_flag(p)
    p.add_argument("--json", action="store_true", help="JSON形式で出力")
    p.add_argument("-o", "--output", metavar="FILE", help="ファイルにエクスポート")
    p.set_defaults(func=cmd_history)

    # history-clear
    p = subparsers.add_parser("history-clear", help="投稿履歴をすべて削除")
    p.set_defaults(func=cmd_history_clear)

    # stats
    p = subparsers.add_parser("stats", help="投稿統計を表示")
    p.set_defaults(func=cmd_stats)

    # attempts
    p = subparsers.add_parser("attempts", help="投稿の試行記録を表示（結果未確認の確認用）")
    add_max_flag(p)
    p.add_argument("--unresolved", action="store_true", help="結果未確認のものだけ表示")
    p.set_defaults(func=cmd_attempts)

    # attempts-resolve
    p = subparsers.add_parser("attempts-resolve", help="結果未確認の試行を確認結果で記録")
    p.add_argument("id", type=int, help="試行ID（attempts で表示される #番号）")
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--posted", action="store_true", help="Xで投稿を確認できた")
    group.add_argument("--not-posted", action="store_true", help="Xに投稿が無いことを確認した（再送できるようになる）")
    p.add_argument("--tweet-id", metavar="ID", help="確認できた投稿のID（--posted と併用）")
    p.set_defaults(func=cmd_attempts_resolve)

    # improve
    p = subparsers.add_parser("improve", help="下書きテキストをAIで改善")
    p.add_argument("text", help="改善したいテキスト")
    p.add_argument("--ai", choices=["gemini", "codex", "claude"], default="gemini", help="使用するAI CLI")
    p.add_argument("--tone", choices=list(TONE_PRESETS.keys()), help="ツイートのトーン")
    p.add_argument("--dry-run", action="store_true", help="投稿せずプレビューのみ")
    p.add_argument("--clipboard", action="store_true", help="投稿せずクリップボードにコピー")
    p.set_defaults(func=cmd_improve)

    # reply-suggest
    p = subparsers.add_parser("reply-suggest", help="ツイートへのリプライ案をAI生成")
    add_tweet_id_arg(p)
    p.add_argument("--ai", choices=["gemini", "codex", "claude"], default="gemini", help="使用するAI CLI")
    p.add_argument("--tone", choices=list(TONE_PRESETS.keys()), help="リプライのトーン")
    p.add_argument("--dry-run", action="store_true", help="投稿せずプレビューのみ")
    p.set_defaults(func=cmd_reply_suggest)

    # digest
    p = subparsers.add_parser("digest", help="タイムラインをAIで要約")
    p.add_argument("--ai", choices=["gemini", "codex", "claude"], default="gemini", help="使用するAI CLI")
    p.add_argument("-t", "--type", choices=["following"], help="following タイムライン")
    add_max_flag(p)
    p.set_defaults(func=cmd_digest)

    # engage
    p = subparsers.add_parser("engage", help="キーワードにマッチするツイートに自動いいね")
    p.add_argument("keywords", nargs="+", help="検索キーワード（複数指定可）")
    add_max_flag(p)
    p.add_argument("--dry-run", action="store_true", help="いいねせずプレビューのみ")
    p.set_defaults(func=cmd_engage)

    # recycle
    p = subparsers.add_parser("recycle", help="過去の投稿をAIでリフレーズして再投稿")
    p.add_argument("--ai", choices=["gemini", "codex", "claude"], default="gemini", help="使用するAI CLI")
    p.add_argument("--tone", choices=list(TONE_PRESETS.keys()), help="ツイートのトーン")
    p.add_argument("--dry-run", action="store_true", help="投稿せずプレビューのみ")
    p.set_defaults(func=cmd_recycle)

    # schedule-add
    p = subparsers.add_parser("schedule-add", help="ツイートを予約キューに追加")
    p.add_argument("text", help="投稿するテキスト")
    p.add_argument("--at", required=True, metavar="DATETIME", help="予約日時 (例: 2026-04-06T18:00)")
    p.set_defaults(func=cmd_schedule_add)

    # schedule-list
    p = subparsers.add_parser("schedule-list", help="予約キューを一覧表示")
    p.set_defaults(func=cmd_schedule_list)

    # schedule-run
    p = subparsers.add_parser("schedule-run", help="予約時刻を過ぎたツイートを投稿")
    p.add_argument("--dry-run", action="store_true", help="投稿せずプレビューのみ")
    p.set_defaults(func=cmd_schedule_run)

    # schedule-remove
    p = subparsers.add_parser("schedule-remove", help="予約キューからツイートを削除")
    p.add_argument("id", type=int, help="削除するキューID")
    p.set_defaults(func=cmd_schedule_remove)

    # draft-save
    p = subparsers.add_parser("draft-save", help="下書きをローカルに保存")
    p.add_argument("text", help="下書きテキスト")
    p.add_argument("--tone", choices=list(TONE_PRESETS.keys()), help="トーンタグ")
    p.set_defaults(func=cmd_draft_save)

    # draft-list
    p = subparsers.add_parser("draft-list", help="下書き一覧を表示")
    p.set_defaults(func=cmd_draft_list)

    # draft-edit
    p = subparsers.add_parser("draft-edit", help="下書きを編集")
    p.add_argument("id", type=int, help="下書きID")
    p.set_defaults(func=cmd_draft_edit)

    # draft-post
    p = subparsers.add_parser("draft-post", help="下書きを投稿")
    p.add_argument("id", type=int, help="下書きID")
    p.add_argument("--dry-run", action="store_true", help="投稿せずプレビューのみ")
    p.set_defaults(func=cmd_draft_post)

    # draft-delete
    p = subparsers.add_parser("draft-delete", help="下書きを削除")
    p.add_argument("id", type=int, help="下書きID")
    p.set_defaults(func=cmd_draft_delete)

    # analyze
    p = subparsers.add_parser("analyze", help="ユーザーの投稿傾向をAI分析")
    add_username_arg(p)
    p.add_argument("--ai", choices=["gemini", "codex", "claude"], default="gemini", help="使用するAI CLI")
    add_max_flag(p)
    p.set_defaults(func=cmd_analyze)

    # translate
    p = subparsers.add_parser("translate", help="ツイートを翻訳してクロスポスト")
    p.add_argument("text", help="翻訳するテキスト")
    p.add_argument("--lang", default="en", help="翻訳先言語コード (デフォルト: en)")
    p.add_argument("--ai", choices=["gemini", "codex", "claude"], default="gemini", help="使用するAI CLI")
    p.add_argument("--dry-run", action="store_true", help="投稿せずプレビューのみ")
    p.add_argument("--clipboard", action="store_true", help="投稿せずクリップボードにコピー")
    p.set_defaults(func=cmd_translate)

    # trending
    p = subparsers.add_parser("trending", help="キーワードのトレンドをAI分析")
    p.add_argument("query", help="検索キーワード")
    p.add_argument("--ai", choices=["gemini", "codex", "claude"], default="gemini", help="使用するAI CLI")
    add_max_flag(p)
    p.set_defaults(func=cmd_trending)

    # chain
    p = subparsers.add_parser("chain", help="生成→改善→投稿/スケジュールの一気通貫ワークフロー")
    p.add_argument("input", nargs="?", help="記事URL、slug、またはフリーテーマ")
    p.add_argument("--topic", metavar="THEME", help="自由なテーマからツイート生成")
    p.add_argument("--ai", choices=["gemini", "codex", "claude"], default="gemini", help="使用するAI CLI")
    p.add_argument("--tone", choices=list(TONE_PRESETS.keys()), help="ツイートのトーン")
    p.add_argument("--at", metavar="DATETIME", help="スケジュール日時 (例: 2026-04-06T18:00)")
    p.add_argument("--dry-run", action="store_true", help="投稿せずプレビューのみ")
    p.add_argument("--auto", action="store_true", help="自動選択")
    p.add_argument("--force", action="store_true", help="重複チェックスキップ")
    p.set_defaults(func=cmd_chain)

    # feed
    p = subparsers.add_parser("feed", help="タイムライン表示")
    p.add_argument("-t", "--type", choices=["following"], help="following タイムライン")
    add_max_flag(p)
    p.add_argument("--filter", action="store_true", help="ランキングフィルター有効化")
    add_output_flags(p)
    add_compact_flag(p)
    add_output_file_flag(p)
    p.set_defaults(func=cmd_feed)

    # bookmarks
    p = subparsers.add_parser("bookmarks", help="ブックマーク表示")
    add_max_flag(p)
    add_output_flags(p)
    add_compact_flag(p)
    add_output_file_flag(p)
    p.set_defaults(func=cmd_bookmarks)

    # search
    p = subparsers.add_parser("search", help="キーワード検索")
    p.add_argument("query", help="検索キーワード")
    p.add_argument("-t", "--type", choices=["Top", "Latest", "Photos", "Videos"], help="検索タイプ")
    add_max_flag(p)
    add_output_flags(p)
    add_compact_flag(p)
    add_output_file_flag(p)
    p.set_defaults(func=cmd_search)

    # tweet
    p = subparsers.add_parser("tweet", help="ツイート詳細表示")
    p.add_argument("id_or_url", help="ツイートID またはURL")
    add_output_flags(p)
    p.set_defaults(func=cmd_tweet)

    # list
    p = subparsers.add_parser("list", help="リストタイムライン")
    p.add_argument("list_id", help="リストID")
    add_max_flag(p)
    add_output_flags(p)
    p.set_defaults(func=cmd_list)

    # user-posts
    p = subparsers.add_parser("user-posts", help="ユーザーのツイート一覧")
    add_username_arg(p)
    add_max_flag(p)
    add_output_flags(p)
    add_compact_flag(p)
    p.set_defaults(func=cmd_user_posts)

    # likes
    p = subparsers.add_parser("likes", help="ユーザーのいいね一覧")
    add_username_arg(p)
    add_max_flag(p)
    add_output_flags(p)
    p.set_defaults(func=cmd_likes)

    # followers
    p = subparsers.add_parser("followers", help="フォロワー一覧")
    add_username_arg(p)
    add_max_flag(p)
    add_output_flags(p)
    p.set_defaults(func=cmd_followers)

    # following
    p = subparsers.add_parser("following", help="フォロー中一覧")
    add_username_arg(p)
    add_max_flag(p)
    add_output_flags(p)
    p.set_defaults(func=cmd_following)

    # whoami
    p = subparsers.add_parser("whoami", help="認証中のユーザー情報")
    add_output_flags(p)
    p.set_defaults(func=cmd_whoami)

    # status
    p = subparsers.add_parser("status", help="認証状態確認")
    p.add_argument("--yaml", action="store_true", help="YAML形式で出力")
    p.set_defaults(func=cmd_status)

    # user
    p = subparsers.add_parser("user", help="ユーザープロフィール")
    add_username_arg(p)
    add_output_flags(p)
    p.set_defaults(func=cmd_user)

    # post
    p = subparsers.add_parser("post", help="ツイート投稿")
    p.add_argument("text", help="投稿するテキスト")
    p.add_argument("--reply-to", metavar="TWEET_ID", help="返信先ツイートID")
    p.set_defaults(func=cmd_post)

    # reply
    p = subparsers.add_parser("reply", help="返信")
    add_tweet_id_arg(p)
    p.add_argument("text", help="返信テキスト")
    p.set_defaults(func=cmd_reply)

    # quote
    p = subparsers.add_parser("quote", help="引用ツイート")
    add_tweet_id_arg(p)
    p.add_argument("text", help="コメントテキスト")
    p.set_defaults(func=cmd_quote)

    # delete
    p = subparsers.add_parser("delete", help="ツイート削除")
    add_tweet_id_arg(p)
    p.set_defaults(func=cmd_delete)

    # like
    p = subparsers.add_parser("like", help="いいね")
    add_tweet_id_arg(p)
    p.set_defaults(func=cmd_like)

    # unlike
    p = subparsers.add_parser("unlike", help="いいね解除")
    add_tweet_id_arg(p)
    p.set_defaults(func=cmd_unlike)

    # retweet
    p = subparsers.add_parser("retweet", help="リツイート")
    add_tweet_id_arg(p)
    p.set_defaults(func=cmd_retweet)

    # unretweet
    p = subparsers.add_parser("unretweet", help="リツイート解除")
    add_tweet_id_arg(p)
    p.set_defaults(func=cmd_unretweet)

    # bookmark
    p = subparsers.add_parser("bookmark", help="ブックマーク追加")
    add_tweet_id_arg(p)
    p.set_defaults(func=cmd_bookmark)

    # unbookmark
    p = subparsers.add_parser("unbookmark", help="ブックマーク解除")
    add_tweet_id_arg(p)
    p.set_defaults(func=cmd_unbookmark)

    # follow
    p = subparsers.add_parser("follow", help="フォロー")
    add_username_arg(p)
    p.set_defaults(func=cmd_follow)

    # unfollow
    p = subparsers.add_parser("unfollow", help="フォロー解除")
    add_username_arg(p)
    p.set_defaults(func=cmd_unfollow)

    args = parser.parse_args()

    if args.command is None:
        parser.print_help()
        return

    # config 不要なコマンド（SQLiteのみで完結）
    if args.command in CONFIG_FREE_CMDS:
        if not hasattr(args, 'func'):
            parser.print_help()
            return
        args.func(args, {})
        return

    config = load_config()
    validate_config(config, args.command)
    if not hasattr(args, 'func'):
        parser.print_help()
        return
    args.func(args, config)


if __name__ == "__main__":
    main()
