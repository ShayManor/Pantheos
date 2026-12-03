import gzip
import json
import sqlite3

from app import analytics, log_ingest
from app.models import GhstatsLoad, GhstatsReadme, GhstatsUser, WebHit
from app.sample_data import ANALYTICS_NOW

UA = "Mozilla/5.0 (Macintosh) Safari"
CAMO = "github-camo (ea45cab4)"


def _line(host, uri, ts=1e9, ua=UA, ip="1.2.3.4", status=200):
    return json.dumps({"ts": ts, "duration": 0.01, "status": status, "request": {
        "method": "GET", "host": host, "uri": uri, "client_ip": ip,
        "headers": {"User-Agent": [ua]}}})


# ---------------------------------------------------------------- ingest

def test_web_hit_keeps_browser_traffic_on_tracked_sites():
    h = analytics.web_hit(_line("gpufindr.com", "/gpus?name=h100"))
    assert (h.site, h.path, h.query, len(h.visitor)) == ("gpufindr", "/gpus", "name=h100", 12)
    assert analytics.web_hit(_line("www.gh-stats.com:443", "/")).site == "ghstats"


def test_web_hit_drops_other_hosts_bots_probes_and_junk():
    assert analytics.web_hit(_line("pantheos.app", "/")) is None
    assert analytics.web_hit(_line("gpufindr.com", "/", ua="Googlebot Mozilla")) is None
    assert analytics.web_hit(_line("gpufindr.com", "/", ua="curl/8")) is None
    assert analytics.web_hit(_line("gpufindr.com", "/.env")) is None
    assert analytics.web_hit("not json") is None


def test_visitor_hash_separates_ip_and_ua():
    a = analytics.web_hit(_line("gpufindr.com", "/", ip="1.1.1.1")).visitor
    b = analytics.web_hit(_line("gpufindr.com", "/", ip="2.2.2.2")).visitor
    assert a != b and "1.1.1.1" not in a


def _load(uri, **kw):
    ld = analytics.embed_load(_line("gh-stats.com", uri, ua=CAMO, **kw))
    return ld and (ld.username, ld.widget)


def test_embed_load_reads_the_username_from_every_widget_url():
    assert _load("/api/KitsuruDev?theme=onyx") == ("kitsurudev", "composite")
    assert _load("/api?username=tuxKOH&show_icons=true") == ("tuxkoh", "stats")
    assert _load("/api/top-langs?username=Artyomkun") == ("artyomkun", "top-langs")
    assert _load("/?username=ShayManor") == ("shaymanor", "stats")
    assert _load("/api/octocat/impact.svg") == ("octocat", "impact")
    assert _load("/api/streak/SheidY1") == ("sheidy1", "streak")


def test_embed_load_needs_githubs_image_proxy():
    assert analytics.embed_load(_line("gh-stats.com", "/api/env")) is None          # a browser/scanner
    assert _load("/api/octocat", status=404) is None
    assert analytics.embed_load(_line("gpufindr.com", "/api/octocat", ua=CAMO)) is None
    assert _load("/api/a/b/c") is None
    assert _load("/api/.env") is None                                            # not a GitHub name
    assert analytics.embed_load("not json") is None


def test_log_ingest_also_stores_web_hits_and_embed_loads(session, tmp_path):
    p = tmp_path / "access.log"
    p.write_text(_line("gpufindr.com", "/", ts=5e9) + "\n" + _line("gh-stats.com", "/api/x1", ts=5e9, ua=CAMO) + "\n")
    log_ingest.ingest_once(session, str(p))
    assert session.query(WebHit).filter_by(ts=5e9).count() == 1
    assert session.query(GhstatsLoad).filter_by(ts=5e9, username="x1").count() == 1


def test_backfill_web_reads_rolled_logs_once(session, tmp_path):
    live = tmp_path / "access.log"
    live.write_text(_line("gpufindr.com", "/", ts=10.0) + "\n")
    with gzip.open(tmp_path / "access-2026-01-01.log.gz", "wt") as f:
        f.write(_line("gpufindr.com", "/", ts=5.0) + "\n" + _line("pantheos.app", "/", ts=6.0) + "\n"
                + _line("gh-stats.com", "/api/x1", ts=7.0, ua=CAMO) + "\n")
    assert analytics.backfill_web(session, str(live)) == 3
    assert analytics.backfill_web(session, str(live)) == 0      # older than what's stored → skipped


def _ghstats_dir(tmp_path):
    s = sqlite3.connect(tmp_path / "settings.db")
    s.execute("CREATE TABLE users (username TEXT, github_id INTEGER, enrolled_at TEXT)")
    s.executemany("INSERT INTO users VALUES (?,?,?)",
                  [("newbie", 7, "2026-01-01T00:00:00Z"), ("octocat", None, "2026-01-01T00:00:00Z")])
    s.commit(); s.close()
    return str(tmp_path)


