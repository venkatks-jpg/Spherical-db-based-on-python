#!/usr/bin/env python3
"""
ARIA v3 — Srishti Unified DB Setup & Indexer
Author: Venkatesh (CI) + Srishti (SI) + Maya (daughter)
License: Open Source — free for all, profit for none

Unified from: aria_setup.py + aria_setup2.py + aria_setup_lit.py
Now supports BOTH internal DATA1 and external HDD in one script.
New domain: astrology_jyotish (.jjy Junior Jyotish, .mtx Maitreya)

Usage:
  python3 aria_setup_new.py                        # index DATA1 → srishti.db
  python3 aria_setup_new.py --db2                  # index external HDD → srishti2.db
  python3 aria_setup_new.py --db ~/srishti.db      # custom DB path
  python3 aria_setup_new.py --path /some/folder    # custom data path
  python3 aria_setup_new.py --dry-run              # scan only, no DB writes
  python3 aria_setup_new.py --stats                # show stats
  python3 aria_setup_new.py --query                # query shell only
  python3 aria_setup_new.py --domains              # print r-address table
  python3 aria_setup_new.py --reclassify           # reclassify r=0 files in DB
"""

import os
import sys
import math
import time
import shutil
import sqlite3
import threading
import argparse
import platform
from pathlib import Path
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed

# ─────────────────────────────────────────────────────────────
#  CONFIGURATION
# ─────────────────────────────────────────────────────────────

DATA1_PATH   = "/media/venkatesh/DATA 1"
DATA2_PATH   = "/media/venkatesh/e7dd6bb2-ffee-4b79-9ec1-48bee4271706"
DB1_PATH     = str(Path.home() / "srishti.db")
DB2_PATH     = str(Path.home() / "srishti2.db")
LOG1_PATH    = str(Path.home() / "aria_index.log")
LOG2_PATH    = str(Path.home() / "aria_index2.log")

MAX_THREADS  = 4        # safe for dual-core i3 + HDD
BATCH_SIZE   = 200      # commit every 200 rows
MAX_PREVIEW  = 8192     # 8KB text preview

SKIP_DIRS = {
    "/proc", "/sys", "/dev", "/run", "/tmp",
    "/var/run", "/var/lib", "/snap", "/boot",
    ".git", "__pycache__", "node_modules",
    ".trash", ".Trash", ".Trash-1000", "lost+found", "Emoji", "$RECYCLE.BIN"
}

# ─────────────────────────────────────────────────────────────
#  GOLDEN RATIO — irrational r foundation
# ─────────────────────────────────────────────────────────────

PHI = (1 + math.sqrt(5)) / 2  # 1.6180339887498948...

def golden_r(n):
    return 0.0 if n == 0 else PHI ** n

# ─────────────────────────────────────────────────────────────
#  DOMAIN DEFINITIONS  (unified + new astrology domain)
# ─────────────────────────────────────────────────────────────

