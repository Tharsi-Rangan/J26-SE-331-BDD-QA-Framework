"""Capture the real persisted UI without inference, edits or human decisions."""
import argparse
import asyncio
import json
from pathlib import Path

from c1_requirement_quality.demo_workflow import DemoSession
from c1_requirement_quality.tui import C1App, QualitySummaryScreen


async def capture(session, out):
    before = session.current.read_bytes(), session.source.read_bytes()
    for width, height in ((120, 40), (100, 30), (80, 24)):
        app = C1App(session=DemoSession(session.workspace))
        async with app.run_test(size=(width, height)) as pilot:
            await pilot.pause()
            await app.workers.wait_for_complete()
            app.save_screenshot(filename=f"actual-review-{width}x{height}.svg", path=str(out))
            app.push_screen(QualitySummaryScreen(session))
            await pilot.pause()
            await app.workers.wait_for_complete()
            await pilot.pause()
            app.save_screenshot(filename=f"actual-summary-{width}x{height}.svg", path=str(out))
    assert (session.current.read_bytes(), session.source.read_bytes()) == before
    print(json.dumps({"actual_persisted_session": True, "inference_replayed": False,
                      "source_unchanged": True, "snapshot_unchanged": True, "captures": 6}))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--session", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    asyncio.run(capture(DemoSession(args.session), args.out))


if __name__ == "__main__":
    main()
