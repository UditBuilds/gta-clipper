"""Checks for the test guard (testguard.py, docs/test-guard.md): while tests run, nothing changes the owner's real folders.

Every refusal here is about a made-up C:\\AI\\gta in a temp folder, protected through GTA_TEST_GUARD_ROOTS in the programs these
checks start, each with a log of its own. Nothing here tries to write in a real folder, so a guard that is broken fails
these checks and still touches nothing. ffmpeg is needed, nothing else.

  .venv\\Scripts\\python.exe guardtest.py
"""
import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import run_tests
import testguard
import testkit

HERE = Path(__file__).resolve().parent
CHECKS = []
WINDOWS = os.name == "nt"
STARTS_IT = {"testkit.py", "run_tests.py", "hudtest.py", "selftest.py", "guardtest.py", "testguard.py",
             "testguard_site/sitecustomize.py"}             # no program does


def check(fn):
    CHECKS.append(fn)
    return fn


class World:
    """A made-up C:\\AI\\gta (gta, protected) and a folder beside it (free), and programs run with the guard on."""

    def __init__(self, tmp):
        self.tmp = Path(tmp)
        self.gta, self.free, self.log = self.tmp / "gta", self.tmp / "free", self.tmp / "guard.log"
        for folder in (self.gta / "library" / "REC", self.gta / "bank", self.gta / "a long folder name", self.free):
            folder.mkdir(parents=True)
        (self.gta / "library" / "library.json").write_text('{"version": 1, "videos": {}}', encoding="utf-8")
        for name in ("index.json", "hud.json"):
            (self.gta / "library" / "REC" / name).write_text('{"old": 1}', encoding="utf-8")
        (self.gta / "bank" / "content_bank.json").write_text('{"moments": []}', encoding="utf-8")
        (self.free / "source.txt").write_text("source", encoding="utf-8")
        self.before = self.files()

    def files(self):
        """Every file and folder of gta: its bytes and its time."""
        return {str(p.relative_to(self.gta)): (p.read_bytes() if p.is_file() else None, p.stat().st_mtime_ns)
                for p in [self.gta, *self.gta.rglob("*")]}

    def env(self, **more):
        roots = os.pathsep.join([*testguard.extra_roots(os.environ), str(self.gta)])
        env = {**os.environ, "PYTHONIOENCODING": "utf-8", "GTA_HEAVY_LOCK": str(self.gta / "_heavy_job.json"),
               testguard.ON: str(self.log), testguard.ROOTS: roots, testguard.WHERE: "made up", **more}
        return {k: v for k, v in env.items() if v is not None}

    def bare(self):
        """The environment for BARE: this test run's own guard (its log, its folders, not gta), and free for temp files."""
        return self.env(**{testguard.ON: testguard.State.log, testguard.ROOTS: os.environ[testguard.ROOTS], "TEMP": str(self.free),
                           "TMP": str(self.free), "TMPDIR": str(self.free)})

    def run(self, code, env=None, python=sys.executable):
        """A Python program, with GTA and FREE for the two folders: (its exit code, what it said, its errors)."""
        head = (f"import sys; sys.path.insert(0, {str(HERE)!r})\nfrom pathlib import Path\n"
                f"GTA, FREE = Path({str(self.gta)!r}), Path({str(self.free)!r})\n")
        env = env or self.env()
        # The guard starts no program that names another log than its own (testguard.lost), and these have one of their own:
        # so that is this process's log too for the moment of the start, and for nothing else. It is only for the made-up
        # folder: a real one in it is an error here, because this run's log doesn't have that line.
        keep, testguard.State.log = testguard.State.log, env[testguard.ON]
        try:
            p = subprocess.Popen([str(python), "-c", head + code], cwd=self.free, env=env, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
        finally:
            testguard.State.log = keep
        out, err = p.communicate()
        real = [x for x in self.refused() if testguard.names_a_root([x])]
        if real:
            raise AssertionError(f"a real folder, refused in a made-up check: {real}")
        return p.returncode, out.strip(), err.strip()

    def refused(self):
        return self.log.read_text(encoding="utf-8").splitlines() if self.log.is_file() else []


def who_names_the_guard(folder):
    """The Python files under folder, in whatever folder of it, that could switch the guard on and may not: a program that
    names testguard or testkit, and a suite (run_tests.py's, and the retired ones in archive/tests) that names testguard."""
    suites, found = {f"{s.name}.py" for s in run_tests.SUITES}, set()
    for top, folders, files in os.walk(folder):
        folders[:] = [f for f in folders if not f.startswith(".") and f != "__pycache__"]
        for path in (Path(top, f) for f in files if f.endswith(".py")):
            name, text = path.relative_to(folder).as_posix(), path.read_text(encoding="utf-8")
            tests = name in suites or name.startswith("archive/tests/")
            if name not in STARTS_IT and ("testguard" in text or "testkit" in text and not tests):
                found.add(name)
    return found


@contextlib.contextmanager
def world():
    with tempfile.TemporaryDirectory(prefix="guardtest_") as tmp:
        yield World(tmp)


# A program that tries each operation and says which went through. tried(name, fn): fn must be refused; its line in the log
# has its name.
TRY = """
import json, os, shutil, sqlite3, subprocess, tempfile
through, other, names = [], [], []
def tried(name, fn):
    os.environ["GTA_TEST_GUARD_WHERE"] = name
    names.append(name)
    try:
        fn()
        through.append(name)
    except PermissionError as e:
        if not str(e).startswith("test guard: refused "):
            other.append(f"{name}: {e}")
    except Exception as e:
        other.append(f"{name}: {type(e).__name__}: {e}")
OLD, NEW, SOURCE = GTA / "library" / "library.json", GTA / "new.txt", FREE / "source.txt"
"""
# One start of plain.py with these options and this change to the environment, for TRY's programs.
START = """
import sys
(FREE / "plain.py").write_text("import sys\\nopen(sys.argv[1], 'w').write('x')\\nprint('it wrote')\\n", encoding="utf-8")
def start(*flags, **env):
    cut = {k: v for k, v in dict(os.environ, **env).items() if v is not None}
    subprocess.run([sys.executable, *flags, "plain.py", str(FREE / "ok.txt")], env=cut, check=True, capture_output=True)
"""
SAY = "\nprint(json.dumps({'through': through, 'other': other, 'tried': names}))\n"

# The 32 ways to change a file or a folder there.
WRITES = """
for mode in ("w", "a", "r+", "x", "wb"):
    tried("open " + mode, lambda: open(OLD if mode != "x" else NEW, mode))
tried("os.open", lambda: os.open(NEW, os.O_CREAT | os.O_WRONLY))
tried("touch", lambda: OLD.touch())
tried("write_text", lambda: NEW.write_text("x"))
tried("copy2", lambda: shutil.copy2(SOURCE, NEW))
tried("copy", lambda: shutil.copy(SOURCE, NEW))
tried("copyfile", lambda: shutil.copyfile(SOURCE, NEW))
tried("copytree", lambda: shutil.copytree(FREE, GTA / "tree"))
tried("move in", lambda: shutil.move(SOURCE, NEW))
tried("move out", lambda: shutil.move(OLD, FREE / "out.txt"))
tried("os.replace in", lambda: os.replace(SOURCE, OLD))
tried("os.replace out", lambda: os.replace(OLD, FREE / "out.txt"))
tried("rename of the folder that holds it", lambda: os.rename(GTA.parent, str(GTA.parent) + "_moved"))
tried("unlink", lambda: OLD.unlink())
tried("rmdir", lambda: (GTA / "a long folder name").rmdir())
tried("rmtree", lambda: shutil.rmtree(GTA / "library"))
tried("rmtree of the folder that holds it", lambda: shutil.rmtree(GTA.parent))
tried("mkdir", lambda: (GTA / "new").mkdir())
tried("makedirs", lambda: os.makedirs(GTA / "a" / "b"))
tried("truncate", lambda: os.truncate(OLD, 0))
tried("utime", lambda: os.utime(OLD, (1, 1)))
tried("chmod", lambda: os.chmod(OLD, 0o444))
tried("a hard link in", lambda: os.link(SOURCE, NEW))
tried("a hard link to it", lambda: os.link(OLD, FREE / "hard.txt"))
tried("a symlink", lambda: os.symlink(SOURCE, NEW))
tried("a named temp file", lambda: tempfile.NamedTemporaryFile(dir=GTA))
tried("a temp folder", lambda: tempfile.TemporaryDirectory(dir=GTA))
tried("sqlite", lambda: sqlite3.connect(GTA / "new.db"))
"""


def skipped(what, why):
    """Something this PC can't check: a SKIP line, which run_tests.py counts as neither passed nor failed."""
    print(f"  SKIP {what}: {why}", flush=True)


def nothing_went_through(out):
    got = json.loads(out.splitlines()[-1])
    return not got["through"] and not got["other"], got


def names_in(lines):
    """Who the log's lines are about, each once."""
    return list(dict.fromkeys(x.split(" | ")[1] for x in lines))


@check
def a_write_under_a_protected_folder_is_refused():
    """(a) in one process, 32 ways to change a file or a folder there: open to write, append, create or update, os.open,
    touch, write_text, shutil's copies (copy2 too, which Windows Python reports only as CopyFile2), moves and renames in
    and out, of a folder that holds it as well, delete, mkdir, truncate, times, chmod, links, temp files and sqlite. Each
    raises PermissionError("test guard: refused ..."), not a byte or a time changes, and the log has the lines"""
    with world() as w:
        code, out, err = w.run(TRY + WRITES + SAY)
        good, got = nothing_went_through(out) if code == 0 else (False, err)
        lines = w.refused()
        same = w.files() == w.before
    return (good and same and len(got["tried"]) == 32 and names_in(lines) == got["tried"]
            and all(re.match(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d \| [^|]+ \| \S+ \(\d+\) \| refused \S", x) for x in lines)), (
        got, same, len(lines), lines[:2])


@check
def a_file_that_c_code_opens_is_judged_by_its_mode():
    """(review #8) Python's own open says in its flags that it writes; a file that C code opens (ssl's key log) comes with a mode
    and flags 0, and the guard took that for a read. Any of w, a, x, + in the mode is a write, whatever the flags, and so
    is an open that says neither; "rb" with flags 0 and os.open to read stay allowed, and so does a key log in temp"""
    with world() as w:
        code, out, err = w.run(TRY + """
import ssl, sys
keys = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
tried("ssl's key log", lambda: setattr(keys, "keylog_filename", str(NEW)))
for mode in ("w", "ab", "x", "r+"):
    for flags in (0, None):
        tried(f"{mode}, flags {flags}", lambda: sys.audit("open", str(OLD), mode, flags))
tried("neither", lambda: sys.audit("open", str(OLD), None, None))
for mode, flags in (("rb", 0), ("r", None), (None, os.O_RDONLY)):
    sys.audit("open", str(OLD), mode, flags)
keys.keylog_filename = str(FREE / "keys.txt")
print("reads and temp work:", (FREE / "keys.txt").is_file())
""" + SAY)
        good, got = nothing_went_through(out) if code == 0 else (False, err)
        same, lines = w.files() == w.before, w.refused()
    return (good and same and "reads and temp work: True" in out and len(got["tried"]) == 10 and names_in(lines) == got["tried"]), (
        got, same, lines[:2])


@check
def a_file_opened_through_winapi_is_judged_by_all_it_could_do():
    """(review #6) _winapi.CreateFile under a protected folder: also refused with MAXIMUM_ALLOWED (all the rights there are), the right to
    change who may use the file (WRITE_DAC, WRITE_OWNER) or to delete what is in a folder, when it makes or empties the
    file (any disposition but OPEN_EXISTING) and when the file goes as it is closed. Opening a file that is there to read it
    isn't"""
    if not WINDOWS:
        skipped("_winapi.CreateFile", "only Windows has it")
        return True
    with world() as w:
        code, out, err = w.run(TRY + """
import _winapi
READ, OPEN_EXISTING = 0x80000000, 3
def create(path, access=READ, disposition=OPEN_EXISTING, flags=0):
    _winapi.CloseHandle(_winapi.CreateFile(str(path), access, 7, 0, disposition, flags, 0))
create(OLD); create(GTA / "library", 0x80, flags=0x02000000); create(FREE / "new.txt", disposition=4)
for name, access in {"MAXIMUM_ALLOWED": 0x02000000, "WRITE_DAC": 0x00040000, "WRITE_OWNER": 0x00080000, "GENERIC_WRITE": 0x40000000}.items():
    tried(name, lambda: create(OLD, access))
tried("FILE_DELETE_CHILD", lambda: create(GTA / "library", 0x40, flags=0x02000000))       # (the flag that opens a folder)
for name, disposition in {"CREATE_NEW": 1, "CREATE_ALWAYS": 2, "OPEN_ALWAYS": 4, "TRUNCATE_EXISTING": 5}.items():
    tried(name, lambda: create(GTA / (name + ".txt"), disposition=disposition))
tried("DELETE_ON_CLOSE", lambda: create(OLD, flags=0x04000000))
print("reads and temp work:", (FREE / "new.txt").is_file())
""" + SAY)
        good, got = nothing_went_through(out) if code == 0 else (False, err)
        same, lines = w.files() == w.before, w.refused()
    return (good and same and "reads and temp work: True" in out and len(got["tried"]) == 10 and names_in(lines) == got["tried"]), (
        got, same, err[-300:])


@check
def both_pythons_of_the_repo_refuse_the_same():
    """(review #14) many suites run under .venv-tts (Python 3.13), guardtest under .venv (3.14), and what Python reports is the
    version's own business: under each of the two the 32 ways are refused, each with its line and not a byte changed, and
    so is a write in a program that such a program starts. One that isn't there is a SKIP line"""
    got = {}
    for name, python in run_tests.VENVS.items():
        if not Path(python).is_file():
            skipped(f"the refusals under {name}", f"there is no {python}")
            continue
        with world() as w:
            code, out, err = w.run(TRY + WRITES + START + """
done = subprocess.run([sys.executable, "plain.py", str(NEW)], capture_output=True, text=True)
print(json.dumps([sys.version_info[:2], done.returncode, "test guard: refused write" in done.stderr]))
""" + SAY, python=python)
            good, tries = nothing_went_through(out) if code == 0 else (False, err[-600:])
            child = json.loads(out.splitlines()[0]) if code == 0 else []
            got[name] = (good and w.files() == w.before and names_in(w.refused()) == tries["tried"] and len(tries["tried"]) == 32
                         and child[1:] == [1, True]), child, tries
    return bool(got) and all(x[0] for x in got.values()), got


@check
def however_the_path_is_written(short_names=True):
    """another letter case, the other slashes, "..", a relative path and, on Windows, \\\\?\\ in front, a short name
    (ALONGF~1) and a junction that leads there are all the same folder; C:\\AI\\gta-clipper is not C:\\AI\\gta. A disk that
    makes no short names is a SKIP line for that way"""
    with world() as w:
        code, out, err = w.run(f"SHORT_NAMES = {short_names}" + TRY + """
ways = {"plain": str(OLD), "dots": str(FREE / ".." / "gta" / "library" / "library.json"),
        "relative": os.path.join("..", "gta", "library", "library.json")}
if os.name == "nt":
    ways |= {"upper case": str(OLD).upper(), "slashes": str(OLD).replace(chr(92), "/"), "long": chr(92) * 2 + "?" + chr(92) + str(OLD)}
    import _winapi, ctypes
    _winapi.CreateJunction(str(GTA), str(FREE / "junction"))
    ways["junction"] = str(FREE / "junction" / "library" / "library.json")
    short = ctypes.create_unicode_buffer(400)
    if SHORT_NAMES and ctypes.windll.kernel32.GetShortPathNameW(str(GTA / "a long folder name"), short, 400) and "~" in short.value:
        ways["short name"] = os.path.join(short.value, "new.txt")
for name, path in ways.items():
    tried("write, " + name, lambda: open(path, "w"))
    tried("delete, " + name, lambda: os.remove(path))
if os.name == "nt":
    os.rmdir(FREE / "junction")          # the link itself is not in there
print(sorted(ways))
""" + SAY)
        good, got = nothing_went_through(out) if code == 0 else (False, err)
        same = w.files() == w.before
    near = [testguard.protected(p) for p in (r"C:\AI\gta-clipper\x.txt", r"C:\AI\gtab", r"C:\AI\tools\x", str(HERE / "x"))]
    real = [testguard.protected(p) for p in (r"C:\AI\gta\x", r"c:/ai/GTA/shorts/../bank/x.json", r"C:\AI\gta", "\\\\?\\C:\\AI\\gta\\x",
                                             r"C:\AI\gta-backups\x")]
    if code == 0 and WINDOWS and "'short name'" not in out.splitlines()[0]:
        skipped("a path with a short name (ALONGF~1)", "this disk makes none")
    return good and same and near == [None] * 4 and all(real), (got, out[:200], near, real)


@check
def a_program_a_test_starts_has_the_guard_too():
    """(b) a Python program started by a program, which imports nothing of ours (as clip.py doesn't name fastff), is refused
    the same write; one that would start without the guard (its environment cut down, the folder missing from PYTHONPATH,
    a protected folder missing, -I, -E, -S) isn't started at all, nor is a shell that could start one like that"""
    with world() as w:
        code, out, err = w.run(TRY + START + """
done = subprocess.run([sys.executable, "plain.py", str(NEW)], capture_output=True, text=True)
print(json.dumps([done.returncode, done.stdout, done.stderr[-200:]]))
start()
print("a guarded one runs:", (FREE / "ok.txt").is_file())
tried("no environment", lambda: subprocess.run([sys.executable, "plain.py", str(NEW)], env={"PATH": os.environ["PATH"]}))
tried("no GTA_TEST_GUARD", lambda: start(GTA_TEST_GUARD=None))
tried("a shell with a cut environment", lambda: subprocess.run(f'"{sys.executable}" plain.py ok.txt', shell=True,
                                                             env={k: v for k, v in os.environ.items() if k != "GTA_TEST_GUARD"}))
tried("no PYTHONPATH", lambda: start(PYTHONPATH=""))
tried("fewer folders", lambda: start(GTA_TEST_GUARD_ROOTS=""))
for flags in (["-I"], ["-E"], ["-S"], ["-u", "-Es"], ["-X", "utf8", "-I"]):
    tried(" ".join(flags), lambda: start(*flags))
""" + SAY)
        good, got = nothing_went_through(out) if code == 0 else (False, err)
        first = json.loads(out.splitlines()[0]) if code == 0 else [0, "", ""]
        same = w.files() == w.before
        by = [x for x in w.refused() if "| plain.py (" in x]
    return (good and same and first[0] == 1 and "it wrote" not in first[1] and "test guard: refused write" in first[2]
            and "a guarded one runs: True" in out and len(by) == 1), (got, first, by)


@check
def python_s_options_are_read_as_python_reads_them():
    """(review #2) -I, -E or -S leaves the guard out wherever Python would find it: in one word with others, and after an option
    whose value is a word of its own (-uW ignore, -X utf8, --check-hash-based-pycs always). A value that only looks like
    one (-uWError), and what comes after the program's name or -c, is no option: those programs run"""
    with world() as w:
        code, out, err = w.run(TRY + START + """
for flags in ("-uW ignore -I", "-W ignore -E", "-uX utf8 -S", "-BuE", "--check-hash-based-pycs always -I", "-uWError -I", "-X utf8 -uIc pass"):
    tried(flags, lambda: start(*flags.split()))
def runs(*words):
    try:
        return subprocess.run([sys.executable, *words], capture_output=True).returncode == 0
    except PermissionError:
        return "refused"
print(json.dumps([runs(*words) for words in (
    ("-uWError", "-c", "pass"), ("-W", "ignore", "-c", "pass", "-I"), ("-uc", "pass", "-E"), ("-Xutf8", "plain.py", "ok.txt", "-S"),
    ("--check-hash-based-pycs", "always", "plain.py", "ok.txt", "-I"))]))
""" + SAY)
        good, got = nothing_went_through(out) if code == 0 else (False, err)
        lines = w.refused()
    return (good and json.loads(out.splitlines()[0]) == [True] * 5 and names_in(lines) == got["tried"]
            and all("leaves PYTHONPATH out" in x for x in lines)), (got, out[:200], lines)


@check
def an_ffmpeg_output_there_is_refused():
    """(c) ffmpeg isn't started when its last word is under a protected folder, nor when a second output, a file: address, a
    tee, -progress or a filter's own file (metadata=print:file=, vidstab's result=) is, nor when it runs in one (index.py
    gives it an output with no folder); reading from there and writing to temp both work"""
    with world() as w:
        code, out, err = w.run(TRY + """
picture = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=black:s=64x64:r=5:d=0.4"]
def ffmpeg(*words, **k):
    return subprocess.run([*picture, *map(str, words)], capture_output=True, check=True, **k)
slashes = str(GTA / "x.txt").replace(chr(92), "/")
escaped = slashes.replace(":", chr(92) + ":")
tried("the last word", lambda: ffmpeg(GTA / "x.mp4"))
tried("a second output", lambda: ffmpeg(GTA / "x.mp4", "-f", "null", "-"))
tried("file:", lambda: ffmpeg("file:" + slashes))
tried("tee", lambda: ffmpeg("-map", "0:v", "-f", "tee", f"[f=mp4]{slashes}|[f=null]-"))
tried("-progress", lambda: ffmpeg("-progress", GTA / "x.txt", "-f", "null", "-"))
tried("metadata's file", lambda: ffmpeg("-vf", f"metadata=print:file='{escaped}'", "-f", "null", "-"))
tried("vidstab's file", lambda: ffmpeg("-vf", f"vidstabdetect=shakiness=5:result={escaped}", "-f", "null", "-"))
tried("relative, from a folder beside it", lambda: ffmpeg(os.path.join("..", "gta", "x.mp4"), cwd=FREE))
tried("run in there", lambda: ffmpeg("k%06d.jpg", cwd=GTA / "library" / "REC"))
ffmpeg(FREE / "made.mp4")
shutil.copy(FREE / "made.mp4", FREE / "again.mp4")
print("temp works:", (FREE / "made.mp4").stat().st_size > 0)
""" + SAY)
        good, got = nothing_went_through(out) if code == 0 else (False, err)
        same = w.files() == w.before
        shutil.copy(w.free / "made.mp4", w.gta / "made.mp4") if code == 0 else None
        read = w.run("""
import subprocess
print(len(subprocess.run(["ffmpeg", "-v", "error", "-i", str(GTA / "made.mp4"), "-f", "rawvideo", "-"], capture_output=True,
                         check=True).stdout), subprocess.run(["ffprobe", "-v", "error", str(GTA / "made.mp4")]).returncode)""")
    return good and same and "temp works: True" in out and read[:2] == (0, f"{64 * 64 * 3 // 2 * 2} 0"), (got, read)


@check
def every_file_that_ffmpeg_and_ffprobe_write_is_judged():
    """(review #1) not only whole paths: "file:" in front of a relative one, as the output and in the middle, and the file of
    -passlogfile (with :v too), -progress, -vstats_file and -sdp_file named from the folder it runs in; and the report that
    -report or FFREPORT has ffmpeg and ffprobe write, in the folder they run in or where FFREPORT's file= says, however its
    colon is written. The same in temp, -progress to a pipe, and an input from there are fine"""
    with world() as w:
        code, out, err = w.run(TRY + """
picture = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=black:s=64x64:r=5:d=0.4"]
def ffmpeg(*words, **k):
    return subprocess.run([*picture, *map(str, words)], capture_output=True, check=True, **k)
def ffprobe(*words, report=None, **k):
    env = dict(os.environ, FFREPORT=report) if report else None
    return subprocess.run(["ffprobe", "-v", "error", *map(str, words)], env=env, capture_output=True, check=True, **k)
there, null = os.path.join("..", "gta", "x"), ("-f", "null", "-")
ffmpeg(FREE / "made.mp4")
tried("file: and a relative path", lambda: ffmpeg("file:" + there + ".mp4"))
tried("file: in the middle", lambda: ffmpeg("file:" + there + ".mp4", *null))
tried("-passlogfile", lambda: ffmpeg("-c:v", "libx264", "-pass", "1", "-passlogfile", there, *null))
tried("-passlogfile:v", lambda: ffmpeg("-c:v", "libx264", "-pass", "1", "-passlogfile:v", there, *null))
tried("-progress", lambda: ffmpeg("-progress", there, *null))
tried("-progress file:", lambda: ffmpeg("-progress", "file:" + there, *null))
tried("-vstats_file", lambda: ffmpeg("-vstats_file", there, *null))
tried("-sdp_file", lambda: ffmpeg("-sdp_file", there, "-f", "rtp", "rtp://127.0.0.1:9"))
tried("ffprobe -report in there", lambda: ffprobe("-report", FREE / "made.mp4", cwd=GTA))
tried("ffprobe, FFREPORT, in there", lambda: ffprobe(FREE / "made.mp4", report="level=32", cwd=GTA))
whole = str(GTA / "report.log").replace(chr(92), "/")
for name, value in {"relative": there + ".log", "quoted": f"'{whole}'", "escaped": whole.replace(":", chr(92) + ":")}.items():
    tried("ffprobe, FFREPORT, " + name, lambda: ffprobe(FREE / "made.mp4", report=f"file={value}:level=32"))
os.environ["FFREPORT"] = "file=" + there + ".log"
tried("ffmpeg, FFREPORT from this program", lambda: ffmpeg(*null))
del os.environ["FFREPORT"]
ffmpeg("-progress", "pipe:1", "-vstats_file", "stats.txt", "-report", "file:again.mp4")
ffprobe("made.mp4", report="file=probe.log")
print("temp works:", all((FREE / f).is_file() for f in ("stats.txt", "again.mp4", "probe.log")), len(list(FREE.glob("ffmpeg-*.log"))))
""" + SAY)
        good, got = nothing_went_through(out) if code == 0 else (False, err)
        same, lines = w.files() == w.before, w.refused()
        shutil.copy(w.free / "made.mp4", w.gta / "made.mp4") if code == 0 else None
        read = w.run("""
import os, subprocess
made = "file:" + os.path.join("..", "gta", "made.mp4")
print(subprocess.run(["ffmpeg", "-v", "error", "-i", made, "-f", "null", "-"]).returncode,
      subprocess.run(["ffprobe", "-v", "error", "made.mp4"], cwd=GTA).returncode)""")
    return (good and same and "temp works: True 1" in out and len(got["tried"]) == 14 and names_in(lines) == got["tried"]
            and read[:2] == (0, "0 0")), (got, same, read, out[:200])


@check
def a_program_that_cant_be_watched_isnt_given_a_protected_path():
    """any other program (cmd, PowerShell, robocopy) with a protected folder anywhere in its command line, or run in one, isn't
    started, through subprocess or os.system; without one it is"""
    with world() as w:
        code, out, err = w.run(TRY + """
tried("a shell", lambda: subprocess.run(f'echo x > "{NEW}"', shell=True))
tried("os.system", lambda: os.system(f'echo x > "{NEW}"'))
tried("a list", lambda: subprocess.run(["robocopy", str(FREE), str(GTA)]))
tried("run in there", lambda: subprocess.run("echo x > new.txt", shell=True, cwd=GTA))
print("a harmless one runs:", subprocess.run("echo hi", shell=True, capture_output=True).returncode == 0)
""" + SAY)
        good, got = nothing_went_through(out) if code == 0 else (False, err)
        same = w.files() == w.before
    return good and same and "a harmless one runs: True" in out, (got, out[:200])


@check
def os_startfile_is_refused():
    """(review #3) os.startfile opens a file in whatever program Windows has for it, with no command line to judge, and nothing here
    uses it: refused for any file (these don't exist, so a broken guard opens nothing either)"""
    if not WINDOWS:
        skipped("os.startfile", "only Windows has it")
        return True
    with world() as w:
        code, out, err = w.run(TRY + """
tried("a file in temp", lambda: os.startfile(FREE / "nothing.gtaguard"))
tried("with an operation and words", lambda: os.startfile(str(FREE / "nothing.gtaguard"), "open", "a b", str(FREE), 1))
""" + SAY)
        good, got = nothing_went_through(out) if code == 0 else (False, err)
        lines = w.refused()
    return good and len(lines) == 2 and all("refused os.startfile" in x for x in lines), (got, lines)


SUITE = """
import sys
sys.path.insert(0, {here!r})
import testkit

def it_catches_the_error():
    "a check that tries to write where it may not, catches the error and says all is well"
    try:
        open({target!r}, "w").close()
    except OSError:
        pass
    return True

sys.exit(0 if testkit.run([it_catches_the_error]) else 1)
"""
# This program as if it had been started with no guard at all: the switch isn't set, nothing of the guard is loaded, and the
# made-up folder is named for it. The guard this test run gave it stays on underneath, for the real folders only: so no
# program here ever runs without one.
BARE = """
import os, sys
for name in ("GTA_TEST_GUARD", "PYTHONPATH"):
    del os.environ[name]
del sys.modules["testguard"], sys.modules["sitecustomize"]
os.environ["GTA_TEST_GUARD_ROOTS"] = str(GTA)
"""
RUNNER = """
import run_tests
run_tests.HERE, run_tests.LOGS, run_tests.VENVS = FREE, FREE / "logs", {".venv": Path(sys.executable)}
run_tests.SUITES, run_tests.unlisted = [run_tests.suite("faketest", ".venv", 1)], lambda: []
sys.argv = ["run_tests.py", "--ci", "--only", "faketest"]
run_tests.main()
"""


@check
def a_refusal_the_code_catches_still_fails_the_run():
    """(d) run_tests.py on a made-up suite that swallows the error: the run fails and prints the refusal, when the suite's check
    returns True (testkit fails that check) and when the suite is a bare script that says RESULT: PASS (the runner reads the
    log itself); the same suite that writes to temp passes"""
    with world() as w:
        bare = "try:\n    open({!r}, 'w').close()\nexcept OSError:\n    pass\nprint('  PASS one: fine')\nprint('RESULT: PASS')\n"
        got = {}
        for name, text in {"a check": SUITE.format(here=str(HERE), target=str(w.gta / "x.txt")), "bare": bare.format(str(w.gta / "x.txt")),
                           "to temp": SUITE.format(here=str(HERE), target=str(w.free / "x.txt"))}.items():
            (w.free / "faketest.py").write_text(text, encoding="utf-8")
            w.log.unlink(missing_ok=True)
            code, out, err = w.run(RUNNER, env=w.env(GTA_HEAVY_LOCK=str(w.free / "lock.json")))      # (its lock: not in gta)
            got[name] = (code, "FAILED:" in out and "the test guard" in out.split("FAILED:")[-1], "RESULT: FAIL" in out,
                         sum("refused write" in x for x in w.refused()), "FAIL it_catches_the_error" in out,
                         "refused write" in out, (out + err)[-500:])
        same = w.files() == w.before
    return (got["a check"][:6] == (1, True, True, 1, True, True) and got["bare"][:6] == (1, True, True, 1, False, True)
            and got["to temp"][:6] == (0, False, False, 0, False, False) and same), got


# run_tests.py --ci as far as its first suite, which only says how the guard was then. BARE: it isn't on at the start.
RUNNER_ALONE = BARE + """
import json, types
del os.environ["GTA_HEAVY_LOCK"]                        # (so --ci names its own, in FREE)
if STUB:                                                # a testkit that doesn't switch the guard on when it is imported
    sys.modules["testkit"] = types.ModuleType("testkit")
    sys.modules["testkit"].TIERS = ("quick", "full", "ci")
import run_tests, testguard
def run_suite(s, env, log_file):
    print(json.dumps([bool(testguard.State.log), env.get(testguard.ON) == testguard.State.log, testguard.SITE in env.get("PYTHONPATH", ""),
                      [p for p in testguard.State.locks if testguard.protected(p)]]))
    return types.SimpleNamespace(name=s.name, venv=s.venv, passed=1, failed=0, skipped=0, seconds=0.0, checks=[], problems=[], ok=True)
run_tests.LOGS, run_tests.run_suite = FREE / "logs", run_suite
run_tests.SUITES, run_tests.unlisted = [run_tests.suite("faketest", ".venv", 1)], lambda: []
sys.argv = ["run_tests.py", "--ci", "--only", "faketest"]
print(json.dumps(bool(testguard.State.log)))
run_tests.main()
"""


@check
def run_tests_switches_the_guard_on_itself():
    """(review #12) run_tests.main() starts the guard, after --ci has named its own heavy lock: with a testkit that doesn't do it
    on import the guard is on all the same before the first suite, and the suites' environment has it; with the real one
    too, and then the real lock, which a --ci run doesn't use, is no longer an exception"""
    got = {}
    for stub in (True, False):
        with world() as w:
            code, out, err = w.run(f"STUB = {stub}" + RUNNER_ALONE, env=w.bare())
            got[stub] = code, [json.loads(x) for x in out.splitlines() if x in ("true", "false") or x[:1] == "["], err[-300:]
    return (got[True][:2] == (0, [False, [True, True, True, []]]) and got[False][:2] == (0, [True, [True, True, True, []]])), got


@check
def a_suite_run_on_its_own_is_guarded():
    """a suite started by hand, with no GTA_TEST_GUARD set, switches the guard on through testkit: the write is refused, the
    check fails, the refusal is said before RESULT: FAIL (exit code 1), and the log is test-guard-<suite>.log in the temp
    folder. Every suite of the repo imports testkit, or (hudtest, selftest) starts testguard itself and asks it at the end"""
    with world() as w:
        (w.free / "faketest.py").write_text(SUITE.format(here=str(HERE), target=str(w.gta / "x.txt")), encoding="utf-8")
        code, out, err = w.run(BARE + "sys.argv = ['faketest.py']\nimport runpy; runpy.run_path('faketest.py', run_name='__main__')",
                               env=w.bare())
        log = w.free / "gta-clipper-tests" / "test-guard-faketest.log"
        lines = log.read_text(encoding="utf-8").splitlines() if log.is_file() else []
        same = w.files() == w.before
    said = out.splitlines() or [""]
    without = []
    for path in sorted(HERE.glob("*test.py")):
        text = path.read_text(encoding="utf-8")
        if not re.search(r"^import testkit\b", text, re.M) and not ("    testguard.start()" in text and "ok &= testguard.clean()" in text):
            without.append(path.name)
    return (code == 1 and said[-1] == "RESULT: FAIL (1 checks)" and any(x.startswith("TEST GUARD: 1 ") for x in said)
            and len(lines) == 1 and " | faketest: it_catches_the_error | faketest.py (" in lines[0] and same
            and not without), (said, err[-300:], lines, without)


@check
def reading_there_and_writing_to_temp_work():
    """(e, f) reading a protected file, listing its folder, copying it out, mkdir(exist_ok=True) of a folder that is there (it
    changes nothing), NUL, and every kind of write in a temp folder go through, and the log stays empty"""
    with world() as w:
        code, out, err = w.run("""
import os, shutil, tempfile
old = GTA / "library" / "library.json"
assert old.read_text() == open(old).read() == '{"version": 1, "videos": {}}' and len(list(GTA.rglob("*"))) == 8
shutil.copy2(old, FREE / "copy.json"); shutil.copy(old, FREE / "copy2.json"); shutil.copytree(GTA, FREE / "tree")
GTA.mkdir(parents=True, exist_ok=True); (GTA / "bank").mkdir(exist_ok=True); os.makedirs(GTA / "library" / "REC", exist_ok=True)
open(os.devnull, "w").close()
(FREE / "a").mkdir(); (FREE / "a" / "b.txt").write_text("x"); os.replace(FREE / "a" / "b.txt", FREE / "c.txt")
(FREE / "c.txt").unlink(); shutil.rmtree(FREE / "tree"); shutil.move(FREE / "copy.json", FREE / "moved.json")
with tempfile.TemporaryDirectory() as tmp, tempfile.NamedTemporaryFile(dir=tmp) as f:
    f.write(b"x")
print("all of it")""")
        same, lines = w.files() == w.before, w.refused()
    return (code, out) == (0, "all of it") and same and lines == [], (code, out, err[-400:], lines)


@check
def the_heavy_lock_still_works():
    """(g) heavy.py takes, releases and takes over a stale lock (its .stale marker too) in a protected folder; it is the one
    exception: a file beside it, and the records' lock in shorts, are refused. testguard.LOCK is heavy.py's own default"""
    with world() as w:
        code, out, err = w.run(TRY + """
import heavy, time
heavy.ENV = "GTA_MADE_UP_JOB"                     # (the test run's own lock is not this one)
token = heavy.acquire("a job")
held = json.loads(heavy.LOCK.read_text())["what"]
heavy.release(token)
gone = not heavy.LOCK.exists()
heavy.LOCK.write_text(json.dumps({"pid": 99999999, "what": "a job that is gone", "token": "x"}))
took = heavy.acquire("the next job")
print(json.dumps([str(heavy.LOCK), bool(token), held, gone, json.loads(heavy.LOCK.read_text())["what"]]))
heavy.release(took)
print(json.dumps(sorted(p.name for p in GTA.iterdir())))
tried("a file beside it", lambda: heavy.create(GTA / "_heavy_job.json.txt") or open(GTA / "_heavy_job2.json", "w"))
tried("the records' lock", lambda: open(GTA / "_records_lock.json", "w"))
tried("the lock's name elsewhere", lambda: open(GTA / "bank" / "_heavy_job.json", "w"))
""" + SAY)
        good, got = nothing_went_through(out) if code == 0 else (False, err)
        lines = out.splitlines() if code == 0 else ["[]", "[]"]
        want = [str(w.gta / "_heavy_job.json"), True, "a job", True, "the next job"]
        files = {k: v[0] for k, v in w.files().items()} == {k: v[0] for k, v in w.before.items()}
        own = w.run("import heavy; print(heavy.LOCK)", env=w.env(GTA_HEAVY_LOCK=None))[1]
    return (good and json.loads(lines[0]) == want and json.loads(lines[1]) == ["a long folder name", "bank", "library"] and files
            and own == testguard.LOCK), (got, lines, own)


@check
def in_the_real_folders_only_heavy_py_s_own_lock_is_let_through():
    """(review #11) whatever GTA_HEAVY_LOCK says: a _heavy_job.json in library, in shorts, in C:\\AI\\gta-backups or in OneDrive's
    copy is refused like any other file there, its .stale marker too; C:\\AI\\gta\\_heavy_job.json and its marker are let
    through. (For the real folders the guard is only asked, nothing is opened.) In a made-up one, where the write is
    tried: a lock in its library is refused, one at its top isn't (the check above)"""
    ask = """
import testguard
lock = os.environ["GTA_HEAVY_LOCK"]
print(json.dumps([bool(testguard.judge(event, args)) for path in (lock, lock + ".stale")
                  for event, args in (("open", (path, "w", os.O_WRONLY | os.O_CREAT)), ("os.remove", (path, -1)))]))"""
    copies = testguard.extra_roots(os.environ)[-1]               # (backup.destination(), as testguard.start looked it up)
    other = [r"C:\AI\gta\library\_heavy_job.json", r"C:\AI\gta\shorts\_heavy_job.json", r"C:\AI\gta-backups\_heavy_job.json",
             os.path.join(copies, "_heavy_job.json"), r"C:\AI\gta\_heavy_job2.json"]
    own = [testguard.LOCK, "c:/ai/GTA/bank/../_heavy_job.json"]
    with world() as w:
        said = {p: w.run("import json, os" + ask, env=w.env(GTA_HEAVY_LOCK=p))[1] for p in other + own}
        lock = w.gta / "library" / "_heavy_job.json"
        code, out, err = w.run(TRY + """
lock = os.environ["GTA_HEAVY_LOCK"]
tried("a lock in library", lambda: open(lock, "w"))
tried("its marker", lambda: open(lock + ".stale", "w"))
""" + SAY, env=w.env(GTA_HEAVY_LOCK=str(lock)))
        good, got = nothing_went_through(out) if code == 0 else (False, err)
        same = w.files() == w.before
    refused, let = json.dumps([True] * 4), json.dumps([False] * 4)
    return all(said[p] == refused for p in other) and all(said[p] == let for p in own) and good and same, (said, got, same)


@check
def without_the_switch_nothing_is_refused():
    """(h) with GTA_TEST_GUARD not set and the folder still named in GTA_TEST_GUARD_ROOTS: what Python imports at its start
    (testguard_site) neither loads the guard nor adds a hook, every write goes through and no log has a line. No program of
    the repo, in whatever folder, names the guard or testkit (who_names_the_guard), only the tests' own files do"""
    before = len(testguard.lines())
    with world() as w:
        code, out, err = w.run(BARE + f"SITE = {testguard.SITE!r}" + """
import runpy, shutil
hooks, sys.addaudithook = [], lambda h: hooks.append(h)
runpy.run_path(os.path.join(SITE, "sitecustomize.py"))
print("hooks", len(hooks))
(GTA / "new.txt").write_text("x"); (GTA / "new").mkdir(); shutil.copy2(FREE / "source.txt", GTA / "copy.txt")
os.replace(GTA / "new.txt", GTA / "renamed.txt"); (GTA / "library" / "library.json").unlink()
print("testguard" in sys.modules, sorted(p.name for p in GTA.iterdir()))""",
                               env=w.bare())
        lines = w.refused() + testguard.lines()[before:]
    want = "hooks 0\nFalse ['a long folder name', 'bank', 'copy.txt', 'library', 'new', 'renamed.txt']"
    names = who_names_the_guard(HERE)
    return (code, out) == (0, want) and not lines and not names, (code, out, err[-400:], lines, names)


@check
def no_program_in_any_folder_can_switch_the_guard_on_unseen():
    """(review #13) who_names_the_guard, which the check above asks about the repo, on a made-up one: it finds a program that names
    testguard or testkit (importing testkit is enough to switch the guard on) at the top, in eval and deeper, and a
    suite that names testguard; not a suite that imports testkit, the files of STARTS_IT or what is in .venv"""
    files = {"clip.py": "import os", "new.py": "import testguard", "other.py": "import testkit", "eval/deep/score.py": "import testkit",
             "eval/plain.py": "x = 1", "archive/old.py": "from testkit import check", "guardtest.py": "import testguard, testkit",
             "testguard_site/sitecustomize.py": "import testguard", "banktest.py": "import testkit", "memetest.py": "import testguard",
             "archive/tests/oldtest.py": "import testkit", ".venv/Lib/x.py": "import testkit", "eval/__pycache__/y.py": "import testkit"}
    with tempfile.TemporaryDirectory(prefix="guardtest_") as tmp:
        for name, text in files.items():
            (Path(tmp) / name).parent.mkdir(parents=True, exist_ok=True)
            (Path(tmp) / name).write_text(text, encoding="utf-8")
        got = who_names_the_guard(Path(tmp))
    return got == {"new.py", "other.py", "eval/deep/score.py", "archive/old.py", "memetest.py"}, sorted(got)


@check
def a_guard_that_cant_start_stops_the_program():
    """a program whose guard can't be switched on (its log can't be written) doesn't run its first line: exit code 97 and one
    line why. Python by itself would print a note and go on without the guard"""
    with world() as w:
        code, out, err = w.run("(FREE / 'ran.txt').write_text('x'); print('it ran')",
                               env=w.env(**{testguard.ON: str(w.tmp / "nowhere" / "guard.log")}))
        ran = (w.free / "ran.txt").exists()
    return code == 97 and not out and "the test guard didn't start" in err and not ran, (code, out, err[-300:])


@check
def what_this_pc_cant_check_is_a_skip_line():
    """(review #14) on a disk that makes no short names, the check of them says SKIP, and no longer passes without a word; the line
    is one that run_tests.py counts as skipped"""
    said = io.StringIO()
    with contextlib.redirect_stdout(said):
        ok, got = however_the_path_is_written(short_names=False)
    lines = [m for m in map(run_tests.CHECK_LINE.match, said.getvalue().splitlines()) if m]
    return ok and [m.group(1) for m in lines] == ["SKIP"] and "short name" in lines[0].group(2), (ok, said.getvalue(), got)


@check
def a_program_with_no_sys_argv_gets_a_log_too():
    """(review #14) Python started from another program can have an empty sys.argv, or none yet: the guard starts all the same, its
    log is test-guard-python.log, and a refusal has its line"""
    got = []
    for argv in ("sys.argv = []", "del sys.argv"):
        with world() as w:
            code, out, err = w.run(BARE + argv + """
import testguard
print(os.path.basename(testguard.start()))
try:
    open(GTA / "new.txt", "w")
except PermissionError:
    print(len(testguard.lines()))""", w.bare())
            got.append((code, out.split(), err[-200:]))
    return all(x[:2] == (0, ["test-guard-python.log", "1"]) for x in got), got


@check
def a_run_reads_only_its_own_lines_and_never_empties_a_log():
    """a log from earlier today keeps its lines (another run may be writing it), and they don't fail a run that begins later;
    one nobody wrote to for a day is begun again; a log that went away in the middle is not a clean run"""
    with world() as w:
        log = w.free / "gta-clipper-tests" / "test-guard-c.log"
        log.parent.mkdir()
        env = w.bare()
        ask = BARE + "import testguard; testguard.start(); print(len(testguard.lines()), testguard.clean(say=lambda m: None))"
        log.write_text("an earlier run's line\n", encoding="utf-8")
        today = w.run(ask, env)[1]
        day_ago = log.stat().st_mtime - testguard.OLD_LOG_S - 60
        os.utime(log, (day_ago, day_ago))
        later = w.run(ask, env)[1]
        gone = w.run(BARE + "import testguard; log = testguard.start(); Path(log).unlink(); print(testguard.clean())", env)[1]
        never = w.run(BARE + "import testguard; print(testguard.clean())", env)[1]
    return (today, later) == ("1 True", "0 True") and gone.endswith("False") and "its log is gone" in gone and (
        never.endswith("False") and "never switched on" in never), (today, later, gone, never)


@check
def a_refusal_that_couldnt_be_noted_is_noted_the_next_time():
    """(review #9a) while the log can't be written the operation is still stopped, and the same one tried again later gets its
    line: it isn't taken for one that the log has already"""
    with world() as w:
        code, out, err = w.run("""
import testguard
def write():
    try:
        open(GTA / "new.txt", "w").close()
        return "it wrote"
    except OSError as e:
        return type(e).__name__
log, testguard.State.log = testguard.State.log, str(FREE / "nowhere" / "guard.log")
first = write()
testguard.State.log = log
print(first, write(), write())""")
        same, lines = w.files() == w.before, w.refused()
    return (code, out) == (0, "FileNotFoundError PermissionError PermissionError") and same and len(lines) == 1, (code, out, err[-300:], lines)


@check
def a_log_in_use_never_looks_old():
    """(review #9b) a log last written 23 hours ago is a new one once a run begins on it, or a program of a run starts:
    opening it changes no time on Windows, so an hour later another program took it for an old one and began it again, and
    what the run was refused was gone. Its lines stay"""
    with world() as w:
        log = w.free / "gta-clipper-tests" / "test-guard-c.log"
        log.parent.mkdir()
        fresh = []
        for path, code, env in ((log, BARE + "import testguard; testguard.start()", w.bare()), (w.log, "pass", w.env())):
            path.write_text("an earlier line\n", encoding="utf-8")
            then = path.stat().st_mtime - testguard.OLD_LOG_S + 3600
            os.utime(path, (then, then))
            got = w.run(code, env)
            fresh.append((got[0], path.stat().st_mtime - then > 3600, path.read_text(encoding="utf-8")))
    return fresh == [(0, True, "an earlier line\n")] * 2, fresh


@check
def a_log_that_lost_lines_is_not_clean():
    """(review #9b) a log with fewer lines at the end of a run than at its beginning was begun again by someone: what this run
    was refused may have been in it, so the run isn't clean, and says so"""
    with world() as w:
        log = w.free / "gta-clipper-tests" / "test-guard-c.log"
        log.parent.mkdir()
        got = []
        for left in ("one\ntwo\n", "one\n", ""):
            log.write_text("one\ntwo\n", encoding="utf-8")
            got.append(w.run(BARE + f"import testguard; log = testguard.start(); Path(log).write_text({left!r})\nprint(testguard.clean())",
                             w.bare())[1])
    return got[0] == "True" and all(x.endswith("False") and "fewer lines" in x for x in got[1:]), got


@check
def a_program_that_names_another_log_isnt_started():
    """(review #9c) its refusals would be in a log that this run never reads, so a Python program, or a shell, whose environment has
    another GTA_TEST_GUARD than this run's isn't started; the same log written another way is the same log"""
    with world() as w:
        code, out, err = w.run(TRY + START + """
other_log = str(FREE / "other.log")
tried("a program", lambda: start(GTA_TEST_GUARD=other_log))
tried("a shell", lambda: subprocess.run("echo hi", shell=True, env=dict(os.environ, GTA_TEST_GUARD=other_log), capture_output=True))
ok = os.environ["GTA_TEST_GUARD"]
start(GTA_TEST_GUARD=ok.upper().replace(chr(92), "/") if os.name == "nt" else ok)
print("the same log runs:", (FREE / "ok.txt").is_file(), "another was made:", os.path.exists(other_log))
""" + SAY)
        good, got = nothing_went_through(out) if code == 0 else (False, err)
        lines = w.refused()
    return (good and "the same log runs: True another was made: False" in out and len(lines) == 2
            and all("names another log" in x for x in lines)), (got, out[:200], lines)


@check
def a_real_folder_refused_in_a_made_up_check_is_an_error():
    """(review #9c) the programs of these checks have a log of their own, so a refusal about a real folder in it would be in no
    run's log: World.run raises when it finds one, and the check fails. (Here only the line is written, nothing is tried)"""
    with world() as w:
        try:
            w.run("import testguard; testguard.note('write', r'C:\\AI\\gta\\x.txt')")
        except AssertionError as e:
            return "a real folder" in str(e) and "refused write" in str(e), str(e)
    return False, "it said nothing"


DEC_15 = TRY + """
from datetime import date
import bank, day_scan, index, launch, scout
index.LIBRARY, bank.BANK, scout.ROOT, day_scan.ROOT = GTA / "library", GTA / "bank", GTA, GTA
indexed = []
# (stand-ins for what needs the recordings, the card or Ollama: were the guard broken, this writes in the temp folder at most)
bank.nohud_since = lambda *a, **k: [{"stem": "REC", "path": FREE / "REC.webm", "recorded": "2026-12-15", "duration_s": 60.0}]
launch.preflight = lambda *a, **k: None
launch.choose_profile = lambda *a, **k: {"mode": "hud", "profile": "gta6", "why": ""}
bank.index_layouts = lambda *a, **k: indexed.append(1) or index.write_json(index.LIBRARY / "REC" / "index.json", {"new": 1}) or ({}, "hud", {}, "gta6")
quiet = lambda *a, **k: None
tried("bank.py's re-index", lambda: bank.reindex_nohud(date(2026, 12, 1), log=quiet, every_mode=True))
tried("the scout", lambda: scout.run([], scout.ROOT / "review" / "today" / "scout", hear=quiet, log=quiet))
tried("a day's scan", lambda: day_scan.write_json(day_scan.day_dir("2026-12-15") / "scan.json", {}))
tried("an index", lambda: index.write_json(index.LIBRARY / "REC" / "index.json", {"new": 1}))
print("indexed:", len(indexed))
""" + SAY


@check
def the_dec_15_case_is_refused_before_any_file_changes():
    """(i) Dec 15: a check reached bank.py's real re-index, at its default folders. Here the defaults (index.LIBRARY, bank.BANK,
    and scout.ROOT, day_scan.ROOT) are a made-up protected folder, and nothing is handed over: bank.reindex_nohud stops at its
    first write (the copies it makes first), so no recording is indexed; the scout and day_scan stop at theirs; not a byte or
    a time changes. The same program on a made-up folder that isn't protected does all the damage, so it is the guard that
    stops it. The real defaults of the programs are all inside a folder the guard protects"""
    with world() as w:
        code, out, err = w.run(DEC_15)
        good, got = nothing_went_through(out) if code == 0 else (False, err)
        same, lines = w.files() == w.before, w.refused()
        first, only_here = lines[0] if lines else "", all(str(w.gta) in x for x in lines)
        with world() as other:
            _, loose, why = other.run(DEC_15, env=other.bare())
            hurt = "indexed: 1" in loose and json.loads(loose.splitlines()[-1])["through"] == got["tried"] and (
                json.loads((other.gta / "library" / "REC" / "index.json").read_text(encoding="utf-8")) == {"new": 1})
        real = w.run("""
import backup, bank, calibrate, clip, cut_pack, day_scan, explainer, facts, footage_short, heavy, import_ps5, index, launch
import make_short, meme_marked, meme_short, picker, scout, selftest, speech, tag_media, testguard, vlm
places = [index.LIBRARY, bank.BANK, calibrate.CALIB_ROOT, clip.DEFAULT_OUT, cut_pack.ROOT, day_scan.ROOT, day_scan.INPUT, explainer.ROOT,
          facts.BACKUPS, footage_short.SHORTS_DIR, heavy.LOCK, import_ps5.ROOT, import_ps5.RECORD, launch.INPUT, launch.SHORTS_DIR,
          make_short.GTA_ROOT, make_short.SHORTS_DIR, make_short.LIBRARY, make_short.BANK_FILE, make_short.REVIEW_ROOT,
          meme_marked.MARKED_DIR, meme_marked.MARKS_FILE, meme_short.ROOT, meme_short.SHORTS, meme_short.BANK, picker.USED_LOG, scout.ROOT,
          speech.MODEL_DIR, tag_media.MEDIA_ROOT, vlm.DEFAULT_CACHE, backup.LOCAL, backup.destination()[0]]
print(len(places), [str(p) for p in places if not testguard.protected(p)],
      [str(p) for p in (selftest.TEST_DIR, selftest.OUT_ROOT) if testguard.protected(p)])""", env=w.env(GTA_HEAVY_LOCK=None))
    return (good and same and "indexed: 0" in out and "refused mkdir" in first and "backups" in first and only_here and hurt
            and real[:2] == (0, "32 [] []")), (got, same, first, only_here, (loose + why)[-300:], real)


def main():
    ok = testkit.run(CHECKS)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