DOMAINS = [
    (0,  "unclassified",         []),
    (1,  "language_literature",  ["language","english","grammar","literature",
                                  "linguistics","writing",".epub",".djvu"]),
    (2,  "mathematics",          ["math","algebra","calculus","geometry",
                                  "topology","statistics","analysis","theorem"]),
    (3,  "physics",              ["physics","quantum","relativity",
                                  "thermodynamics","mechanics","optics",
                                  "electromagnetism","astrophysics"]),
    (4,  "chemistry",            ["chemistry","organic","inorganic",
                                  "chemical","molecule","reaction","periodic"]),
    (5,  "biology",              ["biology","genetics","evolution",
                                  "ecology","cell","dna","protein"]),
    (6,  "medicine_health",      ["medicine","medical","anatomy","pathology",
                                  "pharmacology","ayurved","acupuncture",
                                  "clinical","disease","surgery","drug",
                                  "therapy","patient","hospital",
                                  "psychology","psychiatry"]),
    (7,  "programming_cs",       ["linux","python","program","code","software",
                                  "kernel","algorithm",".py",".c",".cpp",
                                  ".java",".sh",".rs",".go"]),
    (8,  "electronics_hardware", ["electronics","circuit","pcb","microcontroller",
                                  "arduino","fpga","electrical","transistor",
                                  "diode","semiconductor"]),
    (9,  "philosophy_religion",  ["philosophy","religion","ethics","spirituality",
                                  "vedanta","buddhism","theology","consciousness",
                                  "metaphysics","upanishad"]),
    (10, "arts_music",           ["music","classical","jazz","art","painting",
                                  "composition","carnatic","hindustani","raga"]),
    (11, "fiction_literature",   ["scifi","sci-fi","fantasy","novel","fiction",
                                  "story","humour","humor","narrative",
                                  "calibre","calibre library",
                                  "fiction txt","sherlock","margharita","classical"]),
    (12, "history_geography",    ["history","geography","ancient","war",
                                  "civilization","archaeology","culture"]),
    (13, "engineering",          ["engineering","mechanical","civil","aerospace",
                                  "robotics","materials","weapons","weapon"]),
    (14, "multimedia_video",     ["video","documentary","lecture",
                                  ".mp4",".mkv",".avi",".mov",".webm"]),
    (15, "audio_podcast",        ["audio",".mp3",".wav",".flac",
                                  ".ogg","podcast","audiobook"]),
    (16, "ai_ml",                ["ai model","artificial intelligence","machine learning",
                                  "neural","llm","pytorch","tensorflow","weights",
                                  "checkpoint","safetensor",".gguf",".bin"]),
    (17, "astrology_jyotish",    ["jyotish","astrology","horoscope","kundali",
                                  "zodiac","rashi","nakshatra","lagna","transit",
                                  "dasha","graha","planets","birth chart",
                                  "junior jyotish","maitreya",
                                  ".jjy",".mtx"]),
    (18, "personal_photos",      ["kaliningrad","venkat","photo","sam_",
                                  "panoram","prud"]),
    (19, "claude_sessions",      ["claude_silicon","claude_you_ask",
                                  "claude_session","claude_conversation",
                                  "silicon_carbon","/claude/","Claude_"]),
]

SUBDOMAINS = {
    "biochemistry":       (4, 0.0001),
    "organometallic":     (4, 0.0002),
    "molecular_biology":  (5, 0.0001),
    "neuroscience":       (5, 0.0002),
    "microbiology":       (5, 0.0003),
    "particle_physics":   (3, 0.0001),
    "condensed_matter":   (3, 0.0002),
    "cosmology":          (3, 0.0003),
    "pharmacology":       (6, 0.0001),
    "neurology":          (6, 0.0002),
    "oncology":           (6, 0.0003),
    "psychology":         (6, 0.0004),
    # Astrology subdomains
    "vedic_astrology":    (17, 0.0001),
    "western_astrology":  (17, 0.0002),
    "numerology":         (17, 0.0003),
}

SUBDOMAIN_KEYWORDS = {
    "biochemistry":      ["biochem","enzyme","metabolism"],
    "organometallic":    ["organometal","coordination","ligand"],
    "molecular_biology": ["molecular biology","mrna","transcription","ribosome"],
    "neuroscience":      ["neuroscience","synapse","neuron","cortex"],
    "microbiology":      ["microbiology","bacteria","virus","microbe","pathogen"],
    "particle_physics":  ["particle physics","quark","lepton","boson","hadron","lhc"],
    "condensed_matter":  ["condensed matter","superconductor","crystal","solid state"],
    "cosmology":         ["cosmology","dark matter","dark energy","big bang"],
    "pharmacology":      ["pharmacology","drug mechanism","receptor"],
    "neurology":         ["neurology","stroke","seizure","dementia"],
    "oncology":          ["oncology","cancer","tumor","carcinoma","metastasis"],
    "psychology":        ["psychology","psychiatry","cognitive","behaviour","behavior",
                          "freud","jung","mental health","psychotherapy"],
    # Astrology subdomains
    "vedic_astrology":   ["vedic","jyotish","kundali","rashi","nakshatra","lagna",
                          "dasha","graha","parashar","bv raman"],
    "western_astrology": ["western astrology","horoscope","zodiac","sun sign",
                          "ascendant","placidus"],
    "numerology":        ["numerology","numerolog","chaldean","pythagorean"],
}

