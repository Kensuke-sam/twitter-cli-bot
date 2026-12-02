"""tweet_gen.py のユニットテスト"""
import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock
from datetime import datetime, timedelta

# テスト対象のモジュールをインポート
import tweet_gen


def cli_result(payload, returncode=None):
    """_run_post_command の戻り値 (returncode, stdout, timed_out) を作る"""
    if returncode is None:
        returncode = 0 if payload.get("ok") else 1
    return returncode, json.dumps(payload), False


TWEET_ID = "1234567890123456789"
POSTED = cli_result({"ok": True, "schema_version": "1",
                     "data": {"success": True, "action": "post", "id": TWEET_ID}})
NOT_SENT = cli_result({"ok": False, "schema_version": "1",
                       "error": {"code": "not_authenticated", "message": "Cookie expired"}})
UNKNOWN = cli_result({"ok": False, "schema_version": "1",
                      "error": {"code": "api_error", "message": "Failed to create tweet"}})


class TestParseAiTweets(unittest.TestCase):
    """parse_ai_tweets のテスト"""

    def test_simple_numbered_list(self):
        content = "1. First tweet here\n2. Second tweet here\n3. Third tweet here"
        result = tweet_gen.parse_ai_tweets(content, max_count=5)
        self.assertEqual(len(result), 3)
        self.assertEqual(result[0], "First tweet here")

    def test_japanese_numbered_list(self):
        content = "1、最初のツイートです。これは十分な長さのテスト\n2、次のツイートです。これも十分な長さのテスト\n3、最後のツイートです。これも十分な長さのテスト"
        result = tweet_gen.parse_ai_tweets(content, max_count=5)
        self.assertEqual(len(result), 3)
        self.assertEqual(result[0], "最初のツイートです。これは十分な長さのテスト")

    def test_circled_numbers(self):
        content = "① これは最初のツイートです十分な長さ\n② これは二番目のツイートです十分な長さ"
        result = tweet_gen.parse_ai_tweets(content, max_count=5)
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0], "これは最初のツイートです十分な長さ")

    def test_markdown_headers_filtered(self):
        content = "# Header\n---\nActual tweet content here\n```code```"
        result = tweet_gen.parse_ai_tweets(content, max_count=5)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0], "Actual tweet content here")

    def test_bold_markdown_stripped(self):
        content = "1. **This is bold** tweet content"
        result = tweet_gen.parse_ai_tweets(content, max_count=5)
        self.assertEqual(result[0], "This is bold tweet content")

    def test_short_lines_filtered(self):
        content = "OK\nShort\nThis is a real tweet with enough content"
        result = tweet_gen.parse_ai_tweets(content, max_count=5)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0], "This is a real tweet with enough content")

    def test_max_count_respected(self):
        content = "\n".join([f"Tweet number {i} with enough chars" for i in range(10)])
        result = tweet_gen.parse_ai_tweets(content, max_count=3)
        self.assertEqual(len(result), 3)

    def test_empty_lines_skipped(self):
        content = "\n\nFirst real tweet here\n\n\nSecond real tweet here\n\n"
        result = tweet_gen.parse_ai_tweets(content, max_count=5)
        self.assertEqual(len(result), 2)

    def test_bracket_numbered(self):
        content = "1) First tweet bracket\n2] Second tweet bracket"
        result = tweet_gen.parse_ai_tweets(content, max_count=5)
        self.assertEqual(result[0], "First tweet bracket")
        self.assertEqual(result[1], "Second tweet bracket")

    def test_quotes_stripped(self):
        content = "「日本語のツイートです」"
        result = tweet_gen.parse_ai_tweets(content, max_count=5)
        self.assertEqual(result[0], "日本語のツイートです")

    def test_curly_quotes_stripped(self):
        content = "\u201cThis is a curly quoted tweet\u201d"
        result = tweet_gen.parse_ai_tweets(content, max_count=5)
        self.assertEqual(result[0], "This is a curly quoted tweet")

    def test_double_corner_quotes_stripped(self):
        content = "『二重鉤括弧で囲まれたツイート』"
        result = tweet_gen.parse_ai_tweets(content, max_count=5)
        self.assertEqual(result[0], "二重鉤括弧で囲まれたツイート")

    def test_closing_quote_at_start_not_stripped(self):
        """行頭の閉じ括弧は除去しない"""
        content = "」で始まるツイートは珍しいが残すべき"
        result = tweet_gen.parse_ai_tweets(content, max_count=5)
        self.assertEqual(result[0], "」で始まるツイートは珍しいが残すべき")


class TestExtractTweetId(unittest.TestCase):
    """extract_tweet_id のテスト"""

    def test_status_url(self):
        output = "Posted: https://twitter.com/user/status/1234567890123456789"
        self.assertEqual(tweet_gen.extract_tweet_id(output), "1234567890123456789")

    def test_bare_id(self):
        output = "Tweet ID: 1234567890123456789"
        self.assertEqual(tweet_gen.extract_tweet_id(output), "1234567890123456789")

    def test_no_id(self):
        output = "Success!"
        self.assertIsNone(tweet_gen.extract_tweet_id(output))

    def test_empty_output(self):
        self.assertIsNone(tweet_gen.extract_tweet_id(""))


class TestFormatTweetDisplay(unittest.TestCase):
    """format_tweet_display のテスト"""

    def test_basic_display(self):
        result = tweet_gen.format_tweet_display("Short tweet", 1)
        self.assertIn("[1]", result)
        self.assertIn("11文字", result)
        self.assertNotIn("!280文字超", result)

    def test_over_limit_warning(self):
        long_tweet = "x" * 281
        result = tweet_gen.format_tweet_display(long_tweet, 1)
        self.assertIn("!280文字超", result)

    def test_with_total(self):
        result = tweet_gen.format_tweet_display("Thread tweet", 2, total=5)
        self.assertIn("[2/5]", result)


class TestValidateConfig(unittest.TestCase):
    """validate_config のテスト"""

    def test_history_commands_skip_validation(self):
        # history 系コマンドはバリデーションをスキップする
        for cmd in ("history", "history-clear", "stats"):
            tweet_gen.validate_config({}, cmd)  # エラーなく通る

    def test_missing_twitter_cli_path(self):
        with self.assertRaises(SystemExit):
            tweet_gen.validate_config({}, "feed")

    def test_empty_twitter_cli_path(self):
        with self.assertRaises(SystemExit):
            tweet_gen.validate_config({"twitter_cli_path": "  "}, "feed")

    def test_nonexistent_twitter_cli_path(self):
        with self.assertRaises(SystemExit):
            tweet_gen.validate_config(
                {"twitter_cli_path": "/nonexistent/path"}, "feed"
            )

    def warnings_for(self, template, command="generate"):
        config = {"twitter_cli_path": tempfile.gettempdir(), "prompt_template": template}
        with patch('builtins.print') as mock_print:
            tweet_gen.validate_config(config, command)
        return [c.args[0] for c in mock_print.call_args_list if c.args[0].startswith("Warning:")]

    def test_warns_when_prompt_template_has_no_url(self):
        for cmd in ("generate", "generate-batch", "chain"):
            warnings = self.warnings_for("「{title}」を紹介するツイートを5つ", cmd)
            self.assertEqual(len(warnings), 1, cmd)
            self.assertIn("{url}", warnings[0])

    def test_no_warning_when_prompt_template_has_url(self):
        self.assertEqual(self.warnings_for("{title} {url} を紹介するツイートを5つ"), [])

    def test_no_warning_without_prompt_template(self):
        config = {"twitter_cli_path": tempfile.gettempdir()}
        with patch('builtins.print') as mock_print:
            tweet_gen.validate_config(config, "generate")
        mock_print.assert_not_called()

    def test_thread_does_not_use_prompt_template(self):
        self.assertEqual(self.warnings_for("{title} だけ", "generate-thread"), [])