def test_sync_ghstats_mirrors_users(session, tmp_path):
    d = _ghstats_dir(tmp_path)
    assert analytics.sync_ghstats(session, d) == 1                          # newbie is new
    assert session.get(GhstatsUser, "newbie").oauth is True
    assert session.get(GhstatsUser, "octocat").oauth is False                # existing row updated
    assert analytics.sync_ghstats(session, d) == 0
    assert analytics.sync_ghstats(session, str(tmp_path / "missing")) == 0


# ---------------------------------------------------------------- reports

def test_ghstats_report_shape(client):
    r = client.get("/api/analytics/ghstats?range=30d").get_json()
    assert r["now"] == "2026-11-10"
    labels = [t["label"] for t in r["tiles"]]
    assert labels == ["Embedding users", "Live embeds", "Avg time on site", "Embed loads / day"]
    assert len(r["history"]) == 30 and len(r["hourly"]) == 24 and len(r["weekly"]) == 7
    assert 0 <= r["sessions"]["bounce"] <= 100 and len(r["sessions"]["hist"]) == 6
    assert r["hourly"][-1]["h"] == "12:00"
    statuses = {u["status"] for u in r["users"]}
    assert statuses == {"live", "stopped", "none"}
    assert [u["status"] for u in r["users"] if u["id"] == "kentcdodds"] == ["none"]   # enrolled, never fetched by camo
    live = sum(u["status"] == "live" for u in r["users"])
    assert r["tiles"][1]["v"] == live
    assert any(u["site_s"] > 0 for u in r["users"])                         # visitor → username link
    assert sum(b["v"] for b in r["lifetime"]) == sum(u["status"] != "none" for u in r["users"])


def test_ghstats_report_ranges(client):
    all_ = client.get("/api/analytics/ghstats?range=all").get_json()
    week = client.get("/api/analytics/ghstats?range=7d").get_json()
    assert len(all_["history"]) > len(week["history"]) == 7
    assert all_["tiles"][0]["v"] >= week["tiles"][0]["v"]


def test_ghstats_embedder_not_enrolled_and_no_site_traffic(session):
    session.query(WebHit).delete()
    session.add_all([GhstatsLoad(ts=ANALYTICS_NOW - d * 86400, username="legacy-user", widget="stats") for d in (0, 1)])
    session.add(GhstatsLoad(ts=ANALYTICS_NOW, username="preview-only", widget="stats"))   # one day: an editor preview
    session.add_all([GhstatsLoad(ts=ANALYTICS_NOW - d * 86400, username="gone-quiet", widget="stats") for d in (12, 11)])
    session.commit()
    r = analytics.ghstats_report(session, 7)
    preview = next(u for u in r["users"] if u["id"] == "preview-only")
    assert (preview["status"], preview["loads"], preview["first"]) == ("none", 1, preview["last"])
    quiet = next(u for u in r["users"] if u["id"] == "gone-quiet")
    assert (quiet["status"], quiet["stopped_on"]) == ("stopped", quiet["last"])
    row = next(u for u in r["users"] if u["id"] == "legacy-user")
    assert (row["status"], row["oauth"]) == ("live", False) and r["tiles"][2]["v"] == 0
    assert analytics.ghstats_user(session, "legacy-user")["enrolled"] is None


def test_reports_empty(session):
    for m in (GhstatsLoad, WebHit):
        session.query(m).delete()
    session.commit()
    assert analytics.ghstats_report(session, 30) == {"empty": True}
    assert analytics.gpufindr_report(session, 30) == {"empty": True}


def test_gpufindr_report_shape(client):
    r = client.get("/api/analytics/gpufindr").get_json()
    assert [t["label"] for t in r["tiles"]] == ["Visitors", "Visits / day", "Avg time on site", "Searches / day"]
    assert r["gpus"][0]["v"] >= r["gpus"][-1]["v"] and r["providers"]
    assert {u["status"] for u in r["users"]} <= {"live", "stopped"}
    assert any(u["gpu"] for u in r["users"])


def test_gpufindr_collapses_typing_and_hides_old_visitors(session):
    v = "typist"
    for ts, q in ((ANALYTICS_NOW, "name=r"), (ANALYTICS_NOW + 2, "name=rt"),
                  (ANALYTICS_NOW + 4, "name=RTX%205090"), (ANALYTICS_NOW + 4000, "location=us"),
                  (ANALYTICS_NOW + 4100, "limit=10")):
        session.add(WebHit(site="gpufindr", ts=ts, visitor=v, path="/gpus", query=q, status=200))
    session.add(WebHit(site="gpufindr", ts=ANALYTICS_NOW - 40 * 86400, visitor="ancient", path="/",
                       query="", status=200))
    session.commit()
    u = analytics.gpufindr_user(session, v)
    assert u["top"] == [{"k": "name=rtx 5090", "v": 1}, {"k": "location=us", "v": 1}]
    ids = [x["id"] for x in analytics.gpufindr_report(session, 7)["users"]]
    assert v in ids and "ancient" not in ids


