"""Fingerprint + long poll on /display and /requests (2026-12-11, Render bandwidth)."""
import time
import uuid

import anyio
import httpx

import main
from conftest import ADMIN_PIN, CATALOG, FakeHost, sha, token


def test_same_state_answers_204_and_a_change_answers_200(client, host):
    host.start_session()
    url = f"/api/bar/{host.jukebar_id}/display"
    first = client.get(url, params={"s": host.session}).json()
    v = first["v"]
    r = client.get(url, params={"s": host.session, "v": v})
    assert r.status_code == 204 and r.content == b""
    client.post("/api/host/nowplaying", json={"jukebar_id": host.jukebar_id, "session": host.session,
                                              "now_playing": {"id": "s1", "title": "New"}, "is_playing": True})
    r = client.get(url, params={"s": host.session, "v": v})
    assert r.status_code == 200 and r.json()["v"] != v and r.json()["now_playing"]["title"] == "New"


def test_requests_poll_is_fingerprinted_and_still_checks_the_token(client, host):
    host.start_session()
    tok = token(client, host)
    url = f"/api/bar/{host.jukebar_id}/requests"
    v = client.get(url, params={"s": host.session, "token": tok}).json()["v"]
    assert client.get(url, params={"s": host.session, "token": tok, "v": v}).status_code == 204
    assert client.get(url, params={"s": host.session, "token": "bogus", "v": v}).status_code == 401


def _async_client():
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://t")


async def _register(c):
    jid, sess = str(uuid.uuid4()), str(uuid.uuid4())
    r = await c.post("/api/host/register", json={"jukebar_id": jid, "session": sess, "bar_name": "LP",
                                                 "playlist_name": "p", "catalog": CATALOG,
                                                 "pin_hash": sha(ADMIN_PIN), "kiosk_mode": "localAndRemote"})
    assert r.status_code == 200
    return jid, sess


def test_held_poll_answers_as_soon_as_the_host_changes_something(monkeypatch):
    monkeypatch.setattr(main, "LONG_POLL_SECONDS", 5.0)

    async def run():
        async with _async_client() as c:
            jid, sess = await _register(c)
            v = (await c.get(f"/api/bar/{jid}/display", params={"s": sess})).json()["v"]
            out = {}

            async def waiter():
                t = time.monotonic()
                r = await c.get(f"/api/bar/{jid}/display", params={"s": sess, "v": v, "wait": 1})
                out["r"], out["dt"] = r, time.monotonic() - t

            async with anyio.create_task_group() as tg:
                tg.start_soon(waiter)
                await anyio.sleep(0.2)
                await c.post("/api/host/nowplaying", json={"jukebar_id": jid, "session": sess,
                                                           "now_playing": {"id": "s1", "title": "X"}})
            assert out["r"].status_code == 200 and out["r"].json()["now_playing"]["title"] == "X"
            assert 0.15 < out["dt"] < 1.5
    anyio.run(run)


def test_held_poll_gives_up_with_204_and_ends_with_404_on_end_session(monkeypatch):
    monkeypatch.setattr(main, "LONG_POLL_SECONDS", 0.3)

    async def run():
        async with _async_client() as c:
            jid, sess = await _register(c)
            v = (await c.get(f"/api/bar/{jid}/display", params={"s": sess})).json()["v"]
            r = await c.get(f"/api/bar/{jid}/display", params={"s": sess, "v": v, "wait": 1})
            assert r.status_code == 204
            main.LONG_POLL_SECONDS = 5.0
            out = {}

            async def waiter():
                out["r"] = await c.get(f"/api/bar/{jid}/display", params={"s": sess, "v": v, "wait": 1})

            async with anyio.create_task_group() as tg:
                tg.start_soon(waiter)
                await anyio.sleep(0.2)
                await c.post("/api/host/unregister", json={"jukebar_id": jid, "session": sess})
            assert out["r"].status_code == 404
    anyio.run(run)