class TestDatabase(unittest.TestCase):
    """SQLite 履歴機能のテスト"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.db_path = Path(self.tmp) / "test_history.db"
        self.patcher = patch.object(tweet_gen, 'get_db_path', return_value=self.db_path)
        self.patcher.start()

    def tearDown(self):
        self.patcher.stop()
        if self.db_path.exists():
            self.db_path.unlink()
        os.rmdir(self.tmp)

    def test_save_and_find_duplicate(self):
        tweet_gen.save_post("test tweet", article_url="https://example.com/post1")
        dup = tweet_gen.find_duplicate("https://example.com/post1")
        self.assertIsNotNone(dup)
        self.assertEqual(dup[1], "test tweet")

    def test_no_duplicate_for_different_url(self):
        tweet_gen.save_post("test tweet", article_url="https://example.com/post1")
        dup = tweet_gen.find_duplicate("https://example.com/post2")
        self.assertIsNone(dup)

    def test_find_duplicate_none_url(self):
        self.assertIsNone(tweet_gen.find_duplicate(None))

    def test_find_duplicate_empty_url(self):
        self.assertIsNone(tweet_gen.find_duplicate(""))

    def test_get_posted_urls(self):
        tweet_gen.save_post("tweet1", article_url="https://example.com/a")
        tweet_gen.save_post("tweet2", article_url="https://example.com/b")
        tweet_gen.save_post("tweet3", article_url=None)
        urls = tweet_gen.get_posted_urls()
        self.assertEqual(urls, {"https://example.com/a", "https://example.com/b"})

    def test_save_post_with_tone_and_thread(self):
        tweet_gen.save_post("thread tweet", tone="casual", is_thread=True)
        db = tweet_gen.init_db()
        row = db.execute("SELECT tone, is_thread FROM posts").fetchone()
        db.close()
        self.assertEqual(row[0], "casual")
        self.assertEqual(row[1], 1)


class TestTonePresets(unittest.TestCase):
    """トーンプリセットのテスト"""

    def test_all_tones_defined(self):
        expected = {"professional", "casual", "provocative", "technical", "humorous"}
        self.assertEqual(set(tweet_gen.TONE_PRESETS.keys()), expected)

    def test_tones_are_nonempty_strings(self):
        for name, desc in tweet_gen.TONE_PRESETS.items():
            self.assertIsInstance(desc, str, f"Tone '{name}' is not a string")
            self.assertTrue(len(desc) > 0, f"Tone '{name}' is empty")


class TestResolvePostData(unittest.TestCase):
    """resolve_post_data のテスト"""

    def test_url_input(self):
        args = MagicMock(input="https://example.com/article", topic=None, auto=False, force=False)
        result = tweet_gen.resolve_post_data(args, {})
        self.assertEqual(result["url"], "https://example.com/article")

    def test_topic_flag(self):
        args = MagicMock(input=None, topic="AI and ML", auto=False, force=False)
        result = tweet_gen.resolve_post_data(args, {})
        self.assertEqual(result["topic"], "AI and ML")

    def test_freeform_text_without_posts_file(self):
        args = MagicMock(input="some random topic", topic=None, auto=False, force=False)
        result = tweet_gen.resolve_post_data(args, {})
        self.assertEqual(result["topic"], "some random topic")


class TestCopyToClipboard(unittest.TestCase):
    """copy_to_clipboard のテスト"""

    @patch('tweet_gen.platform')
    @patch('tweet_gen.subprocess')
    def test_macos_pbcopy(self, mock_subprocess, mock_platform):
        mock_platform.system.return_value = "Darwin"
        result = tweet_gen.copy_to_clipboard("test text")
        self.assertTrue(result)
        mock_subprocess.run.assert_called_once()
        call_args = mock_subprocess.run.call_args
        self.assertEqual(call_args[0][0], ["pbcopy"])

    @patch('tweet_gen.platform')
    @patch('tweet_gen.subprocess')
    def test_linux_xclip(self, mock_subprocess, mock_platform):
        mock_platform.system.return_value = "Linux"
        result = tweet_gen.copy_to_clipboard("test text")
        self.assertTrue(result)

    @patch('tweet_gen.platform')
    def test_unsupported_os(self, mock_platform):
        mock_platform.system.return_value = "Windows"
        result = tweet_gen.copy_to_clipboard("test text")
        self.assertFalse(result)


class TestScheduleQueue(unittest.TestCase):
    """スケジュールキュー機能のテスト"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.db_path = Path(self.tmp) / "test_history.db"
        self.patcher = patch.object(tweet_gen, 'get_db_path', return_value=self.db_path)
        self.patcher.start()

    def tearDown(self):
        self.patcher.stop()
        if self.db_path.exists():
            self.db_path.unlink()
        os.rmdir(self.tmp)

    def test_init_queue_db_creates_table(self):
        db = tweet_gen.init_queue_db()
        tables = db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
            (tweet_gen.QUEUE_TABLE,)
        ).fetchone()
        db.close()
        self.assertIsNotNone(tables)

    def test_schedule_add_and_list(self):
        args = MagicMock(text="Test scheduled tweet", at="2026-04-06T18:00")
        tweet_gen.cmd_schedule_add(args, {})

        db = tweet_gen.init_queue_db()
        rows = db.execute(f"SELECT tweet_text, status FROM {tweet_gen.QUEUE_TABLE}").fetchall()
        db.close()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][0], "Test scheduled tweet")
        self.assertEqual(rows[0][1], "pending")

    def test_schedule_add_invalid_datetime(self):
        args = MagicMock(text="Test", at="not-a-date")
        with self.assertRaises(SystemExit):
            tweet_gen.cmd_schedule_add(args, {})

    def test_schedule_remove(self):
        args_add = MagicMock(text="To be removed", at="2026-04-06T18:00")
        tweet_gen.cmd_schedule_add(args_add, {})

        db = tweet_gen.init_queue_db()
        row = db.execute(f"SELECT id FROM {tweet_gen.QUEUE_TABLE}").fetchone()
        db.close()

        args_remove = MagicMock(id=row[0])
        tweet_gen.cmd_schedule_remove(args_remove, {})

        db = tweet_gen.init_queue_db()
        remaining = db.execute(f"SELECT id FROM {tweet_gen.QUEUE_TABLE}").fetchall()
        db.close()
        self.assertEqual(len(remaining), 0)


class TestValidateConfigNewCommands(unittest.TestCase):
    """新コマンドの validate_config テスト"""

    def test_schedule_commands_skip_validation(self):
        for cmd in ("schedule-add", "schedule-list", "schedule-remove"):
            tweet_gen.validate_config({}, cmd)  # エラーなく通る

    def test_draft_commands_skip_validation(self):
        for cmd in ("draft-save", "draft-list", "draft-edit", "draft-delete"):
            tweet_gen.validate_config({}, cmd)  # エラーなく通る


