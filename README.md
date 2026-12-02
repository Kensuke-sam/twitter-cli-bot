# twitter-cli-bot

[日本語版 README はこちら](./README.ja.md)

**AI-powered tweet generation from article URLs — no Twitter API key required.**

Generate tweet drafts using Gemini, Claude, or Codex CLI, then post them interactively or automatically via [twitter-cli](https://github.com/jackwener/twitter-cli).

> Built for developers who write blogs and want a CLI-first workflow for sharing content on X (Twitter).

> **Warning — read this first.** This tool reads from and posts to X (Twitter) through **unofficial, browser-cookie-based automation** ([twitter-cli](https://github.com/jackwener/twitter-cli)) — **not** the official X API. This may violate X's Terms of Service and can get your account **rate-limited, suspended, or permanently banned**. It is provided as-is for educational and personal use, with no warranty. Read the [Disclaimer](#disclaimer) before using it.

---

## Disclaimer

This project does **not** use the official X API. It wraps [twitter-cli](https://github.com/jackwener/twitter-cli), which authenticates with **browser session cookies** (`auth_token`, `ct0`) and accesses X (Twitter) the way a logged-in browser would.

**Terms of Service.** Accessing X by automated means outside the official API — automated reading, scraping, and automated posting — may breach the [X Terms of Service](https://x.com/en/tos), the [X Developer Agreement and Policy](https://developer.x.com/en/developer-terms/agreement-and-policy), and the [X Automation Rules](https://help.x.com/en/rules-and-policies/x-automation).

**Account risk.** Automated and bulk activity — `--auto`, `generate-batch`, `engage` (auto-like), `recycle`, and cron-scheduled posting — is exactly the behavior X's anti-spam and automation rules restrict. Using these features can get your account **rate-limited, suspended, or permanently banned**, and X may act without warning. The unofficial cookie-based mechanism can also stop working at any time if X changes its internals.

**Your responsibility.**

- Use this tool **only on an account you personally own**. Never use it on accounts you do not control.
- **You are responsible for everything posted**, including AI-generated text. Review drafts before posting, and be especially careful with fully automatic modes (`--auto`, `chain`, cron).
- Do not use it for spam, mass following, mass engagement, or anything else prohibited by X.
- When generating tweets from an article, respect the source's copyright — summarize and credit the source rather than copying text verbatim.

**No warranty.** This software is provided "as is", without warranty of any kind. The author accepts **no liability** for account suspension, data loss, or any other damage arising from its use. **Use it at your own risk.** If you need a fully compliant solution, use the [official X API](https://developer.x.com/en/docs/x-api) instead.

---

## Why this project exists

Managing social media as a developer is tedious. This tool fits into an existing CLI workflow:

1. You write an article
2. Pass the URL to this tool
3. Your AI CLI generates 5 tweet drafts
4. You pick one (or let it auto-post)

No browser, no dashboard, no Twitter API billing.

---

## What this tool does

- Accepts an article URL or slug as input
- Calls Gemini / Claude / Codex CLI to generate 5 tweet drafts
- Lets you select a draft interactively, or auto-posts one (for cron jobs)
- Wraps the full feature set of twitter-cli: timeline, bookmarks, search, like, follow, and more

---

## Demo

```
$ ./tweet.sh generate https://example.com/my-article --ai gemini --tone provocative

Generating tweets using gemini CLI...
Tone: provocative

--- Generated Tweets for: https://example.com/my-article ---

[1]
Most developers ship without thinking about X distribution.
Here's how to fix that automatically from your CLI.
https://example.com/my-article
--------------------
[2]
You wrote the article. Now automate the tweet.
A CLI-first approach to content distribution.
https://example.com/my-article
--------------------
[3]
Stop copy-pasting blog URLs into Twitter manually.
This shell script does it for you.
https://example.com/my-article
--------------------

番号で選択 (1-3), 'e数字' で編集 (例: e1), 'q' で中止: e2

新しいテキスト:
Automate your content distribution from the terminal.
https://example.com/my-article

[2] (編集済み)
Automate your content distribution from the terminal.
https://example.com/my-article
--------------------

番号で選択 (1-3), 'e数字' で編集 (例: e1), 'q' で中止: 2

Successfully posted!
```

---

## Features

- Generate tweet drafts from any article URL
- **Free-form generation** (`--topic`) — generate tweets about any theme without a URL
- Supports Gemini, Claude Code, and Codex CLI as AI backends
- Interactive draft selection or fully automatic posting
- **Thread generation** — generate and post multi-tweet threads from articles or any topic
- **Tone presets** (`--tone`) — professional, casual, provocative, technical, humorous
- **Post history** (SQLite) — duplicate detection, `history` and `stats` subcommands
- **Smart auto mode** — `--auto` skips already-posted articles automatically
- **Batch generation** (`generate-batch`) — process all unposted articles at once
- **AI improve** (`improve`) — polish a draft text into tweet-ready form
- **AI reply suggestions** (`reply-suggest`) — generate reply drafts for any tweet
- **Timeline digest** (`digest`) — AI-powered summary of your timeline
- **Auto-engage** (`engage`) — auto-like tweets matching keywords
- **Recycle** (`recycle`) — rephrase past posts for re-posting
- **User analysis** (`analyze`) — AI-powered analysis of any user's posting patterns
- **Translate** (`translate`) — translate tweets for cross-posting (en, ja, zh, ko, es, fr, de, pt)
- **Trend analysis** (`trending`) — AI analysis of keyword trends from latest tweets
- **Chain workflow** (`chain`) — generate → improve → post/schedule in one command
- **Draft management** (`draft-save/list/edit/post/delete`) — local draft storage with SQLite
- **Schedule queue** (`schedule-add/list/run/remove`) — queue tweets for timed posting via cron
- **Double-post protection** — every send is recorded before it goes out; when the result is unknown (timeout, no tweet ID), the bot never re-sends on its own (`attempts`, `attempts-resolve`)
- **Character count** — shows X's weighted count per tweet (CJK counts as 2, URLs as 23) and refuses to send drafts over 280
- **Missing-link guard** — drafts generated from an article are not sent or scheduled unless they contain the article link
- **Generation evaluation** (`tweet_eval.py`) — run the AI backends on fixed articles and count drafts that are too long, miss the link, or contain numbers that are not in the article
- **Dry-run mode** (`--dry-run`) — preview without posting
- **Clipboard mode** (`--clipboard`) — copy to clipboard instead of posting
- **Edit before posting** — modify generated tweets inline or via `$EDITOR`
- **Config validation** — clear error messages for misconfigured settings
- Cron-compatible for scheduled posting
- Full twitter-cli wrapper: `feed`, `search`, `bookmarks`, `like`, `follow`, and more
- No Twitter API key needed — uses browser cookies via twitter-cli
- Minimal config — only `twitter_cli_path` is required to get started

---

## Use Cases

- Developers sharing blog posts on X
- CLI-first content automation workflows
- AI-assisted social media posting
- Scheduled content distribution via cron

---

## Requirements

- Python 3.8+
- [uv](https://github.com/astral-sh/uv)
- [twitter-cli](https://github.com/jackwener/twitter-cli) (cloned locally)
- At least one AI CLI: `gemini`, `codex`, or `claude`

---

## Installation

```bash
git clone https://github.com/Kensuke-sam/twitter-cli-bot
cd twitter-cli-bot
cp config.json.sample config.json
```

Edit `config.json` with your settings (see Configuration below), then authenticate twitter-cli:

```bash
cd /path/to/twitter-cli
uv run twitter whoami
```

See [twitter-cli authentication docs](https://github.com/jackwener/twitter-cli) for details.

---

## Configuration

Minimum required config:

```json
{
  "twitter_cli_path": "/path/to/twitter-cli"
}
```

Full config with all options:

```json
{
  "twitter_cli_path": "/path/to/twitter-cli",

  "site_name": "My Blog",
  "base_url": "https://your-domain.com",
  "posts_file_path": "/path/to/posts.ts",
  "prompt_template": "Write 5 tweets about this article...\n\nURL: {url}\nTitle: {title}",

  "twitter_auth_token": "",
  "twitter_ct0": ""
}
```

| Key | Required | Description |
|-----|----------|-------------|
| `twitter_cli_path` | Yes | Path to a local clone of twitter-cli |
| `site_name` | `generate` (posts file mode) only | Site name used in the AI prompt |
| `base_url` | `generate` (posts file mode) only | Your site's root URL |
| `posts_file_path` | `generate` (posts file mode) only | Path to your articles data file (`.ts`, `.js`, `.json`) |
| `prompt_template` | No | Custom AI prompt template. Falls back to a built-in default |
| `twitter_auth_token` / `twitter_ct0` | No | Optional. twitter-cli auto-extracts from browser cookies |

> **Note:** `generate` accepts a URL directly (`./tweet.sh generate https://...`), so the site-related keys are only needed if you want to pull articles from a local posts file.

---

## Usage

### Generate and post tweets

```bash
# Pass a URL directly
./tweet.sh generate https://example.com/my-article --ai gemini

# Use a slug from your posts file
./tweet.sh generate my-article-slug --ai claude

# Auto-post a random draft (for cron)
./tweet.sh generate https://example.com/my-article --auto --ai codex

# Auto-pick a random article from your posts file and post
./tweet.sh generate --auto

# Preview without posting
./tweet.sh generate https://example.com/my-article --dry-run

# Use a specific tone
./tweet.sh generate https://example.com/my-article --tone provocative

# Force post even if the URL was posted before
./tweet.sh generate https://example.com/my-article --force

# Free-form: generate tweets about any topic (no URL needed)
./tweet.sh generate --topic "Rust vs Go for CLI tools"
./tweet.sh generate "Today I learned about WebAssembly" --tone casual

# Copy to clipboard instead of posting
./tweet.sh generate https://example.com/my-article --clipboard
```

### Generate and post threads

```bash
# Generate a 4-tweet thread (default)
./tweet.sh generate-thread https://example.com/my-article --ai gemini

# Generate a 6-tweet thread with a casual tone
./tweet.sh generate-thread https://example.com/my-article --count 6 --tone casual

# Free-form thread about any topic (no URL needed)
./tweet.sh generate-thread --topic "The evolution of CLI tools"

# Preview a thread without posting
./tweet.sh generate-thread https://example.com/my-article --dry-run
```

### Post history

```bash
# View recent post history
./tweet.sh history

# View last 50 posts
./tweet.sh history --max 50

# Clear all history
./tweet.sh history-clear

# View posting statistics
./tweet.sh stats

# Export history to JSON
./tweet.sh history --json
./tweet.sh history --json -o history.json
```

### Batch generation

```bash
# Preview all unposted articles (dry-run)
./tweet.sh generate-batch --dry-run --ai gemini

# Post all unposted articles
./tweet.sh generate-batch --ai gemini --tone professional

# Post up to 5 unposted articles
./tweet.sh generate-batch --max 5 --ai gemini
```

### AI-assisted operations

```bash
# Improve a draft text into tweet-ready form
./tweet.sh improve "I built a CLI tool for Twitter" --ai gemini --tone professional

# Preview improvements without posting
./tweet.sh improve "I built a CLI tool for Twitter" --dry-run

# Generate reply suggestions for a tweet
./tweet.sh reply-suggest 1234567890 --ai gemini --tone casual

# Preview reply suggestions without posting
./tweet.sh reply-suggest 1234567890 --dry-run

# Get an AI summary of your timeline
./tweet.sh digest --ai gemini --max 30

# Auto-like tweets matching keywords
./tweet.sh engage "Rust CLI" "developer tools" --max 5
./tweet.sh engage "AI agent" --dry-run

# Rephrase and re-post a past tweet
./tweet.sh recycle --ai gemini --tone humorous
./tweet.sh recycle --dry-run
```

### User analysis and trends

```bash
# Analyze a user's posting patterns
./tweet.sh analyze username --ai gemini --max 30

# Analyze trends for a keyword
./tweet.sh trending "AI agent" --ai gemini --max 30
```

### Translate and cross-post

```bash
# Translate a tweet to English
./tweet.sh translate "CLIからTwitterを自動化する話" --lang en --ai gemini

# Translate to Korean
./tweet.sh translate "Built a CLI tool for Twitter" --lang ko

# Preview translation without posting
./tweet.sh translate "テスト" --lang en --dry-run
```

### Draft management

```bash
# Save a draft locally
./tweet.sh draft-save "Work in progress tweet" --tone casual

# List all drafts
./tweet.sh draft-list

# Edit a draft
./tweet.sh draft-edit 1

# Post a draft
./tweet.sh draft-post 1

# Delete a draft
./tweet.sh draft-delete 1
```

### Chain workflow (generate → improve → post)

```bash
# Full workflow: generate, improve, then post
./tweet.sh chain https://example.com/my-article --ai gemini --tone professional

# Chain with scheduled posting
./tweet.sh chain --topic "Rust vs Go" --ai gemini --at "2026-04-06T18:00"

# Chain with dry-run
./tweet.sh chain https://example.com/my-article --dry-run
```

### Schedule queue

```bash
# Add a tweet to the schedule queue
./tweet.sh schedule-add "Scheduled tweet text" --at "2026-04-06T18:00"

# View the schedule queue
./tweet.sh schedule-list

# Post all tweets whose scheduled time has passed
./tweet.sh schedule-run

# Preview without posting
./tweet.sh schedule-run --dry-run

# Remove a tweet from the queue
./tweet.sh schedule-remove 3
```

To auto-post scheduled tweets via cron:

```cron
*/5 * * * * cd ~/twitter-cli-bot && ./tweet.sh schedule-run >> bot.log 2>&1
```

If the result of a scheduled post is unknown, the item is marked as such and is not sent again on the next run. `schedule-list` shows it in a separate section until you record the result with `attempts-resolve`. An item whose send was interrupted, or that has the same text as a post whose result is unknown, stays pending and is skipped with an error on every run until that attempt is recorded.

### Double-post protection

The bot posts through twitter-cli, so it cannot always tell whether a post went through. A timeout, or a response without a tweet ID, can still mean the post is live. Retrying in that case is how double posts happen.

Before sending, the bot records the attempt in `history.db`. After sending, it gives the attempt one of these states:

| State | When | Next time |
|---|---|---|
| `posted` | twitter-cli exited with 0 and returned a tweet ID | The same text to the same target is refused |
| `failed` | twitter-cli reported that nothing was sent (`not_authenticated`, `invalid_input`, `rate_limited`) | Can be retried |
| `unknown` | Anything else: timeout, no tweet ID, output that could not be parsed | Not sent again until you record the result |
| `sending` | The process stopped during the send (crash, kill) | Treated like `unknown`. `attempts-resolve` accepts it only after 4 minutes, so a send that is still running is not overwritten |

- For posts generated from an article, the block also applies to the article URL, because AI drafts differ every time. `--auto` and `generate-batch` skip such articles, and `--force` does not override the block.
- `generate-batch` and threads stop at the first `unknown` result.
- The check and the record happen in one SQLite transaction (`BEGIN IMMEDIATE`), so two cron runs that overlap cannot both send the same text.
- Drafts over 280 (X's weighted count) are refused before sending.

To check and record the result:

```bash
# List attempts whose result is unknown
./tweet.sh attempts --unresolved

# The post is on X
./tweet.sh attempts-resolve 12 --posted --tweet-id 1234567890123456789

# The post is not on X (allows a retry; asks for confirmation)
./tweet.sh attempts-resolve 12 --not-posted
```

twitter-cli can retry a request by itself in some fallback paths. That happens below this tool and is not covered here.

### Missing-link guard

A draft generated from an article is not sent or scheduled unless it contains the article link. `https://` and a trailing `/` are ignored when matching.

- `generate --auto` and `generate-batch` pick only from drafts that contain the link. If none does, the article is not posted.
- Interactive `generate` lists the numbers of drafts without the link. Choosing one sends nothing; edit it with `e<number>` to add the link, then choose it again.
- A thread can be posted if at least one of its tweets contains the link.
- `chain` with `--at` does not schedule the improved draft if it lacks the link.
- If your `prompt_template` has no `{url}`, every draft generated from an article is refused. `generate`, `generate-batch` and `chain` print a warning in that case.

### Read operations

```bash
./tweet.sh feed                            # Home timeline
./tweet.sh feed -t following --max 30      # Following timeline
./tweet.sh bookmarks --max 20              # Bookmarks
./tweet.sh search "AI agent" -t Latest     # Search tweets
./tweet.sh tweet 1234567890                # Tweet detail
./tweet.sh user-posts username --max 20    # User's tweets
./tweet.sh likes username                  # User's likes
./tweet.sh followers username --max 50     # Followers
./tweet.sh following username              # Following
./tweet.sh user username                   # User profile
./tweet.sh whoami                          # Current authenticated user
./tweet.sh status                          # Auth status check
```

### Write operations

```bash
./tweet.sh post "Hello from twitter-cli-bot!"
./tweet.sh reply 1234567890 "Great post!"
./tweet.sh quote 1234567890 "Interesting take"
./tweet.sh like 1234567890
./tweet.sh retweet 1234567890
./tweet.sh bookmark 1234567890
./tweet.sh follow username
./tweet.sh delete 1234567890
```

### Output formats

Most read commands support `--yaml`, `--json`, `-c` (compact), and `-o FILE`:

```bash
./tweet.sh feed --json | jq '.[0].text'
./tweet.sh search "rust" --max 10 -c
./tweet.sh bookmarks --yaml -o bookmarks.yaml
```

---

## Automation (Cron)

Post automatically 3 times a day using a random article:

```cron
0 9,12,18 * * * cd ~/twitter-cli-bot && ./tweet.sh generate --auto >> bot.log 2>&1
```

`--auto` skips articles that were already posted and articles whose last post has an unknown result, so a cron run that overlaps or repeats does not post the same article twice. Check the unknown ones with `./tweet.sh attempts --unresolved` (see [Double-post protection](#double-post-protection)).

---

## Evaluation

`tweet_eval.py` runs the AI backends on 10 fixed articles and checks every draft automatically. It never posts.

```bash
# Built-in prompt, Claude and Codex
python3 tweet_eval.py run --ai claude --ai codex --model codex=gpt-5.6-sol

# Use the prompt_template from a config file, under its own label
python3 tweet_eval.py run --ai claude --config config.json.sample --prompt-label sample-config

# Re-score saved outputs without calling the AI again (several runs can be combined)
python3 tweet_eval.py score evals/results/<run1> evals/results/<run2> --out evals/results/<combined>
```

Each run writes `raw.jsonl` (raw AI output), `meta.json` (CLI versions, prompt, git commit), `summary.json`, and `summary.md`.

### What is checked

| Check | What it counts |
|---|---|
| Five drafts | Articles whose output parsed into 5 drafts |
| Over 280 | Drafts whose X weighted count is over 280 |
| Link not exactly once | Drafts where the article URL appears 0 times or more than once (a URL without `https://` also counts) |
| Extra URL | Drafts with a URL other than the article's |
| Number not in the article | Drafts with a number that is not in the article title or text (after normalizing full-width digits, commas, and leading zeros) |
| No key term | Drafts that mention none of the article's key terms (`key_terms`) |

The weighted count was compared with twitter-text 3.1.0 on 105 strings, and 103 matched. The 2 that differ are emoji sequences (ZWJ, skin tone), which this tool counts higher than X does.

### Results (2026-12-02)

Claude (`claude-sonnet-5-5`, Claude Code 2.1.334) and Codex (`gpt-5.6-sol`, codex-cli 0.164.0) wrote 5 drafts for each of the 10 articles, with these prompts: the built-in default before the fix (`built-in`) and after it (`built-in-v2`), and the `prompt_template` in `config.json.sample`.

| AI | Prompt | Five drafts | Over 280 | Link not exactly once | Extra URL | Number not in the article | No key term | Median weighted length | Median response (s) |
|---|---|---|---|---|---|---|---|---|---|
| claude | built-in | 10/10 | 0/50 | 5/50 | 0/50 | 1/50 | 6/50 | 123.5 | 15.1 |
| codex | built-in | 10/10 | 0/50 | 0/50 | 0/50 | 4/50 | 8/50 | 150 | 47.4 |
| claude | built-in-v2 | 10/10 | 0/50 | 0/50 | 0/50 | 2/50 | 9/50 | 124.5 | 13.8 |
| codex | built-in-v2 | 10/10 | 0/50 | 0/50 | 0/50 | 2/50 | 8/50 | 151.5 | 48.8 |
| claude | sample-config | 10/10 | 0/50 | 0/50 | 0/50 | 5/50 | 3/50 | 114 | 21.5 |
| codex | sample-config | 10/10 | 0/50 | 0/50 | 0/50 | 8/50 | 9/50 | 162 | 52.5 |

- With the built-in prompt, Claude left the link out of all 5 drafts for one article (`ja-tutorial`). With the sample-config prompt, no draft missed the link. After this result, drafts without the link are no longer sent ([Missing-link guard](#missing-link-guard)). The built-in prompt now also tells the AI to include the URL exactly once in every draft. With the fixed prompt (`built-in-v2`), both Claude and Codex had 0/50 drafts with the link not exactly once. This was a single run.
- Each of the 22 drafts flagged for numbers was checked against its article. None had a made-up number. 17 wrote the same value another way (10,000 as 1万, "no orders" as 0件, "about a quarter" as 4分の1). The other 5 used a value calculated from the article (120 ms → 8 ms as "15倍", 92% as "the other 8%", 31% as "about 1 in 3"). The calculations are correct, but the article does not say them, so a person still has to decide whether they are acceptable.

Full table and every flagged draft: [`evals/results/2026-12-02/summary.md`](evals/results/2026-12-02/summary.md) (`built-in` and `sample-config`) and [`evals/results/2026-12-02-built-in-v2/summary.md`](evals/results/2026-12-02-built-in-v2/summary.md) (`built-in-v2`).

### Limitations

- The articles are synthetic, written for this evaluation (`evals/fixtures/articles.json`). 10 articles are enough to catch a broken prompt, not to rank models.
- The evaluation gives the article text to the AI. The `generate` command passes only the URL, so in real use the result also depends on whether the AI CLI can read the page.
- Each AI CLI also reads its own global settings and instructions (for example `~/.claude/CLAUDE.md`), which can change the output.
- The number check is strict. Writing "half a year" as "6 months" is flagged. `summary.md` lists every flagged draft for a person to read; the checks find candidates and do not decide.
- Gemini is not in these results because the Gemini CLI was not signed in on the machine that ran them.

---

## Security Notes

- **Never commit `config.json`** — it is gitignored by default, keep it that way
- **Do not share browser cookies** — `twitter_auth_token` and `twitter_ct0` are session credentials
- **Use only on accounts you own** — do not use this tool on accounts you do not control
- **Twitter/X may change behavior** — unofficial cookie-based auth can break without notice

---

## Project Structure

```
twitter-cli-bot/
├── tweet.sh            # Entry point
├── tweet_gen.py        # All subcommand logic
├── tweet_eval.py       # Generation evaluation (never posts)
├── test_tweet_gen.py   # Tests for tweet_gen.py
├── test_tweet_eval.py  # Tests for tweet_eval.py
├── evals/
│   ├── fixtures/       # Synthetic articles used by the evaluation
│   └── results/        # Evaluation outputs
├── config.json.sample  # Configuration template
├── config.json         # Your local config (gitignored)
└── history.db          # Post history and send attempts (gitignored, auto-created)
```

---

## Contributing

1. Fork the repository
2. Create a feature branch: `git checkout -b feature/your-feature`
3. Commit your changes
4. Open a pull request

Bug reports and feature requests are welcome via [Issues](https://github.com/Kensuke-sam/twitter-cli-bot/issues).

---

## Next project

This CLI wrapper is the execution-layer foundation.

The next-generation project built on top of this idea is:
- [twitter-ai-agent](https://github.com/Kensuke-sam/twitter-ai-agent): lightweight CLI-first AI posting engine with history, scoring, and autopilot workflow

---

## Related

- [twitter-cli](https://github.com/jackwener/twitter-cli) — The underlying Twitter/X CLI this bot wraps
