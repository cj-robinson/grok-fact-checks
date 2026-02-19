#!/usr/bin/env python3
"""
Collate all edit JSON files from data/ into a single deduplicated CSV.
Uses the same deduplication logic as compare_edits.py (keeps most recent by updatedAt).
"""

import csv
import json
import glob
import os
from datetime import datetime

DATA_DIR = "data/"
OUTPUT_FILE = "results/all_edits.csv"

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
    if not ts:
        return ""
    try:
        return datetime.fromtimestamp(int(ts)).isoformat()
    except (ValueError, OSError):
        return ts


def load_and_combine_jsons(data_dir):
    all_edits = {}
    json_files = glob.glob(os.path.join(data_dir, "*.json"))

    print(f"Found {len(json_files)} JSON files in {data_dir}")

    for json_file in json_files:
        print(f"  Loading: {os.path.basename(json_file)}...")
        try:
            with open(json_file, "r", encoding="utf-8") as f:
                data = json.load(f)

            edits = data.get("editRequests", data) if isinstance(data, dict) else data
            if not isinstance(edits, list):
                print(f"    Warning: Unexpected format in {json_file}, skipping.")
                continue

            for edit in edits:
                edit_id = edit.get("id")
                if edit_id:
                    if edit_id in all_edits:
                        existing_updated = int(all_edits[edit_id].get("updatedAt", 0) or 0)
                        new_updated = int(edit.get("updatedAt", 0) or 0)
                        if new_updated > existing_updated:
                            all_edits[edit_id] = edit
                    else:
                        all_edits[edit_id] = edit

            print(f"    Loaded {len(edits)} edits (running unique total: {len(all_edits)})")

        except json.JSONDecodeError as e:
            print(f"    Error parsing {json_file}: {e}")
        except Exception as e:
            print(f"    Error loading {json_file}: {e}")

    print(f"\nTotal unique edits after deduplication: {len(all_edits)}")
    return list(all_edits.values())


def write_csv(edits, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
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
    edits = load_and_combine_jsons(DATA_DIR)
    if edits:
        write_csv(edits, OUTPUT_FILE)
    else:
        print("No edits found.")
