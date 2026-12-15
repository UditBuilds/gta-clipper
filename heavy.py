"""One heavy job at a time on this laptop (launch-fixes, Nov 19).

Launch night's prepare was stopped twice for low memory: once the safety step had no memory guard, and once a
prepare ran while other heavy work (test suites, renders) shared the 24 GB. Every heavy entry point (launch.py
prepare and render, index.py, tag_media.py, footage_short.py and the test suites that render) takes this lock
first; a second one refuses with a plain line naming the job that holds it.

records() is a second, small lock (Dec 15): held only for the seconds in which one of the owner's records (what was posted,
the bank, the pictures used) is read, changed and written, so bank.py posted works during a 2-hour build and neither
loses what the other wrote.

The lock is a small JSON file: {"pid", "what", "started", "token", "created"}. A lock whose process is gone (or whose
pid now belongs to a newer process) is stale and is taken over. A child process of the holder (launch.py render runs
explainer.py, say) inherits GTA_HEAVY_JOB=<token> and passes; so does a nested job() in the same process.
Standard library only.
"""
import ctypes
import json
import os
import secrets
import sys
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

LOCK = Path(os.environ.get("GTA_HEAVY_LOCK", r"C:\AI\gta\_heavy_job.json"))
ENV = "GTA_HEAVY_JOB"
WRITING_S = 5.0          # a lock file that can't be read and is younger than this is being written by a job that starts now


RECORDS_LOCK = "_records_lock.json"      # in the shorts folder, beside _used_footage.json
RECORDS_WAIT_S = 30.0                    # a holder writes for a few seconds


class Busy(Exception):
    """Another job holds the lock. held: the lock's contents, when they could be read."""
    held = None


def free_ram_gb():
    """Free physical memory in GB (Windows); None where it can't be read."""
    class Status(ctypes.Structure):
        _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong),
                    ("avail", ctypes.c_ulonglong), ("a", ctypes.c_ulonglong), ("b", ctypes.c_ulonglong),
                    ("c", ctypes.c_ulonglong), ("d", ctypes.c_ulonglong), ("e", ctypes.c_ulonglong)]
    try:
        st = Status()
        st.length = ctypes.sizeof(Status)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
            return None
        return st.avail / 2 ** 30
    except (AttributeError, OSError):
        return None


def ram_line(free=None):
    free = free_ram_gb() if free is None else free
    return "Free memory: " + (f"{free:.1f} GB" if free is not None else "unknown")


def process_created(pid):
    """The process's creation time (seconds since 1970), or None when no such process is running."""
    try:
        k32 = ctypes.windll.kernel32
    except AttributeError:                       # not Windows: assume alive when the pid exists
        try:
            os.kill(pid, 0)
            return 0.0
        except OSError:
            return None
    handle = k32.OpenProcess(0x1000, False, int(pid))      # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return None
    try:
        code = ctypes.c_ulong()
        if not k32.GetExitCodeProcess(handle, ctypes.byref(code)) or code.value != 259:   # 259 = STILL_ACTIVE
            return None
        times = [ctypes.c_ulonglong() for _ in range(4)]
        if not k32.GetProcessTimes(handle, *[ctypes.byref(t) for t in times]):
            return 0.0
        return times[0].value / 1e7 - 11644473600.0         # FILETIME (100 ns since 1601) -> Unix seconds
    finally:
        k32.CloseHandle(handle)


def holder(lock=None, alive=process_created):
    """The live lock's contents, or None when there is no lock or it is stale."""
    lock = Path(lock or LOCK)
    try:
        data = json.loads(lock.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or "pid" not in data:
        return None
    created = alive(data["pid"])
    if created is None:
        return None
    # A reused pid: the running process started after the lock was written.
    if created and data.get("created") and created > data["created"] + 2.0:
        return None
    return data


def create(path, data=b""):
    """Make path with data in it, or return False when it is there already: one step that only one process can do. When the
    data can't be written the file is taken away again and the error goes on (review of PR 64, #6: an empty lock stayed,
    and looked like another job starting)."""
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0))
    except (FileExistsError, PermissionError):           # (PermissionError: Windows, while it is being deleted)
        return False
    try:
        try:
            if os.write(fd, data) != len(data):
                raise OSError(f"{path} could not be written whole")
            os.fsync(fd)
        finally:
            os.close(fd)
    except BaseException:                                # Ctrl+C too
        remove(path)
        raise
    return True


def seen(lock):
    """(bytes, seconds since it was written) of a lock file, or (None, 0) when there is none."""
    try:
        return Path(lock).read_bytes(), time.time() - Path(lock).stat().st_mtime
    except FileNotFoundError:
        return None, 0.0
    except OSError:                                      # being written or deleted right now
        return b"", 0.0


def remove(path, tries=40):
    """Delete a lock file; one that another program is reading can't be deleted for that moment (Windows), so it is tried
    for up to a second. Whether it is gone."""
    for _ in range(tries):
        try:
            Path(path).unlink(missing_ok=True)
            return True
        except OSError:
            time.sleep(0.025)
    return False


