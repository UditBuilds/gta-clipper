"""The test guard: while tests run, nothing writes, renames, moves or deletes anything in the owner's real folders.
Standard library only. docs/test-guard.md says why (Dec 15: a broken check re-indexed the real library) and what it can't see.

Protected: C:\\AI\\gta, C:\\AI\\gta-backups and backup.py's destination. Reading is allowed. The one exception is heavy.py's
lock (LOCK and its ".stale" marker), so a test run and a real job still never run at once.

It is off unless GTA_TEST_GUARD (the log file) is set, and production never sets it. run_tests.py switches it on for a whole
run; testkit.py, hudtest.py and selftest.py for a suite run on its own. From then on Python reports every file operation
here first (sys.addaudithook; a hook can't be taken out again), and one under a protected folder raises
PermissionError("test guard: refused ..."). Each refusal is also a line in the log, because code often catches OSError and
goes on: a run whose log has a line fails.

A Python program a test starts inherits it: testguard_site is on its PYTHONPATH, and Python imports the sitecustomize.py in
there before the program's first line. No program is started with an environment that lost the guard (a shell could start
Python with it), nor Python with -I, -E or -S. Programs that aren't Python can't be watched from inside, so they are judged
by their command line: ffmpeg by what it would write.
"""
import ntpath
import os
import re
import sys
import threading
import time

ON = "GTA_TEST_GUARD"              # the log file; the guard is on when this is set
ROOTS = "GTA_TEST_GUARD_ROOTS"     # more protected folders (backup.py's destination; guardtest's made-up one)
WHERE = "GTA_TEST_GUARD_WHERE"     # the check that runs now, for the log's lines
HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.join(HERE, "testguard_site")
PROTECTED = (r"C:\AI\gta", r"C:\AI\gta-backups")
LOCK = r"C:\AI\gta\_heavy_job.json"          # heavy.LOCK (guardtest checks that they are the same)
LOCK_NAME = "_heavy_job.json"
OLD_LOG_S = 24 * 3600              # a log nobody wrote to for this long is begun again

WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_TRUNC | getattr(os, "O_TEMPORARY", 0)
# CreateFile's rights that change something: GENERIC_WRITE, GENERIC_ALL, MAXIMUM_ALLOWED; DELETE, WRITE_DAC, WRITE_OWNER;
# FILE_WRITE_DATA, FILE_APPEND_DATA, FILE_WRITE_EA, FILE_DELETE_CHILD, FILE_WRITE_ATTRIBUTES
WRITE_ACCESS = (0x40000000 | 0x10000000 | 0x02000000 | 0x00010000 | 0x00040000 | 0x00080000
                | 0x2 | 0x4 | 0x10 | 0x40 | 0x100)
OPEN_EXISTING, DELETE_ON_CLOSE = 3, 0x04000000
# event: (what the log calls it, the arguments that are changed, whether the name itself goes: then a link isn't followed,
# and a folder that holds a protected one counts too)
EVENTS = {
    "os.rename": ("rename", (0, 1), True), "os.remove": ("delete", (0,), True), "os.rmdir": ("delete", (0,), True),
    "os.mkdir": ("mkdir", (0,), False), "os.truncate": ("truncate", (0,), False), "os.utime": ("utime", (0,), False),
    "os.chmod": ("chmod", (0,), False), "os.chown": ("chown", (0,), False), "os.chflags": ("chflags", (0,), False),
    "os.link": ("link", (0, 1), False), "os.symlink": ("symlink", (1,), False),
    "shutil.copyfile": ("copy to", (1,), False), "shutil.copymode": ("chmod", (1,), False),
    "shutil.copystat": ("utime", (1,), False), "shutil.copytree": ("copy to", (1,), False),
    "shutil.move": ("move", (0, 1), True), "shutil.rmtree": ("delete", (0,), True), "shutil.chown": ("chown", (0,), False),
    "shutil.make_archive": ("write", (0,), False), "shutil.unpack_archive": ("write", (1,), False),
    "tempfile.mkstemp": ("write", (0,), False), "tempfile.mkdtemp": ("mkdir", (0,), False),
    # (shutil.copy2 and Path.copy on Windows raise only this one)
    "_winapi.CopyFile2": ("copy to", (1,), False), "_winapi.CreateJunction": ("symlink", (1,), False),
}
PROGRAMS = ("subprocess.Popen", "os.system", "os.spawn", "os.exec", "os.posix_spawn")
STARTFILE = ("os.startfile", "os.startfile/2")
PYTHON = re.compile(r"^(python[\d.]*w?|pyw?)$")
DRIVE = re.compile(r"^[A-Za-z]:[\\/]")
WRITE_OPTIONS = ("passlogfile", "progress", "vstats_file", "sdp_file")     # ffmpeg's options that are given a file to write
NO_FILE = ("-", "nul", "/dev/null", "pipe:")
FILTER_FILE = re.compile(r"(?:^|[:=,;\]])(?:file|result|stats_file|log_path|destfile)='?"
                         r"((?:[A-Za-z]:(?=[\\/]))?[^:,;\[\]']+)")


