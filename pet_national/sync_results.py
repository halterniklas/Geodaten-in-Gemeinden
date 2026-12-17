#!/usr/bin/env python3
"""Companion to run_national.py: after each exported canton, copy its small result files into the repo and commit/push.

Per canton with status "exported": products/summary_<kt>.json and validation_<kt>.json (if any) ->
results/landeslauf_2026-12/; status.json (without long lists) -> results/landeslauf_2026-12/status.json;
table of all cantons -> results/landeslauf_2026-12/STATUS.md. Map files stay local in pet_national/export/<kt>/
(ignored by git). Loops until status "_run" has "finished" or "stopped".
Usage: sync_results.py <root, e.g. /home/user/data/nat2> <branch> [poll seconds]"""
import sys, json, time, shutil, subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
ROOT, BRANCH = Path(sys.argv[1]), sys.argv[2]
POLL = int(sys.argv[3]) if len(sys.argv) > 3 else 120
OUT = REPO / "pet_national/results/landeslauf_2026-12"; OUT.mkdir(parents=True, exist_ok=True)
NAMES = {"zh": "Zürich", "be": "Bern", "lu": "Luzern", "ur": "Uri", "sz": "Schwyz", "ow": "Obwalden", "nw": "Nidwalden",
         "gl": "Glarus", "zg": "Zug", "fr": "Freiburg", "so": "Solothurn", "bs": "Basel-Stadt", "bl": "Basel-Landschaft",
         "sh": "Schaffhausen", "ar": "Appenzell A.Rh.", "ai": "Appenzell I.Rh.", "sg": "St. Gallen", "gr": "Graubünden",
         "ag": "Aargau", "tg": "Thurgau", "ti": "Tessin", "vd": "Waadt", "vs": "Wallis", "ne": "Neuenburg", "ge": "Genf",
         "ju": "Jura"}


def git(*a, check=True):
    return subprocess.run(["git", "-C", str(REPO), *a], check=check, capture_output=True, text=True)


def table(st):
    rows = ["| Kanton | Kacheln | Fläche km² (Maske) | Rechenzeit min | km²/min | PET P50 °C | PET P95 °C | Anteil ≥ 35 °C | Validierung 10 m (R² / MAE / Bias) |",
            "|---|---|---|---|---|---|---|---|---|"]
    for a, s in st.items():
        if a.startswith("_") or not s.get("exported"):
            continue
        sm = s.get("summary") or {}; p = sm.get("pet_pct") or [None] * 5; cs = sm.get("class_share") or {}
        hot = round(cs.get("4", 0) + cs.get("5", 0), 3) if cs else None
        v = s.get("validation_10m"); vt = f"{v['R2']:.2f} / {v['MAE']:.2f} K / {v['bias']:+.2f} K" if v else "–"
        rows.append(f"| {NAMES.get(a, a)} ({a.upper()}) | {s.get('n_tiles')} | {s.get('mask_km2')} | {s.get('compute_min')} | "
                    f"{s.get('km2_per_min')} | {p[2]} | {p[4]} | {hot} | {vt} |")
    return "\n".join(rows)


def sync():
    st = json.load(open(ROOT / "status.json"))
    done = [a for a, s in st.items() if not a.startswith("_") and s.get("exported")]
    for a in done:
        for f in (ROOT / a / "products" / f"summary_{a}.json", ROOT / a / f"validation_{a}.json"):
            if f.exists():
                shutil.copy(f, OUT / f.name)
    slim = {a: {k: v for k, v in s.items() if k not in ("export_files",)} for a, s in st.items()}
    json.dump(slim, open(OUT / "status.json", "w"), indent=1)
    (OUT / "STATUS.md").write_text("# Landeslauf 2026-12: Stand je Kanton\n\nAutomatisch aus `status.json` "
                                   f"(Stand {time.strftime('%Y-%m-%d %H:%M')} UTC). Karten lokal in `pet_national/export/<kürzel>/`.\n\n"
                                   + table(st) + "\n", encoding="utf-8")
    git("add", str(OUT))
    if git("diff", "--cached", "--quiet", check=False).returncode:
        last = done[-1] if done else "-"
        git("commit", "-m", f"Landeslauf 2026-12: results after {last} ({len(done)} cantons exported)\n\n"
            "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\n"
            "Claude-Session: https://claude.ai/code/session_01621kwtMFvvFdjG3Nb9pdQU")
        for k in range(4):
            if git("push", "-u", "origin", BRANCH, check=False).returncode == 0:
                break
            time.sleep(10 * 2 ** k)
    return st.get("_run", {})


if __name__ == "__main__":
    n_prev = -1
    while True:
        try:
            st = json.load(open(ROOT / "status.json"))
            n = sum(1 for a, s in st.items() if not a.startswith("_") and s.get("exported"))
            run = st.get("_run", {})
            if n != n_prev or run:
                run = sync(); n_prev = n
                print(time.strftime("%X"), "synced", n, flush=True)
            if run.get("finished") or run.get("stopped"):
                break
        except Exception as e:
            print(time.strftime("%X"), "sync error", repr(e)[:300], flush=True)
        time.sleep(POLL)
