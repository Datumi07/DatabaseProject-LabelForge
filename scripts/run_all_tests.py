"""Run from any directory. Full mode needs a disposable MySQL server."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true", help="include MySQL/API tests and production build")
    parser.add_argument("--live", type=Path, metavar="ACCOUNTS", help="also check the running demo via Vite (requires --full)")
    parser.add_argument("--race-rounds", type=int, default=20, help="trials per race in full mode")
    args = parser.parse_args()
    if args.race_rounds < 1:
        parser.error("--race-rounds must be positive")
    env = os.environ.copy()
    env.pop("LF_DEMO_ACCOUNTS", None)
    if args.live:
        if not args.full or not args.live.is_file():
            parser.error("--live requires --full and a readable demo accounts file")
        env["LF_DEMO_ACCOUNTS"] = str(args.live.resolve())
    if args.full:
        env["LF_RACE_ROUNDS"] = str(args.race_rounds)
        if not all(env.get(k) for k in ("LF_TEST_HOST", "LF_TEST_USER")):
            parser.error("set LF_TEST_HOST and LF_TEST_USER for a disposable MySQL instance")
    else:
        env.pop("LF_TEST_HOST", None)
        print("QUICK mode excludes MySQL, API integration and the production build.")
    if not args.live:
        print("Live web check excluded. Use --full --live PATH with the running demo.")
    tasks = [
        ("Python", ROOT, [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"]),
        ("Web tests", ROOT / "frontend", ["node", "--experimental-strip-types", "--test", "tests/*.test.ts"]),
    ]
    if args.full:
        tasks.append(("Production build", ROOT / "frontend", ["pnpm", "build"]))
    failures = []
    for name, cwd, command in tasks:
        print(f"\n== {name} ==", flush=True)
        try:
            command[0] = shutil.which(command[0]) or command[0]
            if subprocess.run(command, cwd=cwd, env=env).returncode:
                failures.append(name)
        except OSError as exc:
            print(exc, file=sys.stderr)
            failures.append(name)
    if failures:
        print("Failed stages:", ", ".join(failures), file=sys.stderr)
        return 1
    print("Requested stages completed. See individual suites for skipped cases.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