class State:
    """This process's guard."""
    log = None                     # the log file once it is on
    roots = ()                     # (as given, the spellings of it that paths are compared with)
    locks = ()
    mark = 0                       # the log's lines before this process began
    told = set()                   # (where, what, path) already in the log: code that tries again says it once


_busy = threading.local()          # set while the hook itself works: its own file operations aren't looked at


# --- Paths ---

def plain(path, folder=None):
    """path as one text to compare: whole (from folder, else the working folder), without "..", a \\\\?\\ in front, or a
    difference in letter case or slashes. A Windows path reads the same on another system (GitHub's could be Linux)."""
    text = os.fsdecode(path)
    if text[:4] in ("\\\\?\\", "\\\\.\\", "//?/", "//./", "\\??\\"):
        if text[4:8].upper() in ("UNC\\", "UNC/"):
            text = "\\\\" + text[8:]
        elif text[5:6] == ":":
            text = text[4:]
    if os.name != "nt" and DRIVE.match(text):
        return ntpath.normcase(ntpath.normpath(text))
    return os.path.normcase(os.path.abspath(os.path.join(folder, text) if folder else text))


def spellings(path, folder=None, entry=False):
    """The texts a path may be known by: as it is written, and where it really is (a link, a junction, a short name like
    GTA-BA~1). entry: the name itself is changed, so a link there is the link, not what it points to."""
    whole = plain(path, folder)
    if whole.startswith("\\\\.\\"):                          # a device or a pipe (NUL): looking at it would open it
        return (whole,)
    if entry and (os.path.islink(whole) or getattr(os.path, "isjunction", lambda p: False)(whole)):
        head, name = os.path.split(whole)
        real = os.path.join(os.path.realpath(head), name)
    else:
        real = os.path.realpath(whole)
    real = plain(real)
    return (whole,) if real == whole else (whole, real)


def inside(text, root):
    return text == root or text.startswith(root.rstrip("\\/") + ("\\" if "\\" in root else os.sep))


def protected(path, folder=None, entry=False):
    """The protected folder that a change to path would change, or None. entry (a rename, a delete): a folder that holds a
    protected one counts as well."""
    texts = spellings(path, folder, entry)
    for given, roots in State.roots:
        if any(inside(t, r) or entry and inside(r, t) for t in texts for r in roots):
            return given
    return None


# --- Other programs ---

def words_of(command):
    """A command line's words. Windows Python hands the hook one text, split here by Windows' own rules."""
    if not isinstance(command, (str, bytes, os.PathLike)):
        return [os.fsdecode(w) for w in command]
    text = os.fsdecode(command)
    if os.name != "nt":
        return [text]
    import ctypes
    shell, kernel = ctypes.WinDLL("shell32"), ctypes.WinDLL("kernel32")
    shell.CommandLineToArgvW.argtypes = [ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_int)]
    shell.CommandLineToArgvW.restype = ctypes.POINTER(ctypes.c_wchar_p)
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    n = ctypes.c_int()
    got = shell.CommandLineToArgvW(text, ctypes.byref(n))
    if not got:
        raise OSError(f"test guard: can't read the command line {text[:200]}")
    try:
        return [got[k] for k in range(n.value)]
    finally:
        kernel.LocalFree(ctypes.cast(got, ctypes.c_void_p))


def address(word):
    """A word of ffmpeg's as a path: without the protocol in front (file:C:/x, file:///C:/x, file:..\\x)."""
    word = re.sub(r"^(?:[A-Za-z][A-Za-z0-9+]+:)+(?://(?=/))?/?(?=[A-Za-z]:[\\/])", "", word)
    return re.sub(r"^(?:file:)+", "", word, flags=re.I)


