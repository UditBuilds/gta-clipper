"""A copy of the owner's state files, every night, in a folder the cloud keeps (Dec 1). Standard library only.

  .\\.venv\\Scripts\\python.exe backup.py              copy them now, into a new dated folder (and say where)
  .\\.venv\\Scripts\\python.exe backup.py --list       say what would be copied and where; copy nothing
  .\\.venv\\Scripts\\python.exe backup.py --install    register the nightly task (23:45, this user) and print how to remove it

The state files are the records nothing else can rebuild: the footage locks, what was posted, the bank, the marked and
import records, marks.txt and the confirmed facts (SOURCES); since Dec 15 also the library's library.json (the only
record of a recording that has left input) and marked\\_sources.json, which may not be there (OPTIONAL), and since Dec 23
watched.json, what Gemini has watched (watch.py). A damaged one
stops every program (index.read_record), and until now the only copies were on the same disk (C:\\AI\\gta\\bank\\backups).

Read-only on the sources: each one is opened for reading, once, and never written, moved or deleted. Its bytes are hashed
as read, written to the copy, and the copy is read back and must hash the same.

Where, the first that is there:
  1. %OneDrive%\\gta-clipper-backups               OneDrive's folder: OneDrive uploads what is put there
  2. <drive>:\\My Drive\\gta-clipper-backups        Google Drive for desktop's drive
  3. C:\\AI\\gta-backups                            NOT off the laptop (the same disk); every run says so
Each run writes <where>\\<YYYY-MM-DD_HHMMSS>\\: the files under gta\\ and repo\\ as they sit, and manifest.json (each
file's source, size, modified time, SHA-256 and whether it reads as JSON). It is made in a temp folder outside <where>,
checked, moved in when whole (retried while OneDrive holds the folder), and checked again there. The newest KEEP (14)
folders with that exact name stay, and so does the newest one in which every file read whole, however old (so 14
nights of a damaged record never push out the last good copy); older ones go, only after a good copy, and one OneDrive
still holds is left for the next night. Nothing else in <where> is touched. One line a run goes to
<where>\\backup-log.txt.

Exit code: 0 copied; 1 copied, but a file is missing or doesn't read as JSON (look at it); 2 nothing copied.
The nightly task runs .venv\\Scripts\\pythonw.exe (no window), only while the owner is logged on; if the laptop is
asleep or off at 23:45 it runs when it is next on (StartWhenAvailable), on battery too.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import string
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
GTA = Path(r"C:\AI\gta")
NAME = "gta-clipper-backups"
LOCAL = Path(r"C:\AI\gta-backups")
KEEP = 14
STAMP = "%Y-%m-%d_%H%M%S"
DATED = re.compile(r"^\d{4}-\d{2}-\d{2}_\d{6}$")          # only folders named like this are ever removed
PARTIAL = ".partial"
LOG = "backup-log.txt"
MANIFEST = "manifest.json"
TASK = "gta-clipper backup"
AT = "23:45"
# (where it goes in the copy, the file, what it is). backuptest checks these are the paths the programs use.
SOURCES = [
    ("gta/shorts/_used_footage.json", GTA / "shorts" / "_used_footage.json",
     "the footage locks: posted, rejected and rendered (footage_short.USED_FOOTAGE)"),
    ("gta/shorts/_used_media.json", GTA / "shorts" / "_used_media.json",
     "Rockstar's pictures each Short used (picker.USED_LOG)"),
    ("gta/shorts/_launch_runs.json", GTA / "shorts" / "_launch_runs.json",
     "every /launch run (launch.RUNS_LOG)"),
    ("gta/bank/content_bank.json", GTA / "bank" / "content_bank.json",
     "the content bank: every moment and its status (bank.BANK_FILE)"),
    ("gta/marked/marked_record.json", GTA / "marked" / "marked_record.json",
     "what marked mode made (meme_marked)"),
    ("gta/marked/_sources.json", GTA / "marked" / "_sources.json",
     "your lines on where a saved clip was cut from (make_short.CUT_SOURCES)"),
    ("gta/library/library.json", GTA / "library" / "library.json",
     "every indexed recording, also the ones that left input (index.update_library)"),
    ("gta/import_record.json", GTA / "import_record.json", "what import_ps5.py copied"),
    ("gta/watched.json", GTA / "watched.json", "the seconds Gemini has watched: without it they are paid for again (watch.RECORD)"),
    ("gta/marks.txt", GTA / "marks.txt", "your marks"),
    ("repo/posted_topics.json", HERE / "posted_topics.json", "the topics you posted (launch.POSTED_FILE)"),
    ("repo/facts.json", HERE / "facts.json", "the facts you confirmed (facts.FACTS_FILE)"),
]
OPTIONAL = {"gta/marked/_sources.json"}                     # not there is no fault: no saved clip needs a line from you


class BackupError(Exception):
    """Nothing was copied: the reason."""


def drive_roots():
    if hasattr(os, "listdrives"):
        return [Path(d) for d in os.listdrives()]
    return [Path(f"{letter}:\\") for letter in string.ascii_uppercase]


def destination(env=None, drives=None):
    """(folder, synced, how): OneDrive's folder, else Google Drive's "My Drive", else LOCAL (synced False)."""
    env = os.environ if env is None else env
    for key in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        folder = env.get(key)
        if folder and Path(folder).is_dir():
            return Path(folder) / NAME, True, f"OneDrive (%{key}% = {folder})"
    for root in drive_roots() if drives is None else drives:
        try:
            if (Path(root) / "My Drive").is_dir():
                return Path(root) / "My Drive" / NAME, True, f"Google Drive ({Path(root) / 'My Drive'})"
        except OSError:                                    # an empty card reader, a drive that isn't ready
            continue
    return LOCAL, False, (f"no cloud folder (no %OneDrive%, no drive with \"My Drive\"), so {LOCAL}: the SAME disk as the "
                          "files, not off the laptop")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def json_state(rel, data):
    """"ok", "not JSON" for a file that isn't meant to be, or "DAMAGED: why" for a .json that doesn't read."""
    if not rel.endswith(".json"):
        return "not JSON"
    try:
        json.loads(data.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError) as e:
        return f"DAMAGED: {type(e).__name__}: {str(e)[:120]}"
    return "ok"


def copy_one(rel, src, part):
    """Read src once, write it to part/rel, read that back; its manifest entry. BackupError when the copy differs."""
    data = Path(src).read_bytes()                          # the only time the source is opened, for reading
    st = Path(src).stat()
    out = Path(part) / rel
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    if sha(out.read_bytes()) != sha(data):
        raise BackupError(f"the copy of {src} differs from what was read")
    os.utime(out, ns=(st.st_atime_ns, st.st_mtime_ns))     # the copy keeps the file's time (only the copy is touched)
    return {"file": rel, "from": str(src), "bytes": len(data), "sha256": sha(data),
            "modified": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"), "json": json_state(rel, data)}


def dated(root):
    """This tool's own dated folders under root, oldest first."""
    return sorted(p for p in Path(root).iterdir() if p.is_dir() and DATED.match(p.name)) if Path(root).is_dir() else []


