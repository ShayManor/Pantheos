import json

from app import victoria
from app.api import monitor


def test_areas(client):
    names = [a["name"] for a in client.get("/api/areas").get_json()]
    assert "IDEAS LAB" in names and "STAT 511" in names


def test_projects(client):
    d = client.get("/api/projects").get_json()
    assert "ghstats" in d
    assert d["ghstats"]["status"] == "go"
    assert d["ghstats"]["area"] == "SIDE PROJECTS"
    assert d["ghstats"]["users"] == 146


def test_hosts(client):
    d = client.get("/api/hosts").get_json()
    assert d["minipc"]["kind"] == "always_on"
    assert d["jetson"]["icon"] == "Cpu"


def test_containers(client):
    d = client.get("/api/containers").get_json()
    assert len(d) == 18
    api = next(c for c in d if c["id"] == "ghstats-generator")
    assert api["cpuN"] == 0                            # seeded neutral; live metrics come from the monitor
    assert api["proj"] == "ghstats"


def test_container_metrics(client):
    d = client.get("/api/containers/ghstats-generator/metrics").get_json()
    assert d["off"] is False and len(d["series"]) == 20
    assert client.get("/api/containers/NOPE/metrics").status_code == 404


def test_container_logs_smart_shape(client):
    d = client.get("/api/containers/ghstats-edge/logs").get_json()
    assert d["monitored"] is True
    assert isinstance(d["items"], list) and len(d["items"]) > 0
    assert any(it["type"] == "gap" for it in d["items"])          # long info runs collapsed
    assert any(it.get("lvl") == "err" for it in d["items"] if it["type"] == "line")
    assert client.get("/api/containers/NOPE/logs").status_code == 404


def test_container_logs_raw_mode_has_no_gaps(client):
    d = client.get("/api/containers/ghstats-edge/logs?mode=raw").get_json()
    assert all(it["type"] == "line" for it in d["items"])


def test_container_logs_pagination(client):
    p1 = client.get("/api/containers/ghstats-edge/logs?mode=raw&limit=10").get_json()
    assert p1["next"] is not None
    p2 = client.get(f"/api/containers/ghstats-edge/logs?mode=raw&limit=10&before={p1['next']}").get_json()
    ids1 = {it["id"] for it in p1["items"]}
    ids2 = {it["id"] for it in p2["items"]}
    assert ids1 and ids2 and ids1.isdisjoint(ids2)               # older, non-overlapping page


def test_container_log_range_returns_raw_lines(client):
    raw = client.get("/api/containers/ghstats-edge/logs?mode=raw&limit=50").get_json()["items"]
    ids = sorted(it["id"] for it in raw)
    d = client.get(f"/api/containers/ghstats-edge/logs/range?from={ids[0]}&to={ids[3]}").get_json()
    assert [l["id"] for l in d["lines"]] == sorted([ids[0], ids[1], ids[2], ids[3]], reverse=True)


def test_log_range_empty_for_noninventory_under_caddy(client, tmp_path, monkeypatch):
    # Real logging up, but this container isn't in the inventory: no range lines.
    _caddy_log(tmp_path, monkeypatch)
    d = client.get("/api/containers/merlin-planner/logs/range?from=1&to=2").get_json()
    assert d["lines"] == []


def test_monitor_series(client):
    assert len(client.get("/api/monitor/usage").get_json()) == 14
    assert len(client.get("/api/monitor/errseries").get_json()) == 14


# --------------------------------------------------------------- VictoriaMetrics
# Container current-values, per-container series, and the overview charts come
# from VictoriaMetrics when it's reachable. We monkeypatch the victoria client so
# tests stay hermetic (no TSDB running); absent VM, everything falls back to mock.

def _use_vm(monkeypatch, values=None, range_vals=None, available=True):
    values = values or {}
    monkeypatch.setattr(victoria, "available", lambda: available)

    def q(promql):
        for sub, val in values.items():
            if sub in promql:
                return val
        return None

    monkeypatch.setattr(victoria, "query", q)
    monkeypatch.setattr(victoria, "query_range", lambda promql, **kw: range_vals)


_HEALTHY = {
    "container_cpu_usage": 17.4,
    "container_memory_working_set": 340 * 2 ** 20,
    "changes(container_start_time": 0,
    "pantheos_caddy_rps": 12.3,
    "pantheos_caddy_err_ratio": 0.001,
    "pantheos_caddy_p95_ms": 205.0,
    "probe_success": 1,
}


def _gs(client):
    return next(c for c in client.get("/api/containers").get_json() if c["id"] == "pantheos-app-1")


