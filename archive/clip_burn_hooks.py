"""ARCHIVED, not run: clip.py's --burn-hooks mode and the hooks.txt it wrote after every run, moved verbatim out of
clip.py on Nov 29, 2026 (docs/archive.md). The burner itself is archive/hooks_burner.py (the old hooks.py). These are
clip.py's lines at commit 505fd65, the last commit where they ran with their checks (archive/tests/hooktest.py). They
use clip.py's own globals (fail, pick_encoder), so this file does not run on its own: to bring --burn-hooks back,
check clip.py and hooks.py out of 505fd65.
"""


# --- clip.py lines 26-27 at 505fd65 ---
Each run also writes hooks.txt; --burn-hooks puts the hooks typed there on the finished clips, with a cold open and a zoom
where a peak is typed (hooks.py). It runs no detection and picks nothing.


# --- clip.py lines 35-36 at 505fd65 ---
        python clip.py --burn-hooks <run folder> [--hook-style box|shadow|outline] [--hook-duration S|full]
                       [--no-cold-open] [--no-zoom]


# --- clip.py lines 56-56 at 505fd65 ---
import hooks


# --- clip.py lines 1197-1222 at 505fd65 ---
def burn_hooks(args):
    """--burn-hooks: everything is in hooks.py; this only finds the tools it shares with a normal run."""
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        fail("ffmpeg/ffprobe not found on PATH (install: winget install Gyan.FFmpeg)")
    encoder, enc_args = pick_encoder(ffmpeg)
    try:
        hooks.burn_run(args.burn_hooks, ffmpeg, ffprobe, encoder, enc_args, args.hook_style, args.hook_duration,
                       not args.no_cold_open, not args.no_zoom)
    except hooks.HookError as e:
        fail(str(e))


def hook_duration(value):
    """--hook-duration: seconds above 0, or "full", which is the whole clip however long it is."""
    if value.lower() == "full":
        return math.inf
    try:
        seconds = float(value)
    except ValueError:
        seconds = 0.0
    if not 0 < seconds < math.inf:
        raise argparse.ArgumentTypeError('give a number of seconds above 0, or "full"')
    return seconds


# --- clip.py lines 1227-1237 at 505fd65 ---
    ap.add_argument("--burn-hooks", type=Path, metavar="RUN_FOLDER",
                    help="put the hooks typed in the folder's hooks.txt on its finished clips, and mix in any "
                         "clip_NN_vo.m4a or .wav: writes clip_NN_final.mp4, no detection (give no video)")
    ap.add_argument("--hook-style", choices=tuple(hooks.STYLES), default=hooks.DEFAULT_STYLE,
                    help=f"--burn-hooks: banner look (default {hooks.DEFAULT_STYLE}). box: white rounded box, black text. "
                         "shadow: bold white, drop shadow. outline: white Impact, black outline")
    ap.add_argument("--hook-duration", type=hook_duration, default=hooks.DEFAULT_SECONDS, metavar="SECONDS|full",
                    help=f"--burn-hooks: how long the banner stays (default {hooks.DEFAULT_SECONDS:g}); full is the whole clip")
    ap.add_argument("--no-cold-open", action="store_true",
                    help="--burn-hooks: ignore the peaks typed in hooks.txt for the cold open")
    ap.add_argument("--no-zoom", action="store_true", help="--burn-hooks: ignore the peaks typed in hooks.txt for the zoom")


# --- clip.py lines 1267-1274 at 505fd65 ---
    if args.burn_hooks:
        if args.video:
            fail("give a video or --burn-hooks, not both")
        burn_hooks(args)
        return
    if (args.hook_style != hooks.DEFAULT_STYLE or args.hook_duration != hooks.DEFAULT_SECONDS or args.no_cold_open
            or args.no_zoom):
        fail("--hook-style, --hook-duration, --no-cold-open and --no-zoom only apply with --burn-hooks")


# --- clip.py lines 1519-1519 at 505fd65 ---
    hooks.write_hooks_txt(run_dir, clips)


# --- clip.py lines 1522-1522 at 505fd65 ---
    print(f"Hooks: type them in {run_dir / hooks.HOOKS_FILE}, then run clip.py --burn-hooks \"{run_dir}\"")
