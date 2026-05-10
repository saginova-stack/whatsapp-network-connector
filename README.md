# whatsapp-network-connector

A Claude Code skill + scripts that turn your WhatsApp into a personal CRM. Auto-scans group chats and DMs every day, extracts leads/offers/follow-ups, deduplicates against a JSON store, and syncs the results into your Obsidian vault.

Built on top of [lharries/whatsapp-mcp](https://github.com/lharries/whatsapp-mcp) — that repo gives you the WhatsApp bridge; this one gives you the network-connector workflow.

## What it does

Every time you say `rescan` to Claude Code, the skill:

1. Queries your local WhatsApp SQLite DB for messages since the last scan
2. Identifies needs, offers, and unanswered DMs across your priority communities
3. Resolves WhatsApp JIDs to real names via your contacts DB
4. Cross-matches needs against offers (in this scan + everyone already in your CRM)
5. Writes new entries into `network-results.json`
6. Syncs each new person into your Obsidian `70-People/` folder as a markdown file

You can run it on demand or via the included `cron/scan-network.sh` for daily automation.

## Prerequisites

1. **Working WhatsApp bridge** from [lharries/whatsapp-mcp](https://github.com/lharries/whatsapp-mcp). Get that running first — you should see `messages.db` and `whatsapp.db` populating in `whatsapp-bridge/store/`.
2. **Claude Code** installed: <https://claude.com/claude-code>
3. **Obsidian vault** with a `70-People/` folder (folder structure is configurable — see `scripts/sync-to-obsidian.py`).
4. **Python 3** (no extra packages — only stdlib)
5. **sqlite3** CLI (preinstalled on macOS/Linux)

## Install

```bash
# 1. Clone Luke's WhatsApp bridge and get it running
git clone https://github.com/lharries/whatsapp-mcp.git
cd whatsapp-mcp
# Follow the README there to authenticate and start the bridge

# 2. Drop these files in
git clone https://github.com/saginova-stack/whatsapp-network-connector.git /tmp/wnc
cp /tmp/wnc/scripts/*.py .
cp /tmp/wnc/prompts/scan-network.md .
cp /tmp/wnc/cron/scan-network.sh .
cp /tmp/wnc/CLAUDE.md.example CLAUDE.md   # then edit for your context
chmod +x scan-network.sh

# 3. Install the rescan skill
mkdir -p ~/.claude/skills/rescan
cp /tmp/wnc/skills/rescan/SKILL.md ~/.claude/skills/rescan/SKILL.md
# Then edit the priority businesses + community list in SKILL.md
```

## Configure

Three files need a personal touch — none of them require code:

### 1. `CLAUDE.md` (project memory)

Edit the placeholders to describe your businesses, communities, and Obsidian vault location. This is what Claude reads when you ask it to do anything in this directory.

### 2. `~/.claude/skills/rescan/SKILL.md`

The rescan skill ships with placeholder priority businesses ("Business 1, Business 2") and example communities. Replace with yours. Claude uses the priority list to mark leads as `High`/`Medium`/`Low`/`None` relevance.

### 3. `scripts/sync-to-obsidian.py`

Path defaults to `~/Obsidian/obsidian-vault/70-People`. Override via env var:

```bash
export OBSIDIAN_PEOPLE_PATH="$HOME/Documents/MyVault/People"
python3 sync-to-obsidian.py
```

## Use

**On demand from Claude Code:**

```
> rescan
```

That's it. The skill reads your WhatsApp DB, finds new leads, and syncs to Obsidian. Outputs a digest with priority leads, DM follow-ups, and matches found.

**Daily automation (cron):**

```bash
crontab -e
# Add: run every day at 9 PM
0 21 * * * "/path/to/whatsapp-mcp/scan-network.sh"
```

Logs go to `logs/scan-YYYY-MM-DD_HHMMSS.log`. The script auto-cleans logs older than 30 days.

## How the data flows

```
WhatsApp messages.db
      ↓
   scan-network.md    ← Claude reads this prompt + queries SQLite
      ↓
  /tmp/scan-output.log    (JSON + DM follow-ups between markers)
      ↓
  merge-scan-results.py   (dedup + append)
      ↓
  network-results.json    (your CRM source of truth)
      ↓
  sync-to-obsidian.py     (write markdown files)
      ↓
  Obsidian 70-People/     (you edit notes & status here; changes pull back to JSON)
```

The Obsidian → JSON pull-back means **you can edit `crm_status` and `crm_relationship` in any person file** and the next sync will reflect that in your JSON. That's the bidirectional bit.

## CRM schema

Each person in `70-People/` has YAML frontmatter:

```yaml
---
title: "Person Name - Company"
type: person
crm_category: "Hiring | Service Needed | Partnership | Intro Request | Lead / Prospect | Vendor Search | Software/Tools | Legal/Compliance | Funding | Available for Work | New OG Member"
crm_status: "New | Reached Out | Connected | Matched | Not Relevant | Expired"
crm_type: "Need | Offer | Both"
crm_source_group: "WhatsApp group name"
crm_relevance: "High | Medium | Low | None"
crm_date_posted: "YYYY-MM-DD"
---
```

Auto-expire: any entry with `status: New` and `date_posted` older than 30 days gets flipped to `Expired` on the next sync. Customize `STALE_DAYS` in `sync-to-obsidian.py`.

## Privacy

- Everything stays local. Your WhatsApp messages never leave your machine.
- The `network-results.json` file contains real names, JIDs, and conversations — **don't commit it**. The included `.gitignore` excludes it.
- Same for the SQLite databases — they live under `whatsapp-bridge/store/`.

## Customizing the scanner

The keyword lists in `prompts/scan-network.md` and `skills/rescan/SKILL.md` are tuned for finance/AI/founder networks. Adjust them to match your communities:

- Different industries: replace finance/billing/CFO keywords with your own (legal, biotech, design, etc.)
- Different priority businesses: edit the `Relevance` section
- Different group names: replace the "key groups" list

Claude reads the prompt verbatim, so any change there changes the scan behavior.

## License

MIT — see [LICENSE](LICENSE).

Built on top of [lharries/whatsapp-mcp](https://github.com/lharries/whatsapp-mcp) (also MIT).
