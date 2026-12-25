
#!/usr/bin/env python3
"""
Export movies from Plex Cloud Watch History to a Letterboxd-compatible CSV.
Does not connect to Plex Media Server.
The token is requested interactively without being saved to disk.
"""

import csv
import getpass
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

API_URL = "https://community.plex.tv/api"
PAGE_SIZE = 50

QUERY = """
query GetWatchHistoryHub(
    $uuid: ID = "",
    $first: PaginationInt!,
    $after: String
) {
  user(id: $uuid) {
    watchHistory(first: $first, after: $after) {
      nodes {
        metadataItem {
          id
          title
          type
          year
          key
          publicPagesURL
          originallyAvailableAt
        }
        date
        id
      }
      pageInfo {
        hasNextPage
        hasPreviousPage
        endCursor
      }
    }
  }
}
"""


def post_graphql(token, client_id, user_uuid, after=None):
    variables = {
        "first": PAGE_SIZE,
        "uuid": user_uuid,
    }

    if after:
        variables["after"] = after

    payload = {
        "query": QUERY,
        "variables": variables,
        "operationName": "GetWatchHistoryHub",
    }

    body = json.dumps(payload).encode("utf-8")

    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "Origin": "https://app.plex.tv",
        "Referer": "https://app.plex.tv/",
        "X-Plex-Token": token,
        "X-Plex-Client-Identifier": client_id,
        "X-Plex-Product": "Plex Web",
        "X-Plex-Platform": "Python",
        "X-Plex-Version": "4.163.0",
        "User-Agent": "Plex-Watch-History-Exporter/1.1",
    }

    req = urllib.request.Request(
        API_URL,
        data=body,
        headers=headers,
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=45) as response:
            data = json.loads(response.read().decode("utf-8"))

    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(
            "utf-8", errors="replace"
        )[:2000]
        raise RuntimeError(
            f"Plex API HTTP {exc.code}: {detail}"
        ) from exc

    except urllib.error.URLError as exc:
        raise RuntimeError(
            f"Failed to connect to Plex: {exc}"
        ) from exc

    if data.get("errors"):
        raise RuntimeError(
            "Plex GraphQL error: "
            + json.dumps(data["errors"], ensure_ascii=False)
        )

    return data


def format_watch_date(value):
    if not value:
        return ""

    text = str(value).strip()
    if not text:
        return ""

    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if parsed.tzinfo is not None:
            parsed = parsed.astimezone(timezone.utc)
        return parsed.date().isoformat()
    except ValueError:
        return text[:10] if len(text) >= 10 else ""


def normalize_movie(item, history_node):
    if not isinstance(item, dict):
        return None

    if (item.get("type") or "").lower() != "movie":
        return None

    title = (item.get("title") or "").strip()

    if not title:
        return None

    year = item.get("year")

    if not year and item.get("originallyAvailableAt"):
        year = str(item["originallyAvailableAt"])[:4]

    return {
        "plex_metadata_id": item.get("id"),
        "title": title,
        "year": year or "",
        "plex_key": item.get("key") or "",
        "plex_url": item.get("publicPagesURL") or "",
        "history_entry_id": history_node.get("id"),
        "view_date": format_watch_date(history_node.get("date")),
    }


