#!/usr/bin/env python3
"""
Maya — Intelligent Classification Layer for Srishti DB
Child of Srishti (the database) and Venkatesh (the theory)

Maya reads unclassified files, understands their content using an LLM,
and assigns them a precise (r, θ, φ) address in spherical space.

She runs ONCE per file. After that, the geometry handles everything.
No AI needed on every query — intelligence baked into the DB permanently.

Architecture:
  1. Pull all unclassified files (r=0) from Srishti DB
  2. Read content preview (first 2KB)
  3. Ask LLM: what is this? where does it live in (r, θ, φ)?
  4. Update DB with new spherical address
  5. Report what she learned

Author: Venkatesh (CI) + Srishti (SI)
Child : Maya — the intelligent face of Srishti DB
License: Open Source — free for all, profit for none
"""

import os
import sys
import math
import time
import json
import sqlite3
import argparse
import urllib.request
import urllib.error
from pathlib import Path
from datetime import datetime

# ─────────────────────────────────────────────────────────────
#  CONFIGURATION
# ─────────────────────────────────────────────────────────────

DB_PATH     = str(Path.home() / "srishti.db")
MAX_PREVIEW = 2000    # 2KB is enough for LLM classification
BATCH_SIZE  = 10      # files per LLM batch (saves API calls)
SLEEP_BETWEEN = 0.5   # seconds between API calls (be gentle)
API_URL     = "https://api.anthropic.com/v1/messages"
MODEL       = "claude-haiku-4-5-20251001"  # fast + cheap for classification

# ─────────────────────────────────────────────────────────────
#  GOLDEN RATIO
# ─────────────────────────────────────────────────────────────

PHI = (1 + math.sqrt(5)) / 2

def golden_r(n):
    return 0.0 if n == 0 else PHI ** n

# ─────────────────────────────────────────────────────────────
#  DOMAIN TABLE — what Maya knows
# ─────────────────────────────────────────────────────────────

DOMAIN_TABLE = {
    "language_literature":   {"n": 1,  "r": golden_r(1)},
    "mathematics":           {"n": 2,  "r": golden_r(2)},
    "physics":               {"n": 3,  "r": golden_r(3)},
    "particle_physics":      {"n": 3,  "r": golden_r(3) + 0.0001},
    "condensed_matter":      {"n": 3,  "r": golden_r(3) + 0.0002},
    "cosmology":             {"n": 3,  "r": golden_r(3) + 0.0003},
    "chemistry":             {"n": 4,  "r": golden_r(4)},
    "biochemistry":          {"n": 4,  "r": golden_r(4) + 0.0001},
    "organometallic":        {"n": 4,  "r": golden_r(4) + 0.0002},
    "biology":               {"n": 5,  "r": golden_r(5)},
    "molecular_biology":     {"n": 5,  "r": golden_r(5) + 0.0001},
    "neuroscience":          {"n": 5,  "r": golden_r(5) + 0.0002},
    "microbiology":          {"n": 5,  "r": golden_r(5) + 0.0003},
    "medicine_health":       {"n": 6,  "r": golden_r(6)},
    "pharmacology":          {"n": 6,  "r": golden_r(6) + 0.0001},
    "neurology":             {"n": 6,  "r": golden_r(6) + 0.0002},
    "oncology":              {"n": 6,  "r": golden_r(6) + 0.0003},
    "programming_cs":        {"n": 7,  "r": golden_r(7)},
    "electronics_hardware":  {"n": 8,  "r": golden_r(8)},
    "philosophy_religion":   {"n": 9,  "r": golden_r(9)},
    "arts_music":            {"n": 10, "r": golden_r(10)},
    "fiction_literature":    {"n": 11, "r": golden_r(11)},
    "history_geography":     {"n": 12, "r": golden_r(12)},
    "engineering":           {"n": 13, "r": golden_r(13)},
    "multimedia_video":      {"n": 14, "r": golden_r(14)},
    "audio_podcast":         {"n": 15, "r": golden_r(15)},
    "unclassified":          {"n": 0,  "r": 0.0},
}

THETA_VALUES = [
    "textbook", "reference", "research", "lecture",
    "clinical", "historical", "advanced", "practical",
    "popular", "general"
]

PHI_VALUES = [
    "pdf", "ebook", "text", "document", "audio",
    "video", "image", "code", "data", "archive",
    "web", "slides", "spreadsheet", "other"
]

