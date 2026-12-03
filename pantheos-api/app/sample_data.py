"""Sample fixtures for tests and the E2E reseed endpoint only.

Never seeded into a production/dev DB — ``seed()`` inserts the real scaffolding,
and ``seed_sample()`` layers this demo content on top solely for the test suite
and the ALLOW_RESEED-gated ``/api/admin/reseed`` endpoint the Playwright E2E
drives. Keeps the shipped app free of mock data while giving the gates data to
exercise ticket/monitor/Delphi flows against.
"""

# ---------------------------------------------------------------- tickets
SAMPLE_TICKETS = [
    {"id": "GRD-0182", "proj": "guardrail", "area_id": "ideas_lab",
     "title": "TMLR camera-ready revisions", "pri": 0, "deadline_hours": 48,
     "effort_hours": 6, "life": "active", "agent": "idle", "source": "manual",
     "summary": "Address reviewer 2's ablation request and re-run the OOD detection sweep before Friday.",
     "body": "Reviewers accepted with minor revisions. R2 wants an ablation isolating the teacher-confidence threshold from the entropy gate, plus a table over 3 domain-shift severities. Re-run sweep on Gautschi (8×A100), regenerate Fig 4, update related work with the two ICLR'26 citations flagged by R1.",
     "report": "Ran threshold sweep τ∈{0.5,0.7,0.9} × severity {light,med,heavy}. Cosine-gated variant held +1.2 mIoU over entropy-only at heavy shift. Fig 4 + Table 3 regenerated.",
     "result": "Ablation confirms the teacher gate is the load-bearing component; camera-ready draft ready for your review.",
     "deps": [],
     "links": [
         {"kind": "github_issue", "label": "ShayManor/Guardrail-Distillation #182", "url": "/issues/182"},
         {"kind": "file", "label": "reviews_r1_r2.pdf", "url": "attach"}]},

    {"id": "GHS-0311", "proj": "ghstats", "area_id": "side",
     "title": "500-rate breach on api container", "pri": 0, "deadline_hours": 0.5,
     "effort_hours": 1, "life": "active", "agent": "executing", "source": "alert",
     "summary": "Alert: gh-stats-api 500-rate > 5% for 11m on minipc. Auto-filed, Delphi dispatched.",
     "body": "Alertmanager fired traefik_5xx_ratio{project=ghstats} = 0.061 sustained 11m. Restart count on gh-stats-api jumped to 4 in the last hour. Recent deploy c7f2a1 touched the rate-limit middleware. Likely a null-deref on the new Redis path when the cache is cold.",
     "report": "Reproduced cold-cache null deref in rate-limit middleware. Added guard + fallback to in-memory bucket. CI green. PR opened, self-merge blocked pending green canary.",
     "result": "Fix identified and PR pushed; 500-rate down to 0.3% on canary. Awaiting your merge (full-autonomy would auto-merge on green).",
     "deps": [],
     "links": [
         {"kind": "github_pr", "label": "gh-stats#94 fix(rate-limit)", "url": "/pull/94"},
         {"kind": "github_issue", "label": "auto: alert GHS-0311", "url": "/issues/x"}]},

    {"id": "EVC-0074", "proj": "evc", "area_id": "evc",
     "title": "Fix motor sync on left rear", "pri": 1, "deadline_hours": 96,
     "effort_hours": 5, "life": "queued", "agent": "idle", "source": "slack",
     "summary": "Encoder counts drift ~3% between rear motors above 20 km/h; suspect CAN timing.",
     "body": "From #autonomy Slack: left-rear encoder desyncs from right-rear under load. Reproduces above 20 km/h. Hypothesis: CAN frame jitter on the VESC bus starves the sync loop. Check bus load %, confirm frame IDs aren't colliding with the IMU stream, consider raising sync-loop rate to 200Hz.",
     "report": None, "result": None,
     "deps": [{"id": "EVC-0071", "title": "CAN bus load profiling", "done": True}],
     "links": [{"kind": "slack_message", "label": "#autonomy · thread", "url": "slack"}]},

    {"id": "MER-0093", "proj": "merlin", "area_id": "ideas_lab",
     "title": "Port edge extractor to Rubik Pi 3", "pri": 1, "deadline_hours": 144,
     "effort_hours": 8, "life": "queued", "agent": "idle", "source": "github",
     "summary": "Cross-compile the metric edge stage for the Rubik Pi NPU and benchmark vs Orin Nano.",
     "body": "Move the edge-reconstruction stage off the Jetson Orin Nano onto the Rubik Pi 3 to free the Orin for the planner. Needs INT8 quantization of the extractor, a QNN delegate path, and a latency comparison at 640×480. Target < 22ms/frame.",
     "report": None, "result": None,
     "deps": [{"id": "MER-0088", "title": "INT8 quant of extractor", "done": False}],
     "links": [{"kind": "github_issue", "label": "ShayManor/Merlin #93", "url": "/issues/93"}]},

    {"id": "STA-0044", "proj": None, "area_id": "stat511",
     "title": "STAT 511 · Problem Set 4", "pri": 1, "deadline_hours": 72,
     "effort_hours": 4, "life": "queued", "agent": "idle", "source": "brightspace",
     "summary": "MLE, sufficient statistics, and a Fisher-information derivation. PDF pulled from Brightspace.",
     "body": "Brightspace: PS4 covers maximum likelihood estimation, sufficiency + the factorization theorem, and Cramér-Rao lower bound. 6 problems. Problem 5 asks for the Fisher information of a Gamma(α, β) with known β. Due 11:59pm.",
     "report": None, "result": None, "deps": [],
     "links": [
         {"kind": "brightspace", "label": "STAT 511 · PS4", "url": "bs"},
         {"kind": "file", "label": "ps4.pdf", "url": "attach"}]},

    {"id": "GHS-0308", "proj": "ghstats", "area_id": "side",
     "title": "SEO: programmatic profile pages", "pri": 2, "deadline_hours": 288,
     "effort_hours": 6, "life": "queued", "agent": "idle", "source": "manual",
     "summary": "Generate indexable per-user stat pages to break the traffic plateau.",
     "body": "User growth flat ~3.8k/wk. Hypothesis: no long-tail SEO surface. Generate static, cacheable /u/<handle> pages with OG images, sitemap, and schema.org markup. Measure index coverage in Search Console after 2 weeks.",
     "report": None, "result": None, "deps": [],
     "links": [{"kind": "github_issue", "label": "gh-stats #308", "url": "/issues/308"}]},

    {"id": "GPU-0021", "proj": "gpufindr", "area_id": "side",
     "title": "Stale prices on 2 providers", "pri": 2, "deadline_hours": 120,
     "effort_hours": 3, "life": "queued", "agent": "idle", "source": "alert",
     "summary": "Scraper for Lambda + RunPod returning cached data > 6h old; freshness caution.",
     "body": "Freshness monitor shows lambda + runpod feeds > 6h stale. Their markup changed; selectors likely broke. Re-derive selectors, add a freshness alert at 2h, backfill.",
     "report": None, "result": None, "deps": [],
     "links": [{"kind": "github_issue", "label": "gpufindr #21", "url": "/issues/21"}]},

    {"id": "MER-0088", "proj": "merlin", "area_id": "ideas_lab",
     "title": "INT8 quantization of extractor", "pri": 2, "deadline_hours": None,
     "effort_hours": 5, "life": "backburner", "agent": "idle", "source": "manual",
     "summary": "Post-training INT8 quant with a calibration set from the lab hallway captures.",
     "body": "Prereq for the Rubik Pi port. Build a 300-frame calibration set from hallway captures, run PTQ, verify edge-F1 stays within 2% of FP16.",
     "report": None, "result": None, "deps": [], "links": []},

    {"id": "RV-0012", "proj": "rviewer", "area_id": "side",
     "title": "Add citation-graph hover cards", "pri": 3, "deadline_hours": None,
     "effort_hours": 3, "life": "backburner", "agent": "idle", "source": "manual",
     "summary": "Show a mini citation neighborhood on hover over any paper node.",
     "body": "Low stakes, full autonomy. On hover over a paper, fetch its 5 most-cited neighbors from the Semantic Scholar API and render a small card. Nice-to-have.",
     "report": None, "result": None, "deps": [], "links": []},
]

