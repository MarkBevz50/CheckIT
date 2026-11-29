r"""E1.8: explain how the VAT normalization changed the risk of control tenders (replay, no network, no real LLM cost).

    back-end\.venv\Scripts\python.exe eval/explain_vat_effect.py [--snapshot 2026-11-29] [C02,C07,C08]

Runs the control tenders twice on the same snapshot: with the VAT basis (the code as it is) and with the pre-E1.8
comparison (tender prices compared as they are, `price_with_vat` switched off), and prints per item: the tender price
(and with VAT), the market median, the number of observations, the deviation and the level, plus the aggregate.
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "eval"))

from quality.runner import prepare_environment  # noqa: E402


def collect(runner, capture, tenders):
    with capture:
        runs = runner.run_control(capture, tenders, log=lambda *a, **k: None)
    return {run["id"]: (run["risk"] or {}) for run in runs}


def report_variant(label, results, tenders):
    for tender in tenders:
        risk = results.get(tender) or {}
        breakdown = risk.get("breakdown") or {}
        aggregate = breakdown.get("aggregate_risk") or {}
        print(f"=== {tender} [{label}] score {risk.get('risk_score')} ({risk.get('risk_level')}), price score {risk.get('price_risk_score')}; "
              f"aggregate: {aggregate.get('path')} {aggregate.get('risk_level')} deviation {aggregate.get('deviation_pct')} "
              f"coverage {aggregate.get('coverage_pct')}")
        for d in breakdown.get("price_deviations", []):
            if d.get("risk_level") == "excluded":
                continue
            print(f"    {' '.join(str(d.get('item_name')).split())[:38]:38} tender {d.get('tender_price')} -> {d.get('tender_price_with_vat')} "
                  f"market {d.get('median_market_price')} obs {d.get('observations')} dev {d.get('deviation_pct')} {d.get('risk_level')}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("tenders", nargs="?", default="C02,C07,C08")
    parser.add_argument("--snapshot", default=None)
    parser.add_argument("--variant", choices=("vat", "before"), help="internal: one variant per process (the evaluation database is reset)")
    args = parser.parse_args(argv)
    if sys.stdout.encoding != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")

    if args.variant is None:  # one process per variant: the application is imported once per process
        import subprocess

        for variant in ("before", "vat"):
            cmd = [sys.executable, __file__, args.tenders, "--variant", variant] + (["--snapshot", args.snapshot] if args.snapshot else [])
            done = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
            print(chr(10).join(line for line in done.stdout.splitlines() if line.startswith(("===", "    "))))
            if done.returncode:
                print(done.stderr[-800:], file=sys.stderr)
                return done.returncode
        return 0

    url = prepare_environment()
    from quality import runner
    from quality.capture import Capture
    from quality.snapshot import Snapshot

    from app.services import risk_analyzer

    snapshot = Snapshot(args.snapshot or Snapshot.latest())
    tenders = [t.strip() for t in args.tenders.split(",")]
    if args.variant == "before":  # the comparison before E1.8: tender prices as they are
        risk_analyzer.price_with_vat = lambda price, item, rate=0.2: (price, "unknown", False)
    runner.reset_database(url)
    report_variant("before E1.8" if args.variant == "before" else "with VAT basis",
                   collect(runner, Capture(snapshot, "replay", "replay", 1.0), tenders), tenders)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
