 HEAD
# NetShield — Windows Website Blocker

A modern, beginner-friendly desktop Website Blocker for **Windows 10 and Windows 11** built with Python 3.11+ and Tkinter. It blocks distracting websites by mapping both root and `www.` domains to `127.0.0.1` in the Windows `hosts` file, while automatically creating a `hosts.bak` safety backup before making any edits.

---

## Features

- **Block & Unblock Websites**: Automatically adds or removes both `domain.com` and `www.domain.com` redirected to `127.0.0.1`.
- **Smart Input Cleaning & Validation**: Strips `https://`, `http://`, `www.`, paths, queries, and whitespace. Rejects empty input, invalid domains, IPv4/IPv6 addresses, and `localhost`.
- **Duplicate Prevention**: Prevents adding duplicate redirect entries for already-blocked domains.
- **Searchable Table & Alphabetical Listing**: View all blocked websites sorted alphabetically and filter live with search.
- **Unblock All with Safety Preservation**: Clears only entries created by NetShield (`# WebsiteBlocker`), preserving `localhost` and all existing system mappings.
- **Automatic Backup & Restore (`hosts.bak`)**: Uses `shutil.copy2()` to create `hosts.bak` before modifying the hosts file, with one-click restore in the UI.
- **Administrator Detection & Safe Sandbox Mode**: Automatically detects Windows Administrator privileges, explains when elevation is required, lets you relaunch as Administrator, and includes a **Sample Hosts (`sample_hosts.txt`)** mode for safe testing without admin rights.
- **Analytics Dashboard**: Displays total blocked domains, total redirect entries, most recently blocked websites, blocked vs. system entries, and bar charts (using Matplotlib & Pandas when installed, with a built-in Tkinter Canvas fallback when running on pure standard library).

---

## Project Structure

```text
website_blocker/
├── main.py            # Modern dark-navy Tkinter desktop GUI & navigation
├── blocker.py         # Domain cleaning, validation, blocking, unblocking, and listing
├── storage.py         # Hosts file reading/writing, hosts.bak backup/restore, admin detection
├── analytics.py       # Statistics and charts (optional Pandas + Matplotlib, stdlib fallback)
├── tests.py           # 19 automated unit tests using temporary hosts files
├── sample_hosts.txt   # Safe sample hosts file for sandbox testing
├── hosts.bak          # Sample backup snapshot
└── README.md          # Documentation & setup instructions
```

---

## Requirements

- **Operating System**: Windows 10 or Windows 11
- **Python**: Python **3.11** or newer (core app uses **only Python's standard library**)
- **Optional (for Pandas + Matplotlib analytics charts)**:
  ```powershell
  pip install pandas matplotlib
  ```

---

## Installation & Running

1. Navigate to the project folder:
   ```powershell
   cd C:\Users\Owner\.gemini\antigravity\scratch\website_blocker
   ```

2. **(Optional)** Install Pandas and Matplotlib for enhanced analytics:
   ```powershell
   pip install pandas matplotlib
   ```

3. **Run in Safe Sandbox Mode (No Administrator Privileges Required)**:
   ```powershell
   python main.py --sample
   ```

4. **Run for Live System Blocking (Requires Administrator Privileges)**:
   Modifying `C:\Windows\System32\drivers\etc\hosts` requires Windows Administrator permissions.

### How to Run as Administrator on Windows 10 / 11

- **Option A — Elevated PowerShell / Windows Terminal**:
  1. Press `Win`, type **PowerShell** or **Terminal**.
  2. Right-click it and select **Run as administrator**.
  3. Run:
     ```powershell
     cd C:\Users\Owner\.gemini\antigravity\scratch\website_blocker
     python main.py
     ```
- **Option B — From Inside the App**:
  Launch `python main.py` normally and click **⚡ Relaunch as Admin** in the bottom-left sidebar to elevate via Windows UAC.

> **Tip**: After blocking or unblocking a site in the live Windows hosts file, browsers may briefly cache DNS lookups. Running `ipconfig /flushdns` in PowerShell or restarting the browser applies changes immediately.

---

## Running Automated Unit Tests

All tests use temporary hosts files and never touch `C:\Windows\System32\drivers\etc\hosts`:

```powershell
python -m unittest tests.py -v
```

# PYTHON-CAPSTONE
 139025e4cf59af25e9fe3b1a39f3f1f5ca76be74
