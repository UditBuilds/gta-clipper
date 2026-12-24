"""Checks for backup.py: the nightly copy of the owner's state files (Dec 1). Standard library only; made-up state files
in temp folders, so nothing of the owner's is read or written, and no task is registered.

  .\\.venv\\Scripts\\python.exe backuptest.py
"""
import hashlib
import json
import os
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

import backup
import testkit

CHECKS = []


def check(fn):
    CHECKS.append(fn)
    return fn


def snapshot(paths):
    """Each file's size, modified time and SHA-256 (None when it isn't there)."""
    out = {}
    for p in paths:
        p = Path(p)
        if p.is_file():
            st = p.stat()
            out[str(p)] = (st.st_size, st.st_mtime_ns, hashlib.sha256(p.read_bytes()).hexdigest())
        else:
            out[str(p)] = None
    return out


def made_up_sources(tmp, damaged=False, missing=()):
    """backup.SOURCES' shape over made-up files in tmp/state (the same relative names)."""
    out = []
    for rel, _, what in backup.SOURCES:
        src = Path(tmp) / "state" / rel
        if rel not in missing:
            src.parent.mkdir(parents=True, exist_ok=True)
            body = ("2026-12-01\n11:47 bear attacks protesters\n" if rel.endswith(".txt") else
                    "{\"shorts\": [" if damaged and rel.endswith("_used_footage.json") else
                    json.dumps({"made_up": rel}))
            src.write_text(body, encoding="utf-8")
        out.append((rel, src, what))
    return out


@check
def it_copies_every_state_file_whole_and_never_changes_a_source():
    """Each state file is copied into a new <YYYY-MM-DD_HHMMSS> folder, byte for byte (its SHA-256 in manifest.json, read
    back from the copy), under gta\\ and repo\\ as named; the sources' sizes, times and bytes are the same after; no
    .partial folder is left; a missing source is listed (exit 1 in main), not fatal, and the copy isn't "all ok" then"""
    with tempfile.TemporaryDirectory() as tmp:
        sources = made_up_sources(tmp, missing=("gta/marks.txt",))
        before = snapshot(src for _, src, _ in sources)
        root = Path(tmp) / "cloud" / backup.NAME
        s = backup.backup(root, sources, now=datetime(2026, 12, 1, 23, 45, 0), log=lambda m: None)
        after = snapshot(src for _, src, _ in sources)
        folder = root / "2026-12-01_234500"
        manifest = json.loads((folder / backup.MANIFEST).read_text(encoding="utf-8"))
        same = all((folder / rel).read_bytes() == Path(src).read_bytes() for rel, src, _ in sources if Path(src).is_file())
        hashed = all(hashlib.sha256((folder / f["file"]).read_bytes()).hexdigest() == f["sha256"] for f in manifest["files"])
        partial = [p.name for p in root.iterdir() if p.name.endswith(backup.PARTIAL)]
    return (before == after and s["folder"] == folder and same and hashed and partial == []
            and len(manifest["files"]) == len(sources) - 1 and [m["file"] for m in manifest["missing"]] == ["gta/marks.txt"]
            and manifest["all_ok"] is False and all(f["json"] == "ok" for f in manifest["files"])), (s, manifest)