def ffmpeg_writes(words):
    """The files an ffmpeg command line may write: its last word, the file of an option that writes one (WRITE_OPTIONS), any
    other whole path or file: address that isn't an input (a second output), each output of a tee, and the files its filters
    write (metadata=print:file=, vidstab's result=, stats_file=). An output in the middle that is named without its folder
    isn't seen: where ffmpeg runs is checked for that."""
    out = []
    for k, word in enumerate(words[1:], 1):
        before = words[k - 1]
        if before in ("-i", "-attach") or before.startswith(("-/", "-filter_complex_script", "-filter_script")):
            continue
        named = before.startswith("-") and before[1:].split(":")[0] in WRITE_OPTIONS         # (-passlogfile:v as well)
        parts = [re.sub(r"^\[[^\]]*\]", "", p) for p in word.split("|")] if word.startswith("[") and "|" in word else [word]
        for part in parts:
            path = address(part)
            if (named or path != part or k == len(words) - 1 or os.path.isabs(path) or DRIVE.match(path)) and (
                    not path.lower().startswith(NO_FILE)):
                out.append(path)
        out += FILTER_FILE.findall(re.sub(r"\\+:", ":", word))
    return out


def environment(env):
    """The environment a program is started with, its names in capitals (to Windows they are the same)."""
    return {str(k).upper(): v for k, v in (os.environ if env is None else env).items()}


def report(words, env):
    """Where ffmpeg or ffprobe writes a report, if it is asked for one: -report and FFREPORT do, in the folder it runs in, or in
    the file that FFREPORT names ("file=C\\:/x.log:level=32"). Both are given back."""
    asked = os.fsdecode(environment(env).get("FFREPORT") or "")
    return [".", *FILTER_FILE.findall(re.sub(r"\\+:", ":", asked))] if asked or "-report" in words else []


def lost(env):
    """Why a Python program with this environment would run without the guard, or None."""
    env = environment(env)
    if not env.get(ON):
        return f"{ON} isn't in its environment"
    if plain(env[ON]) != plain(State.log):
        return f"{ON} names another log in its environment"        # (one that this run never reads)
    if plain(SITE) not in [plain(p) for p in env.get("PYTHONPATH", "").split(os.pathsep) if p]:
        return f"{SITE} isn't on its PYTHONPATH"
    if not {plain(given) for given, _ in State.roots} <= {plain(r) for r in (*PROTECTED, *extra_roots(env))}:
        return f"{ROOTS} lost a folder in its environment"
    return None


def leaves_it_out(words):
    """Why Python with these options wouldn't load the guard, or None. Read as Python reads them: letter by letter, up to the
    program's name, -c or -m; W, X and --check-hash-based-pycs take a value, the rest of the word or else the next one."""
    rest = iter(words[1:])
    for word in rest:
        if not word.startswith("-") or word in ("-", "--"):
            return None
        if word.startswith("--"):
            if word == "--check-hash-based-pycs":
                next(rest, None)
            continue
        for k, letter in enumerate(word[1:], 2):
            if letter in "IES":
                return f"{word} leaves PYTHONPATH out"
            if letter in "cm":
                return None
            if letter in "WX":
                if k == len(word):
                    next(rest, None)
                break
    return None


def names_a_root(words):
    """The protected folder that is named anywhere in these words, or None."""
    text = " ".join(words).replace("/", "\\").lower() + " "
    for given, roots in State.roots:
        for r in roots:
            at = text.find(r.replace("/", "\\").lower())
            while at >= 0:
                if text[at + len(r)] in "\\ \"'":
                    return given
                at = text.find(r.replace("/", "\\").lower(), at + 1)
    return None


