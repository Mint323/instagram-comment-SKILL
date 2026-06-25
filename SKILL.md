---
name: instagram-comment-users
description: Fetch username-deduped Instagram comment users from a public Instagram reel/post URL using Apify Scrapesmith. Use when Codex needs to scrape Instagram comment authors, produce a compact people/profile CSV, dedupe by username, or reuse the proven cost-effective top-level-comment workflow without nested replies.
---

# Instagram Comment Users

Use the bundled script for the stable, cost-effective path:

```bash
python scripts/fetch_reel_comment_users.py \
  --url "https://www.instagram.com/reel/SHORTCODE/" \
  --env-file /path/to/.env \
  --exclude-username post_owner_username
```

The script runs `scrapesmith/instagram-comments-scraper`, downloads the actor dataset, normalizes comment author fields, dedupes by `owner_username`, and writes a compact user CSV.

## Environment

Require `APIFY_API_TOKEN` in the shell environment or in the file passed via `--env-file`.

Do not hardcode secrets in prompts, scripts, or skill files. Use `.env.example` as the template only.

## Main Outputs

The default output directory is:

```text
api_test_outputs/instagram_comment_users_<shortcode>/
```

Important files:

```text
users_core_profile_without_post_owner.csv
users_core_profile_without_post_owner.jsonl
comments_normalized.csv
comments.raw.json
summary.json
```

Core user fields:

```text
owner_username
profile_url
owner_user_id
owner_full_name
owner_is_verified
owner_is_private
owner_is_mentionable
owner_profile_pic_url
comment_count
first_timestamp
latest_timestamp
sample_text
```

## Workflow

1. Canonicalize the Instagram URL to `/reel|p|tv/<shortcode>/`.
2. Run the script from this skill or copy it into the working repo if the user wants a project-local artifact.
3. Pass `--exclude-username` when the post owner is known. If unknown, omit it rather than guessing unless the user asks.
4. Check `summary.json` for `raw_comment_rows`, `normalized_comment_rows`, and `unique_usernames`.
5. Return the path to `users_core_profile_without_post_owner.csv` and the key counts.

## Notes

- This skill intentionally uses top-level comments only. In prior testing, nested replies via `apify/instagram-comment-scraper` with `includeNestedComments=true` were much slower and less cost-effective.
- Use `--restart` to force a fresh actor run. Without it, existing `comments.raw.json` in the output directory is reused.
- Use `--raw-items /path/to/comments.raw.json` to test normalization without calling Apify.
- The script does not fetch private or login-only Instagram data.
