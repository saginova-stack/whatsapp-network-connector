#!/usr/bin/env python3
"""
Sync network-results.json to Obsidian vault 70-People/ folder.

Pipeline:
  1. Load network-results.json
  2. Resolve WhatsApp JID names via SQLite contacts DB
  3. For each entry, create or update an Obsidian person markdown file
  4. Auto-expire stale entries (New for 30+ days)
  5. Print sync summary

Configuration:
  Override the Obsidian path with the OBSIDIAN_PEOPLE_PATH environment variable.
  Default is ~/Obsidian/obsidian-vault/70-People
"""

import json
import os
import re
import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path

# Paths
SCRIPT_DIR = Path(__file__).parent
RESULTS_FILE = SCRIPT_DIR / "network-results.json"
WHATSAPP_DB = SCRIPT_DIR / "whatsapp-bridge" / "store" / "whatsapp.db"
OBSIDIAN_PEOPLE = Path(os.path.expanduser(
    os.environ.get("OBSIDIAN_PEOPLE_PATH", "~/Obsidian/obsidian-vault/70-People")
))

TODAY = datetime.now().strftime("%Y-%m-%d")
STALE_DAYS = 30


def load_results():
    if not RESULTS_FILE.exists():
        print("ERROR: network-results.json not found")
        sys.exit(1)
    with open(RESULTS_FILE) as f:
        return json.load(f)


def save_results(entries):
    with open(RESULTS_FILE, "w") as f:
        json.dump(entries, f, indent=2, ensure_ascii=False)


def resolve_name(jid):
    """Look up real name from WhatsApp contacts DB."""
    if not WHATSAPP_DB.exists():
        return None
    try:
        conn = sqlite3.connect(str(WHATSAPP_DB))
        cur = conn.cursor()
        # Try exact JID match
        cur.execute(
            "SELECT full_name, push_name, first_name FROM whatsmeow_contacts WHERE their_jid = ?",
            (jid,)
        )
        row = cur.fetchone()
        if not row:
            # Try without @lid / @s.whatsapp.net suffix, re-add both
            bare = jid.split("@")[0] if "@" in jid else jid
            for suffix in ["@lid", "@s.whatsapp.net"]:
                cur.execute(
                    "SELECT full_name, push_name, first_name FROM whatsmeow_contacts WHERE their_jid = ?",
                    (bare + suffix,)
                )
                row = cur.fetchone()
                if row:
                    break
        conn.close()
        if row:
            return row[0] or row[1] or row[2] or None
    except Exception as e:
        print(f"  Name resolution error: {e}")
    return None


def sanitize_filename(name):
    """Make a safe Obsidian filename from a person name."""
    name = re.sub(r'[<>:"/\\|?*]', '', name)
    name = name.replace('—', '-').replace('_', '-')
    name = re.sub(r'\s+', ' ', name).strip()
    return name[:80]


def find_existing_file(who):
    """Find if a person file already exists (case-insensitive match)."""
    if not OBSIDIAN_PEOPLE.exists():
        return None
    who_lower = who.lower()
    for f in OBSIDIAN_PEOPLE.iterdir():
        if f.suffix == '.md' and who_lower in f.stem.lower():
            return f
    return None


def parse_frontmatter(filepath):
    """Parse YAML frontmatter from an Obsidian file."""
    text = filepath.read_text(encoding='utf-8')
    if not text.startswith('---'):
        return {}, text
    end = text.find('---', 3)
    if end == -1:
        return {}, text
    fm_text = text[3:end].strip()
    body = text[end+3:].strip()
    fm = {}
    current_key = None
    current_list = None
    for line in fm_text.split('\n'):
        if line.startswith('  - '):
            if current_list is not None:
                current_list.append(line.strip('- ').strip())
            continue
        if ':' in line:
            if current_key and current_list is not None:
                fm[current_key] = current_list
            key, val = line.split(':', 1)
            key = key.strip()
            val = val.strip().strip('"')
            if val == '':
                current_key = key
                current_list = []
            else:
                fm[key] = val
                current_key = key
                current_list = None
    if current_key and current_list is not None:
        fm[current_key] = current_list
    return fm, body


def build_person_md(entry):
    """Build Obsidian markdown for a person entry."""
    who = entry.get('who', 'Unknown')
    company = ''
    if '(' in who and who.endswith(')'):
        parts = who.rsplit('(', 1)
        who_name = parts[0].strip()
        company = parts[1].rstrip(')')
    else:
        who_name = who

    # Build tags
    tags = ['type/person']
    rel = entry.get('relevance', 'None')
    if rel in ('High', 'Medium'):
        tags.append('topic/sales')
    cat = entry.get('category', '')
    if 'Hiring' in cat or 'Available' in cat:
        tags.append('topic/hiring')
    if any(kw in entry.get('need', '').lower() + entry.get('offer', '').lower()
           for kw in ['gpu', 'compute', 'h100', 'h200', 'b200', 'a100']):
        tags.append('topic/gpu')
    if any(kw in entry.get('need', '').lower() + entry.get('offer', '').lower()
           for kw in ['billing', 'invoice', 'accounting', 'bookkeeping', 'cfo', 'finance', 'fp&a']):
        tags.append('topic/finance')

    tags_yaml = '\n'.join(f'  - {t}' for t in tags)

    title = who_name
    if company:
        title = f"{who_name} - {company}"
    source = entry.get('source_group', '')
    if source and company == '':
        title = f"{who_name} - {source}"

    fm = f"""---
title: "{title}"
type: person
status: active
company: "{company}"
role: "{entry.get('person_role', '')}"
tags:
{tags_yaml}
crm_category: "{entry.get('category', '')}"
crm_status: "{entry.get('status', 'New')}"
crm_type: "{entry.get('type', 'Need')}"
crm_source_group: "{source}"
crm_relevance: "{rel}"
crm_date_posted: "{entry.get('date_posted', '')}"
created: {TODAY}
updated: {TODAY}
---"""

    body_parts = [f"\n# {title}\n"]

    need = entry.get('need', '')
    offer = entry.get('offer', '')

    if need:
        body_parts.append(f"## What They Need\n- {need}\n")
    if offer:
        body_parts.append(f"## What They Offer\n- {offer}\n")

    notes = entry.get('notes', '')
    rel_notes = entry.get('relevance_notes', '')
    match = entry.get('potential_match', '')

    if notes or rel_notes or match:
        body_parts.append("## Notes")
        if notes:
            body_parts.append(notes)
        if rel_notes:
            body_parts.append(f"Relevance: {rel_notes}")
        if match:
            body_parts.append(f"Potential match: {match}")
        body_parts.append("")

    body_parts.append("Related: [[CRM Network Connector]]")

    return fm + '\n' + '\n'.join(body_parts) + '\n', sanitize_filename(title)


