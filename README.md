# Instagram Comment Users

A Codex / Cursor Agent skill for extracting **username-deduped Instagram comment authors** from public reel or post URLs. It runs [Apify `scrapesmith/instagram-comments-scraper`](https://apify.com/scrapesmith/instagram-comments-scraper), normalizes commenter profile fields, and exports compact CSV / JSONL for outreach, enrichment, or analysis workflows.

## Features

- Scrape **top-level public comments** from Instagram reels, posts, or IGTV URLs
- Normalize commenter profile fields into a compact user table
- **Dedupe by `owner_username`** (one row per commenter)
- Optionally exclude the post owner from the final user list
- Reuse cached raw JSON to avoid redundant Apify runs
- Works as a standalone Python script or as an Agent skill (`SKILL.md`)

## Project Structure

```text
instagram-comment-SKILL/
├── SKILL.md                              # Agent skill instructions
├── scripts/
│   └── fetch_reel_comment_users.py       # Main scraper & normalizer
├── agents/
│   └── openai.yaml                       # Codex agent interface metadata
├── .env.example                          # Environment variable template
├── requirements.txt                      # Python dependencies
└── api_test_outputs/                     # Default output directory (gitignored)
```

## Prerequisites

| Requirement | Required | Notes |
|-------------|----------|-------|
| Python 3.9+ | Yes | |
| [Apify](https://apify.com/) account | Yes | Free tier available; actor runs consume credits |
| `APIFY_API_TOKEN` | Yes | [Apify Console → Settings → Integrations](https://console.apify.com/account/integrations) |
| Apify account balance | Yes | Each run calls a paid Apify actor; cost depends on comment volume |
| `requests` | Yes | Listed in `requirements.txt` |
| `python-dotenv` | Recommended | Without it, export `APIFY_API_TOKEN` in your shell instead |

> **Cost note:** This skill uses Apify's cloud scraper. You pay Apify per actor run, not this repo. Check [Apify pricing](https://apify.com/pricing) and the [actor page](https://apify.com/scrapesmith/instagram-comments-scraper) before running at scale.

## Quick Start

```bash
git clone https://github.com/Mint323/instagram-comment-SKILL.git
cd instagram-comment-SKILL

python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env
# Edit .env and set APIFY_API_TOKEN=...

python scripts/fetch_reel_comment_users.py \
  --url "https://www.instagram.com/reel/SHORTCODE/" \
  --env-file .env \
  --exclude-username post_owner_username
```

The main output is:

```text
api_test_outputs/instagram_comment_users_<shortcode>/users_core_profile_without_post_owner.csv
```

## Usage (Standalone Script)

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

# 2. Re-run normalization only (no Apify call, no extra cost)
python scripts/fetch_reel_comment_users.py \
  --url "https://www.instagram.com/reel/DVhm8MnAsyV/" \
  --raw-items api_test_outputs/instagram_comment_users_DVhm8MnAsyV/comments.raw.json
```

### Environment Variables

Copy `.env.example` to `.env` and fill in your token:

```env
APIFY_API_TOKEN=your_apify_api_token_here
```

Alternatively, export it in your shell:

```bash
export APIFY_API_TOKEN=your_apify_api_token_here
```

> **Do not commit `.env` or hardcode secrets in scripts or prompts.** The repo ships `.env.example` as a template only; `.env` is listed in `.gitignore`.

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

This repo can be used in two ways: run the script directly (above), or install it as a skill so Codex / Cursor agents know when and how to invoke it.

### Option A — Cursor (personal skill)

Install into your personal skills directory so it is available across all projects:

```bash
git clone https://github.com/Mint323/instagram-comment-SKILL.git \
  ~/.cursor/skills/instagram-comment-users
```

Or symlink an existing clone:

```bash
ln -s /path/to/instagram-comment-SKILL ~/.cursor/skills/instagram-comment-users
```

Make sure `~/.cursor/skills/instagram-comment-users/.env` contains your `APIFY_API_TOKEN`, or export the token in your shell before asking the agent to run the script.

### Option B — Cursor (project skill)

For a single project, copy or symlink into that repo:

```bash
mkdir -p .cursor/skills
ln -s /path/to/instagram-comment-SKILL .cursor/skills/instagram-comment-users
```

Anyone who clones the project gets the skill definition; each user still needs their own Apify token in `.env`.

### Option C — Codex

Install into the Codex skills directory:

```bash
git clone https://github.com/Mint323/instagram-comment-SKILL.git \
  ~/.codex/skills/instagram-comment-users
```

The bundled `agents/openai.yaml` provides Codex display metadata. See [`SKILL.md`](./SKILL.md) for the full agent workflow.

### What the agent does

When the skill is loaded, the agent should:

1. Canonicalize the Instagram URL to `/reel|p|tv/<shortcode>/`
2. Run `scripts/fetch_reel_comment_users.py` with `--env-file`
3. Pass `--exclude-username` when the post owner is known
4. Return the path to `users_core_profile_without_post_owner.csv` and key counts from `summary.json`

## Design Notes

- **Top-level comments only.** Nested replies via `apify/instagram-comment-scraper` with `includeNestedComments=true` were slower and less cost-effective in prior testing.
- **Public content only.** The script does not fetch private or login-only Instagram data.
- **Cache-friendly.** Without `--restart`, an existing `comments.raw.json` in the output directory is reused — useful for re-normalizing without another Apify charge.

## FAQ

**Why is `.gitignore` committed to the repo?**

That is normal. `.gitignore` is the rule file that tells Git what *not* to track (`.env`, `.venv/`, output files). It should be shared with every clone so secrets and local artifacts are not accidentally pushed.

**Can I use this without an Agent?**

Yes. Clone the repo, install dependencies, set `APIFY_API_TOKEN`, and run the Python script directly.

**Why is there no `.env` in the repo?**

`.env` contains secrets. The repo only includes `.env.example` as a safe template.

## License

MIT

## Disclaimer

This tool is for legitimate research, outreach, and analysis on **public** Instagram content. You are responsible for complying with Instagram's Terms of Service, Apify's usage policies, and applicable privacy laws in your jurisdiction.
