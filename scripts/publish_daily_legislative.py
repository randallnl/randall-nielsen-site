"""Publish idempotent SQL via D1 query batches, without blocking imports."""
import argparse
import json
import os
import sqlite3
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def query(account, database_id, token, payload):
    url = f"https://api.cloudflare.com/client/v4/accounts/{account}/d1/database/{database_id}/query"
    body = json.dumps(payload).encode("utf-8")
    for attempt in range(4):
        request = Request(url, body, {"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
        try:
            with urlopen(request, timeout=45) as response:
                result = json.load(response)
            if not result.get("success") or any(not item.get("success") for item in result.get("result", [])):
                raise RuntimeError(f"D1 query failed: {result.get('errors', [])}")
            expected = len(payload.get("batch", [None]))
            if len(result.get("result", [])) != expected:
                raise RuntimeError("D1 returned an incomplete batch response")
            return result["result"]
        except HTTPError as exc:
            if exc.code != 429 and exc.code < 500:
                raise RuntimeError(f"D1 API rejected query: HTTP {exc.code}: {exc.read(2000).decode('utf-8', 'replace')}") from exc
            if attempt == 3:
                raise
        except (URLError, TimeoutError):
            if attempt == 3:
                raise
        time.sleep(2 ** attempt)
    raise RuntimeError("D1 retry limit reached")


def statements(path):
    pending = ""
    with Path(path).open(encoding="utf-8") as handle:
        for line in handle:
            pending += line
            if sqlite3.complete_statement(pending):
                yield pending.strip()
                pending = ""
    if pending.strip():
        raise ValueError(f"Incomplete SQL statement in {path}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--database-id", required=True)
    args = parser.parse_args()
    account = os.environ["CLOUDFLARE_ACCOUNT_ID"]
    token = os.environ["CLOUDFLARE_API_TOKEN"]
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    files = manifest["files"]
    if not files or any(not Path(filename).is_file() for filename in files):
        raise ValueError("Missing or empty prepared batch list")
    for index, filename in enumerate(files, 1):
        chunk = []
        for sql in statements(filename):
            chunk.append({"sql": sql})
            if len(chunk) == 500:
                query(account, args.database_id, token, {"batch": chunk})
                chunk.clear()
        if chunk:
            query(account, args.database_id, token, {"batch": chunk})
        print(f"Published {index}/{len(files)}: {Path(filename).name}", flush=True)
    year = int(manifest["start_year"])
    for table, expected in manifest["tables"].items():
        where = "" if table in {"d1_legislators", "d1_committees"} else f" WHERE sessionyear >= {year}"
        result = query(account, args.database_id, token, {"sql": f"SELECT COUNT(*) AS count FROM {table}{where}"})
        actual = result[0]["results"][0]["count"]
        if actual < expected:
            raise RuntimeError(f"D1 row-count verification failed for {table}: {actual} < {expected}")
        print(f"Verified {table}: {actual} rows (source {expected})", flush=True)


if __name__ == "__main__":
    main()