class TestDrafts(unittest.TestCase):
    """下書き機能のテスト"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.db_path = Path(self.tmp) / "test_history.db"
        self.patcher = patch.object(tweet_gen, 'get_db_path', return_value=self.db_path)
        self.patcher.start()

    def tearDown(self):
        self.patcher.stop()
        if self.db_path.exists():
            self.db_path.unlink()
        os.rmdir(self.tmp)

    def test_init_drafts_db_creates_table(self):
        db = tweet_gen.init_drafts_db()
        tables = db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
            (tweet_gen.DRAFTS_TABLE,)
        ).fetchone()
        db.close()
        self.assertIsNotNone(tables)

    def test_draft_save_and_list(self):
        args = MagicMock(text="My draft tweet", tone="casual")
        tweet_gen.cmd_draft_save(args, {})

        db = tweet_gen.init_drafts_db()
        rows = db.execute(f"SELECT text, tone FROM {tweet_gen.DRAFTS_TABLE}").fetchall()
        db.close()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][0], "My draft tweet")
        self.assertEqual(rows[0][1], "casual")

    def test_draft_delete(self):
        args_save = MagicMock(text="To be deleted", tone=None)
        tweet_gen.cmd_draft_save(args_save, {})

        db = tweet_gen.init_drafts_db()
        row = db.execute(f"SELECT id FROM {tweet_gen.DRAFTS_TABLE}").fetchone()
        db.close()

        args_del = MagicMock(id=row[0])
        tweet_gen.cmd_draft_delete(args_del, {})

        db = tweet_gen.init_drafts_db()
        remaining = db.execute(f"SELECT id FROM {tweet_gen.DRAFTS_TABLE}").fetchall()
        db.close()
        self.assertEqual(len(remaining), 0)


class TestBuildTwitterArgs(unittest.TestCase):
    """_build_twitter_args ヘルパーのテスト"""

    def test_basic_command(self):
        args = MagicMock(compact=False, type=None, max=None, filter=False,
                         yaml=False, json=False, output=None)
        result = tweet_gen._build_twitter_args(args, "feed")
        self.assertEqual(result, ["feed"])

    def test_with_all_flags(self):
        args = MagicMock(compact=True, type="following", max=30, filter=True,
                         yaml=False, json=True, output="out.json")
        result = tweet_gen._build_twitter_args(args, "feed")
        self.assertIn("-c", result)
        self.assertIn("--json", result)
        self.assertIn("--max", result)
        self.assertIn("-o", result)

    def test_with_positional(self):
        args = MagicMock(compact=False, type=None, max=None, filter=False,
                         yaml=False, json=False, output=None)
        result = tweet_gen._build_twitter_args(args, "search", ["rust"])
        self.assertEqual(result, ["search", "rust"])


class TestScheduleRun(unittest.TestCase):
    """cmd_schedule_run のテスト"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.db_path = Path(self.tmp) / "test_history.db"
        self.patcher = patch.object(tweet_gen, 'get_db_path', return_value=self.db_path)
        self.patcher.start()

    def tearDown(self):
        self.patcher.stop()
        if self.db_path.exists():
            self.db_path.unlink()
        os.rmdir(self.tmp)

    def test_run_posts_due_tweets(self):
        """予約時刻を過ぎたツイートが投稿される"""
        # 過去の日時で予約を追加
        args_add = MagicMock(text="Past tweet", at="2020-01-01T00:00")
        tweet_gen.cmd_schedule_add(args_add, {})

        with patch.object(tweet_gen, '_run_post_command', return_value=POSTED) as mock_run:
            args_run = MagicMock(dry_run=False)
            tweet_gen.cmd_schedule_run(args_run, {"twitter_cli_path": "/tmp"})
            mock_run.assert_called_once()

        # ステータスが posted に更新されたことを確認
        db = tweet_gen.init_queue_db()
        row = db.execute(
            f"SELECT status FROM {tweet_gen.QUEUE_TABLE}"
        ).fetchone()
        db.close()
        self.assertEqual(row[0], "posted")

    def test_run_dry_run_does_not_post(self):
        """dry-run では投稿されない"""
        args_add = MagicMock(text="Dry run tweet", at="2020-01-01T00:00")
        tweet_gen.cmd_schedule_add(args_add, {})

        with patch.object(tweet_gen, '_run_post_command') as mock_run:
            args_run = MagicMock(dry_run=True)
            tweet_gen.cmd_schedule_run(args_run, {"twitter_cli_path": "/tmp"})
            mock_run.assert_not_called()

        # ステータスが pending のまま
        db = tweet_gen.init_queue_db()
        row = db.execute(
            f"SELECT status FROM {tweet_gen.QUEUE_TABLE}"
        ).fetchone()
        db.close()
        self.assertEqual(row[0], "pending")

    def test_run_skips_future_tweets(self):
        """未来の予約はスキップされる"""
        args_add = MagicMock(text="Future tweet", at="2099-12-31T23:59")
        tweet_gen.cmd_schedule_add(args_add, {})

        with patch.object(tweet_gen, '_run_post_command') as mock_run:
            args_run = MagicMock(dry_run=False)
            tweet_gen.cmd_schedule_run(args_run, {"twitter_cli_path": "/tmp"})
            mock_run.assert_not_called()

    def test_run_empty_queue(self):
        """キューが空の場合でもエラーにならない"""
        args_run = MagicMock(dry_run=False)
        tweet_gen.cmd_schedule_run(args_run, {})  # エラーなく通る

    def test_run_failure_keeps_pending(self):
        """投稿失敗時に status が pending のまま残る"""
        args_add = MagicMock(text="Fail tweet", at="2020-01-01T00:00")
        tweet_gen.cmd_schedule_add(args_add, {})

        with patch.object(tweet_gen, '_run_post_command', return_value=NOT_SENT):
            args_run = MagicMock(dry_run=False)
            tweet_gen.cmd_schedule_run(args_run, {"twitter_cli_path": "/tmp"})

        db = tweet_gen.init_queue_db()
        row = db.execute(
            f"SELECT status FROM {tweet_gen.QUEUE_TABLE}"
        ).fetchone()
        db.close()
        self.assertEqual(row[0], "pending")