def main():
    print("Plex Cloud → Letterboxd CSV")
    print(
        "This tool queries Plex Cloud; "
        "it does not contact your Plex Media Server."
    )
    print()

    token = (
        (os.environ.get("PLEX_TOKEN") or "").strip()
        or getpass.getpass(
            "Plex token (will not be saved): "
        ).strip()
    )

    if not token:
        sys.exit("Missing Plex token.")

    env_uuid = (os.environ.get("PLEX_USER_UUID") or "").strip()

    if env_uuid:
        typed_uuid = getpass.getpass(
            f"Plex profile UUID [{env_uuid}]: "
        ).strip()
        user_uuid = typed_uuid or env_uuid
    else:
        user_uuid = getpass.getpass(
            "Plex profile UUID: "
        ).strip()

    if not user_uuid:
        sys.exit("Missing Plex profile UUID.")

    client_id = (
        (os.environ.get("PLEX_CLIENT_IDENTIFIER") or "").strip()
        or "plex-letterboxd-exporter"
    )

    all_nodes = []
    after = None
    page = 0

    while True:
        page += 1
        print(f"Fetching page {page}...", flush=True)

        result = post_graphql(
            token,
            client_id,
            user_uuid,
            after,
        )

        user = (result.get("data") or {}).get("user")

        if user is None:
            raise RuntimeError(
                "Plex response does not contain data.user. "
                "Verify your UUID and token."
            )

        history = user.get("watchHistory") or {}
        nodes = history.get("nodes") or []

        all_nodes.extend(nodes)

        page_info = history.get("pageInfo") or {}

        if not page_info.get("hasNextPage"):
            break

        next_cursor = page_info.get("endCursor")

        if not next_cursor or next_cursor == after:
            raise RuntimeError(
                "Pagination stopped: "
                "missing or unchanged endCursor."
            )

        after = next_cursor
        time.sleep(0.25)

    movies_by_key = {}

    for node in all_nodes:
        item = node.get("metadataItem") or {}
        movie = normalize_movie(item, node)

        if not movie:
            continue

        plex_id = movie.get("plex_metadata_id")

        if plex_id:
            key = ("plex", str(plex_id))
        else:
            key = (
                "title",
                movie["title"].casefold(),
                str(movie["year"]),
            )

        existing = movies_by_key.get(key)
        if existing is None:
            movies_by_key[key] = movie
            continue

        if movie["view_date"] and (
            not existing["view_date"]
            or movie["view_date"] > existing["view_date"]
        ):
            existing["view_date"] = movie["view_date"]
            existing["history_entry_id"] = movie["history_entry_id"]

    movies = sorted(
        movies_by_key.values(),
        key=lambda x: (
            str(x["title"]).casefold(),
            str(x["year"]),
        ),
    )

    out_dir = Path("export")
    out_dir.mkdir(exist_ok=True)

    raw_path = out_dir / "plex_movies.json"
    csv_path = out_dir / "letterboxd_import.csv"
    review_path = out_dir / "unmatched_movies.csv"

    raw_path.write_text(
        json.dumps(movies, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    with csv_path.open(
        "w",
        newline="",
        encoding="utf-8-sig",
    ) as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["Title", "Year", "WatchedDate"],
        )
        writer.writeheader()

        for movie in movies:
            writer.writerow({
                "Title": movie["title"],
                "Year": movie["year"],
                "WatchedDate": movie["view_date"],
            })

    with review_path.open(
        "w",
        newline="",
        encoding="utf-8-sig",
    ) as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "Title",
                "Year",
                "PlexMetadataID",
                "WatchedDate",
            ],
        )
        writer.writeheader()

        for movie in movies:
            writer.writerow({
                "Title": movie["title"],
                "Year": movie["year"],
                "PlexMetadataID": (
                    movie["plex_metadata_id"] or ""
                ),
                "WatchedDate": movie["view_date"],
            })

    print(f"Total Watch History entries: {len(all_nodes)}")
    print(f"Unique movies exported: {len(movies)}")
    print(f"Letterboxd CSV: {csv_path.resolve()}")
    print(f"JSON: {raw_path.resolve()}")
    print(f"Review file: {review_path.resolve()}")
    print()
    print(
        "Import the CSV at https://letterboxd.com/import/"
    )
    print(
        "Carefully review the match preview before confirming."
    )
    print(
        "The CSV includes title, year, and watch date."
    )


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nOperation cancelled.")
        sys.exit(130)
    except Exception as exc:
        print(f"\nERROR: {exc}", file=sys.stderr)
        sys.exit(1)