def test_container_values_from_victoria(client, monkeypatch):
    _use_vm(monkeypatch, _HEALTHY)
    gs = _gs(client)
    assert gs["cpu"] == "17%" and gs["cpuN"] == 17
    assert gs["mem"] == "340M"
    assert gs["restarts"] == 0
    assert gs["rps"] == "12.3/s"
    assert gs["err"] == "0.1%"
    assert gs["p95"] == "205 ms"
    assert gs["up"] == "AOS" and gs["status"] == "go"


def test_container_status_caution(client, monkeypatch):
    _use_vm(monkeypatch, {**_HEALTHY, "pantheos_caddy_p95_ms": 500.0})
    assert _gs(client)["status"] == "cau"


def test_container_status_fault_by_errors(client, monkeypatch):
    _use_vm(monkeypatch, {**_HEALTHY, "pantheos_caddy_err_ratio": 0.03})
    gs = _gs(client)
    assert gs["err"] == "3.0%" and gs["status"] == "flt"


def test_container_status_fault_by_restarts(client, monkeypatch):
    _use_vm(monkeypatch, {**_HEALTHY, "changes(container_start_time": 5})
    assert _gs(client)["status"] == "flt"


def test_container_down_from_blackbox(client, monkeypatch):
    _use_vm(monkeypatch, {**_HEALTHY, "probe_success": 0})
    gs = _gs(client)
    assert gs["up"] == "LOS" and gs["status"] == "los"


def test_container_memory_gigabytes(client, monkeypatch):
    _use_vm(monkeypatch, {**_HEALTHY, "container_memory_working_set": 2 * 2 ** 30})
    assert _gs(client)["mem"] == "2.0G"


def test_container_partial_vm_keeps_seeded(client, monkeypatch):
    # Only resource metrics present (exporter/blackbox down): request fields and
    # status stay at their seeded mock values rather than blanking.
    _use_vm(monkeypatch, {
        "container_cpu_usage": 5.0,
        "container_memory_working_set": 96 * 2 ** 20,
    })
    gs = _gs(client)
    assert gs["cpu"] == "5%" and gs["mem"] == "96M"
    assert gs["rps"] == "—"           # seeded (neutral), untouched
    assert gs["status"] == "go"       # seeded, not recomputed


def test_noninventory_container_stays_mock_under_vm(client, monkeypatch):
    # merlin-planner runs on the jetson, invisible to the minipc's cAdvisor, so it's
    # not in the inventory and keeps its seeded values even when VM is up.
    _use_vm(monkeypatch, _HEALTHY)
    api = next(c for c in client.get("/api/containers").get_json() if c["id"] == "merlin-planner")
    assert api["cpuN"] == 0 and api["rps"] == "—"     # seeded (neutral), non-inventory stays as-is


def _by_id(client, cid):
    return next(c for c in client.get("/api/containers").get_json() if c["id"] == cid)


def test_ghstats_generator_full_site(client, monkeypatch):
    # The generator fronts gh-stats.com, so it gets the full site treatment.
    _use_vm(monkeypatch, _HEALTHY)
    gen = _by_id(client, "ghstats-generator")
    assert gen["cpu"] == "17%" and gen["mem"] == "340M"
    assert gen["rps"] == "12.3/s" and gen["err"] == "0.1%" and gen["p95"] == "205 ms"
    assert gen["up"] == "AOS" and gen["status"] == "go"


def test_gpufindr_api_full_site(client, monkeypatch):
    # The Go API fronts gpufindr.com; its Postgres is cAdvisor-only.
    _use_vm(monkeypatch, _HEALTHY)
    api = _by_id(client, "gpuscanner-api-1")
    assert api["proj"] == "gpufindr" and api["host"] == "minipc"
    assert api["rps"] == "12.3/s" and api["up"] == "AOS" and api["status"] == "go"
    db = _by_id(client, "gpuscanner-db-1")
    assert db["cpu"] == "17%" and db["rps"] == "—"


def test_autonomoussim_full_site(client, monkeypatch):
    # The tailnet-only sim UI gets the full site treatment, probed over plain HTTP.
    seen = []
    _use_vm(monkeypatch, _HEALTHY)
    q = victoria.query
    monkeypatch.setattr(victoria, "query", lambda promql: seen.append(promql) or q(promql))
    sim = _by_id(client, "autonomoussim")
    assert sim["proj"] == "autosim" and sim["host"] == "minipc"
    assert sim["rps"] == "12.3/s" and sim["p95"] == "205 ms" and sim["up"] == "AOS"
    assert 'pantheos_caddy_rps{site="minipc:8090"}' in seen
    assert 'probe_success{instance="http://100.117.71.56:8090/"}' in seen
    proj = client.get("/api/projects").get_json()["autosim"]
    assert proj["area"] == "EVC" and proj["autonomy"] == "propose"


