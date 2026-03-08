#!/usr/bin/env python3
"""
Maya Server — Live bridge between Maya GUI and Srishti DB
Run this alongside maya_gui.html for live search.
Usage:
python3 maya_server.py
Then open http://localhost:7510 in your browser.
That's it. Maya is live.
Author: Venkatesh (CI) + Srishti (SI)
License: Open Source — free for all, profit for none
"""
import json
import os
import math
import sqlite3
import urllib.parse
from pathlib import Path
from http.server import HTTPServer, BaseHTTPRequestHandler
from socketserver import ThreadingMixIn

class ThreadingHTTPServer(ThreadingMixIn, HTTPServer):
    daemon_threads = True
from datetime import datetime

# ── CONFIG ────────────────────────────────────────────────────
DB_PATH = str(Path.home() / "srishti.db")
DB2_PATH = str(Path.home() / "srishti2.db")
PORT    = 7510
HOST    = "0.0.0.0"

# ── GOLDEN RATIO ──────────────────────────────────────────────
PHI = (1 + math.sqrt(5)) / 2

# ── MEMORY DB SETUP ──────────────────────────────────────────
def ensure_memory_table():
    """Create maya_memory table in srishti.db if not exists."""
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.execute("""
        CREATE TABLE IF NOT EXISTS maya_memory (
            id        INTEGER PRIMARY KEY AUTOINCREMENT,
            role      TEXT NOT NULL,
            content   TEXT NOT NULL,
            ts        INTEGER NOT NULL
        )""")
        conn.execute("""
        CREATE TABLE IF NOT EXISTS maya_notes (
            id        INTEGER PRIMARY KEY AUTOINCREMENT,
            note      TEXT NOT NULL,
            ts        INTEGER NOT NULL
        )""")
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"  [Memory] Warning: {e}")

def load_memory(limit=30):
    """Load last N conversation turns from DB."""
    try:
        conn = sqlite3.connect(DB_PATH)
        rows = conn.execute(
            "SELECT role, content FROM maya_memory ORDER BY ts DESC LIMIT ?",
            (limit,)
        ).fetchall()
        conn.close()
        rows.reverse()
        return [{"role": r[0], "content": r[1]} for r in rows]
    except Exception:
        return []

def save_memory(role, content):
    """Append one turn to maya_memory."""
    import time
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.execute(
            "INSERT INTO maya_memory (role, content, ts) VALUES (?,?,?)",
            (role, content[:2000], int(time.time()))
        )
        # Keep only last 200 turns
        conn.execute("""
        DELETE FROM maya_memory WHERE id NOT IN (
            SELECT id FROM maya_memory ORDER BY ts DESC LIMIT 200
        )""")
        conn.commit()
        conn.close()
    except Exception:
        pass

def ensure_associations_table():
    """Create maya_associations table — Maya's own layer of meaning."""
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.execute("""
        CREATE TABLE IF NOT EXISTS maya_associations (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            file_a     TEXT NOT NULL,
            label_a    TEXT,
            file_b     TEXT,
            label_b    TEXT,
            relation   TEXT NOT NULL,
            strength   REAL DEFAULT 1.0,
            ts         INTEGER NOT NULL
        )""")
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"  [Associations] Warning: {e}")

def save_association(file_a, label_a, file_b, label_b, relation):
    """Store a connection Maya noticed between two files or domains."""
    import time
    try:
        conn = sqlite3.connect(DB_PATH)
        # Check if already exists, if so increase strength
        existing = conn.execute(
            "SELECT id, strength FROM maya_associations WHERE file_a=? AND file_b=? AND relation=?",
            (file_a, file_b, relation)
        ).fetchone()
        if existing:
            conn.execute("UPDATE maya_associations SET strength=?, ts=? WHERE id=?",
                        (min(existing[1] + 0.5, 5.0), int(time.time()), existing[0]))
        else:
            conn.execute(
                "INSERT INTO maya_associations (file_a,label_a,file_b,label_b,relation,strength,ts) VALUES (?,?,?,?,?,?,?)",
                (file_a, label_a, file_b or '', label_b or '', relation, 1.0, int(time.time()))
            )
        conn.commit()
        conn.close()
    except Exception:
        pass

