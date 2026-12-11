"""Launch MIB Studio. Optional arguments: MIB paths or a .mibstudio.json project."""

import sys


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--self-test":
        from mibstudio.selftest import run_self_test

        return run_self_test(sys.argv[2] if len(sys.argv) > 2 else "self-test.json")
    from mibstudio.ui import main as launch

    return launch()


if __name__ == "__main__":
    raise SystemExit(main())