def test_cadvisor_only_real_resources(client, monkeypatch):
    # An internal sidecar (no vhost) gets real cpu/mem/restarts, but its request
    # fields and uptime stay seeded — no site metrics or blackbox probe exist.
    _use_vm(monkeypatch, _HEALTHY)
    db = _by_id(client, "pantheos-db-1")
    assert db["cpu"] == "17%" and db["mem"] == "340M" and db["restarts"] == 0
    assert db["rps"] == "—" and db["err"] == "—" and db["p95"] == "—"
    assert db["status"] == "go"


def _access_lines(session, cid, statuses_ms, age=10):
    import time
    from app.models import LogLine
    for status, ms in statuses_ms:
        session.add(LogLine(container_id=cid, source="docker", ts=time.time() - age, lvl="info",
                            msg=f'"GET /data/x HTTP/1.1" {status} {ms}ms'))
    session.commit()


def test_access_entry_request_fields_from_gunicorn_lines(client, monkeypatch, session):
    # The fetcher has no vhost; its rps / 5xx / p95 come from its own access lines.
    _use_vm(monkeypatch, _HEALTHY)
    _access_lines(session, "ghstats-fetcher", [(200, 10)] * 18 + [(200, 400), (500, 900)])
    _access_lines(session, "ghstats-fetcher", [(500, 5)] * 50, age=3600)  # outside the window
    f = _by_id(client, "ghstats-fetcher")
    assert f["rps"] == "0.0/s" and f["err"] == "5.0%" and f["p95"] == "400 ms"
    assert f["status"] == "flt"                          # 5.0% 5xx is over the 2% line


def test_access_entry_idle_is_zero_traffic(client, monkeypatch):
    # No access lines in the window means real zero traffic, not a seeded value.
    _use_vm(monkeypatch, _HEALTHY)
    e = _by_id(client, "ghstats-edge")
    assert e["rps"] == "0.0/s" and e["err"] == "0.0%" and e["p95"] == "—"
    assert e["status"] == "go"


def test_unprobed_container_up_from_cadvisor(client, monkeypatch):
    # Without a blackbox probe, cAdvisor's last-seen age decides up / down.
    _use_vm(monkeypatch, {**_HEALTHY, "container_last_seen": 8.0})
    assert _by_id(client, "ghstats-generator-cron")["up"] == "AOS"
    _use_vm(monkeypatch, {**_HEALTHY, "container_last_seen": 900.0})
    cron = _by_id(client, "ghstats-generator-cron")
    assert cron["up"] == "LOS" and cron["status"] == "los"


def test_ridebot_cadvisor_only(client, monkeypatch):
    # The Discord bot serves no HTTP: real resources and uptime, no request fields.
    _use_vm(monkeypatch, {**_HEALTHY, "container_last_seen": 5.0})
    bot = _by_id(client, "ridebot")
    assert bot["proj"] == "ridebot" and bot["cpu"] == "17%" and bot["up"] == "AOS"
    assert bot["rps"] == "—" and bot["status"] == "go"
    assert client.get("/api/projects").get_json()["ridebot"]["area"] == "EVC"


def test_cadvisor_only_status_fault_by_restarts(client, monkeypatch):
    # A crash-looping internal container turns red on restarts alone.
    _use_vm(monkeypatch, {**_HEALTHY, "changes(container_start_time": 5})
    db = _by_id(client, "pantheos-db-1")
    assert db["restarts"] == 5 and db["status"] == "flt"


def test_cadvisor_only_metrics_series(client, monkeypatch):
    # cAdvisor-only containers still get a real CPU chart (name-keyed, no site).
    _use_vm(monkeypatch, range_vals=[3.0] * 20)
    d = client.get("/api/containers/pantheos-db-1/metrics").get_json()
    assert len(d["series"]) == 20 and d["series"][0] == {"d": 0, "v": 3.0}


def test_cadvisor_only_logs_from_docker_source(client, tmp_path, monkeypatch, session):
    # No public vhost, but the container now serves its own stdout (source="docker").
    from app.models import LogLine
    _caddy_log(tmp_path, monkeypatch)                    # caddy_logs.available() → True
    session.add(LogLine(container_id="pantheos-db-1", source="docker",
                        ts=1e9, lvl="err", msg="FATAL: connection refused"))
    session.commit()
    d = client.get("/api/containers/pantheos-db-1/logs?mode=raw").get_json()
    assert d["monitored"] is True
    assert any("connection refused" in it["msg"] for it in d["items"])