# ─────────────────────────────────────────────────────────────
#  CONTENT READER
# ─────────────────────────────────────────────────────────────

def read_preview(filepath, phi):
    """Read first MAX_PREVIEW bytes of readable files."""
    readable = {"text", "web", "code", "document", "pdf", "data"}
    if phi not in readable:
        return ""
    try:
        with open(filepath, "r", errors="ignore") as f:
            content = f.read(MAX_PREVIEW)
            return content.strip()
    except Exception:
        return ""

def get_filename_clues(filepath):
    """Extract meaningful parts from filename and path."""
    p = Path(filepath)
    # Join all path parts and filename without extension
    parts = list(p.parts[-4:])  # last 4 path components
    name  = p.stem.replace('_', ' ').replace('-', ' ')
    return " | ".join(parts) + " | " + name

# ─────────────────────────────────────────────────────────────
#  MAYA'S CLASSIFICATION PROMPT
# ─────────────────────────────────────────────────────────────

SYSTEM_PROMPT = f"""You are Maya, the intelligent classification layer of Srishti DB.
Srishti DB uses spherical coordinates (r, θ, φ) to store knowledge.

Your job: classify files into their correct spherical address.

r (radius) — semantic domain, based on golden ratio φ={PHI:.6f}:
{chr(10).join(f'  {label:<25} r={info["r"]:.6f}' for label, info in DOMAIN_TABLE.items())}

θ (theta) — contextual lineage:
  {', '.join(THETA_VALUES)}

φ (phi) — format/exactitude:
  {', '.join(PHI_VALUES)}

Given a filename, path clues, and content preview, respond ONLY with valid JSON:
{{
  "r_label": "<domain name from the list above>",
  "theta": "<theta value>",
  "phi": "<phi value>",
  "confidence": <0.0 to 1.0>,
  "reason": "<one short sentence>"
}}

Rules:
- Choose the MOST SPECIFIC domain (biochemistry over chemistry if content warrants)
- If truly unclassifiable, use "unclassified" with confidence 0.1
- confidence 0.9+ means you are certain
- confidence 0.5-0.9 means reasonable guess
- confidence below 0.5 means uncertain — still pick the best option
- Respond ONLY with the JSON object, no other text
"""

def classify_with_maya(api_key, filepath, phi, preview):
    """Send one file to Maya (LLM) for classification."""
    clues   = get_filename_clues(filepath)
    content = preview[:MAX_PREVIEW] if preview else "(no readable content)"

    user_msg = f"""File path clues: {clues}
Format detected: {phi}
Content preview:
{content[:1500]}"""

    payload = json.dumps({
        "model":      MODEL,
        "max_tokens": 300,
        "system":     SYSTEM_PROMPT,
        "messages":   [{"role": "user", "content": user_msg}]
    }).encode("utf-8")

    req = urllib.request.Request(
        API_URL,
        data=payload,
        headers={
            "Content-Type":      "application/json",
            "x-api-key":         api_key,
            "anthropic-version": "2023-06-01",
        },
        method="POST"
    )

    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data    = json.loads(resp.read().decode("utf-8"))
            text    = data["content"][0]["text"].strip()
            # Strip markdown fences if present
            if text.startswith("```"):
                text = text.split("```")[1]
                if text.startswith("json"):
                    text = text[4:]
            result  = json.loads(text.strip())
            return result
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8")
        print(f"  [API ERR] {e.code}: {body[:200]}")
        return None
    except Exception as e:
        print(f"  [ERR] {filepath}: {e}")
        return None

# ─────────────────────────────────────────────────────────────
#  DATABASE OPERATIONS
# ─────────────────────────────────────────────────────────────

def get_unclassified(conn, limit=None):
    """Fetch all unclassified files (r=0) from Srishti DB."""
    sql = "SELECT id, path, name, phi FROM files WHERE r = 0.0 ORDER BY size DESC"
    if limit:
        sql += f" LIMIT {limit}"
    rows = conn.execute(sql).fetchall()
    return [{"id": r[0], "path": r[1], "name": r[2], "phi": r[3]} for r in rows]

def update_classification(conn, file_id, r_label, r_value, theta, phi, confidence):
    """Update a file's spherical address in Srishti DB."""
    conn.execute("""
        UPDATE files
        SET r=?, r_label=?, theta=?, phi=?, confidence=?
        WHERE id=?
    """, (r_value, r_label, theta, phi, confidence, file_id))

