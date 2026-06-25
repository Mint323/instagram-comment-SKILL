"""Fetch username-deduped Instagram comment users from a reel/post.

Default strategy:
    - Run scrapesmith/instagram-comments-scraper for top-level public comments.
    - Normalize commenter profile fields.
    - Dedupe by owner_username.
    - Optionally remove the post owner username.

Environment:
    APIFY_API_TOKEN is required. Put it in the environment or pass --env-file.

Example:
    python Ins_email/fetch_reel_comment_users_best.py \
        --url "https://www.instagram.com/reel/DVhm8MnAsyV/" \
        --exclude-username liamjohnston.ai
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence
from urllib.parse import urlparse

import requests

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover
    load_dotenv = None


SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
DEFAULT_ENV_FILE = PROJECT_ROOT / ".env"
DEFAULT_API_BASE = "https://api.apify.com/v2"
DEFAULT_ACTOR_ID = "scrapesmith/instagram-comments-scraper"
TERMINAL_STATUSES = {"SUCCEEDED", "FAILED", "ABORTED", "TIMED-OUT"}

RAW_COMMENT_FIELDS = [
    "id",
    "post_url",
    "comment_url",
    "text",
    "timestamp",
    "likes_count",
    "replies_count",
    "owner_username",
    "owner_user_id",
    "owner_full_name",
    "owner_is_verified",
    "owner_is_private",
    "owner_is_mentionable",
    "owner_profile_pic_url",
    "raw_json",
]

USER_FIELDS = [
    "owner_username",
    "profile_url",
    "owner_user_id",
    "owner_full_name",
    "owner_is_verified",
    "owner_is_private",
    "owner_is_mentionable",
    "owner_profile_pic_url",
    "comment_count",
    "first_timestamp",
    "latest_timestamp",
    "sample_text",
]


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def load_env(env_file: Path) -> None:
    if load_dotenv is not None and env_file.exists():
        load_dotenv(env_file)
        return
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def get_apify_token() -> str:
    token = (os.getenv("APIFY_API_TOKEN") or os.getenv("APIFY_TOKEN") or "").strip()
    if not token:
        raise RuntimeError("APIFY_API_TOKEN or APIFY_TOKEN is not set.")
    return token


def actor_path(actor_id: str) -> str:
    return actor_id.replace("/", "~")


def shortcode_from_url(url: str) -> str:
    match = re.search(r"/(?:reels?|p|tv)/([^/?#]+)/?", url)
    if match:
        return match.group(1)
    parsed = urlparse(url)
    return (parsed.path or "instagram_comments").strip("/").replace("/", "_") or "instagram_comments"


def canonical_instagram_url(url: str) -> str:
    match = re.search(r"/(reels?|p|tv)/([^/?#]+)/?", url)
    if match:
        media_type = "reel" if match.group(1) in {"reel", "reels"} else match.group(1)
        return f"https://www.instagram.com/{media_type}/{match.group(2)}/"
    return url.split("?", 1)[0]


def default_output_dir(url: str) -> Path:
    return PROJECT_ROOT / "api_test_outputs" / f"instagram_comment_users_{shortcode_from_url(url)}"


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    tmp_path.replace(path)


def write_jsonl(path: Path, rows: Iterable[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    with tmp_path.open("w", encoding="utf-8") as file:
        for row in rows:
            file.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
    tmp_path.replace(path)


def write_csv(path: Path, rows: Iterable[Dict[str, Any]], fields: Sequence[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    with tmp_path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(fields), extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    tmp_path.replace(path)


def load_json_list(path: Path) -> List[Dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise RuntimeError(f"Expected JSON list: {path}")
    return [item for item in data if isinstance(item, dict)]


def request_json(
    method: str,
    url: str,
    token: str,
    *,
    params: Optional[Dict[str, Any]] = None,
    payload: Optional[Dict[str, Any]] = None,
    timeout: int = 60,
) -> Dict[str, Any]:
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        "User-Agent": "instagram-comment-users/1.0",
    }
    if payload is not None:
        headers["Content-Type"] = "application/json"
    response = requests.request(method, url, params=params, json=payload, headers=headers, timeout=timeout)
    response.raise_for_status()
    data = response.json()
    if not isinstance(data, dict):
        raise RuntimeError(f"Unexpected JSON type: {type(data).__name__}")
    return data


def start_actor_run(api_base: str, actor_id: str, token: str, actor_input: Dict[str, Any], timeout: int) -> Dict[str, Any]:
    url = f"{api_base.rstrip('/')}/acts/{actor_path(actor_id)}/runs"
    response = request_json("POST", url, token, params={"timeout": timeout}, payload=actor_input)
    run = response.get("data")
    if not isinstance(run, dict):
        raise RuntimeError("Apify run response did not include data object.")
    return run


def get_actor_run(api_base: str, run_id: str, token: str) -> Dict[str, Any]:
    response = request_json("GET", f"{api_base.rstrip('/')}/actor-runs/{run_id}", token)
    run = response.get("data")
    if not isinstance(run, dict):
        raise RuntimeError("Apify get-run response did not include data object.")
    return run


def download_dataset(api_base: str, dataset_id: str, token: str, limit: int) -> List[Dict[str, Any]]:
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        "User-Agent": "instagram-comment-users/1.0",
    }
    response = requests.get(
        f"{api_base.rstrip('/')}/datasets/{dataset_id}/items",
        params={"format": "json", "clean": "true", "limit": limit},
        headers=headers,
        timeout=300,
    )
    response.raise_for_status()
    data = response.json()
    if not isinstance(data, list):
        raise RuntimeError(f"Unexpected dataset JSON type: {type(data).__name__}")
    return [item for item in data if isinstance(item, dict)]


def fetch_scrapesmith_comments(args: argparse.Namespace, token: str, post_url: str, output_dir: Path) -> List[Dict[str, Any]]:
    raw_path = output_dir / "comments.raw.json"
    state_path = output_dir / "state.json"
    if raw_path.exists() and not args.restart:
        items = load_json_list(raw_path)
        print(f"Using existing raw comments: {len(items)} ({raw_path})", flush=True)
        return items

    actor_input = {
        "postUrls": [post_url],
        "maxCommentsPerPost": args.max_comments_per_post,
        "sortOrder": args.sort_order,
    }
    run = start_actor_run(args.api_base, args.actor_id, token, actor_input, args.run_timeout)
    state = {
        "actor_id": args.actor_id,
        "actor_input": actor_input,
        "run_id": run.get("id"),
        "run_status": run.get("status"),
        "started_at": utc_now_iso(),
    }
    write_json(state_path, state)
    print(f"Started run {run.get('id')} status={run.get('status')}", flush=True)

    while run.get("status") not in TERMINAL_STATUSES:
        time.sleep(args.poll_interval)
        run = get_actor_run(args.api_base, state["run_id"], token)
        state.update({"run_status": run.get("status"), "stats": run.get("stats")})
        write_json(state_path, state)
        stats = run.get("stats") if isinstance(run.get("stats"), dict) else {}
        print(f"status={run.get('status')} runtime={stats.get('runTimeSecs')}", flush=True)

    state.update(
        {
            "run_status": run.get("status"),
            "finished_at": utc_now_iso(),
            "stats": run.get("stats"),
            "default_dataset_id": run.get("defaultDatasetId"),
        }
    )
    write_json(state_path, state)

    if run.get("status") != "SUCCEEDED":
        raise RuntimeError(f"Actor run ended with status={run.get('status')}; state={state_path}")
    dataset_id = run.get("defaultDatasetId")
    if not dataset_id:
        raise RuntimeError("Actor run succeeded but defaultDatasetId was missing.")

    items = download_dataset(args.api_base, dataset_id, token, args.dataset_limit)
    write_json(raw_path, items)
    state.update({"raw_count": len(items), "raw_path": str(raw_path), "downloaded_at": utc_now_iso()})
    write_json(state_path, state)
    print(f"Downloaded comments: {len(items)}", flush=True)
    return items


def clean_username(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip().lstrip("@").lower()


def first_present(*values: Any) -> Any:
    for value in values:
        if value not in (None, ""):
            return value
    return None


def as_bool(value: Any) -> Any:
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, str):
        lowered = value.lower()
        if lowered in {"true", "1", "yes"}:
            return True
        if lowered in {"false", "0", "no"}:
            return False
    return value


def normalize_comment(item: Dict[str, Any], post_url: str) -> Optional[Dict[str, Any]]:
    owner = item.get("owner") if isinstance(item.get("owner"), dict) else {}
    comment_id = first_present(item.get("commentId"), item.get("id"), item.get("comment_id"))
    username = clean_username(first_present(item.get("ownerUsername"), item.get("username"), owner.get("username")))
    if not username:
        return None
    return {
        "id": str(comment_id) if comment_id is not None else None,
        "post_url": first_present(item.get("postUrl"), post_url),
        "comment_url": item.get("commentUrl"),
        "text": item.get("text"),
        "timestamp": item.get("timestamp"),
        "likes_count": item.get("likesCount"),
        "replies_count": first_present(item.get("repliesCount"), item.get("childCommentCount")),
        "owner_username": username,
        "owner_user_id": str(first_present(item.get("userId"), owner.get("id")) or ""),
        "owner_full_name": first_present(item.get("userFullName"), owner.get("full_name")),
        "owner_is_verified": as_bool(first_present(item.get("isVerified"), owner.get("is_verified"))),
        "owner_is_private": as_bool(first_present(item.get("isPrivate"), owner.get("is_private"))),
        "owner_is_mentionable": as_bool(first_present(item.get("isMentionable"), owner.get("is_mentionable"))),
        "owner_profile_pic_url": first_present(item.get("ownerProfilePicUrl"), owner.get("profile_pic_url")),
        "raw_json": json.dumps(item, ensure_ascii=False, sort_keys=True),
    }


def normalize_comments(items: List[Dict[str, Any]], post_url: str) -> List[Dict[str, Any]]:
    seen_ids = set()
    rows: List[Dict[str, Any]] = []
    for item in items:
        row = normalize_comment(item, post_url)
        if row is None:
            continue
        key = row.get("id") or f"{row['owner_username']}|{row.get('timestamp')}|{row.get('text')}"
        if key in seen_ids:
            continue
        seen_ids.add(key)
        rows.append(row)
    rows.sort(key=lambda row: (str(row.get("timestamp") or ""), str(row.get("id") or "")))
    return rows


def timestamp_value(row: Dict[str, Any]) -> str:
    return str(row.get("timestamp") or "")


def pick_value(rows: List[Dict[str, Any]], key: str) -> Any:
    for row in rows:
        if row.get(key) not in (None, ""):
            return row.get(key)
    return None


def dedupe_users(comment_rows: List[Dict[str, Any]], exclude_username: Optional[str]) -> List[Dict[str, Any]]:
    groups: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for row in comment_rows:
        username = clean_username(row.get("owner_username"))
        if username and username != exclude_username:
            groups[username].append(row)

    users: List[Dict[str, Any]] = []
    for username, rows in groups.items():
        rows = sorted(rows, key=timestamp_value)
        texts = [str(row.get("text")) for row in rows if row.get("text") not in (None, "")]
        users.append(
            {
                "owner_username": username,
                "profile_url": f"https://www.instagram.com/{username}/",
                "owner_user_id": pick_value(rows, "owner_user_id"),
                "owner_full_name": pick_value(rows, "owner_full_name"),
                "owner_is_verified": pick_value(rows, "owner_is_verified"),
                "owner_is_private": pick_value(rows, "owner_is_private"),
                "owner_is_mentionable": pick_value(rows, "owner_is_mentionable"),
                "owner_profile_pic_url": pick_value(rows, "owner_profile_pic_url"),
                "comment_count": len(rows),
                "first_timestamp": rows[0].get("timestamp") if rows else None,
                "latest_timestamp": rows[-1].get("timestamp") if rows else None,
                "sample_text": texts[-1] if texts else None,
            }
        )
    users.sort(key=lambda row: (-int(row.get("comment_count") or 0), row.get("owner_username") or ""))
    return users


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Fetch username-deduped Instagram comment users.")
    parser.add_argument("--url", required=True, help="Instagram reel/post URL.")
    parser.add_argument("--output-dir", type=Path, help="Output directory. Defaults to api_test_outputs by shortcode.")
    parser.add_argument("--env-file", type=Path, default=DEFAULT_ENV_FILE)
    parser.add_argument("--api-base", default=os.getenv("APIFY_API_BASE", DEFAULT_API_BASE))
    parser.add_argument("--actor-id", default=DEFAULT_ACTOR_ID)
    parser.add_argument("--max-comments-per-post", type=int, default=10000)
    parser.add_argument("--sort-order", default="recent_activity", choices=["popular", "recent_activity"])
    parser.add_argument("--dataset-limit", type=int, default=100000)
    parser.add_argument("--run-timeout", type=int, default=7200)
    parser.add_argument("--poll-interval", type=float, default=10.0)
    parser.add_argument("--exclude-username", help="Username to remove from final user CSV, usually the post owner.")
    parser.add_argument("--restart", action="store_true", help="Ignore cached comments.raw.json and start a fresh actor run.")
    parser.add_argument("--raw-items", type=Path, help="Use existing actor dataset JSON for local normalization/testing.")
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    load_env(args.env_file)

    post_url = canonical_instagram_url(args.url)
    output_dir = args.output_dir or default_output_dir(post_url)
    output_dir.mkdir(parents=True, exist_ok=True)
    exclude_username = clean_username(args.exclude_username)

    print(f"Post URL: {post_url}")
    print(f"Output dir: {output_dir}")
    if exclude_username:
        print(f"Excluding username: {exclude_username}")

    if args.raw_items:
        raw_items = load_json_list(args.raw_items)
        write_json(output_dir / "comments.raw.json", raw_items)
        print(f"Loaded raw comments: {len(raw_items)} ({args.raw_items})")
    else:
        token = get_apify_token()
        raw_items = fetch_scrapesmith_comments(args, token, post_url, output_dir)

    comments = normalize_comments(raw_items, post_url)
    users = dedupe_users(comments, exclude_username)

    comments_csv = output_dir / "comments_normalized.csv"
    users_csv = output_dir / "users_core_profile_without_post_owner.csv"
    users_jsonl = output_dir / "users_core_profile_without_post_owner.jsonl"
    summary_path = output_dir / "summary.json"

    write_csv(comments_csv, comments, RAW_COMMENT_FIELDS)
    write_csv(users_csv, users, USER_FIELDS)
    write_jsonl(users_jsonl, users)
    summary = {
        "created_at": utc_now_iso(),
        "post_url": post_url,
        "actor_id": args.actor_id,
        "sort_order": args.sort_order,
        "raw_comment_rows": len(raw_items),
        "normalized_comment_rows": len(comments),
        "unique_usernames": len(users),
        "excluded_username": exclude_username or None,
        "outputs": {
            "users_csv": str(users_csv),
            "users_jsonl": str(users_jsonl),
            "comments_csv": str(comments_csv),
            "summary": str(summary_path),
        },
        "note": "Default flow uses top-level public comments only via Scrapesmith for speed/cost stability.",
    }
    write_json(summary_path, summary)

    print("Done.")
    print(f"Normalized comments: {len(comments)}")
    print(f"Unique users: {len(users)}")
    print(f"Users CSV: {users_csv}")
    print(f"Summary: {summary_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
