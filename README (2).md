# SRISHTI DB
### Spherical Knowledge Database

*Simple Setup Guide — No Technical Knowledge Required*

---

## What Is Srishti DB?

Srishti DB is a system that organises all the files on your computer (or hard drive) into a special kind of map. Instead of flat folders like Windows Explorer, it arranges everything in a sphere — like a globe — using a beautiful mathematical pattern called the Golden Ratio (φ = 1.618...).

Think of it like this: your files are not just sitting in random folders. They are placed at precise addresses on a sphere. Medical files live at one address. Music at another. Videos at another. And you can search them all with plain English.

> 💡 You do not need to understand the mathematics. You just need to run one command and it does everything automatically.

---

## What You Need Before Starting

**Operating System**
- Linux (Ubuntu 22 or 24 recommended)
- Windows users: Install WSL2 (Windows Subsystem for Linux) — free from Microsoft Store
- Mac users: Terminal app works fine

**Software to Install**

Open your Terminal and run these commands one by one:

**Step 1 — Install Python 3:**
```bash
sudo apt install python3 python3-pip
```

**Step 2 — Install SQLite (for the database):**
```bash
sudo apt install sqlite3
```

**Step 3 — No other software needed.**

> 💡 If you are on Windows, first type 'wsl' in your Start menu to open Linux terminal, then run the above commands.

---

## Where to Put the Files

Download the Srishti package. You will get these files:

- `aria_setup.py` — the main indexer (scans your files and builds the database)
- `aria_setup2.py` — same but for an external hard drive
- `aria_incremental.py` — adds NEW files to existing database without rebuilding
- `maya_server_new.py` — the server that powers the search interface
- `maya_gui.html` — the search interface for your main drive
- `maya_gui2.html` — the search interface for your external drive

**On Linux / Mac**

Create a folder called 'srishti' in your home directory and put ALL files there:
```bash
mkdir ~/srishti
cp all_downloaded_files ~/srishti/
```

**On Windows (using WSL2)**
```bash
mkdir ~/srishti
cp /mnt/c/Users/YourName/Downloads/*.py ~/srishti/
cp /mnt/c/Users/YourName/Downloads/*.html ~/srishti/
```
> 💡 Replace 'YourName' with your actual Windows username.

---

## First Time Setup — Building the Database

**Step 1: Open Terminal and go to your srishti folder**
```bash
cd ~/srishti
```

**Step 2: Run the indexer on your files**

Tell it which folder to scan. For example, your Documents folder:
```bash
python3 aria_setup.py /home/YourName/Documents
```

Or your entire home folder (will take longer but finds everything):
```bash
python3 aria_setup.py /home/YourName
```

On Windows (scanning your C drive Documents from WSL2):
```bash
python3 aria_setup.py /mnt/c/Users/YourName/Documents
```

**Step 3: Wait for it to finish**

You will see it counting files as it scans. When done it shows something like:
```
Files indexed: 4,516
Database saved to: /home/YourName/srishti.db
```

> 💡 This might take 5 to 30 minutes depending on how many files you have. Go make some tea.

---

## Starting the Search Server

Every time you want to use Srishti, start the server first:
```bash
cd ~/srishti
python3 maya_server_new.py
```

You will see:
```
Maya is live at http://0.0.0.0:7510
```

Leave this terminal open. Open your browser and go to:
```
http://localhost:7510
```

The search interface will appear. Type anything in plain English — 'show me my music files', 'find medical documents', 'Tamil files' — and it will search your entire collection instantly.

---

## Using an External Hard Drive

If you have files on an external drive, use `aria_setup2.py` to index it separately. First find your drive's path:
```bash
ls /media/YourName/
```

You will see your drive name. Then index it:
```bash
python3 aria_setup2.py /media/YourName/YourDriveName
```

Access it through maya_gui2.html at:
```
http://localhost:7510/gui2
```

---

## Adding New Files Later

When you download new files or create new documents, you do not need to rebuild everything. Use the incremental indexer which only adds new files:
```bash
python3 aria_incremental.py /path/to/new/folder
```

Example — you downloaded new videos to Downloads:
```bash
python3 aria_incremental.py ~/Downloads
```

> 💡 This is fast. It checks what is already in the database and only adds what is new.

---

## Common Problems and Solutions

**Problem: 'python3: command not found'**  
Solution: Run `sudo apt install python3` first.

**Problem: Server starts but browser shows nothing**  
Solution: Make sure you typed `http://localhost:7510` correctly. Not https — just http.

**Problem: 'Permission denied' when scanning files**  
Solution: Only scan folders you own. Avoid /root or system folders.

**Problem: Database shows 0 files**  
Solution: Run aria_setup.py again with the correct path to your files folder.

**Problem: Search returns nothing**  
Solution: Make sure the server is running (the terminal with maya_server_new.py should still be open).

---

## Stopping the Server

In the terminal where the server is running, press:
```
Ctrl + C
```

The server stops. Your database is saved permanently — you do not lose anything.

---

*Srishti DB — Created by Dr. Venkatesh · φ = 1.6180339887*
