"""rb web serve: the read-only hub page (docs/design/2026-11-10-sync-and-hub-page.md, section 6.6 and 7).

Shows stored conversations, job records, pending approvals, the sync state and a status summary
(/status, docs/design/2026-11-11-hub-status-page.md). A request reads
files (the ledger through `threads.load`, stored bodies, the sync status file, the board cache)
and writes nothing (except `/enter`, which consumes an access key in `web/access.json`), opens no node connection and starts no process. Every route except /healthz needs a session
cookie obtained with a one-time key (`rb_host.webaccess`). Stdlib HTTP server on
loopback; GET and HEAD only; no script, no form, no external resource. This module imports
neither `mcp` nor `rb_host.server` nor `rb_host.board` at module level (`board` is loaded on the
first /nodes request).
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from rb_node.withheld import Withheld

from . import configure, jobs, share, threads, webaccess
from .webaccess import AccessError

DEFAULT_PORT = 8767
ROUTE = re.compile(r"^/(?:|threads|jobs|nodes|status|healthz|enter|"
                   r"thread/([A-Za-z0-9][A-Za-z0-9._-]{0,127}))$")
CSP = ("default-src 'none'; style-src 'unsafe-inline'; img-src 'none'; form-action 'none'; "
       "base-uri 'none'; frame-ancestors 'none'")
LOOPBACK_BINDS = ("127.0.0.1",)
MAX_THREAD_ROWS = 500
INDEX_THREADS = 10
STYLE = ("body{font-family:system-ui,sans-serif;margin:16px;max-width:1200px}"
         "table{border-collapse:collapse;margin:4px 0 16px}td,th{border:1px solid #bbb;"
         "padding:3px 8px;text-align:left;vertical-align:top}"
         "pre{white-space:pre-wrap;word-break:break-word;background:#f4f4f4;padding:6px}"
         "code{background:#eee;padding:0 3px}.err{color:#b00020}.stale{color:#a15c00}"
         ".banner{background:#fff3cd;padding:4px 8px;margin:4px 0}"
         ".rec{border-top:1px solid #bbb;margin-top:12px}")
_NAMES = {"": "index", "threads": "threads", "jobs": "jobs", "nodes": "nodes",
          "status": "status", "healthz": "healthz", "enter": "enter"}
NEED_KEY = 'access key required: run "rb web key" in a hub terminal and open the address it prints'


# -- addressing ---------------------------------------------------------------------------
def allowed_hosts(port: int) -> frozenset:
    """The only Host header values served (lowercase)."""
    return frozenset(["127.0.0.1:%d" % port, "localhost:%d" % port, "[::1]:%d" % port])


def route_of(raw_target: str) -> Tuple[str, Optional[str]]:
    """Match the raw request target before any percent-decoding; the query part is ignored."""
    path = raw_target.split("?", 1)[0]
    m = ROUTE.fullmatch(path)
    if m is None:
        return ("other", None)
    if m.group(1) is not None:
        return ("thread", m.group(1))
    return (_NAMES[path.lstrip("/")], None)


# -- html helpers --------------------------------------------------------------------------
class Raw(str):
    """Markup that is already escaped."""


def _e(v: Any) -> str:
    return html.escape(str(v), quote=True)


def _cell(c: Any) -> str:
    return str(c) if isinstance(c, Raw) else _e(c)


def _table(head: List[str], rows: List[List[Any]], empty: str = "(none)") -> str:
    if not rows:
        return "<p>%s</p>" % _e(empty)
    th = "".join("<th>%s</th>" % _e(h) for h in head)
    body = "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % _cell(c) for c in r) for r in rows)
    return "<table><tr>%s</tr>%s</table>" % (th, body)


def _t(wh: Withheld, v: Any, limit: int = 300) -> str:
    """Free text from a record: cleaned, and replaced when it matches a withheld pattern."""
    s = jobs.clean(v, 100000)
    return "(withheld)" if wh.name_hit(s) else s[:limit]


def _link(wh: Withheld, mid: Any) -> Raw:
    """A link to /thread/<id> only for ids the route accepts; the label is masked."""
    s = str(mid)
    label = _t(wh, s, 128)
    if label != "(withheld)" and route_of("/thread/" + s)[0] == "thread":
        return Raw('<a href="/thread/%s">%s</a>' % (_e(s), _e(label)))
    return Raw(_e(label))


def _age(seconds: Optional[float]) -> str:
    if seconds is None:
        return "unknown age"
    s = int(seconds)
    if s < 120:
        return "%d s ago" % s
    if s < 7200:
        return "%d min ago" % (s // 60)
    if s < 172800:
        return "%d h ago" % (s // 3600)
    return "%d d ago" % (s // 86400)


NAV = ('<nav><a href="/">overview</a> | <a href="/threads">threads</a> | '
       '<a href="/jobs">jobs</a> | <a href="/nodes">nodes</a> | <a href="/status">status</a></nav>')


def _page(title: str, body: str, refresh: int) -> bytes:
    return ('<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta http-equiv="refresh" content="%d"><title>%s</title><style>%s</style></head>'
            "<body>\n<h1>%s</h1>\n%s\n<p>Read only: this page changes nothing.</p>\n"
            "%s</body></html>\n" % (refresh, _e(title), STYLE, _e(title), NAV, body)).encode("utf-8")


def _statuses(cfg: Any) -> Dict[str, Optional[dict]]:
    """Each node's sync status file, read once per request."""
    return {n: threads.read_status(cfg, n) for n in sorted(cfg.nodes)}