def program(event, args):
    """(what, which) to refuse about starting a program, or None."""
    executable, cwd, env = None, None, None
    if event == "subprocess.Popen":
        executable, command, cwd, env = args
    elif event == "os.spawn":
        executable, command, env = args[1:4]
    elif event in ("os.exec", "os.posix_spawn"):
        executable, command, env = args[:3]
    else:
        command = args[0]
    words = words_of(command)
    if not words:
        return None
    name = re.sub(r"\.exe$", "", re.split(r"[\\/]", os.fsdecode(executable or words[0]).lower())[-1])
    python = PYTHON.match(name)
    why = lost(env) or python and leaves_it_out(words)
    if why:
        return f"{name} without the guard ({why}):", " ".join(words)[:200]
    if python:
        return None
    if name in ("ffmpeg", "ffprobe"):
        for path in report(words, env):
            if protected(path, cwd):
                return f"{name} report", os.path.normpath(os.path.join(os.fsdecode(cwd or os.getcwd()), path))
    if name == "ffprobe":
        for k, word in enumerate(words[1:], 1):
            if words[k - 1] == "-o" and protected(address(word), cwd):
                return "ffprobe output", word
        return None
    here = os.getcwd() if cwd is None else os.fsdecode(cwd)
    if protected(here):
        return f"{name} running in", here
    if name == "ffmpeg":
        return next((("ffmpeg output", w) for w in ffmpeg_writes(words) if protected(w, cwd)), None)
    if names_a_root(words):
        return f"{name}, which can't be watched, with", " ".join(words)[:200]
    return None


# --- The hook ---

def writes(mode, flags, to_write=WRITE_FLAGS):
    """Whether an "open" event opens its file to write. Python's open gives a mode and flags, os.open no mode, and a file
    that C code opens (ssl's keylog_filename) a mode and flags 0: one of the two is enough. Neither: taken for a write."""
    if isinstance(flags, int) and flags & to_write:
        return True
    if mode is None:
        return not isinstance(flags, int)
    return any(letter in mode for letter in "wax+")


def judge(event, args):
    """(what, path) to refuse, or None: what one event would change under a protected folder."""
    if event == "open":
        path, mode, flags = args
        if not writes(mode, flags):
            return None
        what, targets, entry = "write", (path,), False
    elif event == "_winapi.CreateFile":
        _, access, _, disposition, flags = args
        if not access & WRITE_ACCESS and disposition == OPEN_EXISTING and not flags & DELETE_ON_CLOSE:
            return None
        what, targets, entry = "write", args[:1], False
    elif event == "sqlite3.connect":
        text = os.fsdecode(args[0])
        if text in ("", ":memory:") or text.startswith("file:") and "mode=ro" in text:
            return None
        what, targets, entry = "write", (re.sub(r"^file:/*(?=[A-Za-z]:)", "", text),), False
    elif event in PROGRAMS:
        return program(event, args)
    elif event in STARTFILE:                                   # Windows picks the program: nothing here to judge it by
        return "os.startfile", os.fsdecode(args[0])
    else:
        what, which, entry = EVENTS[event]
        targets = [args[k] for k in which]
    for path in targets:
        if path is None or isinstance(path, int):              # an open file: it was judged when it was opened
            continue
        if "\0" in os.fsdecode(path):                          # no path at all: Python says so itself
            continue
        if not protected(path, entry=entry):
            continue
        if what == "mkdir" and os.path.isdir(path):            # mkdir(exist_ok=True) of a folder that is there: no change
            continue
        if what in ("write", "delete") and set(spellings(path)) & set(State.locks):
            continue                                           # heavy.py's lock: the one exception
        return what, os.fsdecode(path)
    return None


WATCHED = frozenset(EVENTS) | frozenset(PROGRAMS) | frozenset(STARTFILE) | {"open", "_winapi.CreateFile", "sqlite3.connect"}


def hook(event, args, watched=WATCHED, writes=writes):
    """Every audit event of this process. An error in here isn't caught: it stops the operation, which is the safe side."""
    if event not in watched or event == "open" and not writes(args[1], args[2]):
        return                                                 # (a read, by far the most: nothing to look at)
    if State is None or State.log is None or getattr(_busy, "on", False):      # (None: Python is shutting down)
        return
    _busy.on = True
    try:
        bad = judge(event, args)
        if bad:
            note(*bad)
    finally:
        _busy.on = False
    if bad:
        raise PermissionError(f"test guard: refused {bad[0]} {bad[1]}")


def note(what, path):
    """A line in the log for a refusal, once for each check, operation and path."""
    key = (os.environ.get(WHERE, "outside the checks"), what, path)
    if key in State.told:
        return
    program_ = os.path.basename((getattr(sys, "argv", None) or ["?"])[0]) or "?"
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} | {key[0]} | {program_} ({os.getpid()}) | refused {what} {path}"
    fd = os.open(State.log, os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, "O_BINARY", 0))
    try:
        os.write(fd, (" ".join(line.split()) + "\n").encode("utf-8", "replace"))
    finally:
        os.close(fd)
    State.told.add(key)                                        # (not before: a line that couldn't be written isn't told)


# --- On, and what it saw ---