# ---------------------------------------------------------------- hosts
SAMPLE_HOSTS = [
    {"id": "jetson", "name": "Jetson Orin Nano", "kind": "intermittent", "icon": "Cpu",
     "tag": "INTERMITTENT · onboard", "loc": "EVC kart"},
    {"id": "rubikpi", "name": "Rubik Pi 3", "kind": "intermittent", "icon": "HardDrive",
     "tag": "INTERMITTENT · onboard", "loc": "EVC kart"},
]

# ---------------------------------------------------------------- containers
SAMPLE_CONTAINERS = [
    {"id": "merlin-planner", "proj": "merlin", "host": "jetson", "role": "planner", "status": "los",
     "cpu": "—", "cpu_n": 0, "mem": "—", "err": "—", "rps": "—", "p95": "—", "restarts": 0, "up": "LOS", "image": "merlin/planner:orin"},
    {"id": "merlin-edge", "proj": "merlin", "host": "jetson", "role": "perception", "status": "los",
     "cpu": "—", "cpu_n": 0, "mem": "—", "err": "—", "rps": "—", "p95": "—", "restarts": 0, "up": "LOS", "image": "merlin/edge:orin"},
    {"id": "edge-npu", "proj": "merlin", "host": "rubikpi", "role": "perception", "status": "los",
     "cpu": "—", "cpu_n": 0, "mem": "—", "err": "—", "rps": "—", "p95": "—", "restarts": 0, "up": "LOS", "image": "merlin/edge:qnn"},
]