def _banners(cfg: Any, wh: Withheld, statuses: Dict[str, Optional[dict]]) -> str:
    out = []
    if wh.source_error:
        out.append("Withheld pattern file is %s: only the five built-in patterns are applied "
                   "to what this page shows." % wh.source_error)
    elif wh.extra_count == 0:
        out.append("Withheld pattern file gives no usable pattern (%d rejected): only the five "
                   "built-in patterns are applied to what this page shows."
                   % wh.rejected_count)
    elif wh.rejected_count:
        out.append("%d pattern(s) in the withheld pattern file do not compile and are ignored."
                   % wh.rejected_count)
    for n in sorted(cfg.nodes):
        st = statuses.get(n)
        extra = st.get("withheld_extra") if st else None
        if isinstance(extra, int) and not isinstance(extra, bool) and extra == 0:
            out.append("Node %s reports withheld_extra 0: it loaded no pattern file and applies "
                       "only the five built-in patterns." % _t(wh, n, 60))
    return "".join('<p class="banner">%s</p>\n' % _e(b) for b in out)


# -- sections ------------------------------------------------------------------------------
def _nodes_table(cfg: Any, wh: Withheld, statuses: Dict[str, Optional[dict]]) -> str:
    rows = []
    counts = threads.undelivered_counts(cfg)
    for n in sorted(cfg.nodes):
        s = threads.summary(cfg, n, statuses.get(n), counts)
        st = statuses.get(n) or {}
        if not s["synced"]:
            state = Raw("never synced")
            last_ok = ""
        else:
            state = "ok" if s["ok"] else "%s at %s" % (s["error"], s["stage"])
            last_ok = Raw("%s (%s)%s" % (_e(s["last_ok_at"]), _e(_age(s["age_s"])),
                                         ' <span class="stale">stale</span>' if s["stale"] else ""))
        head = st.get("tree_head")
        tree = (str(head)[:12] + ("" if st.get("tree_dirty") is None
                                  else " dirty %s" % st.get("tree_dirty"))) if head else ""
        rows.append([_t(wh, n, 60), state, last_ok, s["last_attempt_at"] or "",
                     _t(wh, s["node_version"], 40), _t(wh, s["protocol"], 20),
                     _t(wh, s["withheld_extra"], 20), _t(wh, tree, 40), s["undelivered"]])
    return _table(["node", "sync", "last success", "last attempt", "node version", "protocol",
                   "withheld_extra", "tree", "undelivered"], rows, "(no nodes configured)")


def _gpus(rec: dict) -> str:
    g = rec.get("gpus")
    return ",".join(str(x) for x in g) if isinstance(g, list) else ""


def _job_cells(wh: Withheld, j: dict, commands: bool) -> List[Any]:
    what = ("cancel of %s" % j.get("target_job_id") if j.get("op") == "cancel"
            else j.get("config_name"))
    jid = _t(wh, j.get("id"), 80)
    row = [jid, j.get("op"), _t(wh, j.get("node"), 60), _t(wh, what), _gpus(j),
           _t(wh, j.get("gpu_hours"), 40), _t(wh, j.get("note")), j.get("created") or "",
           j.get("approved_at") or j.get("rejected_at") or ""]
    if commands:
        row.append(Raw("<code>rb approve %s</code><br><code>rb reject %s</code>"
                       % (_e(jid), _e(jid))) if j.get("status") == "pending_approval" else "")
    return row


JOB_HEAD = ["job", "operation", "node", "config or target", "gpus", "gpu_hours", "note",
            "created", "approved/rejected"]


def _pending_section(data: dict, wh: Withheld) -> str:
    pend = [j for j in data["jobs"] if j.get("status") == "pending_approval"]
    return _table(JOB_HEAD + ["commands (type them in a hub terminal)"],
                  [_job_cells(wh, j, True) for j in pend], "(no pending approvals)")


def _preview(cfg: Any, wh: Withheld, rec: dict) -> str:
    body = threads.read_body(cfg, rec, wh)
    if body["missing"]:
        return "(body not stored)"
    return body["text"].split("\n", 1)[0][:100]


def _threads_table(cfg: Any, wh: Withheld, tlist: List[dict]) -> str:
    rows = []
    for t in tlist:
        rows.append([_link(wh, t["id"]), _t(wh, t["node"], 60), _preview(cfg, wh, t["records"][0]),
                     len(t["records"]), t["last_at"], t["state"], t["undelivered"]])
    return _table(["thread", "node", "first line", "records", "last activity", "state",
                   "undelivered"], rows, "(no conversations stored)")


def _index(cfg: Any, wh: Withheld) -> bytes:
    data = threads.load(cfg)
    statuses = _statuses(cfg)
    body = (_banners(cfg, wh, statuses) + "<h2>Nodes</h2>\n" + _nodes_table(cfg, wh, statuses)
            + "<h2>Pending approvals</h2>\n" + _pending_section(data, wh)
            + "<h2>Latest conversations</h2>\n"
            + _threads_table(cfg, wh, data["threads"][:INDEX_THREADS]))
    return _page("Research bridge", body, 30)


