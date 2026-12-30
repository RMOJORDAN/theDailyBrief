"""Run the existing scheduled production flow without a visible console."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
from pathlib import Path
import traceback


def main() -> int:
    out = Path(__file__).resolve().parent / "out"
    out.mkdir(parents=True, exist_ok=True)
    with (out / "produce.log").open("a", encoding="utf-8", buffering=1) as log:
        with redirect_stdout(log), redirect_stderr(log):
            print(f"===== {datetime.now().astimezone().isoformat()}")
            try:
                import brief
                brief.produce(brief.today())
                return 0
            except SystemExit as exc:
                print(f"Production stopped: {exc}")
                return exc.code if isinstance(exc.code, int) else 1
            except Exception:
                traceback.print_exc()
                return 1


if __name__ == "__main__":
    raise SystemExit(main())
