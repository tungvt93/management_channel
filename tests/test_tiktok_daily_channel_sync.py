from datetime import datetime, timezone

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.main import (
    _run_tiktok_channels_daily_sync_job,
    _register_tiktok_channels_daily_job,
    _sync_single_tiktok_channel_videos,
    refresh_all_tiktok_channels_videos_daily_task,
    startup,
)
from app.models import Base, Channel, Platform, ScrapingStatus, VideoLink, VideoStatus


@pytest.mark.asyncio
async def test_sync_single_channel_inserts_only_new_urls(monkeypatch):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    session = async_sessionmaker(engine, expire_on_commit=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with session() as db:
        channel = Channel(url="https://www.tiktok.com/@demo", platform=Platform.TIKTOK)
        db.add(channel)
        await db.flush()
        db.add(
            VideoLink(
                channel_id=channel.id,
                url="https://www.tiktok.com/@demo/video/1",
                status=VideoStatus.AVAILABLE,
                upload_date=datetime.now(timezone.utc),
            )
        )
        await db.commit()
        await db.refresh(channel)

        observed_cookie = {"value": None}

        async def fake_get_videos(_url, cookie_json_text=None):
            observed_cookie["value"] = cookie_json_text
            return [
                {
                    "url": "https://www.tiktok.com/@demo/video/1",
                    "upload_date": datetime.now(timezone.utc),
                },
                {
                    "url": "https://www.tiktok.com/@demo/video/2",
                    "upload_date": datetime.now(timezone.utc),
                },
            ]

        async def fake_cookie_json():
            return '[{"name":"sessionid","value":"abc"}]'

        monkeypatch.setattr("app.main.get_tiktok_videos", fake_get_videos)
        monkeypatch.setattr("app.main._get_tiktok_cookie_json", fake_cookie_json)

        await _sync_single_tiktok_channel_videos(db, channel.id, channel.url)

        rows = (
            await db.execute(select(VideoLink).where(VideoLink.channel_id == channel.id))
        ).scalars().all()

        assert sorted([r.url for r in rows]) == [
            "https://www.tiktok.com/@demo/video/1",
            "https://www.tiktok.com/@demo/video/2",
        ]
        assert observed_cookie["value"] == '[{"name":"sessionid","value":"abc"}]'


@pytest.mark.asyncio
async def test_sync_single_channel_marks_status_success(monkeypatch):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    session = async_sessionmaker(engine, expire_on_commit=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with session() as db:
        channel = Channel(
            url="https://www.tiktok.com/@statusdemo",
            platform=Platform.TIKTOK,
        )
        db.add(channel)
        await db.commit()
        await db.refresh(channel)

        async def fake_get_videos(_url, cookie_json_text=None):
            return [
                {
                    "url": "https://www.tiktok.com/@statusdemo/video/9",
                    "upload_date": datetime.now(timezone.utc),
                }
            ]

        async def fake_cookie_json():
            return None

        monkeypatch.setattr("app.main.get_tiktok_videos", fake_get_videos)
        monkeypatch.setattr("app.main._get_tiktok_cookie_json", fake_cookie_json)

        await _sync_single_tiktok_channel_videos(db, channel.id, channel.url)

        updated = (
            await db.execute(select(Channel).where(Channel.id == channel.id))
        ).scalar_one()

        assert updated.scraping_status == ScrapingStatus.SUCCESS
        assert updated.last_scraped_at is not None
        assert updated.scraping_error is None


@pytest.mark.asyncio
async def test_sync_single_channel_skips_invalid_video_items(monkeypatch):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    session = async_sessionmaker(engine, expire_on_commit=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with session() as db:
        channel = Channel(
            url="https://www.tiktok.com/@invalid-demo",
            platform=Platform.TIKTOK,
        )
        db.add(channel)
        await db.commit()
        await db.refresh(channel)

        async def fake_get_videos(_url, cookie_json_text=None):
            return [
                {"upload_date": datetime.now(timezone.utc)},
                {"url": "   ", "upload_date": datetime.now(timezone.utc)},
                "not-a-dict",
                {
                    "url": "https://www.tiktok.com/@invalid-demo/video/10",
                    "upload_date": datetime.now(timezone.utc),
                },
            ]

        async def fake_cookie_json():
            return None

        monkeypatch.setattr("app.main.get_tiktok_videos", fake_get_videos)
        monkeypatch.setattr("app.main._get_tiktok_cookie_json", fake_cookie_json)

        await _sync_single_tiktok_channel_videos(db, channel.id, channel.url)

        rows = (
            await db.execute(select(VideoLink).where(VideoLink.channel_id == channel.id))
        ).scalars().all()
        updated = (
            await db.execute(select(Channel).where(Channel.id == channel.id))
        ).scalar_one()

        assert [r.url for r in rows] == ["https://www.tiktok.com/@invalid-demo/video/10"]
        assert updated.scraping_status == ScrapingStatus.SUCCESS


@pytest.mark.asyncio
async def test_sync_single_channel_marks_failed_when_scraper_raises(monkeypatch):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    session = async_sessionmaker(engine, expire_on_commit=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with session() as db:
        channel = Channel(
            url="https://www.tiktok.com/@failure-demo",
            platform=Platform.TIKTOK,
        )
        db.add(channel)
        await db.commit()
        await db.refresh(channel)

        async def fake_get_videos(_url, cookie_json_text=None):
            raise RuntimeError("boom scraper")

        async def fake_cookie_json():
            return None

        monkeypatch.setattr("app.main.get_tiktok_videos", fake_get_videos)
        monkeypatch.setattr("app.main._get_tiktok_cookie_json", fake_cookie_json)

        await _sync_single_tiktok_channel_videos(db, channel.id, channel.url)

        updated = (
            await db.execute(select(Channel).where(Channel.id == channel.id))
        ).scalar_one()

        assert updated.scraping_status == ScrapingStatus.FAILED
        assert updated.scraping_error is not None
        assert "boom scraper" in updated.scraping_error


@pytest.mark.asyncio
async def test_daily_orchestrator_processes_only_tiktok_channels(monkeypatch):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    session = async_sessionmaker(engine, expire_on_commit=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with session() as db:
        db.add_all(
            [
                Channel(url="https://www.tiktok.com/@a", platform=Platform.TIKTOK),
                Channel(url="https://www.youtube.com/@b", platform=Platform.YOUTUBE),
                Channel(url="https://www.tiktok.com/@c", platform=Platform.TIKTOK),
            ]
        )
        await db.commit()

    called = []

    async def fake_sync(db, channel_id, channel_url):
        called.append((channel_id, channel_url))
        if channel_url.endswith("@a"):
            raise RuntimeError("channel a failed")

    monkeypatch.setattr("app.main._sync_single_tiktok_channel_videos", fake_sync)
    monkeypatch.setattr("app.main.AsyncSessionLocal", session)

    await refresh_all_tiktok_channels_videos_daily_task()

    assert len(called) == 2
    assert all("tiktok.com" in url for _, url in called)
    assert any(url.endswith("@c") for _, url in called)


@pytest.mark.asyncio
async def test_daily_job_wrapper_calls_orchestrator(monkeypatch):
    called = {"value": False}

    async def fake_orchestrator():
        called["value"] = True

    monkeypatch.setattr(
        "app.main.refresh_all_tiktok_channels_videos_daily_task",
        fake_orchestrator,
    )

    await _run_tiktok_channels_daily_sync_job()

    assert called["value"] is True


def test_daily_job_registered_with_midnight_cron(monkeypatch):
    added = {}
    removed = {"called": False}

    def fake_add_job(
        func,
        trigger,
        id,
        replace_existing,
        max_instances,
        coalesce,
        misfire_grace_time,
    ):
        added["func"] = func
        added["trigger"] = trigger
        added["id"] = id
        added["replace_existing"] = replace_existing
        added["max_instances"] = max_instances
        added["coalesce"] = coalesce
        added["misfire_grace_time"] = misfire_grace_time

    monkeypatch.setattr("app.main._sync_scheduler.add_job", fake_add_job)
    monkeypatch.setattr(
        "app.main._sync_scheduler.get_job",
        lambda _id: object(),
    )
    monkeypatch.setattr(
        "app.main._sync_scheduler.remove_job",
        lambda _id: removed.__setitem__("called", True),
    )

    _register_tiktok_channels_daily_job()

    assert removed["called"] is True
    assert added["id"] == "tiktok_channels_daily_midnight_job"
    assert added["replace_existing"] is True
    assert added["max_instances"] == 1
    assert added["coalesce"] is True
    assert added["misfire_grace_time"] == 300
    assert "hour='0'" in str(added["trigger"])
    assert "minute='0'" in str(added["trigger"])
    assert str(getattr(added["trigger"].timezone, "key", "")) == "Asia/Ho_Chi_Minh"


@pytest.mark.asyncio
async def test_startup_calls_register_daily_tiktok_channel_job(monkeypatch):
    calls = {"init_db": False, "scheduler_start": False, "register": False, "reload": False}

    async def fake_init_db():
        calls["init_db"] = True

    async def fake_reload():
        calls["reload"] = True

    def fake_register():
        calls["register"] = True

    class FakeScheduler:
        def __init__(self):
            self.running = False

        def start(self):
            calls["scheduler_start"] = True
            self.running = True

        def get_job(self, job_id):
            return None

        def add_job(self, *args, **kwargs):
            pass

        def remove_job(self, job_id):
            pass

    monkeypatch.setattr("app.main.init_db", fake_init_db)
    monkeypatch.setattr("app.main._reload_tiktok_sync_schedule_from_db", fake_reload)
    monkeypatch.setattr("app.main._register_tiktok_channels_daily_job", fake_register)
    monkeypatch.setattr("app.main._sync_scheduler", FakeScheduler())

    await startup()

    assert calls["init_db"] is True
    assert calls["scheduler_start"] is True
    assert calls["register"] is True
    assert calls["reload"] is True