# ---------------------------------------------------------------- Delphi demo
SAMPLE_SKILLS = [
    {"id": "debug", "name": "debug-issue", "on": True, "trigger": "on error / cau / flt",
     "desc": "Root-cause a failing container or ticket from logs before any fix"},
    {"id": "fix", "name": "fix-project", "on": True, "trigger": "manual / cau|flt",
     "desc": "Bring a degraded project back to green within its autonomy ceiling"},
    {"id": "triage", "name": "triage-ticket", "on": True, "trigger": "on new ticket",
     "desc": "Enrich + route an incoming ticket so it's ready to execute"},
    {"id": "research", "name": "research", "on": True, "trigger": "manual / open question",
     "desc": "Answer a cross-cutting question from fleet evidence, citing every claim"},
    {"id": "dispatch", "name": "dispatch-agents", "on": True, "trigger": "manual / batch work",
     "desc": "Fan independent code work into parallel Claude Code runs, each within its ceiling"},
    {"id": "analyze", "name": "analyze-project", "on": True, "trigger": "manual / project review",
     "desc": "Grounded health + risk report for one project from spec, containers, tickets, logs"},
    {"id": "experiment", "name": "run-experiment", "on": True, "trigger": "manual / perf regression",
     "desc": "Test one hypothesis with a single controlled change, measured before and after"},
]

SAMPLE_RUNS = [
    {"ticket": "GHS-0311", "kind": "execute", "status": "needs review", "cost": "$0.42", "when": "12m ago"},
    {"ticket": "GRD-0182", "kind": "enrich", "status": "done", "cost": "$0.03", "when": "1h ago"},
    {"ticket": "STA-0044", "kind": "enrich", "status": "done", "cost": "$0.05", "when": "3h ago"},
    {"ticket": "EVC-0074", "kind": "enrich", "status": "done", "cost": "$0.04", "when": "5h ago"},
]

SAMPLE_SESSIONS = [
    {"id": "s1", "title": "EKF drift on the kart", "ts": "Yesterday", "msgs": [
        {"who": "me", "text": "Why is the EKF drifting on the EVC kart?"},
        {"who": "flight", "text": "The GEM1305 RTK fix was dropping to float during the sweep. I correlated the covariance spikes with EVC-0071 — CAN bus load hitting 82%. Raising the IMU publish rate to 200Hz and re-timing the fusion loop settled it.", "tools": ["queue", "vm"]},
    ]},
    {"id": "s2", "title": "Guardrail rebuttal plan", "ts": "2d ago", "msgs": [
        {"who": "me", "text": "Draft a plan for the Guardrail rebuttal"},
        {"who": "flight", "text": "R2's ablation is the crux. I outlined a 3-point response and staged the sweep under GRD-0182. The teacher-gate isolation is the strongest evidence — cosine-gated held +1.2 mIoU at heavy shift.", "tools": ["brightspace", "queue"]},
    ]},
    {"id": "s3", "title": "gh-stats SEO ideas", "ts": "Mar 3", "msgs": [
        {"who": "me", "text": "How do I break the gh-stats traffic plateau?"},
        {"who": "flight", "text": "Programmatic per-profile pages are the highest-leverage move — indexable long-tail surface you don't have yet. Filed as GHS-0308 with OG images + schema.org markup.", "tools": ["github", "vm"]},
    ]},
]


