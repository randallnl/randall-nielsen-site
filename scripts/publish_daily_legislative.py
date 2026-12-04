"""Publish prepared, idempotent SQL batches to D1; safe to rerun after failure."""
import argparse
import json
import subprocess
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--database", default="nhdb")
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    files = manifest["files"]
    if not files or any(not Path(filename).is_file() for filename in files):
        raise ValueError("Missing or empty prepared batch list")
    for index, filename in enumerate(files, 1):
        print(f"Publishing batch {index}/{len(files)}: {Path(filename).name}", flush=True)
        subprocess.run(["npx", "wrangler", "d1", "execute", args.database,
                        "--remote", "--yes", "--file", filename], check=True)
    year = int(manifest["start_year"])
    for table, expected in manifest["tables"].items():
        where = "" if table == "d1_legislators" else f" WHERE sessionyear >= {year}"
        result = subprocess.run(["npx", "wrangler", "d1", "execute", args.database,
                                 "--remote", "--json", "--command",
                                 f"SELECT COUNT(*) AS count FROM {table}{where}"],
                                check=True, capture_output=True, text=True)
        payload = json.loads(result.stdout)
        if not payload[0].get("success") or payload[0]["results"][0]["count"] < expected:
            raise RuntimeError(f"D1 row-count verification failed for {table}")
        print(f"Verified {table}: at least {expected} rows", flush=True)
    print("Published all batches:", json.dumps(manifest["tables"]), flush=True)


if __name__ == "__main__":
    main()
