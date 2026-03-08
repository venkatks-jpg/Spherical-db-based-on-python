#!/usr/bin/env python3
"""
aria_incremental.py — Append new folder to existing Srishti DB
Unified v3 — matches aria_setup.py domain table exactly
Includes: astrology_jyotish (.jjy/.mtx), both DB1+DB2 support

Usage:
  python3 aria_incremental.py /path/to/folder              # → srishti.db (DB1)
  python3 aria_incremental.py /path/to/folder ~/srishti2.db  # → srishti2.db (DB2)

Author: Venkatesh (CI) + Srishti (SI) + Maya (daughter)
License: Open Source — free for all, profit for none
"""
import math, sqlite3, time
from pathlib import Path

PHI      = (1 + math.sqrt(5)) / 2
DB1_PATH = str(Path.home() / "srishti.db")
DB2_PATH = str(Path.home() / "srishti2.db")

# ─────────────────────────────────────────────────────────────
#  PHI MAP — file format classification
# ─────────────────────────────────────────────────────────────

PHI_MAP = {
    "text":        [".txt",".md",".rst",".tex",".log",".csv",".json",
                    ".xml",".yaml",".yml",".html",".htm"],
    "ebook":       [".epub",".mobi",".djvu",".azw",".lit",".pdf"],
    "image":       [".jpg",".jpeg",".png",".gif",".bmp",".webp",".tiff",".tif"],
    "audio":       [".mp3",".wav",".flac",".ogg",".aac",".m4a",".wma"],
    "video":       [".mp4",".mkv",".avi",".mov",".wmv",".flv",".webm"],
    "code":        [".py",".js",".ts",".c",".cpp",".h",".java",".sh",
                    ".rb",".go",".rs",".php"],
    "data":        [".sqlite",".sql"],
    "archive":     [".zip",".tar",".gz",".bz2",".7z",".rar"],
    "doc":         [".doc",".docx",".odt",".rtf"],
    "sheet":       [".xls",".xlsx",".ods"],
    "slide":       [".ppt",".pptx",".odp"],
    "astrology":   [".jjy",".mtx"],   # Junior Jyotish + Maitreya
}

SKIP_EXTS = {".svg",".ico",".opf",".tmp",".lnk",".url",".ini",".inf",".db"}

# ─────────────────────────────────────────────────────────────
#  DOMAIN KEYWORDS — must match aria_setup.py exactly
# ─────────────────────────────────────────────────────────────

DOMAIN_KEYWORDS = [
    (1,  "language_literature",  ["language","grammar","dictionary","vocabulary",
                                  "novel","story","literature","poetry",
                                  "sherlock","classical","fiction txt"]),
    (2,  "mathematics",          ["math","calculus","algebra","geometry",
                                  "statistics","probability","theorem","equation"]),
    (3,  "physics",              ["physics","quantum","relativity","mechanics",
                                  "thermodynamics","optics","electromagnetism",
                                  "astrophysics","gut","unified","spacetime"]),
    (4,  "chemistry",            ["chemistry","organic","inorganic","biochemistry",
                                  "molecular","periodic","reaction","compound"]),
    (5,  "biology",              ["biology","genetics","cell","evolution","ecology",
                                  "botany","zoology","microbiology","biochem",
                                  "amino acid","protein","dna","rna","metabolism",
                                  "enzyme","neurotransmitter","stem cell","hormone",
                                  "autoimmune","excretory"]),
    (6,  "medicine_health",      ["medicine","medical","anatomy","pathology",
                                  "pharmacology","ayurved","acupuncture","clinical",
                                  "disease","surgery","drug","therapy","patient",
                                  "hospital","health","body","human","cd-book",
                                  "adrenal","bladder","thymus","brain","neurology",
                                  "psychiatry"]),
    (7,  "programming_cs",       ["python","javascript","programming","code",
                                  "software","algorithm","database","linux","unix",
                                  "bash","shell","computer","mysql"]),
    (8,  "electronics_hardware", ["electronics","circuit","transistor","arduino",
                                  "raspberry","microcontroller","sensor","hardware",
                                  "pcb","voltage","current","mosfet","irfz"]),
    (9,  "philosophy_religion",  ["philosophy","religion","spiritual","vedanta",
                                  "buddhism","hinduism","meditation","yoga",
                                  "consciousness","ethics","metaphysics","gita",
                                  "krishna","shiva","ganesha","hanuman","kali",
                                  "lakshmi","saraswati","sanskrit","shloka",
                                  "devotional","mantra","vedic","upanishad",
                                  "radha","rama","vishnu"]),
    (10, "arts_music",           ["music","art","painting","drawing","photography",
                                  "film","cinema","design","creative","carnatic",
                                  "classical","illayaraja","yanni","vangelis",
                                  "vallejo","royo","boris","bowser","achilleos",
                                  "elmore","hildebrandt","julie bell","lockwood",
                                  "nasmith","whelan","cleavenger","hajime",
                                  "caldwell","sorayama"]),
    (11, "fiction_literature",   ["scifi","sci-fi","fantasy","novel","fiction",
                                  "story","humour","humor","narrative","calibre",
                                  "discworld","pratchett","tolkien","star trek",
                                  "calvin","hobbes"]),
    (12, "history_geography",    ["history","geography","ancient","civilization",
                                  "archaeology","culture","tradition","heritage",
                                  "kaliningrad","russia","india","chennai","ussr"]),
    (13, "engineering",          ["engineering","mechanical","civil","electrical",
                                  "structural","manufacturing","materials",
                                  "weapons","weapon"]),
    (14, "multimedia_video",     ["video","youtube","documentary","lecture",
                                  "tutorial","shorts","reels"]),
    (15, "ai_ml",                ["artificial intelligence","machine learning",
                                  "deep learning","neural network","llm","gpt",
                                  "transformer","srishti","maya"]),
    (16, "psychology",           ["psychology","psychiatry","cognitive","behaviour",
                                  "behavior","freud","jung","mental health",
                                  "psychotherapy"]),
    (17, "astrology_jyotish",    ["jyotish","astrology","horoscope","kundali",
                                  "zodiac","rashi","nakshatra","lagna","transit",
                                  "dasha","graha","planets","birth chart",
                                  "junior jyotish","maitreya","vedic astro",
                                  "western astro","numerology"]),
    (20, "personal_photos",      ["kaliningrad","photo","sam_",
                                  "panoram","prud"]),
    (18, "claude_sessions",      ["claude_silicon","claude_you_ask",
                                  "claude_session","claude_conversation",
                                  "silicon_carbon","/claude/","Claude_"]),
]