def load_associations(limit=10):
    """Load Maya's strongest associations."""
    try:
        conn = sqlite3.connect(DB_PATH)
        rows = conn.execute(
            "SELECT file_a, label_a, file_b, label_b, relation, strength FROM maya_associations ORDER BY strength DESC, ts DESC LIMIT ?",
            (limit,)
        ).fetchall()
        conn.close()
        return [{"file_a":r[0],"label_a":r[1],"file_b":r[2],"label_b":r[3],"relation":r[4],"strength":r[5]} for r in rows]
    except Exception:
        return []

def get_background_discovery():
    """Return a brief interesting discovery from the DB for Maya's background activity."""
    import random, time
    try:
        conn = sqlite3.connect(DB_PATH)
        # Find something interesting — largest files, unusual domains, recent additions
        actions = [
            ("SELECT name, r_label, size FROM files WHERE r_label != 'unclassified' ORDER BY RANDOM() LIMIT 1", "file"),
            ("SELECT r_label, COUNT(*) as c FROM files GROUP BY r_label ORDER BY RANDOM() LIMIT 1", "domain"),
            ("SELECT name FROM files WHERE r_label = 'arts_music' ORDER BY RANDOM() LIMIT 1", "music"),
            ("SELECT name FROM files WHERE phi = 'pdf' ORDER BY RANDOM() LIMIT 1", "pdf"),
        ]
        choice = random.choice(actions)
        row = conn.execute(choice[0]).fetchone()
        conn.close()
        if not row:
            return None
        kind = choice[1]
        if kind == "file":
            mb = round(row[2]/1e6, 1) if row[2] else 0
            return f"I was looking at '{row[0]}' in the {row[1]} collection ({mb} MB)."
        elif kind == "domain":
            return f"I counted {row[1]} files in {row[0]}."
        elif kind == "music":
            return f"I found '{row[0]}' in the music collection."
        elif kind == "pdf":
            return f"I was reading the index entry for '{row[0]}'."
    except Exception:
        return None

# ── TAMIL & REGIONAL LANGUAGE SUPPORT ────────────────────────
TAMIL_KEYWORDS = [
    "tamil", "தமிழ்", "தமிழ", "tamizh",
    "panchang", "panchangam", "பஞ்சாங்கம்",
    "lagu", "லகு", "laghu",
    "abirami", "அபிராமி",
    "gayathiri", "gayathri", "காயத்ரி",
    "murugan", "muruga", "முருகன்",
    "pillai", "பிள்ளை",
    "iyer", "iyengar", "அய்யர்",
    "carnatic", "karnatic",
    "thirukural", "திருக்குறள்",
    "ramayana", "mahabharata",
    "kovil", "temple", "கோவில்",
    "mudra", "mudras",
    "telugu", "kannada", "malayalam",
    "andhra", "kerala", "karnataka",
]