def test_vhost_logs_merge_docker_and_caddy(client, tmp_path, monkeypatch, session):
    # A vhost container shows BOTH its stdout (docker) and HTTP access lines (caddy).
    from app import log_ingest
    from app.models import LogLine
    p = _caddy_log(tmp_path, monkeypatch)                # access lines for pantheos.app
    log_ingest.run_once(session, str(p), now=1e9 + 100)
    session.add(LogLine(container_id="pantheos-app-1", source="docker",
                        ts=1e9, lvl="info", msg="gunicorn booting worker"))
    session.commit()
    d = client.get("/api/containers/pantheos-app-1/logs?mode=raw").get_json()
    msgs = " ".join(it["msg"] for it in d["items"])
    assert "gunicorn booting worker" in msgs             # stdout (docker)
    assert "/api/tickets" in msgs                        # access line (caddy)


def test_container_metrics_from_victoria(client, monkeypatch):
    _use_vm(monkeypatch, range_vals=[3.0] * 20)
    d = client.get("/api/containers/pantheos-app-1/metrics").get_json()
    assert len(d["series"]) == 20 and d["series"][0] == {"d": 0, "v": 3.0}


def test_container_metrics_empty_for_noninventory_under_vm(client, monkeypatch):
    # Real monitoring up, but this container isn't in the inventory: no series.
    _use_vm(monkeypatch, range_vals=[3.0] * 20)
    d = client.get("/api/containers/merlin-planner/metrics").get_json()
    assert d["series"] == [] and d["monitored"] is False


def test_container_metrics_falls_back_when_query_fails(client, monkeypatch):
    _use_vm(monkeypatch, range_vals=None)  # VM up but query returns nothing
    d = client.get("/api/containers/pantheos-app-1/metrics").get_json()
    assert len(d["series"]) == 20


def test_errseries_from_victoria(client, monkeypatch):
    _use_vm(monkeypatch, range_vals=[2.0] * 14)
    assert client.get("/api/monitor/errseries").get_json()[0] == {"d": 0, "v": 2}


def test_usage_counts_daily_visitors_from_caddy(client, tmp_path, monkeypatch):
    from app import caddy_logs
    caddy_logs._week_cache.clear()
    p = tmp_path / "access.log"
    p.write_text("\n".join(json.dumps({
        "ts": ts, "duration": 0.01, "status": 200,
        "request": {"method": "GET", "host": "gpufindr.com", "uri": "/search.html",
                    "headers": {"User-Agent": ["Mozilla/5.0"], "Cf-Connecting-Ip": [ip]}}})
        for ts, ip in [(1e9 - 86_400, "1.1.1.1"), (1e9 - 10, "1.1.1.1"), (1e9, "2.2.2.2")]) + "\n")
    monkeypatch.setenv("CADDY_ACCESS_LOG", str(p))
    d = client.get("/api/monitor/usage?project=gpufindr").get_json()
    assert len(d) == 14 and d[-1] == {"d": 13, "v": 2} and d[-2] == {"d": 12, "v": 1}


def test_usage_counts_daily_ghstats_embedders(client, session):
    from app.models import GhstatsLoad
    session.query(GhstatsLoad).delete()
    session.add_all([GhstatsLoad(ts=1e9, username="alice", widget="stats"),
                     GhstatsLoad(ts=1e9 - 5, username="alice", widget="langs"),
                     GhstatsLoad(ts=1e9 - 60, username="bob", widget="stats"),
                     GhstatsLoad(ts=1e9 - 20 * 86_400, username="carol", widget="stats")])  # outside 14 days
    session.commit()
    d = client.get("/api/monitor/usage?project=ghstats").get_json()
    assert len(d) == 14 and d[-1]["v"] == 2 and d[0]["v"] is None  # no loads before that day
    session.query(GhstatsLoad).delete()                    # no loads yet: the mock series
    session.commit()
    assert len(client.get("/api/monitor/usage?project=ghstats").get_json()) == 14


def test_usage_and_errseries_fall_back(client, monkeypatch):
    _use_vm(monkeypatch, range_vals=None)
    assert len(client.get("/api/monitor/usage").get_json()) == 14
    assert len(client.get("/api/monitor/errseries").get_json()) == 14


def test_parse_pct_helper():
    assert monitor._parse_pct("6.1%") == 6.1
    assert monitor._parse_pct("—") == 0.0