# ─────────────────────────────────────────────────────────────
#  CLASSIFIERS
# ─────────────────────────────────────────────────────────────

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

def get_ftype(ext):
    ext_lower = ext.lower()
    for ftype, exts in PHI_MAP.items():
        if ext_lower in exts:
            return ftype
    return "other"

def classify_theta(filepath):
    lower = filepath.lower()
    for name, keywords in THETA_MAP.items():
        for kw in keywords:
            if kw in lower:
                return name
    return "general"

def classify_r(name, path, ext):
    # Extension-first for astrology — always wins
    if ext.lower() in (".jjy", ".mtx"):
        return round(PHI**17, 7), "astrology_jyotish", 0.95

    combined = (name + " " + path).lower()
    for n, label, keywords in DOMAIN_KEYWORDS:
        if any(kw in combined for kw in keywords):
            return round(PHI**n, 7), label, 0.90

    return round(PHI**0, 7), "unclassified", 0.50

# ─────────────────────────────────────────────────────────────
#  MAIN INDEXER
# ─────────────────────────────────────────────────────────────

def incremental_index(folder_path, db_path=None):
    db     = db_path or DB1_PATH
    folder = Path(folder_path)

    if not folder.exists():
        print(f"ERROR: Folder not found: {folder}")
        return

    conn = sqlite3.connect(db)

    # Ensure unique index exists
    try:
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_path ON files(path)")
        conn.commit()
    except Exception:
        pass

    existing = set(row[0] for row in conn.execute("SELECT path FROM files").fetchall())
    print(f"Existing files in DB : {len(existing):,}")

    new_count  = 0
    skip_count = 0
    err_count  = 0
    files_to_insert = []
    now = int(time.time())

    # Use folder name as extra classification context
    folder_context = folder.name.lower()

    for f in folder.rglob("*"):
        if not f.is_file():
            continue
        ext = f.suffix
        if ext.lower() in SKIP_EXTS or f.name.startswith("."):
            continue

        try:
            path_str = f.as_posix()
        except Exception:
            path_str = str(f)

        if path_str in existing:
            skip_count += 1
            continue

        try:
            stat      = f.stat()
            ftype     = get_ftype(ext)
            # Include folder context in classification
            ctx_path  = path_str + " " + folder_context
            r, label, conf = classify_r(f.name, ctx_path, ext)
            theta     = classify_theta(ctx_path)

            files_to_insert.append((
                path_str,           # path
                f.name,             # name
                ext.lower(),        # ext
                stat.st_size,       # size
                int(stat.st_mtime), # mtime
                r,                  # r
                label,              # r_label
                theta,              # theta  — quadrant/slice
                ftype,              # phi    — pinpoint format
                conf,               # confidence
                "",                 # preview
                now,                # indexed_at
            ))
            new_count += 1

        except Exception as e:
            err_count += 1
            if err_count <= 5:
                print(f"  skip {f.name}: {e}")

    if files_to_insert:
        conn.executemany("""
            INSERT OR IGNORE INTO files
            (path, name, ext, size, mtime, r, r_label, theta, phi,
             confidence, preview, indexed_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
        """, files_to_insert)
        conn.commit()

    total = conn.execute("SELECT COUNT(*) FROM files").fetchone()[0]
    conn.close()

    print(f"Added  : {new_count:,} new files")
    print(f"Skipped: {skip_count:,} already indexed")
    if err_count:
        print(f"Errors : {err_count} files could not be read")
    print(f"Total  : {total:,} files in DB")

# ─────────────────────────────────────────────────────────────
#  ENTRY POINT
# ─────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print("Usage: python3 aria_incremental.py /path/to/folder [db_path]")
        print(f"Default DB : {DB1_PATH}")
        print(f"For DB2    : python3 aria_incremental.py /path {DB2_PATH}")
        sys.exit(1)
    folder = sys.argv[1]
    db     = sys.argv[2] if len(sys.argv) > 2 else None
    print(f"\nIncremental index : {folder}")
    print(f"Target DB         : {db or DB1_PATH}")
    print("-" * 50)
    incremental_index(folder, db)