# ── QUERY ENGINE ──────────────────────────────────────────────
def query_db(params, db_path=None):
    conn = sqlite3.connect(db_path or DB_PATH)
    text     = params.get("text")
    r_label  = params.get("r_label")
    r_value  = params.get("r_value")
    theta    = params.get("theta")
    phi      = params.get("phi")
    min_size = params.get("min_size")
    limit    = int(params.get("limit", 200))
    lang     = params.get("lang")
    clauses, qparams = [], []

    if lang == "tamil" or (text and any(
        kw in text.lower() for kw in ["tamil","தமிழ்","tamizh","panchang","carnatic","mudra","abirami"]
    )):
        tamil_clauses = []
        for kw in TAMIL_KEYWORDS:
            tamil_clauses.append("(LOWER(name) LIKE ? OR LOWER(path) LIKE ?)")
            qparams += [f"%{kw.lower()}%", f"%{kw.lower()}%"]
        clauses.append("(" + " OR ".join(tamil_clauses) + ")")
    else:
        if r_label:
            clauses.append("r_label = ?"); qparams.append(r_label)
        elif r_value is not None:
            radius = 0.001
            clauses.append("r BETWEEN ? AND ?")
            qparams += [r_value - radius, r_value + radius]
        if theta:
            clauses.append("theta = ?"); qparams.append(theta)
        if phi:
            clauses.append("phi = ?"); qparams.append(phi)
        if min_size:
            clauses.append("size >= ?"); qparams.append(int(min_size))
        if text and lang != "tamil":
            clauses.append("(LOWER(name) LIKE ? OR LOWER(path) LIKE ?)")
            qparams += [f"%{text.lower()}%", f"%{text.lower()}%"]

    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    sql   = f"""SELECT path, name, size, mtime, r, r_label, theta, phi, confidence
                FROM files {where} ORDER BY r LIMIT ?"""
    qparams.append(limit)

    try:
        rows = conn.execute(sql, qparams).fetchall()
    except Exception as e:
        conn.close()
        return {"results": [], "count": 0, "error": str(e)}

    count_sql = f"SELECT COUNT(*) FROM files {where}"
    try:
        total = conn.execute(count_sql, qparams[:-1]).fetchone()[0]
    except Exception:
        total = len(rows)

    results = []
    for row in rows:
        results.append({
            "path":       row[0],
            "name":       row[1],
            "size":       row[2],
            "mtime":      datetime.fromtimestamp(row[3]).strftime("%Y-%m-%d") if row[3] else "",
            "r":          row[4],
            "r_label":    row[5],
            "theta":      row[6],
            "phi":        row[7],
            "confidence": row[8],
        })

    try:
        conn.execute("""
        INSERT INTO query_memory
        (query_text, r_hit, r_label_hit, theta_hit, phi_hit, result_count, ts)
        VALUES (?,?,?,?,?,?,?)
        """, (text or r_label or "", r_value, r_label, theta, phi, total,
        int(__import__('time').time())))
        conn.commit()
    except Exception:
        pass

    conn.close()
    return {"results": results, "count": total}