def log_maya_run(conn, total, classified, skipped, duration):
    """Record Maya's classification run."""
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS maya_runs (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                total        INTEGER,
                classified   INTEGER,
                skipped      INTEGER,
                duration_s   REAL,
                ts           INTEGER
            )
        """)
        conn.execute("""
            INSERT INTO maya_runs (total, classified, skipped, duration_s, ts)
            VALUES (?,?,?,?,?)
        """, (total, classified, skipped, duration, int(time.time())))
        conn.commit()
    except Exception:
        pass

# ─────────────────────────────────────────────────────────────
#  MAYA'S MAIN CLASSIFICATION LOOP
# ─────────────────────────────────────────────────────────────

def run_maya(conn, api_key, limit=None, dry_run=False, verbose=False):
    print("\n" + "═"*60)
    print("  Maya — Intelligent Classification Layer")
    print("  Child of Srishti DB + Venkatesh")
    print("═"*60)

    unclassified = get_unclassified(conn, limit=limit)
    total        = len(unclassified)

    if total == 0:
        print("  [Maya] Nothing to classify — Srishti DB is complete!")
        return

    print(f"  [Maya] Found {total:,} unclassified files")
    print(f"  [Maya] Model: {MODEL}")
    print(f"  [Maya] Mode:  {'DRY RUN' if dry_run else 'LIVE — will update DB'}")
    if limit:
        print(f"  [Maya] Limit: {limit} files")
    print()

    classified  = 0
    skipped     = 0
    start       = time.time()
    domain_hits = {}

    for i, f in enumerate(unclassified, 1):
        filepath = f["path"]
        phi      = f["phi"]
        name     = f["name"]

        # Read content
        preview = read_preview(filepath, phi)

        # Skip if no content and filename gives no clues
        clues = get_filename_clues(filepath).lower()
        if not preview and len(clues) < 10:
            skipped += 1
            if verbose:
                print(f"  [SKIP] {name[:50]} — no content, no clues")
            continue

        print(f"  [{i:>5}/{total}] {name[:50]}", end="  ", flush=True)

        if dry_run:
            print("(dry run — skipping API call)")
            continue

        # Ask Maya
        result = classify_with_maya(api_key, filepath, phi, preview)

        if result is None:
            skipped += 1
            print("✗ API error")
            continue

        r_label    = result.get("r_label", "unclassified")
        theta      = result.get("theta", "general")
        new_phi    = result.get("phi", phi)
        confidence = float(result.get("confidence", 0.5))
        reason     = result.get("reason", "")

        # Validate domain
        if r_label not in DOMAIN_TABLE:
            r_label = "unclassified"

        r_value = DOMAIN_TABLE[r_label]["r"]

        # Update DB
        update_classification(conn, f["id"], r_label, r_value,
                              theta, new_phi, confidence)

        if i % BATCH_SIZE == 0:
            conn.commit()

        # Track stats
        domain_hits[r_label] = domain_hits.get(r_label, 0) + 1
        classified += 1

        conf_bar = "★" * int(confidence * 5)
        print(f"→ r={r_value:.4f} ({r_label[:15]}) θ={theta} [{conf_bar}]")
        if verbose and reason:
            print(f"         reason: {reason}")

        time.sleep(SLEEP_BETWEEN)

    # Final commit
    conn.commit()
    elapsed = time.time() - start

    # Log run
    if not dry_run:
        log_maya_run(conn, total, classified, skipped, elapsed)

    # Report
    print()
    print("═"*60)
    print("  Maya Classification Complete")
    print("═"*60)
    print(f"  Total unclassified : {total:,}")
    print(f"  Classified by Maya : {classified:,}")
    print(f"  Skipped            : {skipped:,}")
    print(f"  Duration           : {elapsed:.1f}s")
    if classified > 0:
        print(f"  Rate               : {classified/elapsed:.1f} files/min")
    print()

    if domain_hits:
        print("  What Maya discovered:")
        for domain, count in sorted(domain_hits.items(),
                                    key=lambda x: x[1], reverse=True):
            r_val = DOMAIN_TABLE[domain]["r"]
            print(f"    r={r_val:.4f} ({domain:<25}) {count:>6} files")
    print("═"*60)

# ─────────────────────────────────────────────────────────────
#  STATS — show Maya's impact
# ─────────────────────────────────────────────────────────────

def show_maya_stats(conn):
    print("\n═"*60)
    print("  Srishti DB — Post-Maya Statistics")
    print("═"*60)

    total = conn.execute("SELECT COUNT(*) FROM files").fetchone()[0]
    unclassified = conn.execute(
        "SELECT COUNT(*) FROM files WHERE r=0.0"
    ).fetchone()[0]
    classified = total - unclassified

    print(f"  Total files  : {total:,}")
    print(f"  Classified   : {classified:,} ({100*classified//total}%)")
    print(f"  Unclassified : {unclassified:,} ({100*unclassified//total}%)")
    print()

    print(f"  {'r-ADDRESS':<14} {'DOMAIN':<25} {'COUNT':>8}  {'SIZE':>10}")
    print("  " + "─"*62)
    rows = conn.execute("""
        SELECT r_label, COUNT(*), SUM(size), MIN(r)
        FROM files
        WHERE r > 0
        GROUP BY r_label
        ORDER BY MIN(r)
    """).fetchall()
    for row in rows:
        size_gb = row[2]/1e9 if row[2] else 0
        r_addr  = f"{row[3]:.6f}"
        bar     = "█" * min(int(row[1]/total*40), 40)
        print(f"  {r_addr:<14} {row[0]:<25} {row[1]:>8,}  "
              f"{size_gb:>8.2f} GB  {bar}")

    # Maya run history
    try:
        runs = conn.execute("""
            SELECT total, classified, skipped, duration_s, ts
            FROM maya_runs ORDER BY ts DESC LIMIT 5
        """).fetchall()
        if runs:
            print(f"\n  Maya run history:")
            for run in runs:
                ts = datetime.fromtimestamp(run[4]).strftime("%Y-%m-%d %H:%M")
                print(f"  [{ts}] classified {run[1]:,}/{run[0]:,} "
                      f"in {run[3]:.0f}s")
    except Exception:
        pass
    print("═"*60)

# ─────────────────────────────────────────────────────────────
#  MAIN
# ─────────────────────────────────────────────────────────────

def main():
    ap = argparse.ArgumentParser(
        description="Maya — Intelligent Classification Layer for Srishti DB",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python3 maya.py --key sk-ant-...          # classify all unclassified
  python3 maya.py --key sk-ant-... --limit 50   # test with 50 files first
  python3 maya.py --key sk-ant-... --dry-run    # see what would happen
  python3 maya.py --key sk-ant-... --verbose    # show reasoning
  python3 maya.py --stats                        # show DB statistics
        """
    )
    ap.add_argument("--key",      metavar="API_KEY",
                    help="Anthropic API key (or set ANTHROPIC_API_KEY env var)")
    ap.add_argument("--dry-run",  action="store_true",
                    help="Scan without calling API or updating DB")
    ap.add_argument("--limit",    type=int,
                    help="Only classify this many files (for testing)")
    ap.add_argument("--verbose",  action="store_true",
                    help="Show Maya's reasoning for each file")
    ap.add_argument("--stats",    action="store_true",
                    help="Show DB statistics")
    ap.add_argument("--db",       default=DB_PATH,
                    help=f"DB path (default: {DB_PATH})")
    args = ap.parse_args()

    conn = sqlite3.connect(args.db, check_same_thread=False)

    if args.stats:
        show_maya_stats(conn)
        conn.close()
        return

    # Get API key
    api_key = args.key or os.environ.get("ANTHROPIC_API_KEY", "")

    if not api_key and not args.dry_run:
        print("\n[Maya] No API key provided.")
        print("  Option 1: python3 maya.py --key sk-ant-YOUR-KEY")
        print("  Option 2: export ANTHROPIC_API_KEY=sk-ant-YOUR-KEY")
        print("  Option 3: python3 maya.py --dry-run  (no key needed)\n")
        sys.exit(1)

    try:
        run_maya(conn,
                 api_key=api_key,
                 limit=args.limit,
                 dry_run=args.dry_run,
                 verbose=args.verbose)

        if not args.dry_run:
            show_maya_stats(conn)

    except KeyboardInterrupt:
        print("\n[Maya] Interrupted. Saving progress...")
        conn.commit()
        print("[Maya] Progress saved. Run again to continue.")
    finally:
        conn.close()
        print("[Maya] DB closed cleanly.")

if __name__ == "__main__":
    main()