class TestDraftEditAndPost(unittest.TestCase):
    """cmd_draft_edit / cmd_draft_post のテスト"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.db_path = Path(self.tmp) / "test_history.db"
        self.patcher = patch.object(tweet_gen, 'get_db_path', return_value=self.db_path)
        self.patcher.start()

    def tearDown(self):
        self.patcher.stop()
        if self.db_path.exists():
            self.db_path.unlink()
        os.rmdir(self.tmp)

    def test_draft_edit_updates_text(self):
        """下書き編集でテキストが更新される"""
        args_save = MagicMock(text="Original draft", tone=None)
        tweet_gen.cmd_draft_save(args_save, {})

        db = tweet_gen.init_drafts_db()
        row = db.execute(f"SELECT id FROM {tweet_gen.DRAFTS_TABLE}").fetchone()
        db.close()

        with patch.object(tweet_gen, 'edit_tweet', return_value="Edited draft"):
            args_edit = MagicMock(id=row[0])
            tweet_gen.cmd_draft_edit(args_edit, {})

        db = tweet_gen.init_drafts_db()
        updated = db.execute(f"SELECT text FROM {tweet_gen.DRAFTS_TABLE} WHERE id = ?", (row[0],)).fetchone()
        db.close()
        self.assertEqual(updated[0], "Edited draft")

    def test_draft_edit_nonexistent_id(self):
        """存在しない ID を指定してもエラーにならない"""
        args_edit = MagicMock(id=9999)
        tweet_gen.cmd_draft_edit(args_edit, {})  # エラーなく通る

    def test_draft_post_removes_draft(self):
        """投稿後に下書きが削除される"""
        args_save = MagicMock(text="Post me", tone=None)
        tweet_gen.cmd_draft_save(args_save, {})

        db = tweet_gen.init_drafts_db()
        row = db.execute(f"SELECT id FROM {tweet_gen.DRAFTS_TABLE}").fetchone()
        db.close()

        with patch.object(tweet_gen, '_run_post_command', return_value=POSTED), \
             patch('builtins.input', return_value='y'):
            args_post = MagicMock(id=row[0], dry_run=False)
            tweet_gen.cmd_draft_post(args_post, {"twitter_cli_path": "/tmp"})

        db = tweet_gen.init_drafts_db()
        remaining = db.execute(f"SELECT id FROM {tweet_gen.DRAFTS_TABLE}").fetchall()
        db.close()
        self.assertEqual(len(remaining), 0)

    def test_draft_post_dry_run_keeps_draft(self):
        """dry-run では下書きが残る"""
        args_save = MagicMock(text="Keep me", tone=None)
        tweet_gen.cmd_draft_save(args_save, {})

        db = tweet_gen.init_drafts_db()
        row = db.execute(f"SELECT id FROM {tweet_gen.DRAFTS_TABLE}").fetchone()
        db.close()

        args_post = MagicMock(id=row[0], dry_run=True)
        tweet_gen.cmd_draft_post(args_post, {})

        db = tweet_gen.init_drafts_db()
        remaining = db.execute(f"SELECT id FROM {tweet_gen.DRAFTS_TABLE}").fetchall()
        db.close()
        self.assertEqual(len(remaining), 1)

    def test_draft_post_failure_keeps_draft(self):
        """投稿失敗時に下書きが保持される"""
        args_save = MagicMock(text="Fail post", tone=None)
        tweet_gen.cmd_draft_save(args_save, {})

        db = tweet_gen.init_drafts_db()
        row = db.execute(f"SELECT id FROM {tweet_gen.DRAFTS_TABLE}").fetchone()
        db.close()

        with patch.object(tweet_gen, '_run_post_command', return_value=NOT_SENT), \
             patch('builtins.input', return_value='y'):
            args_post = MagicMock(id=row[0], dry_run=False)
            tweet_gen.cmd_draft_post(args_post, {"twitter_cli_path": "/tmp"})

        db = tweet_gen.init_drafts_db()
        remaining = db.execute(f"SELECT id FROM {tweet_gen.DRAFTS_TABLE}").fetchall()
        db.close()
        self.assertEqual(len(remaining), 1)


class TestEditTweet(unittest.TestCase):
    """edit_tweet のテスト"""

    @patch.dict(os.environ, {"EDITOR": "", "VISUAL": ""}, clear=False)
    def test_fallback_empty_input_keeps_original(self):
        """EDITOR 未設定 + 空入力で元のテキストが返る"""
        with patch('builtins.input', return_value=''):
            result = tweet_gen.edit_tweet("original text")
        self.assertEqual(result, "original text")

    @patch.dict(os.environ, {"EDITOR": "", "VISUAL": ""}, clear=False)
    def test_fallback_new_input_replaces(self):
        """EDITOR 未設定 + 入力ありで新しいテキストが返る"""
        with patch('builtins.input', return_value='new text'):
            result = tweet_gen.edit_tweet("original text")
        self.assertEqual(result, "new text")


class TestCmdHistory(unittest.TestCase):
    """cmd_history のテスト"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.db_path = Path(self.tmp) / "test_history.db"
        self.patcher = patch.object(tweet_gen, 'get_db_path', return_value=self.db_path)
        self.patcher.start()

    def tearDown(self):
        self.patcher.stop()
        # JSON エクスポートテストで export.json が生成されるため、
        # db ファイルだけでなく tmp 内の全ファイルを削除する
        for f in Path(self.tmp).iterdir():
            f.unlink()
        os.rmdir(self.tmp)

    def test_history_empty(self):
        """履歴なしの場合"""
        args = MagicMock(max=20, json=False, output=None)
        tweet_gen.cmd_history(args, {})  # エラーなく通る

    def test_history_json_export(self):
        """JSON エクスポートが正しく動作する"""
        tweet_gen.save_post("test tweet 1", article_url="https://example.com/a")
        tweet_gen.save_post("test tweet 2", tone="casual")

        out_file = Path(self.tmp) / "export.json"
        args = MagicMock(max=20, json=True, output=str(out_file))
        tweet_gen.cmd_history(args, {})

        self.assertTrue(out_file.exists())
        data = json.loads(out_file.read_text(encoding="utf-8"))
        self.assertEqual(len(data), 2)
        # 最新が先頭（DESC）
        self.assertEqual(data[0]["text"], "test tweet 2")
        self.assertEqual(data[0]["tone"], "casual")

    def test_history_respects_max(self):
        """--max が反映される"""
        for i in range(5):
            tweet_gen.save_post(f"tweet {i}")

        out_file = Path(self.tmp) / "export.json"
        args = MagicMock(max=2, json=True, output=str(out_file))
        tweet_gen.cmd_history(args, {})

        data = json.loads(out_file.read_text(encoding="utf-8"))
        self.assertEqual(len(data), 2)


class TestCmdStats(unittest.TestCase):
    """cmd_stats のテスト"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.db_path = Path(self.tmp) / "test_history.db"
        self.patcher = patch.object(tweet_gen, 'get_db_path', return_value=self.db_path)
        self.patcher.start()

    def tearDown(self):
        self.patcher.stop()
        if self.db_path.exists():
            self.db_path.unlink()
        os.rmdir(self.tmp)

    def test_stats_empty(self):
        """履歴なしの場合"""
        args = MagicMock()
        tweet_gen.cmd_stats(args, {})  # エラーなく通る

    def test_stats_with_data(self):
        """データがある場合の統計表示"""
        tweet_gen.save_post("single tweet", article_url="https://example.com/a", tone="casual")
        tweet_gen.save_post("thread tweet", tone="professional", is_thread=True)
        tweet_gen.save_post("free tweet")

        args = MagicMock()
        # 例外が出ずに完了することを検証
        tweet_gen.cmd_stats(args, {})


class TestCmdHistoryClear(unittest.TestCase):
    """cmd_history_clear のテスト"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.db_path = Path(self.tmp) / "test_history.db"
        self.patcher = patch.object(tweet_gen, 'get_db_path', return_value=self.db_path)
        self.patcher.start()

    def tearDown(self):
        self.patcher.stop()
        if self.db_path.exists():
            self.db_path.unlink()
        os.rmdir(self.tmp)

    def test_clear_empty_history(self):
        """履歴なしで clear してもエラーにならない"""
        args = MagicMock()
        tweet_gen.cmd_history_clear(args, {})

    def test_clear_with_confirmation(self):
        """確認 'y' で履歴が削除される"""
        tweet_gen.save_post("to be deleted")
        tweet_gen.save_post("also deleted")

        with patch('builtins.input', return_value='y'):
            args = MagicMock()
            tweet_gen.cmd_history_clear(args, {})

        db = tweet_gen.init_db()
        count = db.execute("SELECT COUNT(*) FROM posts").fetchone()[0]
        db.close()
        self.assertEqual(count, 0)

    def test_clear_cancelled(self):
        """確認 'n' で履歴が残る"""
        tweet_gen.save_post("should remain")

        with patch('builtins.input', return_value='n'):
            args = MagicMock()
            tweet_gen.cmd_history_clear(args, {})

        db = tweet_gen.init_db()
        count = db.execute("SELECT COUNT(*) FROM posts").fetchone()[0]
        db.close()
        self.assertEqual(count, 1)


