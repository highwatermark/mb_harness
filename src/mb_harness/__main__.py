"""Allow `python -m mb_harness ...` invocation."""
from mb_harness.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
