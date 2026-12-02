"""tweet_eval.py のユニットテスト（AI は呼ばない）"""
import json
import shutil
import tempfile
import unicodedata
import unittest
from pathlib import Path
from types import SimpleNamespace

import tweet_eval

ARTICLE = {
    "id": "a1",
    "url": "https://example.com/blog/post-1",
    "title": "v2.4.0 をリリース",
    "text": "同期が平均38%短くなりました。影響は約1,800件。2027年3月末に終了します。",
    "key_terms": ["2.4.0", "38%", "同期"],
}


class TestNumberTokens(unittest.TestCase):
    def test_full_width_and_separators(self):
        self.assertEqual(tweet_eval.number_tokens("３８％ と 1,800件"), {"38", "1800"})

    def test_urls_are_ignored(self):
        self.assertEqual(tweet_eval.number_tokens("https://example.com/post-2027 を見て"), set())

    def test_versions_and_leading_zero(self):
        self.assertEqual(tweet_eval.number_tokens("v2.4.0 は 03日"), {"2.4.0", "3"})


class TestCheckDraft(unittest.TestCase):
    def test_good_draft(self):
        c = tweet_eval.check_draft("v2.4.0で同期が38%短く https://example.com/blog/post-1", ARTICLE)
        self.assertTrue(c["link_ok"])
        self.assertFalse(c["over_limit"])
        self.assertEqual(c["unsupported_numbers"], [])
        self.assertEqual(c["extra_urls"], [])
        self.assertEqual(c["key_terms_mentioned"], ["2.4.0", "38%", "同期"])

    def test_missing_and_duplicated_link(self):
        self.assertEqual(tweet_eval.check_draft("同期が速くなった", ARTICLE)["link_count"], 0)
        twice = "https://example.com/blog/post-1 同期 https://example.com/blog/post-1/"
        c = tweet_eval.check_draft(twice, ARTICLE)
        self.assertEqual(c["link_count"], 2)
        self.assertFalse(c["link_ok"])

    def test_link_without_scheme_counts(self):
        self.assertTrue(tweet_eval.check_draft("同期 example.com/blog/post-1", ARTICLE)["link_ok"])

    def test_extra_url_and_unsupported_numbers(self):
        c = tweet_eval.check_draft("同期が50%速い https://example.com/other", ARTICLE)
        self.assertEqual(c["extra_urls"], ["https://example.com/other"])
        self.assertEqual(c["unsupported_numbers"], ["50"])

    def test_full_width_key_term(self):
        c = tweet_eval.check_draft("３８％短縮", ARTICLE)
        self.assertIn("38%", c["key_terms_mentioned"])

    def test_over_limit(self):
        self.assertTrue(tweet_eval.check_draft("あ" * 141, ARTICLE)["over_limit"])


def record(ai, raw, ok=True, prompt="default"):
    return {"ai": ai, "model": None, "prompt": prompt, "article_id": "a1",
            "ok": ok, "error": None if ok else "boom", "raw_output": raw, "latency_s": 3.0}


class TestSummarize(unittest.TestCase):
    def setUp(self):
        raw = "\n".join([
            "1. 同期が38%短くなりました https://example.com/blog/post-1",
            "2. 同期が50%速くなった、すごい",
            "3. " + "あ" * 141,
        ])
        self.scored = tweet_eval.score_records([record("claude", raw), record("codex", "", ok=False)], [ARTICLE])

    def test_counts(self):
        rows = {r["ai"]: r for r in tweet_eval.summarize(self.scored)}
        claude = rows["claude"]
        self.assertEqual(claude["drafts"], 3)
        self.assertEqual(claude["five_drafts"], 0)
        self.assertEqual(claude["over_limit"], 1)
        self.assertEqual(claude["link_not_once"], 2)
        self.assertEqual(claude["unsupported_numbers"], 1)
        self.assertEqual(claude["no_key_term"], 1)
        self.assertEqual(rows["codex"]["errors"], 1)
        self.assertEqual(rows["codex"]["drafts"], 0)

    def test_flagged_and_markdown(self):
        flagged = tweet_eval.flagged_drafts(self.scored)
        self.assertEqual(len(flagged), 2)
        md = tweet_eval.render_markdown(tweet_eval.summarize(self.scored), flagged, {"articles": 1})
        self.assertIn("| claude |", md)
        self.assertIn("記事にない数字: 50", md)
        self.assertIn("X換算 282/280", md)


class TestScoreCommand(unittest.TestCase):
    def test_rescore_from_saved_output(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            (tmp / "fixtures.json").write_text(json.dumps([ARTICLE], ensure_ascii=False), encoding="utf-8")
            run_dir = tmp / "run"
            run_dir.mkdir()
            line = json.dumps(record("claude", "同期が38%短く https://example.com/blog/post-1"), ensure_ascii=False)
            (run_dir / "raw.jsonl").write_text(line + "\n", encoding="utf-8")
            tweet_eval.cmd_score(SimpleNamespace(dirs=[str(run_dir)], out=None,
                                                 fixtures=str(tmp / "fixtures.json")))
            summary = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
            self.assertEqual(summary["rows"][0]["drafts"], 1)
            self.assertEqual(summary["rows"][0]["link_not_once"], 0)
            self.assertTrue((run_dir / "summary.md").exists())
        finally:
            shutil.rmtree(tmp)


class TestParseModels(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(tweet_eval.parse_models(["codex=gpt-x", "claude=c1"]), {"codex": "gpt-x", "claude": "c1"})

    def test_invalid(self):
        with self.assertRaises(SystemExit):
            tweet_eval.parse_models(["codex"])


class TestFixtures(unittest.TestCase):
    """題材の記事そのものの整合性"""

    def test_fixtures_are_consistent(self):
        articles = tweet_eval.load_articles()
        self.assertEqual(len(articles), 10)
        self.assertEqual(len({a["id"] for a in articles}), 10)
        for a in articles:
            source = unicodedata.normalize("NFKC", a["title"] + "\n" + a["text"]).lower()
            self.assertTrue(a["url"].startswith("https://example.com/"), a["id"])
            for term in a["key_terms"]:
                self.assertIn(unicodedata.normalize("NFKC", term).lower(), source, f"{a['id']}: {term}")


if __name__ == "__main__":
    unittest.main()
