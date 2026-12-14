"""Ledger CLI (run from the repository root):

  python -m costguard status
  python -m costguard authorize <envelope> --note "approved by <who> in chat on <date>"
  python -m costguard revoke <envelope>
  python -m costguard recover [--force]
  python -m costguard report <run_id> [--output-csv output.csv] [--out code/evaluation/usage_report.md]

`authorize` is the only way to allow paid calls against an envelope. Do it only after explicit approval.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from costguard import open_ledger  # noqa: E402
from costguard.report import render  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(prog="costguard")
    ap.add_argument("--ledger", type=Path)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    a = sub.add_parser("authorize"); a.add_argument("envelope"); a.add_argument("--note", required=True)
    r = sub.add_parser("revoke"); r.add_argument("envelope")
    rc = sub.add_parser("recover"); rc.add_argument("--force", action="store_true")
    rp = sub.add_parser("report"); rp.add_argument("run_id"); rp.add_argument("--output-csv", type=Path); rp.add_argument("--out", type=Path)
    args = ap.parse_args()
    led = open_ledger(args.ledger)
    if args.cmd == "status":
        print(json.dumps(led.status(), indent=1))
    elif args.cmd == "authorize":
        led.authorize(args.envelope, args.note); print(f"authorized {args.envelope}")
    elif args.cmd == "revoke":
        led.revoke(args.envelope); print(f"revoked {args.envelope}")
    elif args.cmd == "recover":
        print("orphaned call ids:", led.recover(force=args.force))
    elif args.cmd == "report":
        traces = Path(__file__).resolve().parents[1] / "runs" / args.run_id / "traces"
        text = render(led, args.run_id, args.output_csv, trace_dir=traces)
        if args.out:
            args.out.write_text(text, encoding="utf-8", newline="\n"); print(f"wrote {args.out}")
        else:
            print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
