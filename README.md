# Instagram Comment Users

A Codex / Agent skill for extracting **username-deduped Instagram comment authors** from public reel or post URLs. It runs [Apify `scrapesmith/instagram-comments-scraper`](https://apify.com/scrapesmith/instagram-comments-scraper), normalizes commenter profile fields, and exports compact CSV / JSONL for outreach, enrichment, or analysis workflows.

## Features

- Scrape **top-level public comments** from Instagram reels, posts, or IGTV URLs
- Normalize commenter profile fields into a compact user table
- **Dedupe by `owner_username`** (one row per commenter)
- Optionally exclude the post owner from the final user list
- Reuse cached raw JSON to avoid redundant Apify runs
- Designed as an Agent skill (`SKILL.md`) with a standalone Python script

## Project Structure

```text
instagram-comment-SKILL/
├── SKILL.md                              # Agent skill instructions
├── scripts/
│   └── fetch_reel_comment_users.py       # Main scraper & normalizer
├── agents/
│   └── openai.yaml                       # Agent interface metadata
├── .env.example                          # Environment variable template
└── api_test_outputs/                     # Default output directory (gitignored)
```

## Requirements

- Python 3.9+
- An [Apify](https://apify.com/) account and API token
- Dependencies: `requests`, `python-dotenv` (optional but recommended)

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install requests python-dotenv
```

## Setup

1. Clone this repository:

   ```bash
   git clone https://github.com/Mint323/instagram-comment-SKILL.git
   cd instagram-comment-SKILL
   ```

2. Copy the environment template and add your Apify token:

   ```bash
   cp .env.example .env
   ```

   ```env
   APIFY_API_TOKEN=your_apify_api_token_here
   ```

   > **Do not commit `.env` or hardcode secrets in scripts or prompts.**

## Usage

Basic example:

```bash
python scripts/fetch_reel_comment_users.py \
  --url "https://www.instagram.com/reel/SHORTCODE/" \
  --env-file .env \
  --exclude-username post_owner_username
```

### Common Options

| Flag | Description |
|------|-------------|
| `--url` | Instagram reel / post / IGTV URL (**required**) |
| `--output-dir` | Custom output directory (default: `api_test_outputs/instagram_comment_users_<shortcode>/`) |
| `--env-file` | Path to `.env` file (default: project root `.env`) |
| `--exclude-username` | Remove a username from the final CSV (usually the post owner) |
| `--restart` | Ignore cached `comments.raw.json` and run Apify again |
| `--raw-items` | Skip Apify; normalize from an existing raw JSON file |
| `--max-comments-per-post` | Max comments to fetch per post (default: `10000`) |
| `--sort-order` | `recent_activity` (default) or `popular` |

### Example Workflow

```bash
# 1. Fetch comments and build user CSV
python scripts/fetch_reel_comment_users.py \
  --url "https://www.instagram.com/reel/DVhm8MnAsyV/" \
  --exclude-username liamjohnston.ai

# 2. Re-run normalization only (no Apify call)
python scripts/fetch_reel_comment_users.py \
  --url "https://www.instagram.com/reel/DVhm8MnAsyV/" \
  --raw-items api_test_outputs/instagram_comment_users_DVhm8MnAsyV/comments.raw.json
```

## Output Files

Default output directory:

```text
api_test_outputs/instagram_comment_users_<shortcode>/
```

| File | Description |
|------|-------------|
| `users_core_profile_without_post_owner.csv` | Deduped user table (main deliverable) |
| `users_core_profile_without_post_owner.jsonl` | Same data in JSONL format |
| `comments_normalized.csv` | Normalized comment rows |
| `comments.raw.json` | Raw Apify dataset (cached for reuse) |
| `summary.json` | Run stats: raw rows, normalized rows, unique usernames |

### User CSV Fields

```text
owner_username, profile_url, owner_user_id, owner_full_name,
owner_is_verified, owner_is_private, owner_is_mentionable,
owner_profile_pic_url, comment_count, first_timestamp,
latest_timestamp, sample_text
```

Check `summary.json` after each run:

```json
{
  "raw_comment_rows": 1234,
  "normalized_comment_rows": 1234,
  "unique_usernames": 567
}
```

## Using as an Agent Skill

Install or symlink this folder into your Codex skills directory, then reference `SKILL.md` in agent workflows. The skill tells the agent to:

1. Canonicalize the Instagram URL to `/reel|p|tv/<shortcode>/`
2. Run the bundled script with `--env-file`
3. Pass `--exclude-username` when the post owner is known
4. Return the path to `users_core_profile_without_post_owner.csv` and key counts from `summary.json`

See [`SKILL.md`](./SKILL.md) for full agent instructions.

## Design Notes

- **Top-level comments only.** Nested replies via `apify/instagram-comment-scraper` with `includeNestedComments=true` were slower and less cost-effective in prior testing.
- **Public content only.** The script does not fetch private or login-only Instagram data.
- **Cache-friendly.** Without `--restart`, an existing `comments.raw.json` in the output directory is reused.

## License

MIT (or specify your preferred license here.)

## Disclaimer

This tool is for legitimate research, outreach, and analysis on **public** Instagram content. You are responsible for complying with Instagram's Terms of Service, Apify's usage policies, and applicable privacy laws in your jurisdiction.