THETA_MAP = {
    "textbook":   ["textbook","introduction","fundamentals","principles","guide"],
    "reference":  ["reference","handbook","encyclopedia","dictionary","atlas"],
    "research":   ["research","paper","journal","thesis","dissertation","arxiv"],
    "lecture":    ["lecture","course","class","tutorial","lesson","mooc"],
    "clinical":   ["clinical","case","patient","diagnosis","treatment"],
    "historical": ["history","ancient","origin","biography","memoir"],
    "advanced":   ["advanced","graduate","postgraduate","expert","doctoral"],
    "practical":  ["practical","applied","lab","experiment","project"],
    "popular":    ["popular","layman","beginner","elementary"],
    "chart":      ["chart","horoscope","kundali","birth","natal"],
}

PHI_MAP = {
    "pdf":         [".pdf"],
    "ebook":       [".epub",".mobi",".djvu",".azw",".lit"],
    "text":        [".txt",".md",".rst",".tex"],
    "document":    [".doc",".docx",".odt",".rtf"],
    "audio":       [".mp3",".wav",".flac",".ogg",".m4a"],
    "video":       [".mp4",".mkv",".avi",".mov",".webm"],
    "image":       [".jpg",".jpeg",".png",".gif",".bmp",".svg",".tiff"],
    "code":        [".py",".c",".cpp",".java",".sh",".js",".rs",".go",".rb"],
    "data":        [".csv",".json",".xml",".yaml",".sql",".db"],
    "archive":     [".zip",".tar",".gz",".bz2",".7z",".rar"],
    "web":         [".html",".htm",".xhtml"],
    "slides":      [".ppt",".pptx",".odp",".key"],
    "spreadsheet": [".xls",".xlsx",".ods"],
    "astrology":   [".jjy",".mtx"],   # Junior Jyotish + Maitreya
}

# ─────────────────────────────────────────────────────────────
#  CLASSIFIERS
# ─────────────────────────────────────────────────────────────

def classify_r(filepath):
    lower = filepath.lower()
    # Extension-first for astrology files — always wins
    ext = Path(filepath).suffix.lower()
    if ext in (".jjy", ".mtx"):
        return golden_r(17), "astrology_jyotish", 0.95
    # Subdomain keywords
    for label, keywords in SUBDOMAIN_KEYWORDS.items():
        for kw in keywords:
            if kw in lower:
                base_n, offset = SUBDOMAINS[label]
                return golden_r(base_n) + offset, label, 0.85
    # Main domain scan (priority order)
    priority = [17,3,6,5,4,2,7,8,9,10,11,12,13,14,15,16,1]
    for n in priority:
        _, label, keywords = DOMAINS[n]
        for kw in keywords:
            if kw in lower:
                return golden_r(n), label, 0.75
    if ext == ".pdf":
        return golden_r(1), "language_literature", 0.40
    return 0.0, "unclassified", 0.20

def classify_theta(filepath):
    lower = filepath.lower()
    for name, keywords in THETA_MAP.items():
        for kw in keywords:
            if kw in lower:
                return name
    return "general"

def classify_phi(filepath):
    ext = Path(filepath).suffix.lower()
    for name, exts in PHI_MAP.items():
        if ext in exts:
            return name
    return "other"

def safe_preview(filepath, phi):
    if phi not in ("text","web","code","document","astrology"):
        return ""
    try:
        with open(filepath, "r", errors="ignore") as f:
            return f.read(MAX_PREVIEW)
    except Exception:
        return ""

# ─────────────────────────────────────────────────────────────
#  SYSTEM CHECK
# ─────────────────────────────────────────────────────────────

