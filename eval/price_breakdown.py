r"""Per control tender: how the price part of the risk was made (replay, no network, no real LLM cost).

    back-end\.venv\Scripts\python.exe eval/price_breakdown.py [--snapshot 2026-11-29] [C01,C02]

Prints, per tender: the overall level and score, the aggregate (path, level, deviation, coverage), the counts of the
per-item levels (high, medium, low, below market, incomparable by reason, insufficient data, without price) and the
alarm class by the criterion of the metrics. Used for the before/after tables of E1.8 and E1.16: run it on two
versions of the code (for example a worktree of an older branch) and compare.
"""

import argparse
import collections
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "eval"))

from quality.runner import prepare_environment  # noqa: E402


def level_counts(deviations):
    counts = collections.Counter()
    for d in deviations:
        level = d.get("risk_level")
        if d.get("below_market"):
            counts["below_market"] += 1
        elif level == "incomparable":
            counts["incomparable:" + str(d.get("excluded_reason"))] += 1
        elif level in ("excluded", "unknown"):
            counts["no_price"] += 1
        else:
            counts[level] += 1
    return dict(sorted(counts.items()))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("tenders", nargs="?", default=None)
    parser.add_argument("--snapshot", default=None)
    args = parser.parse_args(argv)
    if sys.stdout.encoding != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")

    url = prepare_environment()
    from quality import metrics, runner
    from quality.capture import Capture
    from quality.snapshot import Snapshot

    snapshot = Snapshot(args.snapshot or Snapshot.latest())
    selected = [t.strip() for t in args.tenders.split(",")] if args.tenders else None
    runner.reset_database(url)
    capture = Capture(snapshot, "replay", "replay", 1.0)
    with capture:
        runs = runner.run_control(capture, selected, log=lambda *a, **k: None)

    offers = collections.Counter()
    for run in runs:
        risk = run["risk"] or {}
        breakdown = risk.get("breakdown") or {}
        aggregate = breakdown.get("aggregate_risk") or {}
        alarm = metrics.assess_alarm(risk, run["items"]) if risk else {}
        for d in breakdown.get("price_deviations", []):
            for o in d.get("observations_detail") or []:
                offers[(o["status"], o["pack_source"] or "-", "converted" if o["factor"] not in (None, 1.0) else "as-is")] += 1
        print(f"{run['id']}: {risk.get('risk_level')} {risk.get('risk_score')} | aggregate {aggregate.get('path')} "
              f"{aggregate.get('risk_level')} dev {aggregate.get('deviation_pct')} coverage {aggregate.get('coverage_pct')} "
              f"excluded {aggregate.get('items_excluded')} | items {level_counts(breakdown.get('price_deviations', []))} | "
              f"alarm {alarm.get('class')} {alarm.get('why_unsupported')}")
    if offers:
        print("offers by (status, source of the size, conversion):", dict(sorted(offers.items())))
    items = [item for run in runs for item in run["items"]]
    codes = collections.Counter((item.get("unit_code") or "none", item.get("unit_name")) for item in items)
    print("unit codes of the items:", dict(sorted(codes.items(), key=lambda kv: -kv[1])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