def _threads_page(cfg: Any, wh: Withheld) -> bytes:
    data = threads.load(cfg)
    shown = data["threads"][:MAX_THREAD_ROWS]
    more = len(data["threads"]) - len(shown)
    body = _banners(cfg, wh, _statuses(cfg)) + _threads_table(cfg, wh, shown)
    if more > 0:
        body += "<p>%d more not shown.</p>\n" % more
    return _page("Conversations", body, 30)


def _event_info(cfg: Any, wh: Withheld, ev: dict) -> dict:
    text = threads.read_body(cfg, ev, wh, limit=4000)["text"]
    try:
        info = json.loads(text)
    except ValueError:
        info = {}
    return info if isinstance(info, dict) else {}


def _event_facts(cfg: Any, wh: Withheld, ev: dict,
                 info: Optional[dict] = None) -> Tuple[str, str, str]:
    """(time, status, git_head (12)) of an event record: the event cells of /jobs."""
    info = _event_info(cfg, wh, ev) if info is None else info
    return (threads.node_time(ev), _t(wh, info.get("status"), 40),
            _t(wh, info.get("git_head"), 100)[:12])


def _loose_events_section(cfg: Any, wh: Withheld, by_node: Dict[str, List[dict]]) -> str:
    """Events with no reply_to and no job link, one table per node (design 6.7 rule 3)."""
    parts = []
    for node in sorted(by_node):
        rows = []
        for ev in by_node[node]:
            info = _event_info(cfg, wh, ev)
            when, status, head = _event_facts(cfg, wh, ev, info)
            rows.append([when, _t(wh, ev.get("id"), 128), _t(wh, info.get("event"), 60),
                         status, head])
        parts.append("<h3>%s</h3>\n%s" % (_e(_t(wh, node, 60)), _table(
            ["time", "event id", "event", "status", "git_head"], rows)))
    if not parts:
        return ""
    return "<h2>Events without a thread</h2>\n" + "".join(parts)


def _jobs_page(cfg: Any, wh: Withheld) -> bytes:
    data = threads.load(cfg)
    order = ["pending_approval", "approved", "queued", "cancelled_requested", "rejected"]
    groups = {}  # type: Dict[str, List[dict]]
    for j in data["jobs"]:
        key = j.get("status") if j.get("status") in order else "other"
        groups.setdefault(str(key), []).append(j)
    parts = [_banners(cfg, wh, _statuses(cfg))]
    for key in order + ["other"]:
        js = groups.get(key)
        if not js:
            continue
        rows = []
        for j in sorted(js, key=lambda r: str(r.get("created")), reverse=True):
            fin = Raw("<br>".join(_e("%s %s %s" % _event_facts(cfg, wh, ev))
                                  for ev in j["events"]))
            rows.append(_job_cells(wh, j, True) + [fin])
        parts.append("<h2>%s (%d)</h2>\n%s" % (_e(key), len(js), _table(
            JOB_HEAD + ["commands (type them in a hub terminal)", "job_finished events"], rows)))
    if not data["jobs"]:
        parts.append("<p>(no job records)</p>\n")
    if data["orphan_events"]:
        rows = []
        for ev in data["orphan_events"]:
            when, status, head = _event_facts(cfg, wh, ev)
            rows.append([when, _t(wh, ev.get("node"), 60), status, head])
        parts.append("<h2>Events whose job is not in the ledger</h2>\n"
                     + _table(["time", "node", "status", "git_head"], rows))
    parts.append(_loose_events_section(cfg, wh, data["events_by_node"]))
    return _page("Jobs", "".join(parts), 60)


def _items_table(wh: Withheld, items: Any) -> str:
    rows = [i for i in items if isinstance(i, dict)] if isinstance(items, list) else []
    if not rows:
        return "<p>(no items)</p>"
    cols = []  # type: List[str]
    for r in rows:
        for k in r:
            if k not in cols:
                cols.append(k)
    return _table([_t(wh, c, 40) for c in cols],
                  [[_t(wh, r.get(c), 120) for c in cols] for r in rows])


def _status_dump(wh: Withheld, st: dict) -> str:
    rows = []
    for k in sorted(st):
        v = st[k]
        if isinstance(v, dict):
            v = ", ".join("%s=%s" % (a, b) for a, b in sorted(v.items()))
        rows.append([_t(wh, k, 40), _t(wh, v, 400)])
    return _table(["field", "value"], rows, "(no status file: rb sync has not run)")


def _nodes_page(cfg: Any, wh: Withheld) -> bytes:
    statuses = _statuses(cfg)
    parts = [_banners(cfg, wh, statuses)]
    try:
        from . import board  # loads rb_host.server (and so mcp) on the first request only
        loaded = board.load(cfg)
        by_id = {s.get("source"): s for s in loaded.get("sources", []) if isinstance(s, dict)}
        names = board.NODE_SOURCES
    except Exception:
        by_id, names = {}, ()
        parts.append('<p class="err">board cache unavailable</p>\n')
    for n in sorted(cfg.nodes):
        st = statuses.get(n) or {}
        parts.append("<h2>%s</h2>\n%s" % (_e(_t(wh, n, 60)), _status_dump(wh, st)))
        bmap = st.get("board") if isinstance(st.get("board"), dict) else {}
        for name in names:
            src = by_id.get("%s:%s" % (n, name))
            if src is None:
                continue
            title = "%s:%s" % (_t(wh, n, 60), name)
            if bmap.get(name) == "no_path":
                parts.append("<h3>%s</h3>\n<p>no path configured</p>\n" % _e(title))
                continue
            state = ("ok" if src.get("ok") else "error: %s" % _t(wh, src.get("error"), 60))
            stale = ' <span class="stale">stale</span>' if src.get("stale") else ""
            parts.append("<h3>%s</h3>\n<p>%s; fetched %s%s</p>\n%s\n" % (
                _e(title), _e(state), _e(src.get("fetched_at")), stale,
                _items_table(wh, src.get("items"))))
    return _page("Nodes", "".join(parts), 60)