class TempDbTestCase(unittest.TestCase):
    """一時 SQLite を使うテストの共通処理"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.db_path = Path(self.tmp) / "test_history.db"
        self.patcher = patch.object(tweet_gen, 'get_db_path', return_value=self.db_path)
        self.patcher.start()

    def tearDown(self):
        self.patcher.stop()
        if self.db_path.exists():
            self.db_path.unlink()
        os.rmdir(self.tmp)

    def attempts(self):
        db = tweet_gen.init_attempts_db()
        rows = db.execute(
            f"SELECT id, state, tweet_id, error_code, article_url, ref FROM {tweet_gen.ATTEMPTS_TABLE} ORDER BY id"
        ).fetchall()
        db.close()
        return rows

    def history_count(self):
        db = tweet_gen.init_db()
        count = db.execute("SELECT COUNT(*) FROM posts").fetchone()[0]
        db.close()
        return count


CONFIG = {"twitter_cli_path": "/tmp"}


class TestWeightedLength(unittest.TestCase):
    """weighted_length / find_urls のテスト"""

    def test_ascii_counts_one(self):
        self.assertEqual(tweet_gen.weighted_length("hello"), 5)

    def test_japanese_counts_two(self):
        self.assertEqual(tweet_gen.weighted_length("あ" * 140), 280)
        self.assertEqual(tweet_gen.weighted_length("あ" * 141), 282)

    def test_url_counts_23(self):
        url = "https://example.com/" + "a" * 80
        self.assertEqual(tweet_gen.weighted_length(f"見て {url}"), 4 + 1 + 23)

    def test_japanese_right_after_url_is_not_part_of_url(self):
        text = "https://example.com/aです"
        self.assertEqual(tweet_gen.find_urls(text), ["https://example.com/a"])
        self.assertEqual(tweet_gen.weighted_length(text), 23 + 4)

    def test_trailing_punctuation_excluded(self):
        self.assertEqual(tweet_gen.find_urls("see https://example.com/x."), ["https://example.com/x"])

    def test_bare_domain_counts_as_url(self):
        self.assertEqual(tweet_gen.find_urls("詳しくは example.com/post で"), ["example.com/post"])
        self.assertEqual(tweet_gen.weighted_length("x.com"), 23)

    def test_url_boundaries_match_twitter_text(self):
        # 日本語の直後は URL、英数字の直後やメールアドレスは URL ではない（twitter-text 3.1.0 と照合済み）
        self.assertEqual(tweet_gen.find_urls("こちらhttps://example.com/x"), ["https://example.com/x"])
        self.assertEqual(tweet_gen.find_urls("6https://example.com/x"), [])
        self.assertEqual(tweet_gen.find_urls("メール a@example.com です"), [])
        self.assertEqual(tweet_gen.weighted_length("メール a@example.com です"), 25)


class TestClassifyPostResult(unittest.TestCase):
    """classify_post_result のテスト"""

    def test_ok_with_id_is_posted(self):
        self.assertEqual(tweet_gen.classify_post_result(*POSTED), ("posted", TWEET_ID, None))

    def test_ok_without_id_is_unknown(self):
        result = cli_result({"ok": True, "data": {"success": True, "id": ""}})
        self.assertEqual(tweet_gen.classify_post_result(*result)[0], "unknown")

    def test_ok_with_nonzero_exit_is_unknown(self):
        result = cli_result({"ok": True, "data": {"id": TWEET_ID}}, returncode=1)
        self.assertEqual(tweet_gen.classify_post_result(*result)[0], "unknown")

    def test_not_sent_codes_are_failed(self):
        for code in ("not_authenticated", "invalid_input", "rate_limited"):
            result = cli_result({"ok": False, "error": {"code": code, "message": "x"}})
            self.assertEqual(tweet_gen.classify_post_result(*result), ("failed", None, code))

    def test_other_errors_are_unknown(self):
        self.assertEqual(tweet_gen.classify_post_result(*UNKNOWN), ("unknown", None, "api_error"))

    def test_timeout_is_unknown(self):
        self.assertEqual(tweet_gen.classify_post_result(None, "", True), ("unknown", None, "timeout"))

    def test_json_with_noise_before_it(self):
        returncode, output, timed_out = POSTED
        self.assertEqual(
            tweet_gen.classify_post_result(returncode, "Getting cookies...\n" + output, timed_out)[0],
            "posted"
        )

    def test_plain_text_with_status_url_is_posted(self):
        output = "Tweet posted!\nhttps://x.com/i/status/1234567890123456789\n"
        self.assertEqual(tweet_gen.classify_post_result(0, output)[0], "posted")

    def test_plain_text_failure_is_unknown(self):
        self.assertEqual(tweet_gen.classify_post_result(1, "Traceback ...")[0], "unknown")


class TestPostCliArgs(unittest.TestCase):
    def test_post(self):
        self.assertEqual(tweet_gen._post_cli_args("post", "hi"), ["post", "--json", "hi"])

    def test_post_reply_to(self):
        self.assertEqual(tweet_gen._post_cli_args("post", "hi", "99"),
                         ["post", "--json", "hi", "--reply-to", "99"])

    def test_reply_and_quote(self):
        self.assertEqual(tweet_gen._post_cli_args("reply", "hi", "99"), ["reply", "--json", "99", "hi"])
        self.assertEqual(tweet_gen._post_cli_args("quote", "hi", "99"), ["quote", "--json", "99", "hi"])


class TestPublish(TempDbTestCase):
    """publish（送信前の記録・結果の分類・再送の抑止）のテスト"""

    def test_posted_saves_history_and_attempt(self):
        with patch.object(tweet_gen, '_run_post_command', return_value=POSTED) as mock_run:
            result = tweet_gen.publish(CONFIG, "Hello https://example.com/a", article_url="https://example.com/a")
        mock_run.assert_called_once_with(CONFIG, ["post", "--json", "Hello https://example.com/a"])
        self.assertEqual(result["state"], "posted")
        self.assertEqual(result["tweet_id"], TWEET_ID)
        self.assertEqual(self.history_count(), 1)
        self.assertEqual(self.attempts()[0][1:3], ("posted", TWEET_ID))

    def test_failed_allows_retry(self):
        with patch.object(tweet_gen, '_run_post_command', return_value=NOT_SENT):
            first = tweet_gen.publish(CONFIG, "Retry me")
        self.assertEqual(first["state"], "failed")
        self.assertEqual(self.history_count(), 0)
        with patch.object(tweet_gen, '_run_post_command', return_value=POSTED) as mock_run:
            second = tweet_gen.publish(CONFIG, "Retry me")
        mock_run.assert_called_once()
        self.assertEqual(second["state"], "posted")

    def test_unknown_blocks_same_text(self):
        with patch.object(tweet_gen, '_run_post_command', return_value=UNKNOWN):
            first = tweet_gen.publish(CONFIG, "Maybe sent")
        self.assertEqual(first["state"], "unknown")
        self.assertEqual(self.history_count(), 0)
        with patch.object(tweet_gen, '_run_post_command') as mock_run:
            second = tweet_gen.publish(CONFIG, "Maybe sent")
        mock_run.assert_not_called()
        self.assertEqual(second["state"], "blocked")
        self.assertEqual(second["reason"], "previous_unknown")
        self.assertEqual(second["attempt_id"], first["attempt_id"])

    def test_unknown_blocks_other_text_for_same_article(self):
        url = "https://example.com/post"
        with patch.object(tweet_gen, '_run_post_command', return_value=UNKNOWN):
            tweet_gen.publish(CONFIG, f"Draft A for the article {url}", article_url=url)
        with patch.object(tweet_gen, '_run_post_command') as mock_run:
            second = tweet_gen.publish(CONFIG, f"Totally different draft B {url}", article_url=url)
        mock_run.assert_not_called()
        self.assertEqual(second["reason"], "article_unknown")

    def test_unknown_article_is_skipped_by_auto_selection(self):
        url = "https://example.com/post"
        with patch.object(tweet_gen, '_run_post_command', return_value=UNKNOWN):
            tweet_gen.publish(CONFIG, f"Draft A {url}", article_url=url)
        self.assertIn(url, tweet_gen.get_posted_urls())

    def test_already_posted_text_is_blocked(self):
        with patch.object(tweet_gen, '_run_post_command', return_value=POSTED):
            tweet_gen.publish(CONFIG, "Only once")
        with patch.object(tweet_gen, '_run_post_command') as mock_run:
            second = tweet_gen.publish(CONFIG, "Only once")
        mock_run.assert_not_called()
        self.assertEqual(second["reason"], "already_posted")

    def test_same_text_to_different_reply_target_is_allowed(self):
        with patch.object(tweet_gen, '_run_post_command', return_value=POSTED):
            tweet_gen.publish(CONFIG, "Thanks!", action="reply", target_id="111")
        with patch.object(tweet_gen, '_run_post_command', return_value=POSTED) as mock_run:
            second = tweet_gen.publish(CONFIG, "Thanks!", action="reply", target_id="222")
        mock_run.assert_called_once_with(CONFIG, ["reply", "--json", "222", "Thanks!"])
        self.assertEqual(second["state"], "posted")

    def test_post_reply_to_and_reply_are_the_same_post(self):
        with patch.object(tweet_gen, '_run_post_command', return_value=UNKNOWN):
            tweet_gen.publish(CONFIG, "Thanks!", target_id="111")
        with patch.object(tweet_gen, '_run_post_command') as mock_run:
            second = tweet_gen.publish(CONFIG, "Thanks!", action="reply", target_id="111")
        mock_run.assert_not_called()
        self.assertEqual(second["reason"], "previous_unknown")

    def test_posted_state_and_history_are_saved_together(self):
        """履歴に書けなければ posted にもならず、記事は結果未確認として止まる"""
        url = "https://example.com/post"
        db = tweet_gen.init_attempts_db()
        db.execute("CREATE TRIGGER fail_insert BEFORE INSERT ON posts BEGIN SELECT RAISE(ABORT, 'disk'); END")
        db.commit()
        db.close()
        with patch.object(tweet_gen, '_run_post_command', return_value=POSTED):
            with self.assertRaises(sqlite3.IntegrityError):
                tweet_gen.publish(CONFIG, f"Draft A {url}", article_url=url)
        self.assertEqual(self.attempts()[0][1], "sending")
        self.assertIn(url, tweet_gen.get_posted_urls())

    def test_too_long_is_blocked_before_sending(self):
        with patch.object(tweet_gen, '_run_post_command') as mock_run:
            result = tweet_gen.publish(CONFIG, "あ" * 141)
        mock_run.assert_not_called()
        self.assertEqual(result["reason"], "too_long")
        self.assertEqual(self.attempts(), [])

    def test_crash_during_send_leaves_attempt_unresolved(self):
        with patch.object(tweet_gen, '_run_post_command', side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                tweet_gen.publish(CONFIG, "Interrupted")
        self.assertEqual(self.attempts()[0][1], "sending")
        with patch.object(tweet_gen, '_run_post_command') as mock_run:
            again = tweet_gen.publish(CONFIG, "Interrupted")
        mock_run.assert_not_called()
        self.assertEqual(again["reason"], "previous_unknown")

    def test_concurrent_attempt_is_blocked(self):
        """別プロセスが送信中（sending を記録済み）なら、同じ投稿は送らない"""
        fp = tweet_gen.post_fingerprint("post", "Cron overlap")
        tweet_gen._begin_attempt(fp, "post", "Cron overlap", None, None, None, False, None)
        with patch.object(tweet_gen, '_run_post_command') as mock_run:
            result = tweet_gen.publish(CONFIG, "Cron overlap")
        mock_run.assert_not_called()
        self.assertEqual(result["reason"], "previous_unknown")

    def test_missing_uv_is_failed(self):
        with patch.object(tweet_gen, '_run_post_command', side_effect=FileNotFoundError):
            result = tweet_gen.publish(CONFIG, "No uv")
        self.assertEqual(result["state"], "failed")
        self.assertEqual(self.attempts()[0][1:4], ("failed", None, "uv_missing"))


class TestMissingLink(TempDbTestCase):
    """記事のリンクが無い案を送らないことのテスト"""

    URL = "https://example.com/blog/post-1"
    POST_DATA = {"url": URL, "title": "T"}
    WITH_LINK = "要点をまとめました https://example.com/blog/post-1"
    NO_LINK = "要点をまとめました"

    def test_has_article_link(self):
        self.assertTrue(tweet_gen.has_article_link(self.WITH_LINK, self.URL))
        self.assertTrue(tweet_gen.has_article_link("詳しくは example.com/blog/post-1/ で", self.URL))
        self.assertFalse(tweet_gen.has_article_link(self.NO_LINK, self.URL))
        self.assertFalse(tweet_gen.has_article_link("https://example.com/blog/post-10", self.URL))

    def test_publish_blocks_draft_without_link(self):
        with patch.object(tweet_gen, '_run_post_command') as mock_run:
            result = tweet_gen.publish(CONFIG, self.NO_LINK, article_url=self.URL)
        mock_run.assert_not_called()
        self.assertEqual(result["reason"], "missing_link")
        self.assertEqual(self.attempts(), [])

    def test_publish_without_article_url_is_not_checked(self):
        with patch.object(tweet_gen, '_run_post_command', return_value=POSTED) as mock_run:
            tweet_gen.publish(CONFIG, self.NO_LINK)
        mock_run.assert_called_once()

    def generate(self, drafts, inputs=None, auto=True):
        args = MagicMock(auto=auto, force=True, dry_run=False, clipboard=False, tone=None, ai="claude")
        with patch.object(tweet_gen, 'resolve_post_data', return_value=dict(self.POST_DATA)), \
                patch.object(tweet_gen, 'generate_tweets_with_cli', return_value=list(drafts)), \
                patch.object(tweet_gen, '_run_post_command', return_value=POSTED) as mock_run, \
                patch('builtins.input', side_effect=inputs or []):
            tweet_gen.cmd_generate(args, CONFIG)
        return mock_run

    def test_auto_picks_only_drafts_with_link(self):
        mock_run = self.generate([self.NO_LINK, self.WITH_LINK, "別の案"])
        mock_run.assert_called_once_with(CONFIG, ["post", "--json", self.WITH_LINK])

    def test_auto_posts_nothing_when_no_draft_has_link(self):
        mock_run = self.generate([self.NO_LINK, "別の案"])
        mock_run.assert_not_called()

    def test_interactive_choice_without_link_can_be_chosen_again(self):
        mock_run = self.generate([self.NO_LINK, self.WITH_LINK], inputs=["1", "2"], auto=False)
        mock_run.assert_called_once_with(CONFIG, ["post", "--json", self.WITH_LINK])

    def batch(self, drafts):
        posts = Path(self.tmp) / "posts.ts"
        posts.write_text('slug: "post-1", title: "T"', encoding="utf-8")
        config = dict(CONFIG, posts_file_path=str(posts), base_url="https://example.com")
        args = MagicMock(max=None, tone=None, dry_run=False, ai="claude")
        try:
            with patch.object(tweet_gen, 'generate_tweets_with_cli', return_value=list(drafts)) as mock_gen, \
                    patch.object(tweet_gen, '_run_post_command', return_value=POSTED) as mock_run, \
                    patch('builtins.input', return_value='y'):
                tweet_gen.cmd_generate_batch(args, config)
        finally:
            posts.unlink()
        mock_gen.assert_called_once()  # 記事まで処理が進んだこと
        return mock_run

    def test_batch_skips_article_without_linked_draft(self):
        self.batch([self.NO_LINK]).assert_not_called()

    def test_batch_posts_draft_with_link(self):
        linked = "要点 https://example.com/posts/post-1"
        mock_run = self.batch([self.NO_LINK, linked])
        mock_run.assert_called_once()
        self.assertEqual(mock_run.call_args[0][1], ["post", "--json", linked])

    def chain_schedule(self, draft):
        args = MagicMock(ai="claude", tone=None, at="2030-01-01T09:00", dry_run=False)
        with patch.object(tweet_gen, 'resolve_post_data', return_value=dict(self.POST_DATA)), \
                patch.object(tweet_gen, 'generate_tweets_with_cli', return_value=[draft]), \
                patch.object(tweet_gen, 'run_ai_cli', return_value=""), \
                patch('builtins.input', return_value="1"):
            tweet_gen.cmd_chain(args, CONFIG)
        db = tweet_gen.init_queue_db()
        count = db.execute(f"SELECT COUNT(*) FROM {tweet_gen.QUEUE_TABLE}").fetchone()[0]
        db.close()
        return count

    def test_chain_does_not_schedule_draft_without_link(self):
        self.assertEqual(self.chain_schedule(self.NO_LINK), 0)

    def test_chain_schedules_draft_with_link(self):
        self.assertEqual(self.chain_schedule(self.WITH_LINK), 1)

    def chain_improve_prompt(self, post_data):
        args = MagicMock(ai="claude", tone=None, at=None, dry_run=True)
        with patch.object(tweet_gen, 'resolve_post_data', return_value=post_data), \
                patch.object(tweet_gen, 'generate_tweets_with_cli', return_value=[self.WITH_LINK]), \
                patch.object(tweet_gen, 'run_ai_cli', return_value="") as mock_ai, \
                patch('builtins.input', return_value="1"):
            tweet_gen.cmd_chain(args, CONFIG)
        return mock_ai.call_args[0][1]

    def test_chain_improve_prompt_asks_to_keep_link(self):
        self.assertIn(f"記事のリンク（{self.URL}）", self.chain_improve_prompt(dict(self.POST_DATA)))

    def test_chain_improve_prompt_for_topic_has_no_link_rule(self):
        self.assertNotIn("記事のリンク", self.chain_improve_prompt({"topic": "Rust"}))

    def test_thread_without_link_anywhere_is_not_posted(self):
        args = MagicMock(dry_run=False, clipboard=False, tone=None, count=2, ai="claude")
        with patch.object(tweet_gen, 'resolve_post_data', return_value=dict(self.POST_DATA)), \
                patch.object(tweet_gen, 'generate_thread_with_cli', return_value=["導入", "まとめ"]), \
                patch.object(tweet_gen, '_run_post_command') as mock_run, \
                patch('builtins.input', return_value='y'):
            tweet_gen.cmd_generate_thread(args, CONFIG)
        mock_run.assert_not_called()

    def test_thread_with_link_in_last_tweet_is_posted(self):
        args = MagicMock(dry_run=False, clipboard=False, tone=None, count=2, ai="claude")
        with patch.object(tweet_gen, 'resolve_post_data', return_value=dict(self.POST_DATA)), \
                patch.object(tweet_gen, 'generate_thread_with_cli', return_value=["導入", self.WITH_LINK]), \
                patch.object(tweet_gen, '_run_post_command', return_value=POSTED) as mock_run, \
                patch('builtins.input', return_value='y'):
            tweet_gen.cmd_generate_thread(args, CONFIG)
        self.assertEqual(mock_run.call_count, 2)


class TestScheduleRunWithUnknown(TempDbTestCase):
    """予約投稿で結果未確認になった場合のテスト"""

    def queue_status(self):
        db = tweet_gen.init_queue_db()
        row = db.execute(f"SELECT status FROM {tweet_gen.QUEUE_TABLE}").fetchone()
        db.close()
        return row[0]

    def test_unknown_is_not_resent_until_resolved(self):
        tweet_gen.cmd_schedule_add(MagicMock(text="Scheduled", at="2020-01-01T00:00"), {})
        with patch.object(tweet_gen, '_run_post_command', return_value=UNKNOWN):
            tweet_gen.cmd_schedule_run(MagicMock(dry_run=False), CONFIG)
        self.assertEqual(self.queue_status(), "unknown")

        with patch.object(tweet_gen, '_run_post_command') as mock_run:
            tweet_gen.cmd_schedule_run(MagicMock(dry_run=False), CONFIG)
        mock_run.assert_not_called()

        attempt_id = self.attempts()[0][0]
        with patch('builtins.input', return_value='y'):
            tweet_gen.cmd_attempts_resolve(
                MagicMock(id=attempt_id, posted=False, not_posted=True, tweet_id=None), {}
            )
        self.assertEqual(self.queue_status(), "pending")

        with patch.object(tweet_gen, '_run_post_command', return_value=POSTED) as mock_run:
            tweet_gen.cmd_schedule_run(MagicMock(dry_run=False), CONFIG)
        mock_run.assert_called_once()
        self.assertEqual(self.queue_status(), "posted")

    def test_item_blocked_by_interrupted_send_waits_until_resolved(self):
        tweet_gen.cmd_schedule_add(MagicMock(text="Scheduled", at="2020-01-01T00:00"), {})
        with patch.object(tweet_gen, '_run_post_command', side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                tweet_gen.cmd_schedule_run(MagicMock(dry_run=False), CONFIG)
        with patch.object(tweet_gen, '_run_post_command') as mock_run:
            tweet_gen.cmd_schedule_run(MagicMock(dry_run=False), CONFIG)
        mock_run.assert_not_called()
        self.assertEqual(self.queue_status(), "pending")

        attempt_id = self.attempts()[0][0]
        old = (datetime.now() - timedelta(seconds=tweet_gen.SENDING_STALE_SECONDS + 1)).isoformat()
        db = tweet_gen.init_attempts_db()
        db.execute(f"UPDATE {tweet_gen.ATTEMPTS_TABLE} SET created_at = ? WHERE id = ?", (old, attempt_id))
        db.commit()
        db.close()
        tweet_gen.cmd_attempts_resolve(MagicMock(id=attempt_id, posted=True, not_posted=False, tweet_id=None), {})
        with patch.object(tweet_gen, '_run_post_command') as mock_run:
            tweet_gen.cmd_schedule_run(MagicMock(dry_run=False), CONFIG)
        mock_run.assert_not_called()
        self.assertEqual(self.queue_status(), "posted")


class TestAttemptsResolve(TempDbTestCase):
    """cmd_attempts_resolve のテスト"""

    def make_unknown(self, text="Unknown post", article_url=None):
        with patch.object(tweet_gen, '_run_post_command', return_value=UNKNOWN):
            return tweet_gen.publish(CONFIG, text, article_url=article_url)["attempt_id"]

    def test_mark_posted_records_history(self):
        text = "Unknown post https://example.com/a"
        aid = self.make_unknown(text=text, article_url="https://example.com/a")
        tweet_gen.cmd_attempts_resolve(MagicMock(id=aid, posted=True, not_posted=False, tweet_id=TWEET_ID), {})
        self.assertEqual(self.attempts()[0][1:3], ("posted", TWEET_ID))
        self.assertEqual(self.history_count(), 1)
        with patch.object(tweet_gen, '_run_post_command') as mock_run:
            again = tweet_gen.publish(CONFIG, text)
        mock_run.assert_not_called()
        self.assertEqual(again["reason"], "already_posted")

    def test_mark_not_posted_requires_confirmation(self):
        aid = self.make_unknown()
        with patch('builtins.input', return_value='n'):
            tweet_gen.cmd_attempts_resolve(MagicMock(id=aid, posted=False, not_posted=True, tweet_id=None), {})
        self.assertEqual(self.attempts()[0][1], "unknown")
        with patch('builtins.input', return_value='y'):
            tweet_gen.cmd_attempts_resolve(MagicMock(id=aid, posted=False, not_posted=True, tweet_id=None), {})
        self.assertEqual(self.attempts()[0][1], "failed")
        with patch.object(tweet_gen, '_run_post_command', return_value=POSTED) as mock_run:
            tweet_gen.publish(CONFIG, "Unknown post")
        mock_run.assert_called_once()

    def test_resolved_attempt_cannot_be_changed(self):
        with patch.object(tweet_gen, '_run_post_command', return_value=POSTED):
            aid = tweet_gen.publish(CONFIG, "Posted already")["attempt_id"]
        with patch('builtins.input', return_value='y'):
            tweet_gen.cmd_attempts_resolve(MagicMock(id=aid, posted=False, not_posted=True, tweet_id=None), {})
        self.assertEqual(self.attempts()[0][1], "posted")

    def make_sending(self, age_seconds):
        with patch.object(tweet_gen, '_run_post_command', side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                tweet_gen.publish(CONFIG, "Interrupted")
        aid = self.attempts()[0][0]
        created = (datetime.now() - timedelta(seconds=age_seconds)).isoformat()
        db = tweet_gen.init_attempts_db()
        db.execute(f"UPDATE {tweet_gen.ATTEMPTS_TABLE} SET created_at = ? WHERE id = ?", (created, aid))
        db.commit()
        db.close()
        return aid

    def test_recent_sending_cannot_be_resolved(self):
        aid = self.make_sending(age_seconds=10)
        with patch('builtins.input', return_value='y') as mock_input:
            tweet_gen.cmd_attempts_resolve(MagicMock(id=aid, posted=False, not_posted=True, tweet_id=None), {})
        mock_input.assert_not_called()
        self.assertEqual(self.attempts()[0][1], "sending")

    def test_stale_sending_can_be_resolved(self):
        aid = self.make_sending(age_seconds=tweet_gen.SENDING_STALE_SECONDS + 1)
        with patch('builtins.input', return_value='y'):
            tweet_gen.cmd_attempts_resolve(MagicMock(id=aid, posted=False, not_posted=True, tweet_id=None), {})
        self.assertEqual(self.attempts()[0][1], "failed")

    def test_result_written_during_confirmation_is_not_overwritten(self):
        aid = self.make_sending(age_seconds=tweet_gen.SENDING_STALE_SECONDS + 1)

        def finish_then_confirm(_prompt):
            tweet_gen._finish_attempt(aid, "posted", TWEET_ID, None)
            return 'y'

        with patch('builtins.input', side_effect=finish_then_confirm):
            tweet_gen.cmd_attempts_resolve(MagicMock(id=aid, posted=False, not_posted=True, tweet_id=None), {})
        self.assertEqual(self.attempts()[0][1:3], ("posted", TWEET_ID))

    def test_invalid_tweet_id_is_rejected(self):
        aid = self.make_unknown()
        tweet_gen.cmd_attempts_resolve(MagicMock(id=aid, posted=True, not_posted=False, tweet_id="abc"), {})
        self.assertEqual(self.attempts()[0][1], "unknown")


class TestAiCliCommand(unittest.TestCase):
    """build_ai_cli_command のテスト"""

    def test_claude_uses_print_mode(self):
        self.assertEqual(tweet_gen.build_ai_cli_command("claude", "P"), ["claude", "-p", "P"])
        self.assertEqual(tweet_gen.build_ai_cli_command("claude", "P", "m1"),
                         ["claude", "-p", "--model", "m1", "P"])

    def test_codex_uses_read_only_exec(self):
        self.assertEqual(
            tweet_gen.build_ai_cli_command("codex", "P", "m2"),
            ["codex", "exec", "--skip-git-repo-check", "-s", "read-only", "-m", "m2", "P"]
        )

    def test_gemini_keeps_positional_prompt(self):
        self.assertEqual(tweet_gen.build_ai_cli_command("gemini", "P"), ["gemini", "P"])

    def test_call_ai_cli_raises_on_failure(self):
        with patch('subprocess.run', side_effect=FileNotFoundError):
            with self.assertRaises(tweet_gen.AICLIError):
                tweet_gen.call_ai_cli("gemini", "P")


class TestBuildGenerationPrompt(unittest.TestCase):
    """build_generation_prompt のテスト"""

    def test_source_text_is_appended(self):
        prompt = tweet_gen.build_generation_prompt(
            {"url": "https://example.com/a", "title": "T", "source_text": "本文です"}, {}
        )
        self.assertIn("URL: https://example.com/a", prompt)
        self.assertIn("記事タイトル: T", prompt)
        self.assertTrue(prompt.endswith("記事本文:\n本文です"))

    def test_without_source_text_is_unchanged(self):
        prompt = tweet_gen.build_generation_prompt({"url": "https://example.com/a", "title": ""}, {})
        self.assertNotIn("記事本文", prompt)

    def test_default_prompt_requires_the_link(self):
        prompt = tweet_gen.build_generation_prompt({"url": "https://example.com/a", "title": ""}, {})
        self.assertIn("どの投稿にも、このURLを書き換えずに必ず1回だけ入れてください。", prompt)

    def test_custom_prompt_template_is_used_as_is(self):
        prompt = tweet_gen.build_generation_prompt(
            {"url": "https://example.com/a", "title": "T"}, {"prompt_template": "{title}: {url}"}
        )
        self.assertEqual(prompt, "T: https://example.com/a")

    def test_topic_and_tone(self):
        prompt = tweet_gen.build_generation_prompt({"url": "", "topic": "Rust"}, {}, tone="casual")
        self.assertTrue(prompt.startswith("【トーン指定】"))
        self.assertIn("テーマ: Rust", prompt)


class TestFormatTweetDisplayWeighted(unittest.TestCase):
    def test_japanese_over_limit_warns(self):
        result = tweet_gen.format_tweet_display("あ" * 141, 1)
        self.assertIn("X換算 282/280", result)
        self.assertIn("!280文字超", result)


if __name__ == "__main__":
    unittest.main()