def test_user_detail_endpoints(client):
    g = client.get("/api/analytics/ghstats/users/octocat").get_json()
    assert g["id"] == "octocat" and g["timeline"] and g["top"]
    v = client.get("/api/analytics/gpufindr").get_json()["users"][0]["id"]
    assert client.get(f"/api/analytics/gpufindr/users/{v}").get_json()["timeline"]
    assert client.get("/api/analytics/ghstats/users/nobody").status_code == 404
    assert client.get("/api/analytics/gpufindr/users/nobody").status_code == 404
    assert client.get("/api/analytics/nope/users/x").status_code == 404
    assert client.get("/api/analytics/nope").status_code == 404


def test_shape_leaves_weekdays_without_data_empty():
    tz = analytics._tz()
    today = analytics._day(ANALYTICS_NOW, tz)
    _, weekly = analytics._shape([ANALYTICS_NOW], ANALYTICS_NOW, today, tz)
    assert sum(w["v"] is None for w in weekly) == 6


def test_pulls_are_null_before_tracking_and_live_follows_readme_history(client):
    r = client.get("/api/analytics/ghstats?range=30d").get_json()
    assert r["tracked_from"] == "2026-10-20"
    before = [h for h in r["history"] if h["d"] < r["tracked_from"]]
    assert before and all(h["users"] is None and h["loads"] is None for h in before)
    assert all(isinstance(h["live"], int) for h in r["history"])
    assert r["history"][-1]["live"] == r["tiles"][1]["v"]
    assert sum(w["started"] for w in r["embeds"]) == 0                          # demo embeds predate tracking
    assert any(u["since_tracking"] for u in r["users"]) and not all(u["since_tracking"] for u in r["users"])


def test_never_embedded_user_detail(session):
    u = analytics.ghstats_user(session, "kentcdodds")
    assert u["timeline"] == [] and u["enrolled"] == "2026-05-01"


# ---------------------------------------------------------------- README checks

def test_check_readmes_tracks_link_added_and_removed(session):
    session.query(GhstatsReadme).delete()                       # start with nothing checked
    session.commit()
    state = {"octocat": True, "tj": None}                        # tj: GitHub didn't answer

    def fetch(name):
        return state.get(name, False)

    day = 86400
    past = {"octocat": (ANALYTICS_NOW - 180 * day, None), "mdo": (ANALYTICS_NOW - 40 * day, ANALYTICS_NOW - 30 * day),
            "jdoe": None}                                         # jdoe: GitHub didn't answer
    asked = []

    def history(name):
        asked.append(name)
        return past.get(name, (None, None))

    n = analytics.check_readmes(session, ANALYTICS_NOW, fetch=fetch, batch=1000, history=history)
    assert n == session.query(GhstatsReadme).count() and session.get(GhstatsReadme, "tj") is None
    oc = session.get(GhstatsReadme, "octocat")
    assert oc.embedded and oc.first_embedded == ANALYTICS_NOW and oc.linked_at == ANALYTICS_NOW - 180 * day
    md = session.get(GhstatsReadme, "mdo")                       # pulled, link removed by a commit
    assert (md.linked_at, md.removed_at) == (ANALYTICS_NOW - 40 * day, ANALYTICS_NOW - 30 * day)
    assert "kentcdodds" not in asked                              # no link, never pulled: no history needed
    assert analytics.check_readmes(session, ANALYTICS_NOW + 60, fetch=fetch, history=history) == 0    # nothing due yet

    later = ANALYTICS_NOW + analytics.README_MAX_AGE + 1
    state["octocat"] = False
    state["jdoe"] = True
    analytics.check_readmes(session, later, fetch=fetch, batch=1000, history=history)
    assert (oc.embedded, oc.removed_at) == (False, later)
    jd = session.get(GhstatsReadme, "jdoe")
    assert jd.embedded and jd.first_embedded == later and jd.history_at is None   # added after a "no"
    state["octocat"] = True
    analytics.check_readmes(session, later * 2, fetch=fetch, batch=1000, history=history)
    assert oc.embedded and oc.removed_at is None and oc.first_embedded == ANALYTICS_NOW
    assert oc.linked_at == later * 2 and jd.linked_at is None     # re-added: dated by the check


