# From a script to a checked preview (Dec 22; PowerShell, in the repo)

1. `.\.venv-tts\Scripts\python.exe make_short.py script.json --preview C:\AI\gta\review\<day>\<name>` renders it with unconfirmed facts and unapproved seconds pretended, in memory only. `needs.json` there lists what you would have to confirm and approve. `bank.py posted` always refuses a preview.
2. Every render is NOT READY for a blurred band, black bars, the red "wasted" screen or an almost black first picture. A script may let one through: `"stop_override": {"stop": "bars", "why": "your reason"}`. Finished Shorts: `stops.py FOLDER ...`; old scripts: `stops.py --examples`.
3. `WARNING: REPEATS ...`: the same seconds or idea as an example, a posted topic or used footage. It never stops a Short.
4. The preview's `check\check.md` is for a checker who hasn't seen how it was made; for any finished Short: `checkpack.py FOLDER`. They answer in `verdict.md`.