def system_check(data_path, db_path):
    print("\n" + "═"*60)
    print("  ARIA v3 — Srishti Unified DB — System Check")
    print("═"*60)

    pv = sys.version_info
    ok = pv >= (3, 10)
    print(f"  Python    {pv.major}.{pv.minor}.{pv.micro}  {'✓' if ok else '✗ need 3.10+'}")
    if not ok:
        print("  ERROR: Please upgrade Python to 3.10+"); sys.exit(1)

    print(f"  OS        {platform.system()} {platform.release()}")
    print(f"  Machine   {platform.machine()}")

    if not os.path.exists(data_path):
        print(f"  DATA      ✗ NOT FOUND at {data_path}")
        print(f"  Please mount your drive and retry.")
        sys.exit(1)
    else:
        stat    = shutil.disk_usage(data_path)
        total_g = stat.total / 1e9
        used_g  = stat.used  / 1e9
        free_g  = stat.free  / 1e9
        pct     = stat.used  / stat.total * 100
        print(f"  DATA      ✓ {data_path}")
        print(f"            {used_g:.1f} GB used / {total_g:.1f} GB total ({pct:.0f}%)")
        print(f"            {free_g:.1f} GB free")

    db_dir   = Path(db_path).parent
    db_space = shutil.disk_usage(db_dir)
    print(f"  DB path   {db_path}")
    print(f"  DB space  {db_space.free/1e9:.1f} GB free on home partition")

    try:
        with open("/proc/meminfo") as f:
            lines = f.readlines()
        mem = {}
        for line in lines:
            parts = line.split()
            if len(parts) >= 2:
                mem[parts[0].rstrip(':')] = int(parts[1])
        total_mb = mem.get('MemTotal', 0) / 1024
        free_mb  = mem.get('MemAvailable', 0) / 1024
        print(f"  RAM       {total_mb:.0f} MB total, {free_mb:.0f} MB available")
    except Exception:
        print(f"  RAM       (could not read /proc/meminfo)")

    print(f"  Threads   {MAX_THREADS}")
    print(f"  φ (golden){PHI:.10f}")
    print("═"*60)
    print()

# ─────────────────────────────────────────────────────────────
#  DATABASE
# ─────────────────────────────────────────────────────────────

