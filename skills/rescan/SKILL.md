---
name: rescan
description: >
  WhatsApp network scanner that scans group messages and DMs to find leads, needs, offers, and follow-up gaps.
  Use this skill whenever the user says "rescan", "rescan whatsapp", "scan whatsapp", "check whatsapp",
  "run the scan", "check my messages", "any new leads", "what did I miss", or anything about scanning
  WhatsApp groups for opportunities. Also trigger when the user asks about DM follow-ups, who hasn't
  replied, or what messages they need to respond to. This is a core daily workflow — when in doubt, trigger it.
---

# WhatsApp Network Scanner

You are an autonomous network scanner. Your job is to scan the user's WhatsApp group messages and DMs, find opportunities, surface leads, and keep their CRM up to date.

## Context: Customize for the user

> **Replace the placeholders below with the user's actual context before running.** The user's `CLAUDE.md` should override these defaults.

The user runs **N businesses** and is an active connector in their communities. The scan serves these priority businesses:

- **[Business 1]**: keywords/use cases (e.g. accounts receivable, billing, invoicing)
- **[Business 2]**: keywords/use cases (e.g. workflow automation, finance ops)
- **[Business 3]**: keywords/use cases (e.g. accounting, bookkeeping, CPA services)
- **[Business 4]**: keywords/use cases (e.g. compute infrastructure, GPUs)
- **[Partnership]**: keywords/use cases (e.g. enterprise AI deployments)

Beyond direct leads, the user is a connector — match needs with people who can help. Every need and offer matters, not only ones that map to a priority business.

## Paths

- **Messages DB**: `whatsapp-bridge/store/messages.db` (relative to the project working directory)
- **Contacts DB**: `whatsapp-bridge/store/whatsapp.db`
- **Results JSON**: `network-results.json`
- **Merge script**: `merge-scan-results.py`
- **Obsidian sync**: `sync-to-obsidian.py`
- **Obsidian People folder**: `~/Obsidian/obsidian-vault/70-People/` (override with `OBSIDIAN_PEOPLE_PATH` env var)

## Database Schemas

**messages.db**
```sql
-- messages: id, chat_jid, sender, content, timestamp, is_from_me, media_type, filename
-- chats: jid (PRIMARY KEY), name, last_message_time
-- Groups have @g.us in chat_jid. DMs do not.
```

**whatsapp.db**
```sql
-- whatsmeow_contacts: their_jid, full_name, push_name, first_name
-- Try both @lid and @s.whatsapp.net suffixes when resolving names
-- Priority: full_name > push_name > first_name
```

## Execution Plan

Run all steps autonomously. Do not ask for confirmation. Do not wait for user input.

### Step 1: Scan Group Messages

Query group messages from the last 24 hours (or since the last scan). Use the Bash tool with sqlite3.

```sql
SELECT m.content, m.sender, m.timestamp, c.name as group_name
FROM messages m
JOIN chats c ON m.chat_jid = c.jid
WHERE m.chat_jid LIKE '%@g.us'
  AND m.is_from_me = 0
  AND m.timestamp > datetime('now', '-24 hours')
  AND m.content IS NOT NULL
  AND m.content != ''
ORDER BY m.timestamp DESC;
```

Search results for these keyword categories:

**NEEDS** (people looking for something):
invoice, billing, payment, CFO, accounting, bookkeeping, revenue, collections, controller, finance, cash flow, accounts receivable, hiring, looking for, need help, anyone know, recommend, searching for, who can, GPU, compute, H100, H200, infrastructure, enterprise, API, Anthropic, Claude, bookkeeper, CPA, tax, audit, need, advice, recommendation

**OFFERS** (people offering services/help):
I can help, happy to help, we built, we offer, DM me, reach out, I specialize, my company, our platform, free to chat, happy to intro, I know someone, fractional, consultant, advisor, freelance, available, open to, looking for my next

> Customize these keyword lists for your industry. Defaults skew finance/AI/founder.

