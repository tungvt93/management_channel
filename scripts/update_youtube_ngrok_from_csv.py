"""
Cập nhật ngrok_url (Link Ngrok) cho các kênh YouTube có trong file CSV.

Khớp bản ghi theo channel_id (UC...), nếu không có thì theo URL đã chuẩn hoá.

Chạy:
  python scripts/update_youtube_ngrok_from_csv.py <file.csv> [--ngrok-url URL] [--dry-run]

Ví dụ:
  python scripts/update_youtube_ngrok_from_csv.py youtube-channels-chua-co-topic-20261223-2013.csv --dry-run
  python scripts/update_youtube_ngrok_from_csv.py youtube-channels-chua-co-topic-20261223-2013.csv
"""

import argparse
import asyncio
import csv
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from sqlalchemy import select, update  # noqa: E402

from app.database import AsyncSessionLocal, engine  # noqa: E402
from app.models import YoutubeChannel  # noqa: E402

DEFAULT_NGROK_URL = "https://win-jfujgldp0c0.tail3c34ab.ts.net"
CHANNEL_ID_RE = re.compile(r"(UC[0-9A-Za-z_-]{22})")


def extract_channel_id(*values: str) -> str | None:
    for v in values:
        m = CHANNEL_ID_RE.search(v or "")
        if m:
            return m.group(1)
    return None


def normalize_url(url: str) -> str:
    u = (url or "").strip().lower()
    u = re.sub(r"^https?://", "", u)
    u = re.sub(r"^(www\.|m\.)", "", u)
    u = u.split("?")[0].split("#")[0].rstrip("/")
    for suffix in ("/shorts", "/videos", "/featured", "/streams"):
        if u.endswith(suffix):
            u = u[: -len(suffix)]
    return u


def read_csv(path: str) -> tuple[set[str], set[str]]:
    ids: set[str] = set()
    urls: set[str] = set()
    with open(path, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            cid = extract_channel_id(row.get("channel_id", ""), row.get("channel_url", ""), row.get("name", ""))
            if cid:
                ids.add(cid)
            if row.get("channel_url"):
                urls.add(normalize_url(row["channel_url"]))
    return ids, urls


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("csv_file")
    parser.add_argument("--ngrok-url", default=DEFAULT_NGROK_URL)
    parser.add_argument("--dry-run", action="store_true", help="Chỉ in kết quả, không ghi DB")
    args = parser.parse_args()

    engine.echo = False
    ngrok_url = args.ngrok_url.strip().rstrip("/")

    csv_ids, csv_urls = read_csv(args.csv_file)
    print(f"CSV: {len(csv_ids)} channel_id, {len(csv_urls)} url")

    async with AsyncSessionLocal() as db:
        rows = (await db.execute(select(YoutubeChannel))).scalars().all()

        matched_ids: list[int] = []
        found_cids: set[str] = set()
        found_urls: set[str] = set()
        already = 0
        for ch in rows:
            cid = ch.channel_id or extract_channel_id(ch.url)
            nurl = normalize_url(ch.url)
            if (cid and cid in csv_ids) or nurl in csv_urls:
                if cid:
                    found_cids.add(cid)
                found_urls.add(nurl)
                if (ch.ngrok_url or "").rstrip("/") == ngrok_url:
                    already += 1
                    continue
                matched_ids.append(ch.id)

        missing = [c for c in csv_ids if c not in found_cids]
        print(f"DB: {len(rows)} kênh YouTube")
        print(f"Khớp cần cập nhật: {len(matched_ids)} | Đã đúng ngrok_url: {already}")
        print(f"Không tìm thấy trong DB: {len(missing)}")
        for c in missing[:50]:
            print(f"  - {c}")
        if len(missing) > 50:
            print(f"  ... và {len(missing) - 50} kênh khác")

        if args.dry_run:
            print("[dry-run] Không ghi DB.")
            return
        if not matched_ids:
            print("Không có gì để cập nhật.")
            return

        for i in range(0, len(matched_ids), 500):
            chunk = matched_ids[i : i + 500]
            await db.execute(
                update(YoutubeChannel).where(YoutubeChannel.id.in_(chunk)).values(ngrok_url=ngrok_url)
            )
        await db.commit()
        print(f"✅ Đã cập nhật ngrok_url = {ngrok_url} cho {len(matched_ids)} kênh.")


if __name__ == "__main__":
    asyncio.run(main())