def all_ok(folder):
    """Whether a dated folder's manifest says every file was there and read whole."""
    try:
        m = json.loads((Path(folder) / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return bool(m.get("all_ok"))


def prune(root, keep=KEEP, remove=shutil.rmtree):
    """Remove the dated folders past the newest `keep`, but never the newest one whose files all read whole. Returns
    (names removed, names that couldn't be removed yet: OneDrive can hold a folder while it uploads it; the next night
    tries again). Only folders named YYYY-MM-DD_HHMMSS are ever looked at."""
    folders = dated(root)
    keep_set = set(folders[-keep:]) if keep > 0 else set()
    good = next((f for f in reversed(folders) if all_ok(f)), None)
    if good is not None:
        keep_set.add(good)
    gone, held = [], []
    for f in folders:
        if f not in keep_set:
            try:
                remove(f)
                gone.append(f.name)
            except OSError:
                held.append(f.name)
    return gone, held


TRIES, WAIT_S = 10, 1.0                  # moving the finished copy in, while something (OneDrive) holds the folder


def move_in(part, final, rename=os.replace, sleep=time.sleep):
    """part, a finished copy outside the synced folder, becomes final. On one drive it is a rename; across drives
    (Google Drive's own drive letter) a copy to final's <name>.partial first. The rename is tried TRIES times, WAIT_S
    apart, while it is refused (Dec 1: OneDrive held a new folder it was uploading: Access is denied)."""
    if os.path.splitdrive(str(part))[0].lower() != os.path.splitdrive(str(final))[0].lower():
        near = Path(final).with_name(Path(final).name + PARTIAL)
        shutil.copytree(part, near)
        part = near
    for n in range(TRIES):
        try:
            rename(str(part), str(final))
            return
        except PermissionError:
            if n == TRIES - 1:
                raise
            sleep(WAIT_S)


def check_copy(folder, files):
    """BackupError unless every file in folder has the SHA-256 its manifest entry says."""
    for f in files:
        if sha((Path(folder) / f["file"]).read_bytes()) != f["sha256"]:
            raise BackupError(f"{Path(folder) / f['file']} isn't what was read from {f['from']}")


def backup(root, sources=None, now=None, keep=KEEP, log=print, rename=os.replace, sleep=time.sleep,
           remove=shutil.rmtree):
    """Copy every source into root/<now's stamp>. Returns the summary dict. BackupError when nothing could be copied.

    The copy is made in a temp folder outside root (Dec 1: made inside OneDrive's folder, OneDrive started uploading
    its files at once and the last rename was refused), checked, moved in (move_in) and checked again where it landed."""
    sources = SOURCES if sources is None else sources
    now = now or datetime.now()
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    for stale in root.glob("*" + PARTIAL):                 # a run that stopped half way: its own leftovers only
        if stale.is_dir() and DATED.match(stale.name[:-len(PARTIAL)]):
            shutil.rmtree(stale, ignore_errors=True)
    name = now.strftime(STAMP)
    final = root / name
    if final.exists():
        raise BackupError(f"{final} is there already (two runs in one second?): nothing copied")
    files, missing = [], []
    with tempfile.TemporaryDirectory(prefix="gta-backup-") as tmp:
        part = Path(tmp) / name
        part.mkdir()
        for rel, src, what in sources:
            if rel in OPTIONAL and not Path(src).exists():
                continue
            if not Path(src).is_file():
                missing.append({"file": rel, "from": str(src), "what": what})
                continue
            files.append(dict(copy_one(rel, src, part), what=what))
        if not files:
            raise BackupError("none of the state files is there: nothing copied")
        damaged = [f for f in files if f["json"].startswith("DAMAGED")]
        manifest = {"made": now.isoformat(timespec="seconds"), "files": files, "missing": missing,
                    "all_ok": not damaged and not missing}
        (part / MANIFEST).write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8")
        move_in(part, final, rename, sleep)
    try:
        check_copy(final, files)
    except (BackupError, OSError):
        shutil.rmtree(final, ignore_errors=True)
        raise
    removed, held = prune(root, keep, remove)
    return {"folder": final, "files": files, "missing": missing, "damaged": damaged, "removed": removed,
            "kept_back": held, "bytes": sum(f["bytes"] for f in files), "all_ok": manifest["all_ok"]}


def log_line(root, text):
    """One line in root/backup-log.txt (appended)."""
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    with open(root / LOG, "a", encoding="utf-8") as f:
        f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {text}\n")


def task_xml(python=None, script=None, at=AT, today=None):
    """The scheduled task, as Task Scheduler's XML: daily at `at`, as the logged-on user (no password stored, no admin),
    pythonw.exe (no window), started when the laptop is next on if it was asleep or off (StartWhenAvailable), on battery
    too (schtasks /SC DAILY alone skips a laptop on battery), stopped after 10 minutes."""
    python = Path(python or HERE / ".venv" / "Scripts" / "pythonw.exe")
    script = Path(script or HERE / "backup.py")
    day = (today or datetime.now()).strftime("%Y-%m-%d")
    esc = lambda s: str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>gta-clipper: copies the owner's state files to a cloud-synced folder every night (backup.py)</Description>
  </RegistrationInfo>
  <Triggers>
    <CalendarTrigger>
      <StartBoundary>{day}T{at}:00</StartBoundary>
      <Enabled>true</Enabled>
      <ScheduleByDay>
        <DaysInterval>1</DaysInterval>
      </ScheduleByDay>
    </CalendarTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>
    <ExecutionTimeLimit>PT10M</ExecutionTimeLimit>
    <Enabled>true</Enabled>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{esc(python)}</Command>
      <Arguments>"{esc(script)}"</Arguments>
      <WorkingDirectory>{esc(HERE)}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
"""


REMOVE = f'schtasks /Delete /TN "{TASK}" /F'


def install(log=print, run=subprocess.run):
    """Register the nightly task for this user (schtasks /Create /XML, replacing one of the same name)."""
    with tempfile.TemporaryDirectory(prefix="backup_task_") as tmp:
        xml = Path(tmp) / "task.xml"
        xml.write_text(task_xml(), encoding="utf-16")
        done = run(["schtasks", "/Create", "/TN", TASK, "/XML", str(xml), "/F"], capture_output=True, text=True)
    if done.returncode:
        raise BackupError(f"schtasks could not register the task: {(done.stderr or done.stdout).strip()[:300]}")
    log(f"Registered the task \"{TASK}\": every day at {AT}, as you, while you are logged on (missed ones run when the "
        "laptop is next on).")
    log(f"To remove it:  {REMOVE}")


def main():
    for name in ("stdout", "stderr"):     # pythonw.exe (the nightly task) has no console: both are None (Dec 1)
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))
    sys.stdout.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(description="Copy the owner's state files to a cloud-synced folder.")
    ap.add_argument("--list", action="store_true", help="say what would be copied and where; copy nothing")
    ap.add_argument("--install", action="store_true", help=f"register the nightly task ({AT}, this user)")
    args = ap.parse_args()
    root, synced, how = destination()
    if args.install:
        try:
            install()
        except BackupError as e:
            print(f"ERROR: {e}", file=sys.stderr)
            sys.exit(2)
        return
    if args.list:
        print(f"Where: {root}  ({how})")
        for rel, src, what in SOURCES:
            there = "   " if Path(src).is_file() else "not there, which is fine: " if rel in OPTIONAL else "MISSING "
            print(f"  {there}{src}  ({what})")
        return
    try:
        s = backup(root)
    except (BackupError, OSError) as e:
        line = f"NOTHING COPIED: {type(e).__name__}: {e}"
        print(f"ERROR: {line}", file=sys.stderr)
        for where in (root, LOCAL):
            try:
                log_line(where, line)
                break
            except OSError:
                continue
        sys.exit(2)
    warn = [f"MISSING {m['from']}" for m in s["missing"]] + [f"{f['from']} {f['json']}" for f in s["damaged"]]
    line = (f"{'OK' if s['all_ok'] else 'LOOK'} {len(s['files'])} files, {s['bytes'] / 1e6:.1f} MB -> {s['folder']}"
            + (f"; removed {', '.join(s['removed'])}" if s["removed"] else "")
            + (f"; left for next time (in use): {', '.join(s['kept_back'])}" if s["kept_back"] else "")
            + ("" if synced else "; NOT OFF THE LAPTOP")
            + ("; " + "; ".join(warn) if warn else ""))
    log_line(root, line)
    print(f"Where: {how}")
    print(f"Copied {len(s['files'])} files ({s['bytes'] / 1e6:.1f} MB) to {s['folder']}")
    for f in s["files"]:
        print(f"  {f['from']}  {f['bytes']} bytes  {f['json']}")
    for w in warn:
        print(f"WARNING: {w}")
    if s["removed"]:
        print(f"Removed {len(s['removed'])} older copies: {', '.join(s['removed'])}")
    sys.exit(0 if s["all_ok"] else 1)


if __name__ == "__main__":
    main()