def sync_entry_to_obsidian(entry):
    """Create or skip an Obsidian file for a network entry. Returns action taken."""
    who = entry.get('who', 'Unknown')
    if who == 'Unknown' or who.startswith('WhatsApp ID'):
        return 'skipped_unknown'

    existing = find_existing_file(who)
    if existing:
        return 'exists'

    md_content, filename = build_person_md(entry)
    filepath = OBSIDIAN_PEOPLE / f"{filename}.md"

    if filepath.exists():
        return 'exists'

    filepath.write_text(md_content, encoding='utf-8')
    entry['obsidian_file'] = str(filepath.name)
    return 'created'


def pull_obsidian_updates(entries):
    """Pull status/relationship changes from Obsidian back to JSON."""
    changes = 0
    if not OBSIDIAN_PEOPLE.exists():
        return changes

    who_to_idx = {}
    for i, e in enumerate(entries):
        who = e.get('who', '')
        if who:
            who_to_idx[who.lower()] = i

    for f in OBSIDIAN_PEOPLE.iterdir():
        if f.suffix != '.md':
            continue
        try:
            fm, body = parse_frontmatter(f)
        except Exception:
            continue

        title = fm.get('title', f.stem).lower()
        matched_idx = None
        for who_key, idx in who_to_idx.items():
            if who_key in title or title in who_key:
                matched_idx = idx
                break

        if matched_idx is None:
            continue

        entry = entries[matched_idx]
        obsidian_fields = {
            'crm_status': 'status',
            'crm_relationship': 'relationship',
        }
        for obs_key, json_key in obsidian_fields.items():
            obs_val = fm.get(obs_key, '')
            if obs_val and obs_val != entry.get(json_key, ''):
                entry[json_key] = obs_val
                changes += 1

    return changes


def expire_stale(entries):
    """Auto-expire entries stuck in New for 30+ days."""
    count = 0
    cutoff = (datetime.now() - timedelta(days=STALE_DAYS)).strftime("%Y-%m-%d")
    for e in entries:
        if e.get('status') == 'New' and e.get('date_posted', '') < cutoff:
            e['status'] = 'Expired'
            count += 1
    return count


def main():
    print(f"=== Obsidian Sync started at {datetime.now().isoformat()} ===")

    if not OBSIDIAN_PEOPLE.exists():
        print(f"ERROR: Obsidian People folder not found: {OBSIDIAN_PEOPLE}")
        print(f"  Set OBSIDIAN_PEOPLE_PATH env var to override the default location.")
        sys.exit(1)

    entries = load_results()
    print(f"Loaded {len(entries)} entries from network-results.json")

    # Phase 1: Resolve names
    names_resolved = 0
    for e in entries:
        who = e.get('who', '')
        if who == 'Unknown' or who.startswith('WhatsApp ID'):
            jid = e.get('person_id', '')
            if jid:
                name = resolve_name(jid)
                if name:
                    e['who'] = name
                    names_resolved += 1
                    print(f"  RESOLVED: {jid} → {name}")
    print(f"Names resolved: {names_resolved}")

    # Phase 2: Pull Obsidian updates → JSON
    pulled = pull_obsidian_updates(entries)
    print(f"Pulled from Obsidian: {pulled} changes")

    # Phase 3: Push new entries → Obsidian
    created = 0
    skipped = 0
    exists = 0
    for e in entries:
        if e.get('status') == 'Expired':
            continue
        result = sync_entry_to_obsidian(e)
        if result == 'created':
            created += 1
            print(f"  CREATED: {e.get('who', 'Unknown')}")
        elif result == 'exists':
            exists += 1
        else:
            skipped += 1

    # Phase 4: Auto-expire stale
    expired = expire_stale(entries)
    print(f"Auto-expired: {expired} stale entries")

    save_results(entries)

    follow_ups = sum(1 for e in entries
                     if e.get('follow_up_date', '') and e.get('follow_up_date', '') <= TODAY
                     and e.get('status') in ('New', 'Reached Out'))

    print(f"\n=== SYNC SUMMARY ===")
    print(f"NAMES RESOLVED: {names_resolved}")
    print(f"PULLED FROM OBSIDIAN: {pulled} changes")
    print(f"PUSHED TO OBSIDIAN: {created} new, {exists} already exist, {skipped} skipped")
    print(f"AUTO-EXPIRED: {expired} entries")
    print(f"FOLLOW-UP QUEUE: {follow_ups} entries due today or overdue")
    print(f"TOTAL ENTRIES: {len(entries)}")


if __name__ == "__main__":
    main()