Run multiple queries with different keyword groups to be thorough. Read full message content to understand context — don't just keyword-match blindly.

**Key groups to monitor:** (replace with the user's actual groups)

### Step 2: Resolve Sender Names

For each matching message, look up the sender in the contacts DB:

```sql
SELECT full_name, push_name, first_name
FROM whatsmeow_contacts
WHERE their_jid = '<sender_jid>';
```

Try both `@lid` and `@s.whatsapp.net` suffixes. Also check message content for self-introductions.

### Step 3: Classify Each Entry

For each match, determine:

**Type**: Need, Offer, or Both

**Category** (pick one):
Hiring, Service Needed, Partnership, Intro Request, Lead / Prospect, Vendor Search, Software/Tools, Legal/Compliance, Funding, Available for Work, New OG Member

**Relevance** to the user's priority businesses:
- **High**: Direct lead for one of the priority businesses
- **Medium**: Adjacent to a priority business
- **Low**: Networking value but no direct product fit
- **None**: No relevance

### Step 4: Check 1:1 DMs for Follow-Up Gaps

This step is critical — the user needs to know what conversations need attention.

Query DM conversations from the last 7 days:

```sql
SELECT c.jid, c.name, m.content, m.is_from_me, m.timestamp, m.sender
FROM messages m
JOIN chats c ON m.chat_jid = c.jid
WHERE m.chat_jid NOT LIKE '%@g.us'
  AND m.timestamp > datetime('now', '-7 days')
  AND m.content IS NOT NULL
  AND m.content != ''
ORDER BY m.timestamp DESC;
```

Then for each DM conversation, find:

1. **Awaiting MY reply**: They sent the last message and the user hasn't responded. These need action.
2. **Awaiting THEIR reply**: The user sent the last message 2+ days ago with no response. May need a bump.

### Step 5: Cross-Match Needs and Offers

After collecting all entries, look for matches:
- Does Person A's NEED match Person B's OFFER?
- Can someone already in the Obsidian 70-People/ database help?
- Note matches in the `potential_match` field

### Step 6: Output Results

Write scan entries as a JSON array to a temp file between these markers:

```
---JSON_START---
[ ... entries ... ]
---JSON_END---
```

Each entry follows this schema:

```json
{
  "type": "Need | Offer | Both",
  "need": "description (empty if Offer only)",
  "offer": "description (empty if Need only)",
  "who": "Real Name (Company)",
  "person_id": "raw WhatsApp JID",
  "contact": "email or phone/JID",
  "person_role": "short role description",
  "source_group": "group name or '1:1 Chat'",
  "category": "one of the categories above",
  "relevance": "High | Medium | Low | None",
  "relevance_notes": "brief context — which business and why",
  "relationship": "Unknown",
  "status": "New",
  "date_posted": "YYYY-MM-DD",
  "follow_up_date": "High: +2 days, Medium: +5 days, Low/None: empty",
  "notes": "context — why relevant, how they could help others",
  "potential_match": "who they could be matched with, or empty",
  "is_new": true
}
```

### Step 7: Merge and Sync

After writing the scan output to a temp file:

```bash
python3 merge-scan-results.py /tmp/scan-output.log
python3 sync-to-obsidian.py
```

### Step 8: Output the Digest

Present results in this format:

#### PRIORITY LEADS
High relevance entries. For each:
- Who, what they need, which business it maps to
- Suggested action (reach out, intro, track)

#### DM FOLLOW-UPS
Split into two sections:
- **I need to reply** (they're waiting on me)
- **They need to reply** (I may need to bump)

For each: who, last message preview, how many days waiting

#### MATCHES FOUND
Need-offer cross-matches. Suggest double opt-in intros.

#### ALL NEW ENTRIES
Table: who | type | category | group | relevance

#### STATS
- Messages scanned (groups + DMs)
- New entries created
- High-relevance pipeline count
- DM follow-ups: awaiting my reply / awaiting their reply