def remove_stale(path, was, tries=40):
    """remove(path), but only while it still holds the bytes `was` and is stale: a whole lock (its job was found gone), or
    one that can't be read and is older than WRITING_S. Looked at again before every try (review of PR 64, #6): by the
    time Windows lets it be deleted, or when `was` is as empty as a lock being made right now, it may be another job's."""
    for _ in range(tries):
        data, age = seen(path)
        if data != was or not (readable(data) or age > WRITING_S):
            return
        if remove(path, tries=1):
            return


def clear_stale(lock, was):
    """Delete the stale lock that held the bytes `was`. Only one process at a time may (a marker file beside it, made in
    one step), and only while the lock still holds them: a job that found the same stale lock a moment later must not
    delete the lock the first one has taken since."""
    marker = Path(f"{lock}.stale")
    if not create(marker):
        remove_stale(marker, b"")                        # (an old one: its process stopped in the middle of this)
        return
    try:
        remove_stale(lock, was)
    finally:
        remove(marker)


def acquire(what, lock=None, alive=process_created, pid=None, env=None, tries=100, sleep=time.sleep):
    """Take the lock for `what`; returns the token, or None when this process (or its parent job) already holds it.
    Raises Busy when another live job holds it. The lock file is made in one step that only one process can do (Dec 15,
    Gemini #12: it looked first and wrote after, so two jobs starting at once both took it)."""
    lock, env = Path(lock or LOCK), os.environ if env is None else env
    pid = os.getpid() if pid is None else pid
    token = secrets.token_hex(8)
    lock.parent.mkdir(parents=True, exist_ok=True)
    for _ in range(tries):
        was, age = seen(lock)
        held = holder(lock, alive)
        if held:
            if held["pid"] == pid or (held.get("token") and env.get(ENV) == held["token"]):
                return None
            busy = Busy(f"another heavy job is running: {held.get('what', '?')} (process {held['pid']}, since "
                        f"{held.get('started', '?')}). One heavy job at a time on this laptop: wait for it to finish, "
                        f"then run this again. If that process is really gone, delete {lock}")
            busy.held = held
            raise busy
        if was is None:
            if create(lock, json.dumps({"pid": pid, "what": what, "token": token,
                                        "started": datetime.now().isoformat(timespec="seconds"),
                                        "created": alive(pid) or time.time()}).encode("utf-8")):
                env[ENV] = token
                return token
        elif readable(was) or age > WRITING_S:
            clear_stale(lock, was)
        sleep(0.02)
    raise Busy(f"another heavy job is starting right now ({lock} is being written). Wait a moment, then run this again. If "
               f"nothing else is running, delete {lock}")


def readable(data):
    """Whether a lock file's bytes are a whole lock."""
    try:
        got = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return False
    return isinstance(got, dict) and "pid" in got


def release(token, lock=None, env=None):
    lock, env = Path(lock or LOCK), os.environ if env is None else env
    if token is None:
        return
    try:
        data = json.loads(lock.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = None
    if isinstance(data, dict) and data.get("token") == token:
        remove(lock)
    if env.get(ENV) == token:
        env.pop(ENV, None)


@contextmanager
def job(what, lock=None, log=print, alive=process_created):
    """with heavy.job("launch prepare"): ... -- prints free memory, refuses (Busy) while another heavy job runs."""
    token = acquire(what, lock, alive)
    try:
        if token and log:
            log(f"{ram_line()} (start of {what})")
        yield token
    finally:
        release(token, lock)


@contextmanager
def records(folder, what, wait_s=None, alive=process_created, sleep=time.sleep, log=None):
    """with heavy.records(shorts_dir, "bank.py posted"): the owner's records may be read, changed and written; no other
    program of this repo writes them meanwhile. folder: the shorts folder, for every record (the bank's too), so there is
    one lock. It is waited for up to wait_s (RECORDS_WAIT_S), then Busy, with nothing changed. A process that holds it may
    take it again (one record's writer inside another's); one whose process is gone is taken over. GTA_HEAVY_JOB is never
    touched: this lock and the heavy one can be held together."""
    lock, wait_s = Path(folder) / RECORDS_LOCK, RECORDS_WAIT_S if wait_s is None else wait_s
    end, told = time.monotonic() + wait_s, False
    while True:
        try:
            token = acquire(what, lock, alive, env={})
            break
        except Busy as e:
            held = e.held or {}
            who = f"{held.get('what', 'another program')} (process {held.get('pid', '?')}, since {held.get('started', '?')})"
            if time.monotonic() >= end:
                busy = Busy(f"{who} is writing your records and wasn't done after {wait_s:g} s, so nothing was changed. Run "
                            f"the same command again in a minute. If that process is really gone, delete {lock}")
                busy.held = e.held
                raise busy from None
            if log and not told:
                log(f"Waiting for {who} to finish writing your records...")
                told = True
            sleep(0.2)
    try:
        yield token
    finally:
        release(token, lock, env={})


def main_guard(what):
    """For a script's __main__: take the lock or print the reason and exit 3. Released when the process exits."""
    import atexit
    try:
        token = acquire(what)
    except Busy as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(3)
    if token:
        print(f"{ram_line()} (start of {what})", flush=True)
        atexit.register(release, token)
    return token