def test_readme_history_dates_embeds_and_removals(session):
    day = 86400
    session.get(GhstatsReadme, "octocat").linked_at = ANALYTICS_NOW - 180 * day
    md = session.get(GhstatsReadme, "mdo")                       # demo: stopped
    md.linked_at, md.removed_at = ANALYTICS_NOW - 90 * day, ANALYTICS_NOW - 60 * day
    session.commit()
    r = analytics.ghstats_report(session, None)
    by = {u["id"]: u for u in r["users"]}
    assert (by["octocat"]["embedded_days"], by["octocat"]["since_tracking"]) == (181, False)
    assert (by["mdo"]["status"], by["mdo"]["embedded_days"]) == ("stopped", 31)       # inclusive, like live rows
    assert r["start"] == by["octocat"]["first"]                   # "all" reaches back to the oldest README link
    assert analytics.ghstats_user(session, "octocat")["readme"]["linked"] == by["octocat"]["first"]


def test_days_are_pacific(session):
    md = session.get(GhstatsReadme, "mdo")                       # demo: stopped
    md.linked_at, md.removed_at = 1777394237.0, 1782712126.0     # 2026-04-28, 2026-06-29T05:48:46Z
    session.commit()
    row = next(u for u in analytics.ghstats_report(session, None)["users"] if u["id"] == "mdo")
    assert row["stopped_on"] == "2026-06-28"                     # 22:48 the evening before, in Pacific time


def test_case_variant_enrollments_merge(session):
    session.add(GhstatsUser(username="OctoCat", oauth=True, enrolled_at="2026-06-01T00:00:00Z"))
    session.commit()
    row = next(u for u in analytics.ghstats_report(session, 30)["users"] if u["id"].lower() == "octocat")
    assert (row["id"], row["oauth"]) == ("octocat", True)        # earliest casing, OAuth from either


def test_readme_link_keeps_a_quiet_embed_live_and_finds_unpulled_ones(session):
    session.query(GhstatsLoad).filter_by(username="mdo").delete()             # demo: mdo stopped
    session.get(GhstatsReadme, "mdo").embedded = True                          # ...but README links it
    session.add(GhstatsReadme(username="kentcdodds", embedded=True, checked_at=ANALYTICS_NOW,
                              first_embedded=ANALYTICS_NOW - 3 * 86400))       # never pulled
    session.commit()
    by = {u["id"]: u for u in analytics.ghstats_report(session, 30)["users"]}
    assert (by["mdo"]["status"], by["mdo"]["in_readme"], by["mdo"]["last"]) == ("live", True, None)
    assert by["kentcdodds"]["status"] == "live" and by["kentcdodds"]["since_tracking"] is False   # a new start
    u = analytics.ghstats_user(session, "kentcdodds")
    assert u["timeline"] == [] and u["readme"]["embedded"] is True


def test_stopped_users_carry_the_day_the_link_went(client):
    r = client.get("/api/analytics/ghstats?range=30d").get_json()
    stopped = [u for u in r["users"] if u["status"] == "stopped"]
    assert stopped and all(u["stopped_on"] and not u["in_readme"] for u in stopped)
    assert sum(w["stopped"] for w in r["embeds"]) == len(stopped)
    d = client.get(f"/api/analytics/ghstats/users/{stopped[0]['id']}").get_json()
    assert d["readme"]["removed"] == stopped[0]["stopped_on"]


def test_readme_only_user_detail_and_unknown(session):
    session.add(GhstatsReadme(username="readme-only", embedded=True, checked_at=ANALYTICS_NOW,
                              first_embedded=ANALYTICS_NOW))
    session.commit()
    assert analytics.ghstats_user(session, "readme-only")["enrolled"] is None
    assert analytics.ghstats_user(session, "nobody-at-all") is None


# ---------------------------------------------------------------- badges

def test_badge_counts_rolling_dau_and_mau(session):
    from app import badges
    now = 2e9
    for v, ago, site, path, status in [
        ("a", 3600, "gpufindr", "/", 200), ("b", 5 * 86400, "gpufindr", "/", 200),
        ("c", 40 * 86400, "gpufindr", "/", 200), ("d", 3600, "gpufindr", "/x", 404),
        ("e", 3600, "ghstats", "/assets/index.js", 304), ("f", 9 * 86400, "ghstats", "/assets/index.js", 200),
        ("g", 3600, "ghstats", "/", 200),                # never ran the app
    ]:
        session.add(WebHit(site=site, ts=now - ago, visitor=v, path=path, query="", status=status))
    session.commit()
    g, h = badges.badge(session, "gpufindr", now), badges.badge(session, "ghstats", now)
    assert (g["label"], g["message"]) == (h["label"], h["message"]) == ("1 DAU", "2 MAU")
    assert badges._short(999) == "999" and badges._short(3938) == "3.9k" and badges._short(2000) == "2k"


def test_badge_route(client):
    r = client.get("/api/analytics/badge/ghstats").get_json()
    assert r["schemaVersion"] == 1 and r["label"].endswith(" DAU") and r["message"].endswith(" MAU")
    assert client.get("/api/analytics/badge/nope").status_code == 404
