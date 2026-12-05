"""/api/map registration: empty playlists never reach the map (2026-12-05)."""


def register(client, name, artists, jid="bar-map-1"):
    r = client.post("/api/map/register", json={
        "jukebar_id": jid, "bar_name": "Map Bar", "location": "Somewhere",
        "playlist_name": name, "artists": artists, "lat": 47.5, "lng": 19.0,
    })
    assert r.status_code == 200


def playlists(client, jid="bar-map-1"):
    bars = client.get("/api/map").json()["bars"]
    return [p["name"] for b in bars if b["jukebar_id"] == jid for p in b["playlists"]]


def test_empty_playlist_is_not_listed(client):
    register(client, "Fun", [{"name": "Dismember", "song_count": 2}])
    register(client, "Mt", [])
    assert playlists(client) == ["Fun"]


def test_empty_playlist_does_not_push_out_a_real_one(client):
    for name in ("A", "B", "C"):
        register(client, name, [{"name": f"Band {name}", "song_count": 1}])
    register(client, "Mt", [])
    assert sorted(playlists(client)) == ["A", "B", "C"]


def test_stored_empty_playlist_is_dropped_on_next_register(client):
    import main
    register(client, "Fun", [{"name": "Dismember", "song_count": 2}])
    main._map_entries["bar-map-1"].playlists.append(
        {"name": "Old empty", "display_name": "Old empty", "note": "", "artists": [], "updated_at": 0})
    register(client, "Fun", [{"name": "Dismember", "song_count": 2}])
    assert playlists(client) == ["Fun"]


def test_bar_with_only_an_empty_playlist_still_registers(client):
    register(client, "Mt", [])
    bars = client.get("/api/map").json()["bars"]
    assert [b["bar_name"] for b in bars] == ["Map Bar"]
    assert playlists(client) == []
