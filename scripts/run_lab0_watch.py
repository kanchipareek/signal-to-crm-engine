"""Lab0 watch: check job boards for oracle implementation signals and print them.

  python scripts/run_lab0_watch.py                         # live, config/lab0_boards.csv
  python scripts/run_lab0_watch.py --demo                  # offline, made-up sample boards
  python scripts/run_lab0_watch.py --csv leads/lab0.csv    # also save a csv

It only reports for now. It doesn't write to the signals table or send
anything to n8n/hubspot (that's the next step, see the readme).
"""
import argparse
import csv
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.fetch import FetchError
from src.lab0 import classify_board, load_rule
from src.lab0_fetch import fetch_with_text, load_fixture

DEMO_DIR = ROOT / "tests" / "fixtures" / "lab0"
ORDER = {"high": 0, "medium": 1}


def load_boards(path):
    with open(path, encoding="utf-8") as fh:
        rows = [r for r in csv.DictReader(fh)
                if r.get("name") and not r["name"].startswith("#") and (r.get("board_token") or "").strip()]
    return rows


def run(boards, get_postings, rule, pause=0.0):
    """[(board row, signal)] for every board. get_postings(source, token) -> postings."""
    results = []
    for row in boards:
        source, token = row["source"].strip(), row["board_token"].strip()
        try:
            postings = get_postings(source, token)
        except (FetchError, OSError) as exc:
            print(f"  ! {row['name']}: {exc}")
            continue
        for s in classify_board(postings, row.get("kind", ""), rule):
            results.append((row, s))
        time.sleep(pause)
    results.sort(key=lambda r: (r[1]["label"] != "hit", ORDER.get(r[1]["priority"], 2), r[0]["name"]))
    return results


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--boards", default=str(ROOT / "config" / "lab0_boards.csv"))
    ap.add_argument("--demo", action="store_true", help="offline run on the made-up sample boards")
    ap.add_argument("--csv", help="also save the signals to this csv")
    args = ap.parse_args(argv)

    rule = load_rule()
    if args.demo:
        boards = load_boards(DEMO_DIR / "boards.csv")
        results = run(boards, lambda s, t: load_fixture(DEMO_DIR, s, t), rule)
    else:
        boards = load_boards(args.boards)
        if not boards:
            print(f"no boards in {args.boards} yet. add rows, or try --demo.")
            return []
        results = run(boards, fetch_with_text, rule, pause=0.5)

    print(f"checked {len(boards)} boards, {len(results)} signals\n")
    for row, s in results:
        print(f"[{s['label']}/{s['priority']}] {s['signal']:18} {row['name']}: {s['title']}")
        print(f"    matched: {', '.join(s['matched'])}")
        if s["snippet"]:
            print(f"    says: \"{s['snippet']}\"")
        if s["source_url"]:
            print(f"    {s['source_url']}")

    if args.csv:
        Path(args.csv).parent.mkdir(parents=True, exist_ok=True)
        with open(args.csv, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["company", "domain", "kind", "signal", "label", "priority", "title", "matched", "snippet", "url"])
            for row, s in results:
                w.writerow([row["name"], row.get("domain", ""), row.get("kind", ""), s["signal"], s["label"],
                            s["priority"], s["title"], "; ".join(s["matched"]), s["snippet"], s["source_url"]])
        print(f"\nsaved {args.csv}")
    return results


if __name__ == "__main__":
    main()