@check
def it_keeps_the_14_newest_and_the_last_good_copy_and_touches_nothing_else():
    """After a good copy, dated folders past the newest 14 go, oldest first; a folder that isn't named like its own
    (notes, a copy you made) and a file in the backup folder are never touched. A damaged record (a .json that doesn't
    read) is still copied, flagged DAMAGED and makes the copy not "all ok"; 15 nights of it never remove the newest copy
    in which every file read whole, however old"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "cloud" / backup.NAME
        good = made_up_sources(Path(tmp) / "a")
        start = datetime(2026, 12, 1, 23, 45, 0)
        for n in range(16):
            backup.backup(root, good, now=start + timedelta(days=n), log=lambda m: None)
        (root / "my notes").mkdir()
        (root / "readme.txt").write_text("mine", encoding="utf-8")
        names = [p.name for p in backup.dated(root)]
        bad = made_up_sources(Path(tmp) / "b", damaged=True)
        flagged = []
        for n in range(16, 32):
            s = backup.backup(root, bad, now=start + timedelta(days=n), log=lambda m: None)
            flagged.append((s["all_ok"], [f["file"] for f in s["damaged"]]))
        left = [p.name for p in backup.dated(root)]
        others = sorted(p.name for p in root.iterdir() if not backup.DATED.match(p.name))
    last_good = (start + timedelta(days=15)).strftime(backup.STAMP)
    return (len(names) == 14 and names[0] == (start + timedelta(days=2)).strftime(backup.STAMP)
            and all(f == (False, ["gta/shorts/_used_footage.json"]) for f in flagged)
            and len(left) == 15 and left[0] == last_good and others == ["my notes", "readme.txt"]), (names, left, others)


@check
def the_backup_goes_to_onedrive_then_google_drive_then_says_it_is_not_off_the_laptop():
    """%OneDrive% (OneDrive's own folder) first, then a drive with Google Drive's "My Drive", else C:\\AI\\gta-backups,
    which is said to be the same disk, not off the laptop; a %OneDrive% that isn't a folder doesn't count"""
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        (t / "OneDrive").mkdir()
        (t / "G" / "My Drive").mkdir(parents=True)
        (t / "E").mkdir()
        one = backup.destination({"OneDrive": str(t / "OneDrive")}, drives=[t / "E", t / "G"])
        google = backup.destination({"OneDrive": str(t / "gone")}, drives=[t / "E", t / "G"])
        none = backup.destination({}, drives=[t / "E"])
    return (one[0] == t / "OneDrive" / backup.NAME and one[1] is True
            and google[0] == t / "G" / "My Drive" / backup.NAME and google[1] is True
            and none[0] == backup.LOCAL and none[1] is False and "not off the laptop" in none[2]), (one, google, none)


@check
def it_backs_up_the_files_the_programs_really_use():
    """backup.SOURCES are the paths the programs read their records from (so a moved record isn't silently left out):
    footage_short's _used_footage.json and picker's _used_media.json in the shorts folder, /launch's runs and posted
    topics, the bank, marked mode's record and marks.txt, import_ps5's record and facts.json; since Dec 15 (Gemini
    #11) the library's library.json and the owner's marked\\_sources.json; and since Dec 23 watch.py's watched.json, which is
    missing when it isn't there (only _sources.json may be)"""
    import bank
    import facts
    import footage_short
    import import_ps5
    import index
    import launch
    import make_short
    import meme_marked
    import picker
    import watch
    want = {Path(make_short.SHORTS_DIR) / footage_short.USED_FOOTAGE, Path(picker.USED_LOG),
            Path(make_short.SHORTS_DIR) / launch.RUNS_LOG, Path(bank.BANK) / bank.BANK_FILE,
            Path(meme_marked.MARKED_DIR) / meme_marked.RECORD_NAME, Path(meme_marked.MARKS_FILE),
            Path(import_ps5.RECORD), Path(launch.POSTED_FILE), Path(facts.FACTS_FILE),
            Path(index.LIBRARY) / "library.json", Path(meme_marked.MARKED_DIR) / make_short.CUT_SOURCES,
            Path(watch.ROOT) / watch.RECORD}
    got = {Path(src) for _, src, _ in backup.SOURCES}
    norm = lambda paths: {os.path.normcase(os.path.normpath(str(p))) for p in paths}
    return norm(got) == norm(want) and len(backup.SOURCES) == len(want) and backup.OPTIONAL == {"gta/marked/_sources.json"}, (sorted(map(str, got)), sorted(map(str, want)))


@check
def dec15_the_library_and_your_sources_file_are_copied_and_no_sources_file_is_no_fault():
    """Gemini #11: library.json (every indexed recording, the only record of one that has left input) and the hand-typed
    marked\\_sources.json were in no backup. Both are copied byte for byte; the second may not be there (no clip needs a
    line): then it isn't "missing", the copy is still "all ok" and the 14-night pruning still counts it as a good one. A
    library.json that isn't there is still listed as missing"""
    with tempfile.TemporaryDirectory() as tmp:
        root, start = Path(tmp) / "cloud" / backup.NAME, datetime(2026, 12, 15, 23, 45, 0)
        both, got = ("gta/library/library.json", "gta/marked/_sources.json"), []
        for n, gone in enumerate([(), both[1:], both[:1]]):
            sources = made_up_sources(Path(tmp) / str(n), missing=gone)
            s = backup.backup(root, sources, now=start + timedelta(days=n), log=lambda m: None)
            copied = {f["file"] for f in s["files"]}
            same = all((s["folder"] / rel).read_bytes() == Path(src).read_bytes() for rel, src, _ in sources
                       if rel in both and rel not in gone)
            got.append((s["all_ok"], backup.all_ok(s["folder"]), sorted(copied & set(both)), same,
                        [m["file"] for m in s["missing"]]))
    return got == [(True, True, sorted(both), True, []), (True, True, [both[0]], True, []),
                   (False, False, [both[1]], True, [both[0]])], got


@check
def the_nightly_task_is_this_users_at_23_45_and_runs_after_a_missed_night_on_battery_too():
    """--install registers one task with schtasks /XML (a stand-in here: nothing is registered): daily at 23:45 as the
    logged-on user without admin, pythonw.exe running backup.py by its whole path (the task starts in System32), started
    when the laptop is next on after a missed 23:45, on battery too, stopped after 10 min; it prints how to remove it"""
    calls, said = [], []

    class Done:
        returncode, stdout, stderr = 0, "SUCCESS", ""

    def run(cmd, **kw):
        xml = Path(cmd[cmd.index("/XML") + 1]).read_text(encoding="utf-16")
        calls.append((cmd, xml))
        return Done()
    backup.install(log=said.append, run=run)
    cmd, xml = calls[0]
    return (len(calls) == 1 and cmd[:4] == ["schtasks", "/Create", "/TN", backup.TASK] and cmd[-1] == "/F"
            and "T23:45:00</StartBoundary>" in xml and "<DaysInterval>1</DaysInterval>" in xml
            and "<LogonType>InteractiveToken</LogonType>" in xml and "<RunLevel>LeastPrivilege</RunLevel>" in xml
            and "<StartWhenAvailable>true</StartWhenAvailable>" in xml
            and "<DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>" in xml
            and "<StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>" in xml
            and "<ExecutionTimeLimit>PT10M</ExecutionTimeLimit>" in xml
            and f"<Command>{backup.HERE / '.venv' / 'Scripts' / 'pythonw.exe'}</Command>" in xml
            and f"\"{backup.HERE / 'backup.py'}\"</Arguments>" in xml
            and any(f'schtasks /Delete /TN "{backup.TASK}" /F' in s for s in said)), (cmd, said)


@check
def the_nightly_task_runs_without_a_console():
    """Found on the task's first real run (Dec 1): pythonw.exe (no window) gives the program no console, so sys.stdout and
    sys.stderr are None, and main() stopped on its first line with exit code 1, copying nothing and logging nothing. Now
    main() runs without them: it copies, writes its log line and exits 0 (made-up sources, into a temp folder)"""
    with tempfile.TemporaryDirectory() as tmp:
        sources = made_up_sources(tmp)
        root = Path(tmp) / "cloud" / backup.NAME
        keep = backup.SOURCES, backup.destination, sys.stdout, sys.stderr, sys.argv
        backup.SOURCES, backup.destination = sources, lambda: (root, True, "a test folder")
        sys.stdout = sys.stderr = None
        sys.argv = ["backup.py"]
        try:
            backup.main()
            code = "no exit"
        except SystemExit as e:
            code = e.code
        except Exception as e:
            code = f"{type(e).__name__}: {e}"
        finally:
            backup.SOURCES, backup.destination, sys.stdout, sys.stderr, sys.argv = keep
        made = [p.name for p in backup.dated(root)]
        log = (root / backup.LOG).read_text(encoding="utf-8") if (root / backup.LOG).is_file() else ""
        files = sorted(str(p.relative_to(root / made[0])) for p in (root / made[0]).rglob("*") if p.is_file()) if made else []
    return (code == 0 and len(made) == 1 and f" OK {len(sources)} files" in log and len(files) == len(sources) + 1), (code, made, log)


@check
def a_busy_onedrive_folder_is_waited_for_and_an_old_copy_it_holds_is_left_for_next_time():
    """Found on the task's second real run (Dec 1): the copy was made in <name>.partial inside OneDrive, and renaming it
    failed (Access is denied: OneDrive was already uploading its files), so nothing was kept. Now the copy is made in a
    temp folder outside the synced one, moved in when whole, the move retried while something holds it (here it fails
    twice, then works), and its bytes checked again where they landed; an old copy that can't be removed yet (OneDrive
    holds it) is left for the next night and never fails tonight's copy"""
    tries, waits = [], []

    def busy_twice(a, b):
        tries.append((Path(a).parent, Path(b).parent))
        if len(tries) <= 2:
            raise PermissionError(5, "Access is denied")
        os.replace(a, b)

    def held(path):
        raise PermissionError(5, "Access is denied")
    with tempfile.TemporaryDirectory() as tmp:
        sources = made_up_sources(tmp)
        root = Path(tmp) / "cloud" / backup.NAME
        start = datetime(2026, 12, 1, 23, 45, 0)
        for n in range(2):
            backup.backup(root, sources, now=start + timedelta(days=n), log=lambda m: None)
        s = backup.backup(root, sources, now=start + timedelta(days=2), keep=1, log=lambda m: None, rename=busy_twice,
                          sleep=waits.append, remove=held)
        made = [p.name for p in backup.dated(root)]
        staged_outside = all(root not in a.parents and a != root for a, _ in tries)
        partial = [p.name for p in root.iterdir() if p.name.endswith(backup.PARTIAL)]
    return (len(tries) == 3 and len(waits) == 2 and staged_outside and len(made) == 3 and partial == []
            and s["folder"].name == made[-1] and len(s["kept_back"]) == 2 and s["removed"] == []), (tries, made, s)


def main():
    ok = testkit.run(CHECKS)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
