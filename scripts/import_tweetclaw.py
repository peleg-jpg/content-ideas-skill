#!/usr/bin/env python3
"""Normalize a TweetClaw JSON or JSONL export into twitter_data.json shape."""

import argparse
import json
import re
import sys
from pathlib import Path


TEXT_KEYS = (
    "text",
    "full_text",
    "tweet_text",
    "content",
    "body",
    "caption",
)
URL_KEYS = ("url", "tweet_url", "status_url", "permalink")
AUTHOR_KEYS = ("author", "username", "screen_name", "handle")


def load_rows(path):
    """Load JSON arrays, JSON objects, or line-delimited JSON rows."""
    raw = path.read_text(encoding="utf-8").strip()
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        rows = []
        for line_number, line in enumerate(raw.splitlines(), start=1):
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise SystemExit(f"Invalid JSONL on line {line_number}: {exc}") from exc
        return rows
    if isinstance(parsed, list):
        return parsed
    if isinstance(parsed, dict):
        for key in ("tweets", "posts", "results", "data", "items"):
            value = parsed.get(key)
            if isinstance(value, list):
                return value
        return [parsed]
    raise SystemExit("TweetClaw export must be a JSON object, array, or JSONL file")


def first_text(row, keys):
    """Return the first non-empty string field in a row."""
    for key in keys:
        value = row.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def number_value(row, keys):
    """Return the first numeric value found in a row."""
    for key in keys:
        value = row.get(key)
        if isinstance(value, bool):
            continue
        if isinstance(value, (int, float)):
            return int(value)
        if isinstance(value, str) and value.isdigit():
            return int(value)
    return 0


def status_id(row, url):
    """Extract a stable status identifier when one is available."""
    for key in ("id", "tweet_id", "status_id", "rest_id"):
        value = row.get(key)
        if isinstance(value, (str, int)) and str(value).strip():
            return str(value).strip()
    match = re.search(r"/status(?:es)?/(\d+)", url)
    if match:
        return match.group(1)
    return url


def normalize_row(row):
    """Convert one TweetClaw row into a viral tweet string plus metadata."""
    if not isinstance(row, dict):
        return None
    text = first_text(row, TEXT_KEYS)
    if not text:
        return None
    url = first_text(row, URL_KEYS)
    author = first_text(row, AUTHOR_KEYS)
    likes = number_value(row, ("likes", "like_count", "favorite_count"))
    reposts = number_value(row, ("reposts", "retweets", "retweet_count"))
    replies = number_value(row, ("replies", "reply_count"))
    quotes = number_value(row, ("quotes", "quote_count"))
    engagement = likes + reposts + replies + quotes
    label = text
    if author:
        label = f"@{author.lstrip('@')}: {label}"
    return {
        "id": status_id(row, url),
        "label": label,
        "engagement": engagement,
        "url": url,
    }


def main():
    parser = argparse.ArgumentParser(description="Import TweetClaw X/Twitter source rows")
    parser.add_argument("--input", required=True, help="TweetClaw JSON or JSONL export")
    parser.add_argument("--topic", required=True, help="Topic used by the content ideas run")
    parser.add_argument("--output", required=True, help="Output twitter_data.json path")
    args = parser.parse_args()

    rows = load_rows(Path(args.input))
    normalized = []
    seen = set()
    for row in rows:
        item = normalize_row(row)
        if not item or item["id"] in seen:
            continue
        seen.add(item["id"])
        normalized.append(item)

    normalized.sort(key=lambda item: item["engagement"], reverse=True)
    output = {
        "topic": args.topic,
        "trending_hashtags": [],
        "viral_tweets": [item["label"] for item in normalized[:20]],
        "sources": {
            "tweetclaw_rows_read": len(rows),
            "tweetclaw_rows_used": len(normalized),
        },
        "note": "Imported from a reviewed TweetClaw export. Treat as read-only source evidence.",
    }
    Path(args.output).write_text(
        json.dumps(output, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(
        f"Imported {len(normalized)} TweetClaw rows into {args.output}",
        file=sys.stderr,
    )


if __name__ == "__main__":
    main()
