#!/usr/bin/env python3
"""
Merge new scan results into network-results.json.

Reads scan output (from stdin or a log file), extracts JSON between
---JSON_START--- and ---JSON_END--- markers, deduplicates against
existing entries, and writes the merged result.

Usage:
  python3 merge-scan-results.py < scan-output.log
  python3 merge-scan-results.py /path/to/scan-output.log
"""

import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent
RESULTS_FILE = SCRIPT_DIR / "network-results.json"

START_MARKER = "---JSON_START---"
END_MARKER = "---JSON_END---"


def extract_json_from_text(text):
    """Extract JSON array between markers in scan output."""
    start = text.find(START_MARKER)
    end = text.find(END_MARKER)

    if start == -1 or end == -1:
        return None

    json_text = text[start + len(START_MARKER):end].strip()

    try:
        entries = json.loads(json_text)
        if isinstance(entries, list):
            return entries
        print(f"WARNING: JSON between markers is not an array (got {type(entries).__name__})")
        return None
    except json.JSONDecodeError as e:
        print(f"ERROR: Failed to parse JSON between markers: {e}")
        return None


def build_dedup_keys(entries):
    """Build set of dedup keys from existing entries."""
    keys = set()
    for entry in entries:
        # Title-based key (first 50 chars, lowercased)
        need = entry.get("need", "")
        offer = entry.get("offer", "")
        entry_type = entry.get("type", "Need")

        if entry_type == "Offer" and offer and not need:
            title = offer
        else:
            title = need or offer or ""

        title_key = title.strip().lower()[:50]
        if title_key:
            keys.add(("title", title_key))

        # Person-based key
        person_id = entry.get("person_id", "")
        source_group = entry.get("source_group", "")
        if person_id and title_key:
            keys.add(("person", person_id, source_group, title_key))

    return keys


def is_duplicate(entry, dedup_keys):
    """Check if a new entry is a duplicate of an existing one."""
    need = entry.get("need", "")
    offer = entry.get("offer", "")
    entry_type = entry.get("type", "Need")

    if entry_type == "Offer" and offer and not need:
        title = offer
    else:
        title = need or offer or ""

    title_key = title.strip().lower()[:50]
    person_id = entry.get("person_id", "")
    source_group = entry.get("source_group", "")

    if person_id and title_key:
        return ("person", person_id, source_group, title_key) in dedup_keys

    return ("title", title_key) in dedup_keys


def main():
    # Read scan output from file argument or stdin
    if len(sys.argv) > 1:
        log_path = Path(sys.argv[1])
        if not log_path.exists():
            print(f"ERROR: File not found: {log_path}")
            sys.exit(1)
        scan_text = log_path.read_text()
    else:
        scan_text = sys.stdin.read()

    # Extract new entries from scan output
    new_entries = extract_json_from_text(scan_text)
    if new_entries is None:
        print("No JSON markers found in scan output. Nothing to merge.")
        sys.exit(0)

    print(f"Extracted {len(new_entries)} entries from scan output.")

    if not new_entries:
        print("Empty array — no new entries this scan.")
        sys.exit(0)

    # Load existing results
    existing = []
    if RESULTS_FILE.exists():
        try:
            existing = json.load(open(RESULTS_FILE))
        except (json.JSONDecodeError, IOError) as e:
            print(f"WARNING: Could not read {RESULTS_FILE}: {e}")
            existing = []

    print(f"Existing entries: {len(existing)}")

    # Deduplicate
    dedup_keys = build_dedup_keys(existing)
    added = 0
    skipped = 0

    for entry in new_entries:
        # Ensure is_new flag
        entry["is_new"] = True

        if is_duplicate(entry, dedup_keys):
            skipped += 1
            continue

        existing.append(entry)
        added += 1

        # Add to dedup keys for same-batch dedup
        need = entry.get("need", "")
        offer = entry.get("offer", "")
        entry_type = entry.get("type", "Need")
        if entry_type == "Offer" and offer and not need:
            title = offer
        else:
            title = need or offer or ""
        title_key = title.strip().lower()[:50]
        if title_key:
            dedup_keys.add(("title", title_key))
        person_id = entry.get("person_id", "")
        source_group = entry.get("source_group", "")
        if person_id and title_key:
            dedup_keys.add(("person", person_id, source_group, title_key))

    # Write merged results
    with open(RESULTS_FILE, "w") as f:
        json.dump(existing, f, indent=2)

    print(f"Merged: {added} new, {skipped} duplicates skipped.")
    print(f"Total entries: {len(existing)}")


if __name__ == "__main__":
    main()
