"""Measure a read-only General Court import into disposable PostgreSQL."""
import argparse
import time

from sync_nhdb import TABLE_MAPPINGS, ensure_schemas_and_log_table, get_postgres_engine, get_sqlserver_connection, sync_table


def main(skip_testimony=False):
    engine = get_postgres_engine()
    ensure_schemas_and_log_table(engine)
    with engine.begin() as conn:
        for source, target, year in TABLE_MAPPINGS:
            if source == "houseRemoteTestify":
                continue
            started = time.monotonic()
            print(f"Starting {source}", flush=True)
            count = sync_table(source, target, year, conn=conn)
            print(f"Completed {source}: {count} rows in {time.monotonic() - started:.1f}s", flush=True)
    print("Legislative tables committed to temporary database", flush=True)
    if skip_testimony:
        return
    print("Testing one testimony row with a 30-second query timeout", flush=True)
    with get_sqlserver_connection() as source:
        source.timeout = 30
        cursor = source.cursor()
        started = time.monotonic()
        cursor.execute("SELECT TOP 1 t.id FROM houseRemoteTestify t WHERE EXISTS (SELECT 1 FROM docket d WHERE d.LegislationID = t.legislationID AND d.SessionYear >= 2025)")
        row = cursor.fetchone()
        print(f"Testimony sample found: {row is not None}; elapsed {time.monotonic() - started:.1f}s", flush=True)
        try:
            started = time.monotonic()
            cursor.execute("SELECT COUNT_BIG(*) FROM houseRemoteTestify")
            print(f"Total testimony rows: {cursor.fetchone()[0]}; elapsed {time.monotonic() - started:.1f}s", flush=True)
        except Exception as exc:
            print(f"Bounded testimony count did not finish: {type(exc).__name__}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-testimony", action="store_true")
    main(skip_testimony=parser.parse_args().skip_testimony)