# ----------------------------------------------------------------- Caddy access log
# The access log still drives per-container LOG LINES and the project visitor
# count (VictoriaMetrics stores metrics, not log lines or per-visitor identity).

def _caddy_log(tmp_path, monkeypatch):
    p = tmp_path / "access.log"
    p.write_text("\n".join(
        json.dumps({"ts": 1e9 + i, "duration": 0.01 * (i + 1),
                    "status": 500 if i == 2 else 200,
                    "request": {"method": "GET", "host": "pantheos.app",
                                "uri": f"/api/tickets?p={i}"}})
        for i in range(5)) + "\n")
    monkeypatch.setenv("CADDY_ACCESS_LOG", str(p))
    return p


def test_pantheos_logs_from_caddy(client, tmp_path, monkeypatch, session):
    from app import log_ingest
    p = _caddy_log(tmp_path, monkeypatch)          # writes a 5xx line for pantheos.app
    log_ingest.run_once(session, str(p), now=1e9 + 100)
    d = client.get("/api/containers/pantheos-app-1/logs?mode=raw").get_json()
    assert d["monitored"] is True
    assert any("/api/tickets" in it["msg"] for it in d["items"])
    assert any(it["lvl"] == "err" for it in d["items"])


def test_pantheos_logs_fall_back_to_mock(client, monkeypatch):
    monkeypatch.delenv("CADDY_ACCESS_LOG", raising=False)
    d = client.get("/api/containers/pantheos-app-1/logs").get_json()
    assert d["monitored"] is True and len(d["items"]) > 0        # seeded mock rows


def test_logs_empty_for_noninventory_under_caddy(client, tmp_path, monkeypatch):
    # Real logging up, but this container isn't in the inventory: no log lines.
    _caddy_log(tmp_path, monkeypatch)
    d = client.get("/api/containers/merlin-planner/logs").get_json()
    assert d["items"] == [] and d["monitored"] is False


def _rv_caddy_log(tmp_path, monkeypatch):
    ips = ["1.1.1.1", "1.1.1.1", "2.2.2.2", "3.3.3.3"]  # 3 distinct visitors
    p = tmp_path / "access.log"
    p.write_text("\n".join(
        json.dumps({"ts": 1e9 + i, "duration": 0.05, "status": 200,
                    "request": {"method": "GET", "host": "researchviewer.org",
                                "uri": f"/paper/{i}", "client_ip": "127.0.0.1",
                                "headers": {"Cf-Connecting-Ip": [ip],
                                            "User-Agent": ["Mozilla/5.0"]}}})
        for i, ip in enumerate(ips)) + "\n")
    monkeypatch.setenv("CADDY_ACCESS_LOG", str(p))
    return p


def test_rviewer_logs_from_caddy(client, tmp_path, monkeypatch, session):
    from app import log_ingest
    p = _rv_caddy_log(tmp_path, monkeypatch)
    log_ingest.run_once(session, str(p), now=1e9 + 100)
    d = client.get("/api/containers/researchviewer/logs?mode=raw").get_json()
    assert d["monitored"] is True
    assert any("/paper/" in it["msg"] for it in d["items"])


def test_rviewer_project_users_are_real_visitor_count(client, tmp_path, monkeypatch):
    _rv_caddy_log(tmp_path, monkeypatch)
    projects = client.get("/api/projects").get_json()
    assert projects["rviewer"]["users"] == 3  # distinct Cf-Connecting-Ip count


def test_gpufindr_project_users_are_real_visitor_count(client, tmp_path, monkeypatch):
    p = tmp_path / "access.log"
    p.write_text(json.dumps({"ts": 1e9, "duration": 0.05, "status": 200,
                             "request": {"method": "GET", "host": "www.gpufindr.com", "uri": "/",
                                         "client_ip": "127.0.0.1",
                                         "headers": {"Cf-Connecting-Ip": ["4.4.4.4"],
                                                     "User-Agent": ["Mozilla/5.0"]}}}) + "\n")
    monkeypatch.setenv("CADDY_ACCESS_LOG", str(p))
    assert client.get("/api/projects").get_json()["gpufindr"]["users"] == 1


def test_rviewer_project_users_none_without_log(client, monkeypatch):
    monkeypatch.delenv("CADDY_ACCESS_LOG", raising=False)
    assert client.get("/api/projects").get_json()["rviewer"]["users"] is None


def test_seed_populates_mock_log_lines(session):
    from app.models import LogLine
    n = session.query(LogLine).filter_by(container_id="ghstats-edge", source="mock").count()
    assert n > 0
