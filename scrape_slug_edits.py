import requests
import csv
import time
import random
from datetime import datetime

SLUG = "Elon_Musk"
LIMIT = 50
BASE_URL = "https://grokipedia.com/api/list-edit-requests-by-slug"

CSV_FIELDS = [
    "id", "slug", "status", "type", "source", "summary",
    "sectionTitle", "editStartHeader", "editEndHeader",
    "originalContent", "proposedContent",
    "reviewReason", "reviewedBy",
    "createdAt", "updatedAt", "reviewedAt",
    "upvoteCount", "downvoteCount",
    "userId", "language", "detectedLanguage", "localeScope",
]


def ts_to_iso(ts):
    """Convert unix timestamp string to ISO datetime, or return as-is."""
    if not ts:
        return ""
    try:
        return datetime.fromtimestamp(int(ts)).isoformat()
    except (ValueError, OSError):
        return ts


def fetch_all_edits():
    offset = 0
    all_edits = []

    while True:
        params = {"slug": SLUG, "limit": LIMIT, "offset": offset}
        print(f"Fetching offset {offset}...")
        try:
            resp = requests.get(BASE_URL, params=params, timeout=30)
            resp.raise_for_status()
            data = resp.json()
        except Exception as e:
            print(f"Error at offset {offset}: {e}")
            break

        edits = data.get("editRequests", [])
        if not edits:
            print("No more edits.")
            break

        all_edits.extend(edits)
        print(f"  Got {len(edits)} edits (total: {len(all_edits)}, API totalCount: {data.get('totalCount')})")

        if not data.get("hasMore", False):
            break

        offset += len(edits)
        time.sleep(random.uniform(1, 3))

    return all_edits


def write_csv(edits, path):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS, extrasaction="ignore")
        writer.writeheader()
        for e in edits:
            row = {k: e.get(k, "") for k in CSV_FIELDS}
            for ts_field in ("createdAt", "updatedAt", "reviewedAt"):
                row[ts_field] = ts_to_iso(row[ts_field])
            writer.writerow(row)
    print(f"Wrote {len(edits)} rows to {path}")


if __name__ == "__main__":
    edits = fetch_all_edits()
    if edits:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        out_path = f"results/elon_musk_edits_{timestamp}.csv"
        write_csv(edits, out_path)
    else:
        print("No edits collected.")
