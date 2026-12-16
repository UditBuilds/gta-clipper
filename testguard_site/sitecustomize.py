"""Python imports this before a program's first line when this folder is on its PYTHONPATH, which only the test guard does
(testguard.start): so every Python program a test starts has the guard too, clip.py and "python -c" as well. If the guard
can't be switched on, the program stops here: Python itself would print a note and go on without it."""
import os
import sys

if os.environ.get("GTA_TEST_GUARD"):
    try:
        repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        sys.path.append(repo)
        try:
            import testguard
        finally:
            sys.path.remove(repo)
        testguard.start()
    except BaseException as e:
        sys.stderr.write(f"ERROR: the test guard didn't start ({type(e).__name__}: {e}), so this program doesn't run\n")
        sys.stderr.flush()
        os._exit(97)