def extra_roots(env):
    return [p for p in (env.get(ROOTS) or "").split(os.pathsep) if p]


def lock_files(lock):
    """The one exception, as texts to compare: heavy.py's lock and its ".stale" marker. In the real folders that is exactly
    LOCK, whatever GTA_HEAVY_LOCK says. Only guardtest's made-up C:\\AI\\gta, in the temp folder, has one of its own, at its top.
    A lock that isn't in a protected folder (GitHub's) needs no exception."""
    whole = plain(lock)
    if whole != plain(LOCK):
        import tempfile
        temp = spellings(tempfile.gettempdir())
        made_up = [r for _, roots in State.roots for r in roots if any(inside(r, t) for t in temp)]
        folder, name = os.path.split(whole)
        if name != LOCK_NAME or folder not in made_up:
            return ()
    return tuple(s + end for s in spellings(lock) for end in ("", ".stale"))


def default_log():
    """%TEMP%\\gta-clipper-tests\\test-guard.log for a run of run_tests.py, test-guard-<suite>.log for a suite on its own."""
    import tempfile
    name = os.path.splitext(os.path.basename((getattr(sys, "argv", None) or [""])[0] or "python"))[0]
    return os.path.join(tempfile.gettempdir(), "gta-clipper-tests",
                        "test-guard.log" if name == "run_tests" else f"test-guard-{name.strip('-') or 'python'}.log")


def start(log=None):
    """Switch the guard on, in this process and for every program it starts; returns the log. With GTA_TEST_GUARD set already
    (a run is on), that run's log and folders are used. Else backup.py's destination (looked up once, here) joins the
    protected folders, and the log is this program's own; it is added to, never emptied: another run may be using it, and
    each run reads only the lines after its start. Again in the same process: only heavy.py's lock is looked up again (run_tests.py
    --ci names its own after its imports)."""
    if State.log:
        State.locks = lock_files(os.environ.get("GTA_HEAVY_LOCK") or LOCK)
        return State.log
    if not os.environ.get(ON):
        import backup
        log = os.path.abspath(log or default_log())
        os.makedirs(os.path.dirname(log), exist_ok=True)
        if os.path.isfile(log) and time.time() - os.path.getmtime(log) > OLD_LOG_S:
            os.remove(log)
        os.environ[ROOTS] = os.pathsep.join([*extra_roots(os.environ), str(backup.destination()[0])])
        os.environ["PYTHONPATH"] = os.pathsep.join([SITE, *filter(None, [os.environ.get("PYTHONPATH")])])
        os.environ[ON] = log
    roots = [*PROTECTED, *extra_roots(os.environ)]
    State.roots = tuple((r, tuple(dict.fromkeys(spellings(r)))) for r in dict.fromkeys(roots))
    State.locks = lock_files(os.environ.get("GTA_HEAVY_LOCK") or LOCK)      # as heavy.py reads it
    open(os.environ[ON], "a").close()                          # a refusal that can't be noted could be missed: stop here
    os.utime(os.environ[ON])                                   # in use, so not old (on Windows, opening it changes no time)
    State.log = os.environ[ON]
    State.mark = len(lines())
    sys.addaudithook(hook)
    return State.log


def lines():
    """Every line of the log so far."""
    try:
        with open(State.log or os.environ[ON], encoding="utf-8", errors="replace") as f:
            return f.read().splitlines()
    except (FileNotFoundError, KeyError):
        return []


def at(check):
    """The log's next lines are this check's, here and in the programs it starts. Returns what it was."""
    was = os.environ.pop(WHERE, None)
    if check is not None:
        os.environ[WHERE] = check
    return was


def clean(say=print):
    """Whether nothing was refused since this process began; if something was, its lines are said. A suite's last word. A
    guard that isn't on, or whose log is gone or lost lines, is never clean."""
    if not State.log or not os.path.isfile(State.log):
        say(f"TEST GUARD: {'its log is gone: ' + State.log if State.log else 'it was never switched on'}")
        return False
    now = lines()
    if len(now) < State.mark:
        say(f"TEST GUARD: its log has fewer lines ({len(now)}) than when this began ({State.mark}), so a refusal may be gone: {State.log}")
        return False
    new = now[State.mark:]
    if new:
        say(f"TEST GUARD: {len(new)} change(s) to the owner's real folders refused (log: {State.log}):")
        for line in new:
            say("  " + line)
    return not new
