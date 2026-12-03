"""Command line: run, list rules, and serve the local review UI."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import List, Optional

from .models import Verdict
from .pipeline import run_package
from .rules.base import load_packs
from .rules.testing import run_pack_tests


def _cmd_run(args: argparse.Namespace) -> int:
    pkg = Path(args.package)
    if not pkg.is_dir():
        print(f"not a folder: {pkg}", file=sys.stderr)
        return 2
    only = [s.strip() for s in args.only.split(",")] if args.only else None
    run = run_package(pkg, Path(args.out), only)
    fails = sum(1 for f in run.store.findings() if f.verdict == Verdict.FAIL)
    alerts = sum(1 for f in run.store.findings() if f.verdict == Verdict.ALERT)
    passed = sum(s.passed for s in run.result.summaries)
    total = len(run.store.findings())
    print(f"{total} findings ({fails} fail, {alerts} alert); {passed} checks passed")
    for name, stats in run.notes["extraction"].items():
        print(f"  {name}: {stats}")
    if run.skipped:
        print(f"  skipped {len(run.skipped)} file type(s) not handled yet")
    print(f"outputs in {Path(args.out).resolve()}")
    return 0


def _cmd_rules(args: argparse.Namespace) -> int:
    bad = 0
    for pack in load_packs():
        line = f"{pack.id:8} stage {pack.stage}  source={pack.source:8} {pack.title}"
        if args.test and pack.tests:
            results = run_pack_tests(pack)
            ok = sum(r.passed for r in results)
            bad += len(results) - ok
            line += f"   tests {ok}/{len(results)}"
        print(line)
    return 1 if bad else 0


def _cmd_serve(args: argparse.Namespace) -> int:
    from .webui.server import serve

    out_dir = Path(args.out)
    if not (out_dir / "findings.json").exists() or not (out_dir / "run_manifest.json").exists():
        print(f"missing findings.json/run_manifest.json in: {out_dir}", file=sys.stderr)
        return 2
    server = serve(out_dir, host=args.host, port=args.port)
    url = f"http://{args.host}:{args.port}/"
    print(f"Serving NHAI DPR review UI at {url}")
    print(f"Output dir: {out_dir.resolve()}")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="nhai-review", description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_run = sub.add_parser("run", help="review a package folder")
    p_run.add_argument("package")
    p_run.add_argument("--out", default="out")
    p_run.add_argument("--only", help="comma separated rule ids, e.g. SCH-01,XLS-01")
    p_run.set_defaults(func=_cmd_run)
    p_rules = sub.add_parser("rules", help="list rule packs")
    p_rules.add_argument("--test", action="store_true", help="run each pack's embedded tests")
    p_rules.set_defaults(func=_cmd_rules)
    p_serve = sub.add_parser("serve", help="serve the local review UI for an output folder")
    p_serve.add_argument("--out", default="out", help="output folder with findings.json")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8787)
    p_serve.set_defaults(func=_cmd_serve)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
