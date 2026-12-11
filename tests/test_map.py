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


def entry(client, jid="bar-map-1"):
    return next(b for b in client.get("/api/map").json()["bars"] if b["jukebar_id"] == jid)


def test_same_name_refreshes_in_place(client):
    register(client, "Fun", [{"name": "Dismember", "song_count": 2}])
    t1 = entry(client)["playlists"][0]["updated_at"]
    client.post("/api/map/register", json={"jukebar_id": "bar-map-1", "bar_name": "Map Bar",
                "playlist_name": "Fun", "playlist_note": "Fridays",
                "artists": [{"name": "Skinless", "song_count": 1}]})
    pls = entry(client)["playlists"]
    assert len(pls) == 1
    assert pls[0]["artists"] == ["Skinless"] and pls[0]["note"] == "Fridays"
    assert pls[0]["updated_at"] >= t1


def test_new_name_appends_and_fourth_evicts_the_oldest(client):
    for name in ("A", "B", "C"):
        register(client, name, [{"name": f"Band {name}", "song_count": 1}])
    assert sorted(playlists(client)) == ["A", "B", "C"]
    register(client, "D", [{"name": "Band D", "song_count": 1}])
    assert sorted(playlists(client)) == ["B", "C", "D"]


def test_legacy_and_new_artist_formats(client):
    register(client, "Legacy", ["Zeta", "alpha"])
    register(client, "New", [{"name": "Beta", "song_count": 3}])
    pls = {p["name"]: p["artists"] for p in entry(client)["playlists"]}
    assert pls == {"Legacy": ["alpha", "Zeta"], "New": ["Beta"]}


def test_lat_lng_kept_when_a_later_register_omits_them(client):
    register(client, "Fun", [{"name": "Dismember", "song_count": 2}])
    client.post("/api/map/register", json={"jukebar_id": "bar-map-1", "bar_name": "Map Bar",
                "playlist_name": "Fun", "artists": [{"name": "Dismember", "song_count": 2}]})
    e = entry(client)
    assert (e["lat"], e["lng"]) == (47.5, 19.0)


def test_live_from_session_start_until_end_session_on_any_transport(client, host):
    # 2026-12-11 (user): WiFi/hotspot bars show as live too; the map hears only session start
    # (map register) and End Session; a crashed kiosk simply stays live.
    import main, time
    register(client, "Fun", [{"name": "Dismember", "song_count": 2}])      # WiFi bar, no relay session
    assert entry(client)["is_live"] is True
    main._map_entries["bar-map-1"].last_seen = time.time() - 10 * 86400   # silence changes nothing
    assert entry(client)["is_live"] is True
    assert client.post("/api/map/session_end", json={"jukebar_id": "bar-map-1"}).status_code == 200
    e = entry(client)
    assert e["is_live"] is False and e["playlists"]                          # still on the map
    assert client.post("/api/map/session_end", json={"jukebar_id": "nope"}).status_code == 200
    # Internet bar: the relay's own End Session (host unregister) greys it out too.
    register(client, "Fun", [{"name": "Dismember", "song_count": 2}], jid=host.jukebar_id)
    assert entry(client, host.jukebar_id)["is_live"] is True
    host.end_session()
    assert entry(client, host.jukebar_id)["is_live"] is False


def test_empty_playlist_stored_before_the_fix_is_hidden_without_a_new_register(client):
    import main
    register(client, "Fun", [{"name": "Dismember", "song_count": 2}])
    main._map_entries["bar-map-1"].playlists.append(
        {"name": "Old empty", "display_name": "Old empty", "note": "", "artists": [], "updated_at": 0})
    assert playlists(client) == ["Fun"]


def test_profile_uses_only_the_playlists_listed_now(client, monkeypatch):
    import main
    register(client, "Fun", [{"name": "Dismember", "song_count": 2}])
    monkeypatch.setattr(main, "_bar_profiles", {})
    monkeypatch.setattr(main, "_profiles_loaded_at", 1e18)  # keep the test profile (no reload)
    main._bar_profiles["bar-map-1"] = {
        "combined_pie": {"indie": 1.0},
        "playlists": {
            "Fun":    {"pie": {"death metal": 1.0},
                       "artists": [{"name": "Dismember", "band_color": "death metal", "tags": ["death metal"]}]},
            "Dropped": {"pie": {"indie": 1.0},
                        "artists": [{"name": "Belle and Sebastian", "band_color": "indie", "tags": ["indie"]}]},
        },
    }
    prof = entry(client)["profiling"]
    assert prof["artist_colors"] == {"Dismember": "death metal"}
    assert prof["combined_pie"] == {"death metal": 1.0}


def test_no_profiling_until_a_listed_playlist_is_profiled(client, monkeypatch):
    import main
    register(client, "Fun", [{"name": "Dismember", "song_count": 2}])
    monkeypatch.setattr(main, "_bar_profiles", {})
    monkeypatch.setattr(main, "_profiles_loaded_at", 1e18)  # keep the test profile (no reload)
    main._bar_profiles["bar-map-1"] = {"combined_pie": {"indie": 1.0},
        "playlists": {"Dropped": {"pie": {"indie": 1.0}, "artists": [{"name": "X", "band_color": "indie"}]}}}
    assert entry(client)["profiling"] is None


