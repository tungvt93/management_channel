import asyncio

from app.scraper import _tiktok_entry_video_url, _tiktok_entry_views, get_tiktok_videos


def test_tiktok_entry_video_url_prefers_direct_url_without_query():
    entry = {"url": "https://www.tiktok.com/@demo/video/123456789?lang=en"}
    got = _tiktok_entry_video_url(entry, "https://www.tiktok.com/@fallback")
    assert got == "https://www.tiktok.com/@demo/video/123456789"


def test_tiktok_entry_video_url_builds_from_id_and_channel():
    entry = {"id": "987654321"}
    got = _tiktok_entry_video_url(entry, "https://www.tiktok.com/@demo?lang=en")
    assert got == "https://www.tiktok.com/@demo/video/987654321"


def test_tiktok_entry_video_url_returns_none_when_unusable():
    entry = {"id": "not-numeric", "uploader_url": "https://www.tiktok.com/discover/trending"}
    got = _tiktok_entry_video_url(entry, "https://www.tiktok.com/discover/trending")
    assert got is None


def test_tiktok_entry_views_supports_nested_stats_and_non_negative():
    assert _tiktok_entry_views({"stats": {"viewCount": 1234}}) == 1234
    assert _tiktok_entry_views({"view_count": -5}) == 0
    assert _tiktok_entry_views({"unknown": "value"}) == 0


async def main():
    url = "https://www.tiktok.com/@user1057495745111"
    print(f"Testing scraper with URL: {url}")
    videos = await get_tiktok_videos(url)
    print(f"Found {len(videos)} videos")
    for v in videos:
        print(f"- {v['url']} ({v['upload_date']})")


if __name__ == "__main__":
    asyncio.run(main())