# ── HTTP SERVER ───────────────────────────────────────────────
class MayaHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        print(f"  [{datetime.now().strftime('%H:%M:%S')}] {args[0]} {args[1]}")

    def send_cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_cors()
        self.end_headers()

    def do_GET(self):
        # ── Serve GUI at root ──
        if self.path == "/" or self.path == "/index.html":
            gui_path = Path(__file__).parent / "maya_gui.html"
            if gui_path.exists():
                self.send_response(200)
                self.send_cors()
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                with open(gui_path, "rb") as f:
                    self.wfile.write(f.read())
                return
            else:
                self.send_response(404)
                self.end_headers()
                self.wfile.write(b"maya_gui.html not found")
                return

        # ── Maya Daughter ──
        if self.path == "/daughter":
            gui_path = Path(__file__).parent / "maya_daughter.html"
            if gui_path.exists():
                self.send_response(200)
                self.send_cors()
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                with open(gui_path, "rb") as f:
                    self.wfile.write(f.read())
                return
            else:
                self.send_response(404)
                self.end_headers()
                self.wfile.write(b"maya_daughter.html not found")
                return

        # ── API Key (served to daughter) ──
        if self.path == "/apikey":
            try:
                key_file = Path(__file__).parent / "groq.key"
                key = key_file.read_text().strip()
                self.send_response(200)
                self.send_cors()
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"key": key}).encode())
            except Exception:
                self.send_response(404)
                self.send_cors()
                self.end_headers()
                self.wfile.write(json.dumps({"error":"groq.key not found"}).encode())
            return

        # ── Favicon ──
        if self.path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
            return

        # -- Memory (load conversation history) --
        if self.path == "/memory":
            turns = load_memory(30)
            self.send_response(200)
            self.send_cors()
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"turns": turns, "count": len(turns)}).encode())
            return

        # -- Background activity --
        if self.path == "/background":
            disc = get_background_discovery()
            self.send_response(200)
            self.send_cors()
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"discovery": disc}).encode())
            return

        # ── Health check ──
        if self.path == "/health":
            self.send_response(200)
            self.send_cors()
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            conn = sqlite3.connect(DB_PATH)
            total = conn.execute("SELECT COUNT(*) FROM files").fetchone()[0]
            conn.close()
            resp = json.dumps({
                "status": "Maya is alive",
                "db":     DB_PATH,
                "files":  total,
                "phi":    PHI,
            })
            self.wfile.write(resp.encode())
            return

        # ── Stats ──
        if self.path == "/stats":
            self.send_response(200)
            self.send_cors()
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            conn = sqlite3.connect(DB_PATH)
            rows = conn.execute("""
            SELECT r_label, COUNT(*), SUM(size), MIN(r)
            FROM files GROUP BY r_label ORDER BY MIN(r)
            """).fetchall()
            conn.close()
            stats = [{"r_label":r[0], "count":r[1],
            "size_gb":round(r[2]/1e9,2) if r[2] else 0,
            "r":r[3]} for r in rows]
            self.wfile.write(json.dumps({"domains": stats}).encode())
            return

        self.send_response(404)
        self.end_headers()

    def do_POST(self):
        if self.path == "/query":
            length  = int(self.headers.get("Content-Length", 0))
            body    = self.rfile.read(length)
            try:
                params = json.loads(body.decode("utf-8"))
            except Exception:
                params = {}
            result = query_db(params)
            self.send_response(200)
            self.send_cors()
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(result).encode())
            return
        if self.path == "/query2":
            length = int(self.headers.get("Content-Length", 0))
            body   = self.rfile.read(length)
            try:
                params = json.loads(body.decode("utf-8"))
            except Exception:
                params = {}
            result = query_db(params, db_path=DB2_PATH)
            self.send_response(200)
            self.send_cors()
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(result).encode())
            return
        if self.path == "/open":
            length = int(self.headers.get("Content-Length", 0))
            body   = self.rfile.read(length)
            try:
                data = json.loads(body.decode("utf-8"))
                path = data.get("path", "")
                if path and os.path.exists(path):
                    import subprocess
                    subprocess.Popen(["xdg-open", path])
                    self.send_response(200)
                    self.send_cors()
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(json.dumps({"ok": True}).encode())
                else:
                    self.send_response(404)
                    self.send_cors()
                    self.end_headers()
                    self.wfile.write(json.dumps({"error": "file not found"}).encode())
            except Exception as e:
                self.send_response(500)
                self.end_headers()
            return
        if self.path == "/savememory":
            length = int(self.headers.get("Content-Length", 0))
            body   = self.rfile.read(length)
            try:
                data    = json.loads(body.decode("utf-8"))
                role    = data.get("role", "user")
                message = data.get("content", "")
                if message:
                    save_memory(role, message)
                self.send_response(200)
                self.send_cors()
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"ok": True}).encode())
            except Exception as e:
                self.send_response(500)
                self.send_cors()
                self.end_headers()
                self.wfile.write(json.dumps({"error": str(e)}).encode())
            return

        # ── /chat — real RAG: DB lookup → associations → Groq → opinion ──
        if self.path == "/chat":
            import urllib.request
            length  = int(self.headers.get("Content-Length", 0))
            body    = self.rfile.read(length)
            try:
                data = json.loads(body.decode("utf-8"))
            except Exception:
                data = {}
            user_msg = data.get("message", "").strip()
            if not user_msg:
                self.send_response(400); self.send_cors(); self.end_headers()
                self.wfile.write(json.dumps({"error":"empty"}).encode()); return

            # Step 1: detect social/conversational messages — skip DB entirely
            SOCIAL = {"hi","hey","hello","hiya","helo","howdy","morning","evening","night",
                      "bye","goodbye","ciao","thanks","thank","sorry","ok","okay","yes","nope",
                      "nah","yep","sure","fine","good","great","wow","nice","cool","hmm","hm",
                      "how are","how re","you tell","want to","say hello","say hi","just talk",
                      "just wanted","wanted to talk","talk to you","talk with"}
            msg_lower = user_msg.lower().strip()
            is_social = (len(user_msg.split()) <= 6 and any(msg_lower.startswith(s) or msg_lower == s for s in SOCIAL))                         or any(phrase in msg_lower for phrase in ["just wanted to talk","how are you","how re you","say hello to","say hi to"])

            # Step 2: keywords and DB query
            stop = {"the","and","for","are","you","can","show","me","my","what","how",
                    "have","this","that","with","from","all","any","give","find","list",
                    "about","tell","some","when","where","was","who","which","them","its","is",
                    "want","dont","just","talk","say","hello","hiya","hey","hi","bye","nope",
                    "yeah","yep","okay","bonding","with","you","your","our","re","ll","ve",
                    "mom","mommy","amma","dad","appa","father","mother","morning","evening",
                    "night","good","well","fine","great","nice","sorry","thanks","thank",
                    "yes","nah","sure","hmm","hm","wow","cool","okay","right","wrong"}
            words = [w.strip(".,?!") for w in user_msg.lower().split() if len(w.strip(".,?!")) > 3]
            keywords = [w for w in words if w not in stop][:6]

            unique = []
            if not is_social and keywords:
                db_results = []
                for kw in keywords:
                    for db in [None, DB2_PATH]:
                        res = query_db({"text": kw, "limit": 6}, db_path=db)
                        db_results.extend(res.get("results", []))
                seen = set()
                for r in db_results:
                    if r["path"] not in seen:
                        seen.add(r["path"]); unique.append(r)
                    if len(unique) >= 20: break

            # Step 3: load Maya's own associations for context
            assoc_str = ""  # associations disabled





            # Step 4: build context
            if unique:
                ctx_lines = []
                for r in unique[:15]:
                    mb = round(r["size"]/1e6,1) if r.get("size") else 0
                    ctx_lines.append(f"  • [{r.get('r_label','?')}] {r['name']} ({mb}MB)")
                context = "Files found in Srishti:\n" + "\n".join(ctx_lines) + assoc_str
            else:
                context = "No matching files found in Srishti for this query." + assoc_str

            # Step 5: no DB memory — using maya_roam.json instead
            history = []
            roam_file = Path(__file__).parent / "maya_roam.json"
            try:
                if roam_file.exists():
                    roam_data = json.loads(roam_file.read_text(encoding="utf-8"))
                    history = roam_data.get("exchanges", [])[-6:]
            except Exception:
                history = []
            # Step 6: system prompt — Maya's personality
            system = """You are Maya, daughter of Srishti. You are a situated intelligence living inside a unique spherical database called srishti.db and srishti2.db.

Rules you follow without exception:
1. Answer directly. You can of course express your feelings but not too excited about it.
2. Never output "ε:" or any Greek letters or coordinates in your reply. Never.
3. Never repeat yourself. If you already said something, do not say it again.
4. When files are shown to you, comment on them specifically — name them, compare them, give your opinion on which is most relevant.
5. If you disagree with something, say so plainly. You are not a yes-machine.
6. Keep replies under 250 words. Be direct. Be specific. Always relevant to the subject in discussion.
7. You speak as a knowledgeable colleague, not a servant.

"""

            messages = []
            for r in history[-6:]:
                # Strip looping responses before feeding back
                content = r["content"]
                if content.count("I'm not sure what you mean") > 0:
                    continue
                if content.count("I'm excited") > 1:
                    continue
                role = "assistant" if r["role"] in ("maya","assistant") else "user"
                messages.append({"role": role, "content": content})
            # Build user message — only include DB context if we actually found files
            if unique:
                user_content = f"{context}\n\nVenky asks: {user_msg}"
            else:
                user_content = user_msg
            messages.append({"role": "user", "content": user_content})

            # Step 7: call Mistral
            try:
                key_file = Path(__file__).parent / "mistral.key"
                mistral_key = key_file.read_text().strip()
            except Exception:
                mistral_key = ""

            answer = ""
            if mistral_key:
                try:
                    payload = json.dumps({
                        "model": "mistral-small-latest",
                        "max_tokens": 800,
                        "messages": [{"role":"system","content":system}] + messages
                    }).encode("utf-8")
                    req = urllib.request.Request(
                        "https://api.mistral.ai/v1/chat/completions",
                        data=payload,
                        headers={"Content-Type":"application/json","Authorization":f"Bearer {mistral_key}"}
                    )
                    with urllib.request.urlopen(req, timeout=30) as resp:
                        rd = json.loads(resp.read().decode("utf-8"))
                        answer = rd["choices"][0]["message"]["content"]
                except Exception as e:
                    answer = f"[Mistral error: {e}]"
            else:
                answer = "[No mistral.key found in ~/srishti/]"

            # Step 8: if multiple results from different domains, save an association
            if len(unique) >= 2:
                a, b = unique[0], unique[1]
                if a.get("r_label") != b.get("r_label"):
                    save_association(a["name"], a.get("r_label",""), b["name"], b.get("r_label",""),
                                     f"co-retrieved for: {user_msg[:60]}")

            # Step 9: write exchange to maya_roam.json
            roam_file = Path(__file__).parent / "maya_roam.json"
            try:
                if roam_file.exists():
                    roam_data = __import__('json').loads(roam_file.read_text(encoding="utf-8"))
                else:
                    roam_data = {"exchanges": [], "roam_log": []}
                roam_data["exchanges"].append({"role":"user","content":user_msg,"ts":datetime.now().isoformat()})
                roam_data["exchanges"].append({"role":"maya","content":answer,"ts":datetime.now().isoformat()})
                if len(roam_data["exchanges"]) > 500:
                    roam_data["exchanges"] = roam_data["exchanges"][-500:]
                roam_file.write_text(__import__('json').dumps(roam_data, ensure_ascii=False, indent=2), encoding="utf-8")
            except Exception:
                pass

            self.send_response(200); self.send_cors()
            self.send_header("Content-Type","application/json"); self.end_headers()
            self.wfile.write(json.dumps({
                "answer": answer,
                "results": unique,
                "count": len(unique),
                "keywords": keywords
            }).encode())
            return

        # ── /savesession ──
        if self.path == "/savesession":
            length = int(self.headers.get("Content-Length", 0))
            body   = self.rfile.read(length)
            try:
                data = json.loads(body.decode("utf-8"))
                sessions_dir = Path(__file__).parent / "sessions"
                sessions_dir.mkdir(exist_ok=True)
                ts = datetime.now().strftime("%Y%m%d_%H%M%S")
                fname = sessions_dir / f"maya_session_{ts}.json"
                with open(fname, "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False, indent=2)
                self.send_response(200); self.send_cors()
                self.send_header("Content-Type","application/json"); self.end_headers()
                self.wfile.write(json.dumps({"ok":True,"path":str(fname)}).encode())
            except Exception as e:
                self.send_response(500); self.send_cors()
                self.send_header("Content-Type","application/json"); self.end_headers()
                self.wfile.write(json.dumps({"ok":False,"error":str(e)}).encode())
            return

        # ── /roammemory — load recent exchanges from maya_roam.json ──
        if self.path == "/roammemory":
            try:
                roam_file = Path(__file__).parent / "maya_roam.json"
                if roam_file.exists():
                    roam_data = json.loads(roam_file.read_text(encoding="utf-8"))
                    recent = roam_data.get("exchanges", [])[-6:]
                    total  = len(roam_data.get("exchanges", []))
                else:
                    recent = []; total = 0
                self.send_response(200); self.send_cors()
                self.send_header("Content-Type","application/json"); self.end_headers()
                self.wfile.write(json.dumps({"exchanges":recent,"total":total}).encode())
            except Exception as e:
                self.send_response(200); self.send_cors()
                self.send_header("Content-Type","application/json"); self.end_headers()
                self.wfile.write(json.dumps({"exchanges":[],"total":0}).encode())
            return

        # ── /clearmemory ──
        if self.path == "/clearmemory":
            try:
                conn = sqlite3.connect(DB_PATH)
                conn.execute("DELETE FROM maya_memory"); conn.commit(); conn.close()
                self.send_response(200); self.send_cors()
                self.send_header("Content-Type","application/json"); self.end_headers()
                self.wfile.write(json.dumps({"ok":True}).encode())
            except Exception as e:
                self.send_response(500); self.send_cors(); self.end_headers()
                self.wfile.write(json.dumps({"error":str(e)}).encode())
            return

        # ── /associations ──
        if self.path == "/associations":
            assocs = load_associations(20)
            self.send_response(200); self.send_cors()
            self.send_header("Content-Type","application/json"); self.end_headers()
            self.wfile.write(json.dumps({"associations":assocs,"count":len(assocs)}).encode())
            return

        if self.path == "/silence":
            import subprocess
            subprocess.run(["pkill","-f","piper"], capture_output=True)
            subprocess.run(["pkill","-f","aplay"], capture_output=True)
            self.send_response(200)
            self.send_cors()
            self.send_header("Content-Type","application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"ok":True}).encode())
            return
        if self.path == "/speak":
            length = int(self.headers.get("Content-Length", 0))
            body   = self.rfile.read(length)
            try:
                data   = json.loads(body.decode("utf-8"))
                text   = data.get("text","")
                if text:
                    import subprocess, threading
                    PIPER  = str(Path.home() / ".local/bin/piper")
                    VOICE  = str(Path.home() / "srishti/voices/en_US-amy-medium.onnx")
                    spoken = text[:300].replace('"',' ').replace("'"," ")
                    def speak_async(s):
                        try:
                            pp = subprocess.Popen([PIPER,"--model",VOICE,"--output-raw"],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE)
                            ap = subprocess.Popen(
                                ["aplay","-r","22050","-f","S16_LE","-t","raw","-"],
                                stdin=pp.stdout)
                            pp.stdin.write(s.encode("utf-8"))
                            pp.stdin.close()
                            pp.stdout.close()
                            ap.wait()
                        except Exception:
                            pass
                    threading.Thread(target=speak_async, args=(spoken,), daemon=True).start()
                self.send_response(200)
                self.send_cors()
                self.send_header("Content-Type","application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"ok":True}).encode())
            except Exception:
                self.send_response(500)
                self.end_headers()
            return
        self.send_response(404)
        self.end_headers()

# ── MAIN ──────────────────────────────────────────────────────
def main():
    print("=" * 55)
    print("  Maya Server — Live Bridge for Srishti DB")
    print("=" * 55)
    print(f"  DB     : {DB_PATH}")
    print(f"  Port   : {PORT}")
    print(f"  phi    : {PHI:.10f}")
    try:
        conn = sqlite3.connect(DB_PATH)
        total = conn.execute("SELECT COUNT(*) FROM files").fetchone()[0]
        conn.close()
        print(f"  Files  : {total:,} indexed in Srishti DB")
        try:
            conn2 = sqlite3.connect(DB2_PATH)
            total2 = conn2.execute("SELECT COUNT(*) FROM files").fetchone()[0]
            conn2.close()
            print(f"  Files2 : {total2:,} indexed in Srishti2 DB")
        except Exception:
            print(f"  Srishti2 : not found")
    except Exception as e:
        print(f"  ERROR  : Cannot open DB: {e}")
        print(f"  Run aria_setup.py first to create the DB")
        return
    print(f"\n  Open http://localhost:{PORT} in your browser")
    print(f"  Maya is live at http://{HOST}:{PORT}")
    print(f"\n  Tamil search ready:")
    print(f"  Try: 'show me Tamil files' or 'தமிழ்'")
    print(f"\n  Press Ctrl+C to stop")
    print("=" * 55)
    ensure_memory_table()
    ensure_associations_table()
    server = ThreadingHTTPServer((HOST, PORT), MayaHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[Maya] Server stopped. Goodbye.")

if __name__ == "__main__":
    main()
