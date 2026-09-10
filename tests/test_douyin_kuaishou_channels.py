import pytest
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.main import app, detect_douyin_kuaishou_platform, get_db, require_login_api
from app.models import Base, DouyinKuaishouChannel, DouyinKuaishouPlatform


def test_detect_douyin_kuaishou_platform():
    # Auto-detection
    assert detect_douyin_kuaishou_platform("https://www.douyin.com/user/MS4wLjABAAA") == DouyinKuaishouPlatform.DOUYIN
    assert detect_douyin_kuaishou_platform("https://v.kuaishou.com/xxxx") == DouyinKuaishouPlatform.KUAISHOU
    assert detect_douyin_kuaishou_platform("https://kwai.com/profile/123") == DouyinKuaishouPlatform.KUAISHOU

    # Explicit input override
    assert detect_douyin_kuaishou_platform("https://example.com/user/1", "kuaishou") == DouyinKuaishouPlatform.KUAISHOU
    assert detect_douyin_kuaishou_platform("https://v.kuaishou.com/xxxx", "douyin") == DouyinKuaishouPlatform.DOUYIN


@pytest.mark.asyncio
async def test_douyin_kuaishou_channels_crud_and_apis():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async def override_get_db():
        async with session_factory() as db:
            yield db

    async def override_require_login_api():
        return 1

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[require_login_api] = override_require_login_api

    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            # 1. Add Douyin channel
            resp_add_1 = await client.post(
                "/api/douyin-kuaishou-channels",
                json={
                    "url": "https://www.douyin.com/user/user_douyin_1",
                    "latest_video_id": "7111222333444",
                    "note": "Douyin channel test",
                },
                headers={"accept": "application/json"},
            )
            assert resp_add_1.status_code == 200
            data_1 = resp_add_1.json()
            assert data_1["ok"] is True
            assert data_1["channel"]["platform"] == "douyin"
            assert data_1["channel"]["latest_video_id"] == "7111222333444"
            channel_1_id = data_1["channel"]["id"]

            # 2. Add Kuaishou channel
            resp_add_2 = await client.post(
                "/api/douyin-kuaishou-channels",
                json={
                    "url": "https://v.kuaishou.com/user_kwai_2",
                    "latest_video_id": "999888777666",
                    "note": "Kuaishou channel test",
                },
                headers={"accept": "application/json"},
            )
            assert resp_add_2.status_code == 200
            data_2 = resp_add_2.json()
            assert data_2["ok"] is True
            assert data_2["channel"]["platform"] == "kuaishou"
            assert data_2["channel"]["latest_video_id"] == "999888777666"

            # 3. Get channel links list API (All)
            resp_list_all = await client.get("/api/douyin-kuaishou-channels")
            assert resp_list_all.status_code == 200
            list_all_data = resp_list_all.json()
            assert list_all_data["ok"] is True
            assert list_all_data["total"] == 2
            assert len(list_all_data["links"]) == 2
            assert "https://www.douyin.com/user/user_douyin_1" in list_all_data["links"]
            assert "https://v.kuaishou.com/user_kwai_2" in list_all_data["links"]

            # 4. Get channel links list API (Filter by platform = douyin)
            resp_list_douyin = await client.get("/api/douyin-kuaishou-channels?platform=douyin")
            assert resp_list_douyin.status_code == 200
            list_douyin_data = resp_list_douyin.json()
            assert list_douyin_data["total"] == 1
            assert list_douyin_data["channels"][0]["platform"] == "douyin"

            # 5. Update record info API (PUT by channel ID)
            resp_update = await client.put(
                f"/api/douyin-kuaishou-channels/{channel_1_id}",
                json={
                    "latest_video_id": "7888999000111",
                    "note": "Updated note for Douyin",
                },
            )
            assert resp_update.status_code == 200
            up_data = resp_update.json()
            assert up_data["ok"] is True
            assert up_data["channel"]["latest_video_id"] == "7888999000111"
            assert up_data["channel"]["note"] == "Updated note for Douyin"

            # 6. Update record info API (POST /api/douyin-kuaishou-channels/update by URL)
            resp_update_by_url = await client.post(
                "/api/douyin-kuaishou-channels/update",
                json={
                    "url": "https://v.kuaishou.com/user_kwai_2",
                    "latest_video_id": "111222333444",
                },
            )
            assert resp_update_by_url.status_code == 200
            up_url_data = resp_update_by_url.json()
            assert up_url_data["ok"] is True
            assert up_url_data["channel"]["latest_video_id"] == "111222333444"

            # 7. Delete channel
            resp_del = await client.delete(f"/api/douyin-kuaishou-channels/{channel_1_id}")
            assert resp_del.status_code == 200

            # Verify deletion
            resp_list_after_del = await client.get("/api/douyin-kuaishou-channels")
            assert resp_list_after_del.json()["total"] == 1

    finally:
        app.dependency_overrides.clear()
        await engine.dispose()
