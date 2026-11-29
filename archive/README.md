# archive/

Code that no live path runs any more, kept for the record. Nothing here is imported, run or tested. It was moved out
on Nov 29, 2026; [docs/archive.md](../docs/archive.md) says what each file was, how it was found dead and which checks
went with it.

Every file is exactly as it was at commit `505fd65`, the last commit where all of it ran and its checks passed. To use
any of it again, check the originals out of that commit (`git checkout 505fd65 -- launch.py hooks.py clip.py ...`),
not these copies: the extracted parts use globals of the files they came from.

- `launch_engines_v1_v3.py`: /launch's render engines v1, v2 and v3 (launch.py's v4 is the only engine left)
- `edit2.py`: edit engine v2, the story layer (PR 26), used only by engine v2
- `hooks_burner.py`: the old hooks.py whole: clip.py --burn-hooks (banners, cold opens, zooms, voiceovers)
- `clip_burn_hooks.py`: clip.py's --burn-hooks flags and the hooks.txt it wrote after every run
- `make_review.py`, `make_rating_page.py`: the review and blind-rating pages of the October GTA V clipper (the held-out
  test's ratings they collected are in `eval/ratings/`)
- `tests/`: the retired checks (`retired_checks.py`), and `hooktest.py` and `storytest.py` whole
