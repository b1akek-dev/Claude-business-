"""One-time setup: make the scanner run by itself on this computer.

  python install_schedule.py              # set up config + phone alerts, schedule a scan every 15 minutes
  python install_schedule.py --uninstall  # remove the schedule
  python install_schedule.py --dry-run    # show what it would do

Windows: Task Scheduler.  Mac: launchd.  Linux: cron.
Scans only happen while the computer is on and awake; outside US market hours they exit immediately.
"""
import argparse, json, os, platform, secrets, string, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCANNER = HERE / "scanner.py"
CONFIG = HERE / "config.json"
LOG = HERE / "scanner_runs.log"
NAME = "StockNewsScanner"
MAC_LABEL = "com.stocknews.scanner"
MAC_PLIST = Path.home() / "Library" / "LaunchAgents" / f"{MAC_LABEL}.plist"
CRON_MARK = "# stock-news-scanner"

def run(cmd, dry, check=True, **kw):
    print("  $ " + (cmd if isinstance(cmd, str) else subprocess.list2cmdline(cmd)))
    if dry:
        return subprocess.CompletedProcess(cmd, 0, "", "")
    return subprocess.run(cmd, check=check, text=True, capture_output=True, **kw)

def python_exe():
    exe = Path(sys.executable)
    if os.name == "nt":  # pythonw runs without flashing a console window every 15 minutes
        w = exe.with_name("pythonw.exe")
        if w.exists():
            return str(w)
    return str(exe)

def scan_args():
    return [python_exe(), str(SCANNER), "scan", "--only-when-open", "--log-file", str(LOG)]

def ensure_config(dry):
    """Create config.json from the example and give it a private, random ntfy topic."""
    cfg = json.loads((CONFIG if CONFIG.exists() else HERE / "config.example.json").read_text())
    topic = cfg["alerts"].get("ntfy_topic")
    if not topic:
        topic = "stocks-" + "".join(secrets.choice(string.ascii_lowercase + string.digits) for _ in range(20))
        cfg["alerts"]["ntfy_topic"] = topic
    if not dry:
        CONFIG.write_text(json.dumps(cfg, indent=2))
    print(f"Config: {CONFIG}")
    return topic

def install_windows(dry, minutes):
    run(["schtasks", "/Create", "/F", "/TN", NAME, "/SC", "MINUTE", "/MO", str(minutes),
         "/TR", subprocess.list2cmdline(scan_args())], dry)

def uninstall_windows(dry):
    run(["schtasks", "/Delete", "/F", "/TN", NAME], dry, check=False)

def install_mac(dry, minutes):
    home = Path.home()
    if any(p in HERE.parents or p == HERE for p in (home / "Documents", home / "Desktop", home / "Downloads")):
        print(f"WARNING: macOS blocks background jobs from reading {HERE}.\n"
              f"  Move this folder somewhere like {home / 'stock-scanner'} and run this installer again.")
    args = "".join(f"<string>{a}</string>" for a in scan_args())
    plist = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>{MAC_LABEL}</string>
  <key>ProgramArguments</key><array>{args}</array>
  <key>StartInterval</key><integer>{minutes * 60}</integer>
  <key>RunAtLoad</key><true/>
  <key>StandardErrorPath</key><string>{LOG}</string>
</dict></plist>
"""
    print(f"  write {MAC_PLIST}")
    if not dry:
        MAC_PLIST.parent.mkdir(parents=True, exist_ok=True)
        MAC_PLIST.write_text(plist)
    run(["launchctl", "unload", str(MAC_PLIST)], dry, check=False)
    run(["launchctl", "load", "-w", str(MAC_PLIST)], dry)

def uninstall_mac(dry):
    run(["launchctl", "unload", "-w", str(MAC_PLIST)], dry, check=False)
    print(f"  remove {MAC_PLIST}")
    if not dry and MAC_PLIST.exists():
        MAC_PLIST.unlink()

def _crontab_without_ours():
    try:
        r = subprocess.run(["crontab", "-l"], text=True, capture_output=True)
    except FileNotFoundError:
        sys.exit("cron isn't installed (no 'crontab' command). Install cron, or run: python scanner.py watch")
    return [l for l in (r.stdout.splitlines() if r.returncode == 0 else []) if CRON_MARK not in l]

def install_linux(dry, minutes):
    line = f"*/{minutes} * * * 1-5 {subprocess.list2cmdline(scan_args())} {CRON_MARK}"
    lines = _crontab_without_ours() + [line]
    print("  crontab += " + line)
    if not dry:
        subprocess.run(["crontab", "-"], input="\n".join(lines) + "\n", text=True, check=True)

def uninstall_linux(dry):
    print("  remove scanner line from crontab")
    if not dry:
        subprocess.run(["crontab", "-"], input="\n".join(_crontab_without_ours()) + "\n", text=True, check=True)

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--uninstall", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--minutes", type=int, default=15, help="how often to scan (default 15)")
    ap.add_argument("--os", choices=["Windows", "Darwin", "Linux"], default=platform.system(), help=argparse.SUPPRESS)
    a = ap.parse_args()
    if sys.version_info < (3, 9):
        sys.exit("Python 3.9 or newer is required.")
    impl = {"Windows": (install_windows, uninstall_windows), "Darwin": (install_mac, uninstall_mac),
            "Linux": (install_linux, uninstall_linux)}.get(a.os)
    if not impl:
        sys.exit(f"Unsupported system: {a.os}")
    if a.uninstall:
        impl[1](a.dry_run); print("Schedule removed."); return

    topic = ensure_config(a.dry_run)
    print(f"Scheduling a scan every {a.minutes} minutes ({a.os}):")
    try:
        impl[0](a.dry_run, a.minutes)
    except subprocess.CalledProcessError as e:
        sys.exit(f"Scheduling failed: {(e.stderr or e.stdout or '').strip()}")
    print("\nSending a test alert...")
    if not a.dry_run:
        subprocess.run([sys.executable, str(SCANNER), "test-alert"])
    print(f"""
Done. Next steps:
  1. Install the free "ntfy" app on your phone (App Store / Google Play).
  2. In the app tap +, and subscribe to this topic (keep it private, anyone with it can read your alerts):
         {topic}
     You should then see the test alert. You can also open https://ntfy.sh/{topic} in a browser.
  3. Check it ran: {LOG}
  4. In a few weeks: python "{SCANNER}" review
To stop: python "{Path(__file__).resolve()}" --uninstall""")

if __name__ == "__main__":
    main()
