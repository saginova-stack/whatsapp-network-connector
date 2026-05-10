#!/bin/bash
# WhatsApp Network Scanner — runs daily via cron
# Step 1: Claude scans messages.db directly (SQLite queries, no MCP needed)
# Step 2: Extract JSON from scan output → merge into network-results.json
# Step 3: Sync JSON → Obsidian 70-People/ folder

set -u

# Resolve PROJECT_DIR to the directory of this script's parent
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="${PROJECT_DIR:-$(cd "$SCRIPT_DIR/.." && pwd)}"

# Ensure PATH is set for cron environment
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:$PATH"

LOGDIR="$PROJECT_DIR/logs"
PROMPT_FILE="$PROJECT_DIR/scan-network.md"
MERGE_SCRIPT="$PROJECT_DIR/merge-scan-results.py"
SYNC_SCRIPT="$PROJECT_DIR/sync-to-obsidian.py"
RESULTS_FILE="$PROJECT_DIR/network-results.json"
LOGFILE="$LOGDIR/scan-$(date +%Y-%m-%d_%H%M%S).log"

CLAUDE_BIN="${CLAUDE_BIN:-$(command -v claude || echo /opt/homebrew/bin/claude)}"

mkdir -p "$LOGDIR"

echo "=== WhatsApp Network Scan started at $(date) ===" >> "$LOGFILE"

# ─── STEP 1: WhatsApp Scan via SQLite ─────────────────────────────────

MESSAGES_DB="$PROJECT_DIR/whatsapp-bridge/store/messages.db"
if [ -f "$MESSAGES_DB" ]; then
    echo "✓ Messages database found at $MESSAGES_DB" >> "$LOGFILE"
    MSG_COUNT=$(sqlite3 "$MESSAGES_DB" "SELECT COUNT(*) FROM messages WHERE timestamp > datetime('now', '-24 hours');" 2>/dev/null || echo "?")
    echo "  Messages in last 24h: $MSG_COUNT" >> "$LOGFILE"
else
    echo "✗ ERROR: Messages database not found. Is the WhatsApp bridge running?" >> "$LOGFILE"
    echo "  Start with: cd '$PROJECT_DIR/whatsapp-bridge' && ./whatsapp-bridge" >> "$LOGFILE"
    exit 1
fi

echo "" >> "$LOGFILE"
echo "── Step 1: Running WhatsApp scan via Claude (direct SQLite) ──" >> "$LOGFILE"

cd "$PROJECT_DIR"
"$CLAUDE_BIN" -p \
    --max-turns 50 \
    --output-format text \
    --allowedTools "Bash,Read,Grep" \
    < "$PROMPT_FILE" >> "$LOGFILE" 2>&1
SCAN_EXIT=$?

echo "" >> "$LOGFILE"
echo "Scan exit code: $SCAN_EXIT" >> "$LOGFILE"

# ─── STEP 2: Merge scan results ──────────────────────────────────────

echo "" >> "$LOGFILE"
echo "── Step 2: Merging scan results ──" >> "$LOGFILE"

if [ -f "$MERGE_SCRIPT" ]; then
    python3 "$MERGE_SCRIPT" "$LOGFILE" >> "$LOGFILE" 2>&1
    MERGE_EXIT=$?
    echo "Merge exit code: $MERGE_EXIT" >> "$LOGFILE"
else
    echo "✗ ERROR: Merge script not found at $MERGE_SCRIPT" >> "$LOGFILE"
    MERGE_EXIT=1
fi

if [ -f "$RESULTS_FILE" ]; then
    ENTRY_COUNT=$(python3 -c "import json; print(len(json.load(open('$RESULTS_FILE'))))" 2>/dev/null || echo "unknown")
    NEW_COUNT=$(python3 -c "import json; print(sum(1 for e in json.load(open('$RESULTS_FILE')) if e.get('is_new')))" 2>/dev/null || echo "unknown")
    echo "Results file: $ENTRY_COUNT total entries, $NEW_COUNT new" >> "$LOGFILE"
else
    echo "✗ WARNING: Results file does not exist" >> "$LOGFILE"
fi

# ─── STEP 3: Obsidian Sync ────────────────────────────────────────────

echo "" >> "$LOGFILE"
echo "── Step 3: Syncing to Obsidian ──" >> "$LOGFILE"

if [ -f "$SYNC_SCRIPT" ]; then
    python3 "$SYNC_SCRIPT" >> "$LOGFILE" 2>&1
    SYNC_EXIT=$?
    echo "Sync exit code: $SYNC_EXIT" >> "$LOGFILE"
else
    echo "✗ ERROR: Sync script not found at $SYNC_SCRIPT" >> "$LOGFILE"
    SYNC_EXIT=1
fi

echo "" >> "$LOGFILE"
echo "=== Pipeline completed at $(date) ===" >> "$LOGFILE"

# Clean up old logs (keep last 30 days)
find "$LOGDIR" -name "scan-*.log" -mtime +30 -delete 2>/dev/null

if [ $SCAN_EXIT -ne 0 ] || [ $MERGE_EXIT -ne 0 ] || [ $SYNC_EXIT -ne 0 ]; then
    exit 1
fi
exit 0