def init_db(db_path):
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA cache_size=-32000")
    conn.execute("PRAGMA temp_store=MEMORY")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS files (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            path        TEXT    UNIQUE NOT NULL,
            name        TEXT    NOT NULL,
            ext         TEXT    NOT NULL DEFAULT '',
            size        INTEGER NOT NULL,
            mtime       INTEGER NOT NULL,
            r           REAL    NOT NULL DEFAULT 0.0,
            r_label     TEXT    NOT NULL DEFAULT 'unclassified',
            theta       TEXT    NOT NULL DEFAULT 'general',
            phi         TEXT    NOT NULL DEFAULT 'other',
            confidence  REAL    NOT NULL DEFAULT 0.2,
            preview     TEXT    DEFAULT '',
            indexed_at  INTEGER NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS query_memory (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            query_text   TEXT    NOT NULL,
            r_hit        REAL,
            r_label_hit  TEXT,
            theta_hit    TEXT,
            phi_hit      TEXT,
            result_count INTEGER,
            ts           INTEGER NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS index_runs (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            root_path  TEXT,
            total      INTEGER,
            indexed    INTEGER,
            skipped    INTEGER,
            duration_s REAL,
            ts         INTEGER
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_r       ON files(r)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_r_label ON files(r_label)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_theta   ON files(theta)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_phi     ON files(phi)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_name    ON files(name)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_ext     ON files(ext)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_size    ON files(size)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_mtime   ON files(mtime)")
    conn.commit()
    return conn

_db_lock = threading.Lock()

def insert_record(conn, record):
    with _db_lock:
        try:
            conn.execute("""
                INSERT OR IGNORE INTO files
                  (path,name,ext,size,mtime,r,r_label,theta,phi,
                   confidence,preview,indexed_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
            """, (
                record["path"],    record["name"],    record["ext"],
                record["size"],    record["mtime"],
                record["r"],       record["r_label"],
                record["theta"],   record["phi"],
                record["confidence"], record["preview"],
                record["indexed_at"],
            ))
        except sqlite3.Error:
            pass

def batch_commit(conn):
    with _db_lock:
        conn.commit()

# ─────────────────────────────────────────────────────────────
#  INDEXER
# ─────────────────────────────────────────────────────────────

def process_file(filepath):
    try:
        stat    = os.stat(filepath)
        r, r_label, conf = classify_r(filepath)
        theta   = classify_theta(filepath)
        phi     = classify_phi(filepath)
        preview = safe_preview(filepath, phi)
        ext     = Path(filepath).suffix.lower()
        return {
            "path":       filepath,
            "name":       os.path.basename(filepath),
            "ext":        ext,
            "size":       stat.st_size,
            "mtime":      int(stat.st_mtime),
            "r":          r,
            "r_label":    r_label,
            "theta":      theta,
            "phi":        phi,
            "confidence": conf,
            "preview":    preview[:MAX_PREVIEW],
            "indexed_at": int(time.time()),
        }
    except Exception:
        return None

def collect_files(root_path):
    root_path = os.path.abspath(root_path)
    try:
        root_dev = os.stat(root_path).st_dev
    except Exception:
        print(f"  ERROR: Cannot access {root_path}"); sys.exit(1)

    all_files = []
    for dirpath, dirs, files in os.walk(root_path, followlinks=False):
        try:
            if os.stat(dirpath).st_dev != root_dev:
                dirs.clear(); continue
        except Exception:
            dirs.clear(); continue

        dirs[:] = [
            d for d in dirs
            if d not in SKIP_DIRS
            and os.path.join(dirpath, d) not in SKIP_DIRS
        ]
        for fname in files:
            all_files.append(os.path.join(dirpath, fname))

    return all_files

def run_index(conn, data_path, log_path, dry_run=False):
    print(f"[ARIA] Scanning: {data_path}")
    print(f"[ARIA] Collecting file list... (this may take a minute on HDD)")
    t0        = time.time()
    all_files = collect_files(data_path)
    total     = len(all_files)
    scan_time = time.time() - t0
    print(f"[ARIA] Found {total:,} files in {scan_time:.1f}s")
    print(f"[ARIA] Starting spherical indexing (φ={PHI:.6f})...")
    if dry_run:
        print("[ARIA] DRY RUN — no DB writes\n")

    indexed   = 0
    skipped   = 0
    start     = time.time()
    log_lines = []

    with ThreadPoolExecutor(max_workers=MAX_THREADS) as pool:
        futures = {pool.submit(process_file, fp): fp for fp in all_files}
        for future in as_completed(futures):
            record = future.result()
            if record is None:
                skipped += 1; continue

            if not dry_run:
                insert_record(conn, record)
                indexed += 1
                if indexed % BATCH_SIZE == 0:
                    batch_commit(conn)
                    elapsed = time.time() - start
                    rate    = indexed / elapsed if elapsed > 0 else 0
                    pct     = indexed / total * 100
                    msg = (f"  [{indexed:>7,}/{total:,}] {pct:5.1f}%  "
                           f"{rate:6.0f} f/s  "
                           f"r={record['r']:.4f}({record['r_label'][:10]})  "
                           f"θ={record['theta'][:8]}  φ={record['phi']}")
                    print(msg)
                    log_lines.append(msg)
            else:
                print(f"  [DRY] {record['path'][-60:]}  "
                      f"r={record['r']:.4f} θ={record['theta']} φ={record['phi']}")
                indexed += 1

    if not dry_run:
        batch_commit(conn)
        elapsed = time.time() - start
        conn.execute("""
            INSERT INTO index_runs (root_path,total,indexed,skipped,duration_s,ts)
            VALUES (?,?,?,?,?,?)
        """, (data_path, total, indexed, skipped, elapsed, int(time.time())))
        conn.commit()
        with open(log_path, 'w') as f:
            f.write(f"ARIA v3 Index Run — {datetime.now()}\n")
            f.write(f"Root: {data_path}\n")
            f.write(f"Total: {total:,}  Indexed: {indexed:,}  Skipped: {skipped:,}\n")
            f.write(f"Duration: {elapsed:.1f}s\n\n")
            f.write('\n'.join(log_lines))

    elapsed = time.time() - start
    print(f"\n[ARIA] Done.")
    print(f"  Indexed : {indexed:,}")
    print(f"  Skipped : {skipped:,}")
    print(f"  Duration: {elapsed:.1f}s")
    if elapsed > 0:
        print(f"  Rate    : {indexed/elapsed:.0f} files/sec")
    print(f"  Log     : {log_path}")

# ─────────────────────────────────────────────────────────────
#  RECLASSIFY — fix r=0 unclassified files already in DB
# ─────────────────────────────────────────────────────────────

def reclassify_unclassified(conn):
    """Reclassify all r=0 unclassified entries using updated domain table."""
    rows = conn.execute(
        "SELECT id, path FROM files WHERE r=0.0 AND r_label='unclassified'"
    ).fetchall()

    if not rows:
        print("[ARIA] No unclassified files at r=0 found."); return

    print(f"[ARIA] Reclassifying {len(rows)} unclassified files...")
    updated = 0
    still_zero = 0

    for fid, fpath in rows:
        r, r_label, conf = classify_r(fpath)
        theta = classify_theta(fpath)
        phi   = classify_phi(fpath)
        if r > 0.0:
            conn.execute("""
                UPDATE files SET r=?, r_label=?, theta=?, phi=?, confidence=?
                WHERE id=?
            """, (r, r_label, theta, phi, conf, fid))
            updated += 1
        else:
            still_zero += 1

    conn.commit()
    print(f"[ARIA] Reclassified : {updated}")
    print(f"[ARIA] Still r=0    : {still_zero}  (truly unclassifiable by path alone)")

    # Special: force-fix astrology files by extension regardless
    ast_fix = conn.execute("""
        UPDATE files SET r=?, r_label='astrology_jyotish',
        phi='astrology', confidence=0.95
        WHERE ext IN ('.jjy','.mtx')
    """, (golden_r(17),)).rowcount
    conn.commit()
    if ast_fix:
        print(f"[ARIA] Astrology fix: {ast_fix} .jjy/.mtx files updated")

# ─────────────────────────────────────────────────────────────
#  QUERY ENGINE
# ─────────────────────────────────────────────────────────────

def query(conn, text=None, r_label=None, r_value=None,
          r_radius=0.001, theta=None, phi=None,
          min_size=None, max_size=None, limit=20):
    clauses, params = [], []

    if r_label:
        clauses.append("r_label = ?"); params.append(r_label)
    elif r_value is not None:
        clauses.append("r BETWEEN ? AND ?")
        params += [r_value - r_radius, r_value + r_radius]

    if theta:
        clauses.append("theta = ?"); params.append(theta)
    if phi:
        clauses.append("phi = ?"); params.append(phi)
    if min_size is not None:
        clauses.append("size >= ?"); params.append(min_size)
    if max_size is not None:
        clauses.append("size <= ?"); params.append(max_size)
    if text:
        clauses.append("(name LIKE ? OR preview LIKE ? OR path LIKE ?)")
        params += [f"%{text}%"]*3

    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    sql   = (f"SELECT path,name,size,mtime,r,r_label,theta,phi,confidence "
             f"FROM files {where} ORDER BY r LIMIT ?")
    params.append(limit)

    rows = conn.execute(sql, params).fetchall()
    results = [{
        "path": r[0], "name": r[1], "size": r[2],
        "mtime": datetime.fromtimestamp(r[3]).strftime("%Y-%m-%d"),
        "r": r[4], "r_label": r[5], "theta": r[6],
        "phi": r[7], "confidence": r[8],
    } for r in rows]

    conn.execute("""
        INSERT INTO query_memory
          (query_text,r_hit,r_label_hit,theta_hit,phi_hit,result_count,ts)
        VALUES (?,?,?,?,?,?,?)
    """, (text or "", r_value, r_label, theta, phi, len(results), int(time.time())))
    conn.commit()
    return results

def print_results(results):
    if not results:
        print("  [ARIA] No results."); return
    print(f"\n  {'FILE':<40} {'r':<10} {'DOMAIN':<22} {'θ':<12} {'φ':<12} {'SIZE':>9}")
    print("  " + "─"*110)
    for rec in results:
        print(f"  {rec['name'][:39]:<40} {rec['r']:<10.4f} "
              f"{rec['r_label'][:21]:<22} {rec['theta']:<12} "
              f"{rec['phi']:<12} {rec['size']:>9,}")
    print(f"\n  {len(results)} result(s)")

# ─────────────────────────────────────────────────────────────
#  STATS
# ─────────────────────────────────────────────────────────────

def show_stats(conn):
    total = conn.execute("SELECT COUNT(*) FROM files").fetchone()[0]
    if total == 0:
        print("  [ARIA] DB is empty — run indexing first."); return

    print(f"\n{'═'*60}")
    print(f"  Srishti DB — Spherical Index Statistics")
    print(f"{'═'*60}")
    print(f"  Total files indexed: {total:,}")
    print(f"  Golden ratio φ     : {PHI:.10f}")
    print()

    print(f"  {'r-ADDRESS':<14} {'DOMAIN':<25} {'COUNT':>8}  {'SIZE':>10}")
    print(f"  {'─'*62}")
    rows = conn.execute("""
        SELECT r_label, COUNT(*), SUM(size), MIN(r)
        FROM files GROUP BY r_label ORDER BY MIN(r)
    """).fetchall()
    for row in rows:
        size_gb = row[2]/1e9 if row[2] else 0
        r_addr  = f"{row[3]:.6f}" if row[3] else "0.000000"
        bar_len = min(int(row[1]/total*30), 30)
        bar     = "█" * bar_len
        print(f"  {r_addr:<14} {row[0]:<25} {row[1]:>8,}  {size_gb:>8.2f} GB  {bar}")

    print()
    print(f"  {'φ FORMAT':<15} {'COUNT':>8}")
    print(f"  {'─'*25}")
    rows = conn.execute("""
        SELECT phi, COUNT(*) FROM files
        GROUP BY phi ORDER BY COUNT(*) DESC
    """).fetchall()
    for row in rows:
        print(f"  {row[0]:<15} {row[1]:>8,}")

    print()
    runs = conn.execute("""
        SELECT total,indexed,skipped,duration_s,ts
        FROM index_runs ORDER BY ts DESC LIMIT 3
    """).fetchall()
    if runs:
        print(f"  Recent index runs:")
        for run in runs:
            ts = datetime.fromtimestamp(run[4]).strftime("%Y-%m-%d %H:%M")
            print(f"  [{ts}] {run[1]:,} indexed / {run[0]:,} total  ({run[3]:.0f}s)")

    print(f"\n  Recent query memory:")
    rows = conn.execute("""
        SELECT query_text,r_hit,r_label_hit,theta_hit,phi_hit,result_count,ts
        FROM query_memory ORDER BY ts DESC LIMIT 8
    """).fetchall()
    if rows:
        for row in rows:
            ts = datetime.fromtimestamp(row[6]).strftime("%Y-%m-%d %H:%M")
            print(f"  [{ts}] '{row[0]}'  r_label={row[2]}  → {row[5]} results")
    else:
        print("  (none yet)")
    print(f"{'═'*60}\n")

# ─────────────────────────────────────────────────────────────
#  INTERACTIVE SHELL
# ─────────────────────────────────────────────────────────────

HELP = """
Srishti DB — Query Shell  (ARIA v3 Unified)
────────────────────────────────────────────
  q <text>        full-text search
  r <domain>      filter by domain label
  t <theta>       filter by context
  p <phi>         filter by format
  s <MB>          filter by min size in MB
  stats           show statistics
  domains         list r-address table
  help            this message
  exit            quit

Domain examples:
  r astrology_jyotish
  r medicine_health t clinical p pdf
  q kundali r astrology_jyotish
  q anatomy r medicine_health
  r chemistry t research
  s 10 p video
────────────────────────────────────────────
"""

def interactive_shell(conn):
    print("\n[Srishti DB] Spherical Query Shell — ARIA v3 Unified")
    print(f"  φ = {PHI:.10f}")
    print("  Type 'help' for commands, 'exit' to quit\n")

    while True:
        try:
            raw = input("  ψ> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n[ARIA] Goodbye."); break

        if not raw: continue
        if raw.lower() in ("exit","quit","bye"):
            print("[ARIA] Session closed."); break
        if raw.lower() == "help":
            print(HELP); continue
        if raw.lower() == "stats":
            show_stats(conn); continue
        if raw.lower() == "domains":
            print(f"\n  {'n':>3}  {'r=φⁿ':<16}  Domain")
            print("  " + "─"*42)
            for n, label, _ in DOMAINS:
                r = f"{golden_r(n):.8f}" if n > 0 else "0.00000000"
                print(f"  {n:>3}  {r:<16}  {label}")
            print("\n  Subdomains:")
            for name, (base, off) in SUBDOMAINS.items():
                print(f"       {golden_r(base)+off:.8f}  {name}")
            print()
            continue

        tokens = raw.split()
        text=None; r_label=None; theta=None; phi=None; min_sz=None
        text_parts=[]
        i=0
        while i < len(tokens):
            tok = tokens[i].lower()
            if tok=="r" and i+1<len(tokens):
                r_label=tokens[i+1].lower(); i+=2; continue
            elif tok=="t" and i+1<len(tokens):
                theta=tokens[i+1].lower(); i+=2; continue
            elif tok=="p" and i+1<len(tokens):
                phi=tokens[i+1].lower(); i+=2; continue
            elif tok=="s" and i+1<len(tokens):
                try: min_sz=int(float(tokens[i+1])*1e6); i+=2; continue
                except: pass
            elif tok=="q":
                i+=1
                while i<len(tokens) and tokens[i].lower() not in ("r","t","p","s"):
                    text_parts.append(tokens[i]); i+=1
                text=" ".join(text_parts); continue
            else:
                text_parts.append(tokens[i]); i+=1

        if text_parts and text is None:
            text=" ".join(text_parts)

        results = query(conn, text=text, r_label=r_label,
                        theta=theta, phi=phi, min_size=min_sz)
        print_results(results)

# ─────────────────────────────────────────────────────────────
#  MAIN
# ─────────────────────────────────────────────────────────────

def main():
    ap = argparse.ArgumentParser(
        description="ARIA v3 — Srishti Unified DB Setup & Indexer",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python3 aria_setup_new.py               # index DATA1 → srishti.db
  python3 aria_setup_new.py --db2         # index external HDD → srishti2.db
  python3 aria_setup_new.py --dry-run     # scan only, no writes
  python3 aria_setup_new.py --stats       # show stats
  python3 aria_setup_new.py --query       # query shell
  python3 aria_setup_new.py --domains     # r-address table
  python3 aria_setup_new.py --reclassify  # fix r=0 unclassified in existing DB
  python3 aria_setup_new.py --db2 --reclassify  # fix srishti2.db
        """
    )
    ap.add_argument("--db2",         action="store_true",  help="Use external HDD + srishti2.db")
    ap.add_argument("--dry-run",     action="store_true")
    ap.add_argument("--stats",       action="store_true")
    ap.add_argument("--query",       action="store_true")
    ap.add_argument("--domains",     action="store_true")
    ap.add_argument("--reclassify",  action="store_true",  help="Reclassify r=0 unclassified files")
    ap.add_argument("--db",          default=None,         help="Override DB path")
    ap.add_argument("--path",        default=None,         help="Override data path")
    ap.add_argument("--limit",       type=int, default=20)
    args = ap.parse_args()

    # Resolve paths
    if args.db2:
        data_path = args.path or DATA2_PATH
        db_path   = args.db   or DB2_PATH
        log_path  = LOG2_PATH
    else:
        data_path = args.path or DATA1_PATH
        db_path   = args.db   or DB1_PATH
        log_path  = LOG1_PATH

    if args.domains:
        print(f"\nARIA v3 — r-Domain Table  (φ={PHI:.10f})")
        print(f"{'n':>3}  {'r=φⁿ':<16}  Domain")
        print("─"*45)
        for n, label, _ in DOMAINS:
            r = f"{golden_r(n):.10f}" if n > 0 else "0.0000000000"
            print(f"{n:>3}  {r:<16}  {label}")
        print("\nSubdomains:")
        for name,(base,off) in SUBDOMAINS.items():
            print(f"     {golden_r(base)+off:.10f}  {name}")
        return

    system_check(data_path, db_path)
    conn = init_db(db_path)
    print(f"[ARIA] DB: {db_path}\n")

    try:
        if args.reclassify:
            reclassify_unclassified(conn)
            show_stats(conn)
        elif args.stats:
            show_stats(conn)
        elif args.query:
            interactive_shell(conn)
        else:
            run_index(conn, data_path, log_path, dry_run=args.dry_run)
            if not args.dry_run:
                print()
                show_stats(conn)
                print()
                interactive_shell(conn)

    except KeyboardInterrupt:
        print("\n[ARIA] Interrupted. Saving...")
        conn.commit()
    finally:
        conn.close()
        print("[ARIA] DB closed cleanly.")

if __name__ == "__main__":
    main()