def test_personal_mode_bar_is_never_listed(client):
    """Personal mode (free_only, 2026-12-07): no map entry; an existing one is removed."""
    register(client, "Fun", [{"name": "Dismember", "song_count": 2}])
    r = client.post("/api/map/register", json={
        "jukebar_id": "bar-map-1", "bar_name": "Map Bar", "playlist_name": "Fun",
        "artists": [{"name": "Dismember", "song_count": 2}], "free_only": True,
    })
    assert r.status_code == 409
    assert playlists(client) == []


def test_live_personal_session_blocks_listing(client, host):
    """An older client that doesn't send free_only is still refused once its sync says so."""
    host.settings["free_only"] = True
    host.sync()
    r = client.post("/api/map/register", json={
        "jukebar_id": host.jukebar_id, "bar_name": "X", "playlist_name": "P",
        "artists": [{"name": "Band", "song_count": 1}],
    })
    assert r.status_code == 409
    assert playlists(client, host.jukebar_id) == []


def test_leaving_the_map_drops_the_genre_profile(client):
    """No genre profile is kept for a bar that leaves the map (2026-12-07)."""
    import main
    register(client, "Fun", [{"name": "Dismember", "song_count": 2}])
    main._bar_profiles["bar-map-1"] = {"playlists": {"Fun": {"genres": []}}}
    client.post("/api/map/unregister", json={"jukebar_id": "bar-map-1"})
    assert "bar-map-1" not in main._bar_profiles
    assert client.get("/api/bar/bar-map-1/genres?playlist=Fun").status_code == 404


def test_genres_endpoint_picks_up_a_new_profile(client, monkeypatch):
    """B56 (2026-12-09): the profile cache was refreshed only by /api/map, so a kiosk polling
    /genres never saw a freshly written profile unless someone opened /discover."""
    import main
    register(client, "Fun", [{"name": "Dismember", "song_count": 2}])
    monkeypatch.setattr(main, "_bar_profiles", {})
    monkeypatch.setattr(main, "_profiles_loaded_at", 0)   # cache stale

    def fake_load():
        main._bar_profiles = {"bar-map-1": {"playlists": {"Fun": {"pie": {"death metal": 1.0},
            "artists": [{"name": "Dismember", "band_color": "death metal", "tags": []}]}}}}
        main._profiles_loaded_at = 1e18
    monkeypatch.setattr(main, "_load_bar_profiles_sync", fake_load)
    r = client.get("/api/bar/bar-map-1/genres?playlist=Fun")
    assert r.status_code == 200
    assert r.json()["pie"] == {"death metal": 1.0}


def test_genres_without_a_playlist_name_uses_the_map_default(client, monkeypatch):
    """B57 (2026-12-09): an Android local-folder bar registers no playlist name; map_register()
    files it as "Playlist", and /genres with no name (customer page) must find it there."""
    import main
    r = client.post("/api/map/register", json={
        "jukebar_id": "bar-map-1", "bar_name": "Map Bar", "playlist_name": "",
        "artists": [{"name": "Dismember", "song_count": 2}]})
    assert r.status_code == 200
    assert playlists(client) == ["Playlist"]
    monkeypatch.setattr(main, "_profiles_loaded_at", 1e18)
    monkeypatch.setattr(main, "_bar_profiles", {"bar-map-1": {"playlists": {"Playlist": {
        "pie": {"death metal": 1.0}, "artists": [{"name": "Dismember", "band_color": "death metal"}]}}}})
    r = client.get("/api/bar/bar-map-1/genres")
    assert r.status_code == 200 and r.json()["pie"] == {"death metal": 1.0}


def test_spotify_setup_page(client):
    r = client.get("/spotify-setup")
    assert r.status_code == 200 and "spotonjukebar://callback" in r.text


def test_visitor_calls_do_not_keep_a_silent_host_alive(client, host):
    # B62: a customer page polls /display every 5 s; that must not count as the host being alive,
    # or a host that died without End Session stays "live" (and is never cleaned up) while a
    # customer tab is open.
    import main, time
    register(client, "Fun", [{"name": "Dismember", "song_count": 2}], jid=host.jukebar_id)
    host.sync()
    stale = time.time() - main.BAR_TIMEOUT_SECONDS - 5
    main._bars[host.jukebar_id].last_seen = stale
    assert client.get(f"/api/bar/{host.jukebar_id}/display?s={host.session}").status_code == 200
    assert client.get(f"/api/bar/{host.jukebar_id}/catalog?s={host.session}").status_code == 200
    assert main._bars[host.jukebar_id].last_seen == stale
    assert main._bars[host.jukebar_id].host_silent
    host.sync()
    assert not main._bars[host.jukebar_id].host_silent


def test_pie_folds_genres_past_the_top_ten_into_other():
    # Dropping genres past the top 10 left an empty wedge on /discover's pie.
    from lastfm import combine_playlist_pies, compute_playlist_pie
    many = {f"g{i}": 1.0 for i in range(12)} | {"other": 3.0}
    for pie in (compute_playlist_pie([many]), combine_playlist_pies([(many, 5)])):
        assert len(pie) == 10
        assert abs(sum(pie.values()) - 1) < 0.001
        assert pie["other"] == round(6 / 15, 4)   # its own 3 + the 3 smallest genres
    small = {"rock": 2.0, "pop": 1.0}
    assert compute_playlist_pie([small]) == {"rock": 0.6667, "pop": 0.3333}