# -- /status (docs/design/2026-11-11-hub-status-page.md §8) ----------------------------------
def _num(v: Any) -> str:
    return str(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else ""


def _src_errors(wh: Withheld, srcs: List[dict]) -> str:
    """One error line per failed source, beside the numbers it would have fed."""
    return "".join('<p class="err">%s: %s; the numbers above leave this source out</p>\n'
                   % (_e(_t(wh, s.get("id"), 80)), _e(_t(wh, s.get("error"), 40)))
                   for s in srcs if not s.get("ok"))


def _status_now(wh: Withheld, snap: dict, by_suffix: Dict[str, List[dict]]) -> str:
    exp = snap["experiments"]
    q, g = exp["queue"], exp["gpu"]
    rows = [[k, _num(q.get(k))] for k in ("queued", "running", "done", "failed")]
    rows += [["other state", _num(q.get("other"))],
             ["GPUs in use", "%s of %s" % (_num(g.get("in_use")), _num(g.get("total")))],
             ["pending approvals", Raw('%s (<a href="/jobs">jobs</a>)'
                                       % _e(_num(q.get("pending_approvals"))))],
             ["GPU-hours requested in the period", _num(g.get("gpu_hours_period"))]]
    return (_table(["", "all nodes"], rows)
            + _src_errors(wh, by_suffix.get("queue", []) + by_suffix.get("gpu", [])
                          + by_suffix.get("ledger", []))
            + '<p>Each node: <a href="/nodes">nodes</a>.</p>\n')


def _status_activity(wh: Withheld, snap: dict, ledger: List[dict]) -> str:
    keys = ("submits", "cancels", "approved", "finished", "failed", "sent", "received")
    rows = [[_t(wh, r.get("date"), 10)] + [_num(r.get(k)) for k in keys]
            for r in snap["activity"] if isinstance(r, dict)]
    return (_table(["date (UTC)", "submitted", "cancels", "approved",
                    "job_finished", "of these failed", "sent", "received"], rows, "(no rows)")
            + _src_errors(wh, ledger))


def _no_source(what: str, key: str, src: Optional[dict], wh: Withheld) -> Optional[str]:
    if src is None or src.get("error") == "not_configured":
        return "<p>No %s source is configured (host.json share.%s).</p>\n" % (what, key)
    if not src.get("ok"):
        return '<p class="err">%s source: %s</p>\n' % (what, _e(_t(wh, src.get("error"), 40)))
    return None


def _node_sessions_lines(wh: Withheld, n: dict) -> str:
    """The lines of one node in the Sessions section (docs/design/2026-11-11-node-sessions.md
    §8 "Page"): one per state, and with numbers the counts that are above 0."""
    name = _e(_t(wh, n.get("node"), 40))
    state = n.get("state")
    if state == "unsupported":
        return ("<p>node %s does not offer the sessions operation (update rb_node on the "
                "node).</p>\n" % name)
    if state == "not_configured":
        return ("<p>sessions directory is not configured on node %s (<code>rb-node config set "
                "sessions_dir ...</code> on the node console).</p>\n" % name)
    if state != "ok":
        return '<p class="err">node %s sessions: error %s</p>\n' % (
            name, _e(_t(wh, n.get("error"), 40)))
    out = ["<p>node %s: %s session(s) in the period, %s active hours; %s active within 15 "
           "minutes before the fetch at %s</p>\n"
           % (name, _num(n.get("sessions")), _num(n.get("active_h")), _num(n.get("active_now")),
              _e(_t(wh, n.get("fetched_at") or "an unknown time", 40)))]
    if n.get("outside"):
        out.append("<p>node %s: %s session(s) outside the research tree (counted, not "
                   "listed).</p>\n" % (name, _num(n.get("outside"))))
    if n.get("unparsed"):
        out.append('<p class="err">node %s: %s of %s record file(s) the node could not read as '
                   "sessions</p>\n" % (name, _num(n.get("unparsed")), _num(n.get("files"))))
    if n.get("ignored"):
        out.append("<p>node %s: %s file(s) in the node's sessions directory are not session "
                   "records (ignored)</p>\n" % (name, _num(n.get("ignored"))))
    for key, how, where in (("deeper", "high", "deeper"), ("shallower", "low", "shallower")):
        if n.get(key):
            out.append('<p class="err">node %s: the sessions directory on the node looks one '
                       "level too %s: %s session record file(s) are one level %s (see the check "
                       "<code>sessions</code> of <code>rb-node doctor</code> on the node "
                       "console)</p>\n" % (name, how, _num(n.get(key)), where))
    if n.get("skipped"):
        out.append('<p class="err">node %s: %s session(s) of the last answer failed the checks '
                   "on the hub and were left out</p>\n" % (name, _num(n.get("skipped"))))
    if n.get("truncated"):
        by = [b for b in n.get("truncated_by") or [] if isinstance(b, str)]
        out.append("<p>node %s: the last fetch stopped at a per-call bound%s; the next passes "
                   "continue.</p>\n" % (name, " (%s)" % _e(", ".join(by)) if by else ""))
    return "".join(out)


def _status_sessions(wh: Withheld, snap: dict, src: Optional[dict]) -> str:
    sess = snap["sessions"]
    tot = sess.get("totals", {})
    cost = _num(tot.get("cost_usd"))
    nodes = [n for n in sess.get("nodes", []) if isinstance(n, dict)]
    none = _no_source("session", "calendar_sessions", src, wh)
    if none is not None and not nodes:
        return none + ("<p>cost (USD) %s</p>\n" % _e(cost) if cost else "")
    parts = []
    if none is None:
        parts.append("<p>sessions %s, routines %s, active hours %s%s</p>\n" % (
            _num(tot.get("sessions")), _num(tot.get("routines")), _num(tot.get("active_h")),
            _e(", cost (USD) %s" % cost) if cost else ""))
    else:
        if src is not None and src.get("error") != "not_configured":
            parts.append(none)  # the file source failed: its error line
        if cost:
            parts.append("<p>cost (USD) %s</p>\n" % _e(cost))
    parts.extend(_node_sessions_lines(wh, n) for n in nodes)
    if any(n.get("state") == "ok" for n in nodes):
        parts.append("<p>active now (all nodes): %s</p>\n" % _num(sess.get("active_now")))
    rows = [[_t(wh, r.get("date"), 10), _t(wh, r.get("lane"), 40), _t(wh, r.get("project"), 60),
             _num(r.get("count")), _num(r.get("active_h"))]
            for r in sess.get("per_day", []) if isinstance(r, dict)]
    return "".join(parts) + _table(["date (UTC)", "lane", "project", "sessions", "active hours"],
                                   rows, "(no sessions in the period)")


def _status_runs(wh: Withheld, snap: dict, src: Optional[dict]) -> str:
    none = _no_source("run", "runs", src, wh)
    if none is not None:
        return none
    rows = [[_t(wh, r.get("date"), 10), _t(wh, r.get("project"), 60), _num(r.get("started")),
             _num(r.get("finished")), _num(r.get("failed"))]
            for r in snap["experiments"].get("runs_per_day", []) if isinstance(r, dict)]
    return _table(["date (UTC)", "project", "started", "finished", "failed"], rows,
                  "(no runs in the period)")


def _status_sources(wh: Withheld, snap: dict) -> str:
    rows = []
    for s in snap["sources"]:
        age = share.age_s(s.get("fetched_at"))
        unset = s.get("error") in ("not_configured", "no_path", "unsupported")
        rows.append([_t(wh, s.get("id"), 80),
                     "ok" if s.get("ok") else "no path configured" if s.get("error") == "no_path"
                     else "not offered by the node" if s.get("error") == "unsupported"
                     else "not configured" if unset
                     else "error: %s" % _t(wh, s.get("error"), 40),
                     _t(wh, s.get("fetched_at") or "", 40), _age(age) if age is not None else "",
                     Raw('<span class="stale">stale</span>') if s.get("stale") and not unset
                     else ""])
    return _table(["source", "state", "fetched", "age", "stale"], rows)


def _status_page(cfg: Any, wh: Withheld) -> bytes:
    parts = [_banners(cfg, wh, _statuses(cfg))]
    try:
        snap = share.snapshot(cfg)
    except Exception:  # no exception text on the page
        parts.append('<p class="err">status summary unavailable</p>\n')
        return _page("Status", "".join(parts), 60)
    srcs = [s for s in snap["sources"] if isinstance(s, dict)]
    by_id = {s.get("id"): s for s in srcs}
    by_suffix = {}  # type: Dict[str, List[dict]]
    for s in srcs:
        by_suffix.setdefault(str(s.get("id")).rsplit(":", 1)[-1], []).append(s)
    per = snap["period"]
    parts.append("<p>Period: %s to %s (UTC days).</p>\n" % (_e(per["from"]), _e(per["to"])))
    parts.append("<h2>Now</h2>\n" + _status_now(wh, snap, by_suffix))
    parts.append("<h2>Per day</h2>\n" + _status_activity(wh, snap, by_suffix.get("ledger", [])))
    parts.append("<h2>Sessions</h2>\n" + _status_sessions(wh, snap, by_id.get("calendar:sessions")))
    parts.append("<h2>Runs</h2>\n" + _status_runs(wh, snap, by_id.get("runs")))
    tracks = [t for t in snap["experiments"].get("tracks", []) if isinstance(t, dict)]
    if tracks:
        rows = [[_t(wh, t.get("track"), 60), _t(wh, t.get("stage"), 4),
                 _age(t.get("last_event_age_s"))] for t in tracks]
        parts.append("<h2>Stages</h2>\n" + _table(["track", "stage", "last event"], rows))
    parts.append("<h2>Sources</h2>\n" + _status_sources(wh, snap))
    if snap.get("dropped"):
        parts.append("<p>%s item(s) dropped by the withheld re-check.</p>\n"
                     % _e(_num(snap["dropped"])))
    return _page("Status", "".join(parts), 60)


def _attachment_section(cfg: Any, wh: Withheld, rec: dict) -> str:
    att = threads.attachments(cfg, rec, wh)
    rows = [[f["name"], f["bytes"], str(f["sha256"])[:12], f["status"]] for f in att["files"]]
    if not rows:  # no provenance file: names from the ledger record, still masked
        names = rec.get("files") if rec.get("direction") == "in" else rec.get("attachments")
        rows = [[_t(wh, nm, 200), "", "", ""] for nm in names] if isinstance(names, list) else []
    out = _table(["attachment", "bytes", "sha256 (12)", "status"], rows, "(no attachments)")
    nq = max(len(att["quarantined"]), int(rec.get("quarantined") or 0)
             if isinstance(rec.get("quarantined"), int) else 0)
    if nq:
        reasons = ", ".join(q["reason"] for q in att["quarantined"])
        out += "<p>quarantined files: %d%s</p>" % (nq, _e(" (%s)" % reasons) if reasons else "")
    return out


def _thread_page(cfg: Any, wh: Withheld, anyid: str) -> Tuple[int, str, bytes]:
    data = threads.load(cfg)
    tid = data["by_msg"].get(anyid)
    t = next((x for x in data["threads"] if x["id"] == tid), None)
    if t is None:
        return 404, "text/plain; charset=utf-8", b"not found"
    in_thread = {r["id"] for r in t["records"]}
    parts = [_banners(cfg, wh, _statuses(cfg)),
             "<p>thread %s · node %s · state <b>%s</b> · %d records</p>\n" % (
                 _e(_t(wh, t["id"], 128)), _e(_t(wh, t["node"], 60)), _e(t["state"]),
                 len(t["records"]))]
    for r in t["records"]:
        inbound = r.get("direction") == "in"
        kind = r.get("msg_kind") or "message"
        facts = [("time", threads.node_time(r)),
                 ("direction", "node to hub" if inbound else "hub to node"), ("kind", kind),
                 ("from_session", _t(wh, r.get("from_session"), 120)),
                 ("status", _t(wh, r.get("status"), 40))]
        if inbound and r.get("delivered") is False:
            facts.append(("poll", "not yet returned by poll"))
        rt = r.get("reply_to")
        if isinstance(rt, str) and rt:
            facts.append(("reply_to", _link(wh, rt) if rt in in_thread else
                          _t(wh, rt, 128) + (" (unknown)" if r["id"] in t["reply_to_unknown"]
                                             else "")))
        body = threads.read_body(cfg, r, wh)
        if body["missing"]:
            shown = "<p>%s</p>" % ("body file missing" if inbound else "body not stored")
        else:
            shown = "<pre>%s</pre>" % _e(body["text"])
        parts.append('<div class="rec"><h3>%s</h3>\n%s\n%s\n%s</div>\n' % (
            _e(_t(wh, r.get("id"), 128)),
            _table(["field", "value"], [[k, v] for k, v in facts]),
            _attachment_section(cfg, wh, r), shown))
    return 200, "text/html; charset=utf-8", _page("Thread", "".join(parts), 60)


def _healthz() -> bytes:
    """Liveness only: this route needs no session, so it carries no data of the hub."""
    return json.dumps({"ok": True}).encode("utf-8")


def render(cfg: Any, route: str, arg: Optional[str]) -> Tuple[int, str, bytes]:
    """(status, content type, body) for one route. Reads files only."""
    html_type = "text/html; charset=utf-8"
    if route == "healthz":
        return 200, "application/json; charset=utf-8", _healthz()
    wh = Withheld.load(Path(cfg.withheld_patterns_file))
    if route == "index":
        return 200, html_type, _index(cfg, wh)
    if route == "threads":
        return 200, html_type, _threads_page(cfg, wh)
    if route == "jobs":
        return 200, html_type, _jobs_page(cfg, wh)
    if route == "nodes":
        return 200, html_type, _nodes_page(cfg, wh)
    if route == "status":
        return 200, html_type, _status_page(cfg, wh)
    if route == "thread" and arg is not None:
        return _thread_page(cfg, wh, arg)
    return 404, "text/plain; charset=utf-8", b"not found"


# -- server ----------------------------------------------------------------------------------
class _Handler(BaseHTTPRequestHandler):
    server_version = "rb-web"
    sys_version = ""
    timeout = 10  # an idle connection must not hold a handler thread forever

    def _raw(self) -> str:
        parts = str(getattr(self, "requestline", "")).split()
        return parts[1] if len(parts) == 3 else ""

    def _plain(self, code: int, text: str, head: bool = False) -> None:
        body = text.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if not head:
            self.wfile.write(body)

    def _session_ok(self) -> bool:
        """Any value under the exact cookie name may be the session token (at most 8 tried);
        junk in other cookies or duplicates of the name does not matter."""
        name = cookie_name(self.server.server_address[1])  # type: ignore[attr-defined]
        tried = 0
        for line in self.headers.get_all("Cookie") or []:
            for part in str(line).split(";"):
                k, sep, v = part.partition("=")
                if sep and k.strip() == name:
                    tried += 1
                    if webaccess.session_ok(self.server.cfg, v.strip()):  # type: ignore[attr-defined]
                        return True
                    if tried >= 8:
                        return False
        return False

    def _enter(self, raw: str, head: bool) -> None:
        """GET /enter?key=...: exchange a one-time key for a session cookie. HEAD never does."""
        keys = []  # type: List[str]
        skip = False
        purpose = " ".join((self.headers.get_all("Sec-Purpose") or [])
                           + (self.headers.get_all("Purpose") or [])).lower()
        if "prefetch" in purpose or "preview" in purpose:
            skip = True  # a prefetch or preview never uses a key; the 401 body is complete on GET
        if not (head or skip) and "?" in raw:
            keys = [v for k, v in urllib.parse.parse_qsl(raw.split("?", 1)[1].split("#")[0],
                                                          keep_blank_values=True) if k == "key"]
        got = webaccess.redeem(self.server.cfg, keys[0]) if len(keys) == 1 else None  # type: ignore[attr-defined]
        if got is None:
            return self._plain(401, NEED_KEY, head)
        token, seconds = got
        self.send_response(303)
        self.send_header("Location", "/")
        self.send_header("Set-Cookie", "%s=%s; HttpOnly; SameSite=Strict; Path=/; Max-Age=%d"
                         % (cookie_name(self.server.server_address[1]), token, seconds))  # type: ignore[attr-defined]
        self.send_header("Content-Length", "0")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()

    def _serve(self, head: bool) -> None:
        host = (self.headers.get("Host") or "").lower()
        if host not in self.server.allowed:  # type: ignore[attr-defined]
            return self._plain(403, "forbidden", head)
        raw = self._raw()
        route, arg = route_of(raw)
        if route == "other" or self.path.split("?", 1)[0] != raw.split("?", 1)[0]:
            return self._plain(404, "not found", head)
        if route == "enter":
            return self._enter(raw, head)
        if route != "healthz" and self.server.require_key and not self._session_ok():  # type: ignore[attr-defined]
            return self._plain(401, NEED_KEY, head)
        try:
            status, ctype, data = render(self.server.cfg, route, arg)  # type: ignore[attr-defined]
        except Exception:
            return self._plain(500, "error", head)
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        if not head:
            self.wfile.write(data)

    def do_GET(self) -> None:
        self._serve(False)

    def do_HEAD(self) -> None:
        self._serve(True)

    def _no_method(self) -> None:
        body = b"method not allowed"
        self.send_response(405)
        self.send_header("Allow", "GET, HEAD")
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Connection", "close")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)
        self.close_connection = True

    def send_error(self, code: int, message: Optional[str] = None,
                   explain: Optional[str] = None) -> None:
        if code == 501:
            return self._no_method()
        self.close_connection = True
        self._plain(code, "error", getattr(self, "command", None) == "HEAD")

    do_POST = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = _no_method

    def log_request(self, code: Any = "-", size: Any = "-") -> None:
        # method, route name and status only: no path, id, query, address or header
        sys.stderr.write("%s %s %s\n" % (getattr(self, "command", None) or "-",
                                         route_of(self._raw())[0], code))

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        pass


PROC_TCP = "/proc/net/tcp"


def _hexaddr(addr: Tuple[Any, ...]) -> str:
    """'127.0.0.1', 8767 as /proc/net/tcp writes it: little-endian IPv4 hex, ':', port hex."""
    parts = str(addr[0]).split(".")
    if len(parts) != 4:
        raise ValueError("not an IPv4 address")
    octets = [int(x) for x in parts]
    if any(not 0 <= o <= 255 for o in octets) or not 0 <= int(addr[1]) <= 65535:
        raise ValueError("not an IPv4 address")
    return "%02X%02X%02X%02X:%04X" % (octets[3], octets[2], octets[1], octets[0], int(addr[1]))


def socket_owner(tcp_text: str, client: Tuple[Any, ...], server: Tuple[Any, ...]) -> Optional[int]:
    """The uid column of the row of `/proc/net/tcp` text whose local address is `client` and
    whose remote address is `server` (the client's end of the connection), or None."""
    try:
        want_local, want_remote = _hexaddr(client), _hexaddr(server)
    except (ValueError, TypeError, IndexError):
        return None
    for line in tcp_text.splitlines()[1:]:
        f = line.split()
        if len(f) >= 8 and f[1].upper() == want_local and f[2].upper() == want_remote:
            try:
                return int(f[7])
            except ValueError:
                return None
    return None


def proc_tcp_readable() -> bool:
    try:
        with open(PROC_TCP, encoding="ascii") as fh:
            fh.readline()
        return True
    except OSError:
        return False


MAX_CONNECTIONS = 32  # connections in the account check or being served at once
QUEUE_SIZE = 128
REFUSAL_LOG_INTERVAL_S = 10.0


def _clock() -> float:
    return time.monotonic()


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = QUEUE_SIZE

    def __init__(self, *a: Any, **k: Any) -> None:
        self._slots = threading.BoundedSemaphore(MAX_CONNECTIONS)
        self._refused = 0
        self._last_log = None  # type: Optional[float]
        self._log_lock = threading.Lock()
        super().__init__(*a, **k)

    def _refuse(self) -> None:
        """Count a refusal; write at most one line per interval (no address, no port)."""
        with self._log_lock:
            self._refused += 1
            now = _clock()
            if self._last_log is not None and now - self._last_log < REFUSAL_LOG_INTERVAL_S:
                return
            n, self._refused, self._last_log = self._refused, 0, now
        sys.stderr.write("refused: %d connection(s) not owned by this account or over the limit\n"
                         % n)

    def verify_request(self, request: Any, client_address: Any) -> bool:
        """Runs in the accept thread, so it only takes a slot: at once, without blocking and
        without reading anything. The account check runs in the connection's own thread."""
        if self._slots.acquire(False):
            return True
        self._refuse()
        return False

    def process_request(self, request: Any, client_address: Any) -> None:
        try:
            super().process_request(request, client_address)
        except BaseException:
            self._slots.release()  # the thread never started, so its `finally` will not run
            raise

    def _owned(self, request: Any, client_address: Any) -> bool:
        if not self.peer_check:  # type: ignore[attr-defined]
            return True
        try:
            with open(PROC_TCP, encoding="ascii") as fh:
                uid = socket_owner(fh.read(), client_address, request.getsockname())
            return uid is not None and uid == os.getuid()
        except Exception:
            return False  # fail closed

    def process_request_thread(self, request: Any, client_address: Any) -> None:
        """The account check comes first, before any request byte is read."""
        try:
            if not self._owned(request, client_address):
                self._refuse()
                return
            self.finish_request(request, client_address)
        except Exception:
            self.handle_error(request, client_address)
        finally:
            self.shutdown_request(request)
            self._slots.release()

    def handle_error(self, request: Any, client_address: Any) -> None:
        sys.stderr.write("request error: %s\n" % sys.exc_info()[0].__name__)


def check_bind(bind: str, port: int) -> None:
    if bind not in LOOPBACK_BINDS:
        raise ValueError("--bind accepts only 127.0.0.1; from another machine use: "
                         "ssh -N -L %d:127.0.0.1:%d <hub>" % (port, port))
    if not 0 <= port <= 65535:
        raise ValueError("--port must be between 0 and 65535")


def cookie_name(port: int) -> str:
    """Cookies are not separated by port, so the port is part of the name."""
    return "rb_web_%d" % port


def make_server(cfg: Any, bind: str = "127.0.0.1", port: int = DEFAULT_PORT,
                require_key: bool = True, peer_check: bool = True) -> ThreadingHTTPServer:
    """Build (do not start) the page server. Only a loopback bind is accepted.

    `require_key=False` serves every route without a session. It exists only for tests that are
    about rendering; no command-line flag or config key reaches it. Likewise `peer_check=False`
    (accept connections of any account) is for tests only."""
    check_bind(bind, port)
    srv = _Server((bind, port), _Handler)
    srv.cfg = cfg  # type: ignore[attr-defined]
    srv.require_key = require_key  # type: ignore[attr-defined]
    srv.peer_check = peer_check  # type: ignore[attr-defined]
    srv.allowed = allowed_hosts(srv.server_address[1])  # type: ignore[attr-defined]
    return srv


def serve(cfg: Any, bind: str, port: int) -> None:
    srv = make_server(cfg, bind, port)
    sys.stderr.write("serving the read-only hub page on http://127.0.0.1:%d/\n"
                     % srv.server_address[1])
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


def _access_error(exc: Exception) -> str:
    return "error: %s; nothing was changed; to replace the file run: rb web key --revoke" % exc


def key_main(args: argparse.Namespace) -> int:
    """rb web key: issue a one-time access key, or revoke everything, or show counts."""
    if args.revoke or args.status:
        cfg = configure.host_cfg()
        if cfg is None:
            return 1
        if args.revoke:
            try:
                k, n = webaccess.revoke_all(cfg)
            except FileNotFoundError:
                print("error: the data directory %s does not exist; run: rb setup" % cfg.data_root)
                return 1
            except OSError as exc:
                print("error: cannot write the access file (%s)"
                      % (exc.strerror or type(exc).__name__))
                return 1
            print("revoked %d pending key(s) and %d session(s)" % (k, n))
        else:
            try:
                k, n = webaccess.counts_strict(cfg)
            except AccessError as exc:
                print(_access_error(exc))
                return 1
            print("%d pending key(s), %d live session(s)" % (k, n))
        return 0
    lo, hi = webaccess.KEY_MINUTES
    if not lo <= args.minutes <= hi:
        print("error: --minutes must be between %d and %d" % (lo, hi))
        return 1
    lo, hi = webaccess.SESSION_HOURS
    if not lo <= args.session_hours <= hi:
        print("error: --session-hours must be between %d and %d" % (lo, hi))
        return 1
    if not 1 <= args.port <= 65535:
        print("error: --port must be between 1 and 65535")
        return 1
    cfg = configure.host_cfg()
    if cfg is None:
        return 1
    try:
        key = webaccess.issue_key(cfg, args.minutes, args.session_hours)
    except AccessError as exc:
        print(_access_error(exc))
        return 1
    except FileNotFoundError:
        print("error: the data directory %s does not exist; run: rb setup" % cfg.data_root)
        return 1
    except OSError as exc:
        print("error: cannot write the access file (%s)" % (exc.strerror or type(exc).__name__))
        return 1
    expires = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() + args.minutes * 60))
    print("http://127.0.0.1:%d/enter?key=%s" % (args.port, key))
    print("the key works once and expires at %s (%d minutes)" % (expires, args.minutes))
    print("the browser session then lasts %d hours" % args.session_hours)
    return 0


def cli_main(args: argparse.Namespace) -> int:
    if args.action == "key":
        return key_main(args)
    try:
        check_bind(args.bind, args.port)
    except ValueError as exc:
        print("error: %s" % exc)
        return 1
    if not proc_tcp_readable():
        print("error: the hub page needs /proc/net/tcp to check who connects (Linux only)")
        return 1
    cfg = configure.host_cfg()
    if cfg is None:
        return 1
    try:
        serve(cfg, args.bind, args.port)
    except OSError as exc:
        print("error: cannot listen on %s:%d (%s)" % (args.bind, args.port,
                                                      exc.strerror or type(exc).__name__))
        return 1
    return 0
