"""Prepare idempotent General Court upserts without modifying editorial fields."""
import argparse
import json
import math
import sqlite3
from pathlib import Path

import pandas as pd
from sqlalchemy import text
from sync_nhdb import get_postgres_engine

TABLES = {
    "d1_committees": {
        "keys": ["committeeid"],
        "query": """SELECT committeeid, committeecode, longname, committeename,
            committeeabbreviation, committeelocation, committeephone, oldcommitteesecretary,
            activecommittee, committeeresearcher, committeesecretary,
            committeeaideemailaddress, committeeemailaddress, database_name FROM raw.committees""",
    },
    "d1_docket": {
        "keys": ["sessionyear", "legislationid", "statusorder", "legislativebody"],
        "query": """SELECT sessionyear, legislationid, statusorder, legislativebody, lsr,
            expandedbillno, statusdate, condensedbillno, description, database_name, orderdate
            FROM raw.docket WHERE sessionyear >= :start_year""",
    },
    "d1_sponsors": {
        "keys": ["sessionyear", "legislationid", "personid"],
        "query": """SELECT sessionyear, legislationid, personid, lsr, lsrsequenceno,
            employeeno, primesponsor, signedoff, username, datemodified, sponsorwithdrawn
            FROM raw.sponsors WHERE sessionyear >= :start_year""",
    },
    "d1_bills": {
        "keys": ["sessionyear", "legislationid"],
        "query": """SELECT DISTINCT ON (sessionyear, legislationid) sessionyear, legislationid,
            condensedbillno, expandedbillno, legislativebody, description, statusdate, statusorder
            FROM raw.docket WHERE sessionyear >= :start_year AND legislationid IS NOT NULL
            ORDER BY sessionyear, legislationid, statusdate DESC NULLS LAST, statusorder DESC NULLS LAST""",
    },
    "d1_legislators": {
        "keys": ["personid"],
        "query": """SELECT personid, employeeno, firstname, lastname, middlename, legislativebody,
            active, seatno, countycode, district, party, address, address2, city, zipcode,
            emailaddress, gendercode, secretaryid, database_name FROM raw.legislators""",
    },
    "d1_rollcallsummary": {
        "keys": ["sessionyear", "legislativebody", "votesequencenumber"],
        "query": """SELECT sessionyear, legislativebody, votesequencenumber, votedate,
            condensedbillno, yeas, nays, present, absent, question_motion, title1, title2,
            verified, calendaritemid FROM raw.rollcallsummary WHERE sessionyear >= :start_year""",
    },
    "d1_rollcallhistory": {
        "keys": ["sessionyear", "legislativebody", "votesequencenumber", "employeenumber"],
        "query": """SELECT sessionyear, legislativebody, votesequencenumber, employeenumber,
            condensedbillno, vote, calendaritemid FROM raw.rollcallhistory WHERE sessionyear >= :start_year""",
    },
}


def literal(value):
    if pd.isna(value):
        return "NULL"
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, (int, float)):
        if not math.isfinite(value):
            raise ValueError("Non-finite numeric value")
        return str(value)
    return "'" + str(value).replace("'", "''") + "'"


def build_statement(table, columns, keys, values):
    updates = [column for column in columns if column not in keys]
    assignments = ", ".join(f"{c}=excluded.{c}" for c in updates)
    changed = " OR ".join(f"{c} IS NOT excluded.{c}" for c in updates)
    return (f"INSERT INTO {table} ({', '.join(columns)}) VALUES "
            f"({', '.join(literal(v) for v in values)}) ON CONFLICT ({', '.join(keys)}) "
            f"DO UPDATE SET {assignments} WHERE {changed};\n")


def prepare(engine, output_dir, start_year, batch_size=3000, verify_sqlite=False):
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest = {"start_year": start_year, "tables": {}, "files": []}
    frames = {}
    for table, config in TABLES.items():
        frame = pd.read_sql(text(config["query"]), engine, params={"start_year": start_year})
        keys = config["keys"]
        if frame.empty or frame[keys].isna().any().any() or frame.duplicated(keys).any():
            raise ValueError(f"Invalid source data for {table}: empty table, null key, or duplicate key")
        frames[table] = frame
        manifest["tables"][table] = len(frame)
    for table, frame in frames.items():
        for start in range(0, len(frame), batch_size):
            chunk = frame.iloc[start:start + batch_size]
            path = output_dir / f"{table}_{start // batch_size:04d}.sql"
            with path.open("w", encoding="utf-8") as handle:
                for values in chunk.itertuples(index=False, name=None):
                    handle.write(build_statement(table, list(frame.columns), TABLES[table]["keys"], values))
            manifest["files"].append(str(path))
        print(f"Prepared {len(frame)} rows for {table}", flush=True)
    (output_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    if verify_sqlite:
        with sqlite3.connect(":memory:") as db:
            for table, frame in frames.items():
                columns = ", ".join(f'"{col}"' for col in frame.columns)
                keys = ", ".join(TABLES[table]["keys"])
                db.execute(f"CREATE TABLE {table} ({columns}, PRIMARY KEY ({keys}))")
            for filename in manifest["files"]:
                db.executescript(Path(filename).read_text(encoding="utf-8"))
            for table, expected in manifest["tables"].items():
                actual = db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                if actual != expected:
                    raise ValueError(f"SQLite verification failed for {table}: {actual} != {expected}")
        print("Verified all generated SQL batches in SQLite", flush=True)
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    parser.add_argument("--start-year", type=int, default=2025)
    parser.add_argument("--verify-sqlite", action="store_true")
    args = parser.parse_args()
    prepare(get_postgres_engine(), Path(args.output), args.start_year, verify_sqlite=args.verify_sqlite)
