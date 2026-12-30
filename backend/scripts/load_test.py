"""T-22: 100 users search while a 30,000 row feed is imported. Goal: 95% of the answers in less than 500 ms.

Run it against its own database whose name ends in _load. It is EMPTIED first.

    DATABASE_URL=postgresql+psycopg://shopsherpa:shopsherpa@localhost:5432/shopsherpa_load python -m scripts.load_test
"""
import argparse
import asyncio
import os
import subprocess
import sys
import time
from datetime import timedelta

import httpx
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.permissions import SYSTEM
from app.db.session import SessionLocal, set_scope
from app.models import Merchant, Offer
from app.services import feed_service
from app.utils.time import utcnow
from scripts import seed

PORT = 8099
PAUSE = 4
QUERIES = [{"category": "mixer_grinder", "deliver_to": "411038", "attributes": [{"name": "power_w", "value": 750}]},
           {"category": "electric_kettle", "deliver_to": "411038", "max_landed_cost": 2000},
           {"keywords": ["Dhwani"], "deliver_to": "411038"}, {"category": "backpack", "deliver_to": "411001"}]


def feed_file(rows: int, minutes: int, price: int) -> bytes:
    """A price list of a big shop with many categories; the products have different names and models."""
    when = (utcnow() + timedelta(seconds=minutes)).isoformat()
    lines = ["sku,title,category,variant,price,stock,updated_at,brand,model,screen_in"]
    lines += [f"L-{i},Orbit {i} inch line {i * 7} Television,Television,Black,{price + i % 900},{i % 50},{when},Orbit,OT{i},{20 + i % 60}"
              for i in range(rows)]
    return "\n".join(lines).encode()


def import_feed(rows: int, minutes: int, price: int, queue: bool = False) -> float:
    """queue=True: only put the import into the job table. The web server then does it by itself."""
    started = time.perf_counter()
    with SessionLocal() as db:
        set_scope(db, system=True)
        merchant = db.scalar(select(Merchant).where(Merchant.display_name == "Deccan Appliances"))
        feed = feed_service.upload(db, merchant, "Load test", "load.csv", feed_file(rows, minutes, price))
        feed_service.save_mapping(db, feed, {c: c for c in feed.columns if c != "screen_in"} | {"attr:screen_in": "screen_in"})
        if queue:
            feed_service.run(db, feed, merchant, "test", SYSTEM)
            job = feed_service.enqueue(db, feed, "publish", False)
            db.commit()
            while job.status not in ("done", "failed"):
                time.sleep(1)
                db.refresh(job)
                db.commit()
            print(f"  job in the web server: {job.status}")
            return time.perf_counter() - started
        run = feed_service.run(db, feed, merchant, "publish", SYSTEM, tested=True)
        print(f"  feed: {run.message}")
        db.commit()
    return time.perf_counter() - started


async def users(count: int, seconds: int) -> list[float]:
    times: list[float] = []
    limits = httpx.Limits(max_connections=count, max_keepalive_connections=count)
    async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{PORT}/api/v1", timeout=30, limits=limits, trust_env=False) as client:
        end = time.perf_counter() + seconds

        async def one(n: int) -> None:
            await asyncio.sleep(n / count * PAUSE)  # real people do not all start at the same moment
            while time.perf_counter() < end:
                started = time.perf_counter()
                r = await client.post("/search", json={"filters": QUERIES[n % len(QUERIES)]})
                r.raise_for_status()
                times.append((time.perf_counter() - started) * 1000)
                await asyncio.sleep(PAUSE)  # a person reads the results before searching again
        await asyncio.gather(*(one(n) for n in range(count)))
    return sorted(times)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--rows", type=int, default=30_000)
    parser.add_argument("--users", type=int, default=100)
    parser.add_argument("--seconds", type=int, default=40)
    parser.add_argument("--only-import", action="store_true", help="used by the test itself: the second import")
    parser.add_argument("--web", type=int, default=1, help="number of web processes; dev.sh starts one")
    parser.add_argument("--in-web", action="store_true", help="the web server also does the import (RUN_JOBS_IN_WEB=true)")
    args = parser.parse_args()
    if not get_settings().database_url.split("?")[0].endswith("_load"):
        sys.exit("Use a database whose name ends in _load, because it is emptied")
    if args.only_import:
        import_feed(args.rows, 1, 9100, queue=args.in_web)
        return
    with SessionLocal() as db:
        set_scope(db, system=True)
        seed.reset(db)
        seed.create_all(db)
        db.commit()
    print(f"First import of {args.rows:,} rows: {import_feed(args.rows, 0, 9000):.0f} s")
    with SessionLocal() as db:
        set_scope(db, system=True)
        print(f"Offers in the database: {db.scalar(select(func.count()).select_from(Offer)):,}")
    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(PORT), "--workers", str(args.web),
         "--log-level", "warning",         "--timeout-keep-alive", "60"],
        env={**os.environ, "REQUESTS_PER_MINUTE": "1000000", "RUN_JOBS_IN_WEB": str(args.in_web)}, stderr=subprocess.DEVNULL)
    try:
        time.sleep(6)
        asyncio.run(users(args.users, 10))  # warm up: a website that is already running, like in real life
        quiet = asyncio.run(users(args.users, 20))
        print(f"Without an import: {len(quiet)} searches, 95% in {quiet[int(len(quiet) * 0.95)]:.0f} ms")
        started = time.perf_counter()
        worker = subprocess.Popen([sys.executable, "-m", "scripts.load_test", "--only-import", "--rows", str(args.rows),
                                   *(["--in-web"] if args.in_web else [])])
        times = asyncio.run(users(args.users, args.seconds))
        still_running = worker.poll() is None
        worker.wait()
        took = time.perf_counter() - started
    finally:
        server.terminate()
    p95 = times[int(len(times) * 0.95)]
    print(f"{args.users} users, {len(times):,} searches during an import of {args.rows:,} rows ({took:.0f} s, "
          f"{'still running at the end' if still_running else 'finished earlier'})")
    print(f"Half of the answers in {times[len(times) // 2]:.0f} ms, 95% in {p95:.0f} ms, slowest {times[-1]:.0f} ms")
    print("Goal of T-22 (95% below 500 ms):", "REACHED" if p95 < 500 else "NOT REACHED")


if __name__ == "__main__":
    main()