# Analytics station demo traffic (gh-stats + GPUFindr). Deterministic: a hash
# stands in for randomness and every timestamp hangs off ANALYTICS_NOW, so the
# E2E gate sees the same page on every run.
ANALYTICS_NOW = 1794340800.0      # 2026-11-10 12:00 America/Los_Angeles
_GHS_USERS = ["octocat", "torvalds", "sindresorhus", "gaearon", "yyx990803", "tj", "kentcdodds",
              "addyosmani", "jdoe", "alice-dev", "mrdoob", "antfu", "rauchg", "shadcn", "leerob",
              "bradtraversy", "wesbos", "getify", "mpj", "fireship-io", "t3dotgg", "jessfraz",
              "bkeepers", "defunkt", "mojombo", "pjhyett", "wycats", "dhh", "fat", "mdo"]
_GPUS = ["rtx 5090", "h100", "a100", "rtx 4090", "l40s"]
_PROVIDERS = ["runpod", "vast", "lambda", "lium", "azure"]


def _r(*key):
    import hashlib
    return int(hashlib.sha256(repr(key).encode()).hexdigest()[:8], 16) / 2 ** 32


def _hour_weight(h):
    """Diurnal load curve peaking mid-afternoon."""
    return 0.25 + 0.75 * max(0.0, 1 - abs(h - 15) / 9)


def sample_analytics():
    """(ghstats users, camo widget loads, web hits, README checks) as dicts. Fetch tracking
    starts 20 days before ANALYTICS_NOW, like a deploy partway into a range.

    Every seventh user enrolled but never embedded (an editor preview or a
    scanner-made name), so they get no proxy loads at all."""
    day = 86400.0
    users, loads, hits, readmes = [], [], [], []
    for i, name in enumerate(_GHS_USERS):
        users.append({"username": name, "oauth": i % 4 == 0, "enrolled_at": "2026-05-01T00:00:00Z"})
        kind = "none" if i % 7 == 6 else "stopped" if i % 5 == 4 else "live"
        if kind == "none":
            continue
        # Profile README: still linked for live users, removed when they stopped.
        readmes.append({"username": name.lower(), "embedded": kind == "live", "checked_at": ANALYTICS_NOW - 600,
                        "first_embedded": ANALYTICS_NOW - 20 * day,
                        "removed_at": None if kind == "live" else ANALYTICS_NOW - (8 + _r("end", i) * 5) * day})
        start = min(20, int(10 + _r("start", i) * 150))       # days ago it began (or tracking did)
        end = 0 if kind == "live" else int(8 + _r("end", i) * 5)    # stopped 8–12 days ago
        rate = 3 + int(_r("rate", i) * 25)
        for ago in range(start, end - 1, -1):
            for h in range(24 if ago else 16):              # nothing after "now"
                n = int(rate * _hour_weight(h) / 24 + _r("ev", i, ago, h))
                for k in range(n):
                    loads.append({"username": name.lower(),
                                  "ts": ANALYTICS_NOW - ago * day - (15 - h) * 3600 + k * 97,
                                  "widget": "composite" if k % 3 else "top-langs"})
    for v in range(40):
        site = "gpufindr" if v % 3 else "ghstats"
        for visit in range(1 + int(_r("visits", v) * 4)):
            t = ANALYTICS_NOW - int(_r("when", v, visit) * 13 * day) - 3600
            for step in range(1 + int(_r("steps", v, visit) * 6)):
                ts = t + step * (20 + int(_r("gap", v, visit, step) * 120))
                path, query = "/", ""
                if site == "gpufindr" and step:
                    path = "/gpus"
                    query = f"name={_GPUS[v % 5]}&source={_PROVIDERS[(v + step // 3) % 5]}&limit=500"
                elif site == "ghstats" and step:
                    path = f"/api/{_GHS_USERS[v % 30]}/settings"
                hits.append({"site": site, "ts": ts, "visitor": f"v{v:03d}{site[:3]}", "path": path,
                             "query": query, "status": 200})
    return users, loads, hits, readmes
