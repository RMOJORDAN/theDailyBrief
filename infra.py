"""Feed reliability for the Morning Brief. No audio and no ElevenLabs.

  python infra.py check
  python infra.py watchdog
  python infra.py self-test

The watchdog and the pre-production check share one lock and one state file.
A connected tunnel is not restarted just because the public URL failed.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "out"

FEED = "morning-brief-feed"
TUNNEL = "morning-brief-tunnel"
LOCAL_FEED = "http://127.0.0.1:8765/feed.xml"
PUBLIC_FEED = "https://brief.mydailybrief.us/feed.xml"
TUNNEL_READY = "http://127.0.0.1:20241/ready"
INTERNET_PROBE = "https://cloudflare.com/cdn-cgi/trace"
DOCKER_DESKTOP = Path(r"C:\Program Files\Docker\Docker\Docker Desktop.exe")

MAX_ATTEMPTS = 3
COOLDOWN = timedelta(minutes=15)
NOTICE_COOLDOWN = timedelta(hours=6)
ATTEMPT_GAP = timedelta(minutes=2)
STARTUP_GRACE = timedelta(seconds=90)
DOCKER_WAIT = timedelta(seconds=90)
RUN_BUDGET = 150
WINDOWLESS_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_held = threading.local()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _stamp(moment: datetime | None = None) -> str:
    return (moment or _now()).astimezone().strftime("%Y-%m-%d %H:%M:%S")


def _env_path(name: str, default: Path) -> Path:
    return Path(os.environ.get(name, default))


def _state_path() -> Path:
    return _env_path("BRIEF_INFRA_STATE", OUT / "infra-state.json")


def _log_path() -> Path:
    return _env_path("BRIEF_INFRA_LOG", OUT / "watchdog.log")


def _alerts_path() -> Path:
    return _env_path("BRIEF_INFRA_ALERTS", OUT / "alerts.log")


def _lock_path() -> Path:
    return _env_path("BRIEF_INFRA_LOCK", OUT / "infra.lock")


def _log(text: str) -> None:
    path = _log_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(f"{_stamp()} {text}\n")


def _load() -> dict:
    try:
        return json.loads(_state_path().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _save(state: dict) -> None:
    """Replace the state file in one step so a reader never sees a partial write."""
    path = _state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.parent / f"{path.name}.tmp"
    temporary.write_text(json.dumps(state, indent=2), encoding="utf-8")
    os.replace(temporary, path)


def _parse(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def http_status(url: str, timeout: float = 6, require_rss: bool = False) -> int:
    # Cloudflare answers Python's default client with 403 while the feed is public.
    request = urllib.request.Request(
        url, headers={"User-Agent": "MorningBriefWatchdog/1.0"}
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read(512)
            status = int(response.status)
            if require_rss and b"<rss" not in body.lower():
                return status if status != 200 else 0
            return status
    except urllib.error.HTTPError as exc:
        return int(exc.code)
    except (urllib.error.URLError, TimeoutError, OSError):
        return 0


def internet_up() -> bool:
    """True when any HTTP response comes back from a host that is not our feed."""
    for _attempt in range(2):
        if http_status(INTERNET_PROBE, timeout=4) != 0:
            return True
    return False


def _run(args: list[str], timeout: float = 20) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            args, capture_output=True, text=True, timeout=timeout, check=False,
            creationflags=WINDOWLESS_FLAGS,
        )
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(args, 124, "", f"timed out after {timeout:.0f}s")
    except OSError as exc:
        return subprocess.CompletedProcess(args, 1, "", str(exc))


def engine_up() -> bool | None:
    """True, False, or None when Docker does not answer in time."""
    completed = _run(["docker", "info"], timeout=12)
    if completed.returncode == 124:
        return None
    return completed.returncode == 0


def container_state(name: str) -> tuple[str, str]:
    """Return (status, health). Status is unknown when inspect times out."""
    completed = _run(
        [
            "docker", "inspect", "-f",
            "{{.State.Status}} {{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}",
            name,
        ],
        timeout=10,
    )
    if completed.returncode == 124:
        return "unknown", "none"
    if completed.returncode != 0:
        return "missing", "none"
    parts = (completed.stdout or "").split()
    status = parts[0] if parts else "missing"
    health = parts[1] if len(parts) > 1 else "none"
    return status, health


def container_feed_probe() -> bool | None:
    """Check actual RSS inside the private Docker network.

    A missing host port is normal and does not mean the feed is down.
    None means Docker could not perform the check; it is not a feed failure.
    """
    script = """import urllib.error
import urllib.request

try:
    request = urllib.request.Request(
        'http://127.0.0.1:8765/feed.xml',
        headers={'User-Agent': 'MorningBriefWatchdog/1.0'},
    )
    with urllib.request.urlopen(request, timeout=5) as response:
        valid = response.status == 200 and b'<rss' in response.read(512).lower()
except (urllib.error.URLError, TimeoutError, OSError):
    valid = False
print('RSS_OK' if valid else 'RSS_FAILED')
"""
    completed = _run(["docker", "exec", FEED, "python", "-c", script], timeout=12)
    if completed.returncode != 0:
        return None
    marker = (completed.stdout or "").strip()
    if marker == "RSS_OK":
        return True
    if marker == "RSS_FAILED":
        return False
    return None


def snapshot(public_feed: str = PUBLIC_FEED) -> dict:
    engine = engine_up()
    feed_status, feed_health = ("missing", "none")
    tunnel_status, tunnel_health = ("missing", "none")
    local_ok = False
    ready = 0
    public_status = 0
    if engine is True:
        feed_status, feed_health = container_state(FEED)
        tunnel_status, tunnel_health = container_state(TUNNEL)
        local_ok = container_feed_probe() if feed_status == "running" else False
        ready = http_status(TUNNEL_READY, timeout=3)
        public_status = http_status(public_feed, timeout=6, require_rss=True)
    elif engine is None:
        local_ok = http_status(LOCAL_FEED, timeout=3, require_rss=True) == 200
    return {
        "engine": engine,
        "feed_status": feed_status,
        "feed_health": feed_health,
        "tunnel_status": tunnel_status,
        "tunnel_health": tunnel_health,
        "local_feed": local_ok,
        "public_feed": public_status == 200,
        "public_status": public_status,
        "tunnel_ready": ready,  # 200 connected, 0 no measurement, other not connected
        "internet": None,
    }


def _finding(actions: list[str], kind: str, detail: str) -> dict:
    return {"actions": actions, "kind": kind, "detail": detail}


def _in_grace(state: dict, name: str) -> bool:
    restarted = state.get("restarted") or {}
    moment = _parse(restarted.get(name))
    return bool(moment and _now() - moment < STARTUP_GRACE)


def _public_status(report: dict) -> int:
    if "public_status" in report and report["public_status"] is not None:
        return int(report["public_status"])
    return 200 if report.get("public_feed") else 0


def diagnose(report: dict, state: dict | None = None, *, honor_grace: bool = True) -> dict:
    """Classify one snapshot. This does not call Docker or the network."""
    state = state or {}
    engine = report.get("engine")
    if engine is None:
        return _finding([], "docker-timeout", "Docker did not answer in time")
    if engine is False:
        return _finding(["start-docker"], "engine", "Docker engine is not running")
    if report.get("feed_status") == "unknown" or report.get("tunnel_status") == "unknown":
        return _finding([], "docker-timeout", "Docker inspect did not answer in time")

    feed_running = report.get("feed_status") == "running"
    feed_unhealthy = report.get("feed_health") == "unhealthy"
    feed_starting = report.get("feed_health") == "starting"
    local_result = report.get("local_feed")
    local_ok = local_result is True
    feed_ok = feed_running and not feed_unhealthy and local_ok
    # Only a positive local failure, not an unavailable measurement, warrants recovery.
    need_feed = (not feed_running) or feed_unhealthy or (local_result is False and not feed_starting)
    if need_feed:
        if honor_grace and _in_grace(state, FEED):
            return _finding([], "starting", "feed container is still in its startup window")
        detail = f"feed is {report.get('feed_status')}/{report.get('feed_health')}"
        if local_result is False:
            detail += "; internal RSS check failed"
        return _finding(["restart-feed"], "feed", detail)
    if local_result is None and not feed_starting:
        return _finding([], "feed-probe", "internal RSS check could not be completed; no restart")
    if not feed_ok:
        return _finding([], "starting", "feed is running and its health check has not finished")

    tunnel_running = report.get("tunnel_status") == "running"
    tunnel_unhealthy = report.get("tunnel_health") == "unhealthy"
    ready = int(report.get("tunnel_ready") or 0)
    if not tunnel_running or tunnel_unhealthy:
        if honor_grace and _in_grace(state, TUNNEL):
            return _finding([], "starting", "tunnel container is still in its startup window")
        return _finding(
            ["restart-tunnel"], "tunnel",
            f"tunnel is {report.get('tunnel_status')}/{report.get('tunnel_health')}",
        )
    if ready not in (0, 200):
        if report.get("internet") is False:
            return _finding([], "internet", f"tunnel readiness returned {ready} and the internet check failed")
        if report.get("internet") is True:
            if honor_grace and _in_grace(state, TUNNEL):
                return _finding([], "starting", "tunnel connector is still registering")
            return _finding(["restart-tunnel"], "tunnel", f"tunnel readiness returned {ready}")
        return _finding([], "tunnel", f"tunnel readiness returned {ready}; internet was not checked")
    if report.get("public_feed"):
        return _finding([], "ok", "serving")
    status = _public_status(report)
    if status == 0 and report.get("internet") is False:
        return _finding([], "internet", "public feed did not answer and the internet check failed")
    if status == 0 and report.get("internet") is None:
        return _finding([], "public", "public feed did not answer; internet was not checked")
    return _finding([], "cloudflare", f"public feed returned HTTP {status} while the tunnel is connected")


def plan(report: dict, state: dict | None = None) -> list[str]:
    """Actions for this report. Empty means leave every container alone."""
    return diagnose(report, state)["actions"]


def _needs_probe(report: dict) -> bool:
    if report.get("engine") is not True:
        return False
    if report.get("feed_status") != "running" or not report.get("local_feed"):
        return False
    if report.get("feed_health") == "unhealthy":
        return False
    if report.get("tunnel_status") != "running":
        return False
    if report.get("internet") is not None:
        return False
    ready = int(report.get("tunnel_ready") or 0)
    if ready not in (0, 200):
        return True
    return not report.get("public_feed") and _public_status(report) == 0


def _classified(report: dict, state: dict | None = None, *, honor_grace: bool = True) -> tuple[dict, dict]:
    if _needs_probe(report):
        report = dict(report, internet=internet_up())
    return report, diagnose(report, state, honor_grace=honor_grace)


def _mark_restarted(state: dict, actions: list[str]) -> None:
    restarted = dict(state.get("restarted") or {})
    moment = _now().isoformat()
    names = []
    if "start-docker" in actions:
        names.extend((FEED, TUNNEL))
    if "restart-feed" in actions:
        names.append(FEED)
    if "restart-tunnel" in actions:
        names.append(TUNNEL)
    for name in names:
        restarted[name] = moment
    state["restarted"] = restarted


def _restart(name: str) -> str:
    state, _health = container_state(name)
    if state == "unknown":
        return f"{name} was not restarted because Docker inspect timed out"
    if state == "missing":
        return f"{name} is not a container on this machine"
    command = "start" if state in {"exited", "created", "dead"} else "restart"
    completed = _run(["docker", command, name], timeout=45)
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip() or "no docker output"
        return f"{command} {name} failed: {detail}"
    return f"{command} {name}"


def recover(actions: list[str]) -> list[str]:
    notes: list[str] = []
    for action in actions:
        if action == "start-docker":
            if not DOCKER_DESKTOP.exists():
                notes.append(f"Docker Desktop is not at {DOCKER_DESKTOP}")
                continue
            subprocess.Popen(  # noqa: S603 - fixed local executable
                [str(DOCKER_DESKTOP)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            deadline = time.monotonic() + DOCKER_WAIT.total_seconds()
            while time.monotonic() < deadline:
                if engine_up() is True:
                    notes.append("Docker Desktop started")
                    break
                time.sleep(3)
            else:
                notes.append("Docker Desktop did not become ready within 90 seconds")
            if engine_up() is True:
                for name in (FEED, TUNNEL):
                    status, _ = container_state(name)
                    if status in {"exited", "created", "dead"}:
                        notes.append(_restart(name))
        elif action == "restart-feed":
            notes.append(_restart(FEED))
        elif action == "restart-tunnel":
            notes.append(_restart(TUNNEL))
    return notes


def _holding() -> bool:
    return bool(getattr(_held, "depth", 0))


@contextmanager
def _guard(wait: float):
    """One recovery at a time, across the watchdog and production."""
    if _holding():
        _held.depth += 1
        try:
            yield True
        finally:
            _held.depth -= 1
        return
    path = _lock_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = path.open("a+b")
    if handle.seek(0, os.SEEK_END) == 0:
        handle.write(b"\0")
        handle.flush()
    handle.seek(0)
    acquired = False
    deadline = time.monotonic() + max(0, wait)
    try:
        import msvcrt
    except ImportError:
        import fcntl
        deadline = time.monotonic() + max(0, wait)
        try:
            while True:
                try:
                    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    acquired = True
                    break
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        break
                    time.sleep(0.2)
            if acquired:
                _held.depth = 1
            yield acquired
        finally:
            if acquired:
                _held.depth = 0
                fcntl.flock(handle, fcntl.LOCK_UN)
            handle.close()
        return
    try:
        while True:
            try:
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                acquired = True
                break
            except OSError:
                if time.monotonic() >= deadline:
                    break
                time.sleep(0.2)
        if acquired:
            _held.depth = 1
        yield acquired
    finally:
        if acquired:
            _held.depth = 0
            try:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            except OSError:
                pass
        handle.close()


def _update_state(mutator, wait: float = 5) -> bool:
    if _holding():
        state = _load()
        mutator(state)
        _save(state)
        return True
    with _guard(wait) as acquired:
        if not acquired:
            return False
        state = _load()
        mutator(state)
        _save(state)
        return True


def notify(key: str, message: str) -> bool:
    """Notify once per failure type per six hours. Returns whether a notice was sent."""
    outcome = {"sent": False}

    def change(state: dict) -> None:
        notices = dict(state.get("notices") or {})
        legacy = state.get("last_notice_key")
        if legacy and state.get("last_notice") and legacy not in notices:
            notices[legacy] = state["last_notice"]
        last = _parse(notices.get(key))
        if last and _now() - last < NOTICE_COOLDOWN:
            outcome["sent"] = False
            return
        path = _alerts_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(f"{_stamp()} {message}\n")
        if os.environ.get("BRIEF_INFRA_NOTIFY", "toast") == "toast":
            _toast(message)
        notices[key] = _now().isoformat()
        state["notices"] = notices
        outcome["sent"] = True

    if not _update_state(change):
        _log(f"notice skipped; recovery lock busy ({key})")
        return False
    if outcome["sent"]:
        _log(f"notice sent ({key})")
    else:
        _log(f"notice suppressed ({key})")
    return outcome["sent"]


def _toast(message: str) -> None:
    safe = message.replace("'", "''")
    script = (
        "Add-Type -AssemblyName System.Windows.Forms; "
        "Add-Type -AssemblyName System.Drawing; "
        "$n = New-Object System.Windows.Forms.NotifyIcon; "
        "$n.Icon = [System.Drawing.SystemIcons]::Warning; "
        "$n.Visible = $true; "
        f"$n.ShowBalloonTip(8000, 'Morning Brief', '{safe}', 'Warning'); "
        "Start-Sleep -Seconds 6; $n.Dispose()"
    )
    subprocess.Popen(
        ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", script],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=WINDOWLESS_FLAGS,
    )


def _allowed(state: dict) -> bool:
    attempts = int(state.get("attempts") or 0)
    last = _parse(state.get("last_attempt"))
    if attempts >= MAX_ATTEMPTS and last and _now() - last < COOLDOWN:
        return False
    if last and _now() - last < ATTEMPT_GAP and attempts:
        return False
    return True


def _blocks_production(report: dict, finding: dict) -> bool:
    """Voice credits require positively verified public and local RSS."""
    return not (
        finding["kind"] == "ok"
        and not finding["actions"]
        and report.get("engine") is True
        and report.get("local_feed") is True
        and report.get("public_feed") is True
        and _public_status(report) == 200
        and report.get("feed_status") == "running"
        and report.get("tunnel_status") == "running"
    )


def _warming(report: dict, finding: dict) -> bool:
    if "restart-feed" in finding["actions"] and report.get("feed_status") == "running":
        return True
    if "restart-tunnel" in finding["actions"] and report.get("tunnel_status") == "running":
        return True
    return False


def ensure_serving(purpose: str = "watchdog", public_feed: str = PUBLIC_FEED) -> dict:
    """Check the feed. Recover within the cooldown. Notify if it stays down."""
    try:
        wait = 45 if purpose == "produce" else 0
        with _guard(wait) as acquired:
            if not acquired:
                _log(f"{purpose} skipped; another recovery holds the lock")
                if purpose == "produce":
                    raise SystemExit("Infrastructure recovery is busy. No audio was generated.")
                return {}
            return _ensure_locked(purpose, public_feed)
    except SystemExit:
        raise
    except Exception as exc:
        _log(f"{purpose} failed: {type(exc).__name__}: {exc}")
        notify("error", f"Morning Brief {purpose} check failed: {exc}")
        if purpose == "produce":
            raise SystemExit(f"Infrastructure check failed ({exc}). No audio was generated.") from exc
        return {}


def _safe_snapshot(public_feed: str) -> dict:
    try:
        return snapshot(public_feed)
    except Exception as exc:
        _log(f"snapshot failed: {type(exc).__name__}: {exc}")
        return {"engine": None, "local_feed": False, "tunnel_status": "unknown", "feed_status": "unknown"}


def _ensure_locked(purpose: str, public_feed: str) -> dict:
    started = time.monotonic()
    report, finding = _classified(snapshot(public_feed), _load())
    state = _load()
    actions = finding["actions"]
    if not actions:
        if finding["kind"] == "ok":
            state["attempts"] = 0
            state["last_ok"] = _now().isoformat()
            _save(state)
            _log(f"{purpose} ok")
        else:
            _log(f"{purpose} {finding['kind']}: {finding['detail']}")
            if purpose == "produce" or finding["kind"] != "starting":
                notify(finding["kind"], f"Morning Brief {finding['kind']}: {finding['detail']}")
            if purpose == "produce" and _blocks_production(report, finding):
                raise SystemExit(f"Feed is not serving ({finding['detail']}). No audio was generated.")
        return report
    reason = finding["detail"]
    if not _allowed(state):
        _log(f"{purpose} {finding['kind']}: {reason}; recovery cooling down")
        notify(finding["kind"], f"Morning Brief is still down ({reason}). Recovery is cooling down.")
        if purpose == "produce":
            raise SystemExit(f"Feed is not serving ({reason}). No audio was generated.")
        return report
    if time.monotonic() - started > RUN_BUDGET:
        _log(f"{purpose} stopped; the check exceeded its time budget")
        notify("error", "Morning Brief recovery exceeded its time budget.")
        if purpose == "produce":
            raise SystemExit("Infrastructure check timed out. No audio was generated.")
        return report
    if int(state.get("attempts") or 0) >= MAX_ATTEMPTS:
        state["attempts"] = 0
    state["attempts"] = int(state.get("attempts") or 0) + 1
    state["last_attempt"] = _now().isoformat()
    _mark_restarted(state, actions)
    _save(state)
    notes = recover(actions)
    _log(f"{purpose} recovery {state['attempts']}/{MAX_ATTEMPTS} {finding['kind']}: {'; '.join(notes)}")
    deadline = time.monotonic() + 25
    while True:
        report = snapshot(public_feed)
        report, finding = _classified(report, state, honor_grace=False)
        if finding["kind"] == "ok" or time.monotonic() >= deadline:
            break
        if time.monotonic() - started > RUN_BUDGET:
            break
        time.sleep(3)
    if finding["kind"] == "ok":
        state = _load()
        state["attempts"] = 0
        state["last_ok"] = _now().isoformat()
        _save(state)
        _log(f"{purpose} restored")
        if purpose == "produce" and _blocks_production(report, finding):
            raise SystemExit(f"Feed is not serving ({finding['detail']}). No audio was generated.")
    elif _warming(report, finding):
        _log(f"{purpose} started; waiting for the startup window. {finding['detail']}")
        if purpose == "produce":
            raise SystemExit("Infrastructure is still starting. No audio was generated.")
    else:
        detail = finding["detail"] + "; " + ("; ".join(notes) or reason)
        notify(finding["kind"], f"Morning Brief could not be restored ({finding['kind']}). {detail}")
        if purpose == "produce":
            raise SystemExit(f"Feed is not serving ({detail}). No audio was generated.")
    return report


def _healthy_report() -> dict:
    return {
        "engine": True, "feed_status": "running", "feed_health": "healthy",
        "tunnel_status": "running", "tunnel_health": "healthy",
        "local_feed": True, "public_feed": True, "public_status": 200,
        "tunnel_ready": 200, "internet": None,
    }


def decision_tests() -> None:
    """Classification only. No Docker and no network."""
    healthy = _healthy_report()
    assert diagnose(healthy) == _finding([], "ok", "serving")
    assert diagnose(dict(healthy, engine=False))["actions"] == ["start-docker"]
    assert diagnose(dict(healthy, engine=None))["kind"] == "docker-timeout"
    assert diagnose(dict(healthy, engine=None))["actions"] == []
    assert diagnose(dict(healthy, feed_status="unknown"))["kind"] == "docker-timeout"
    feed_down = diagnose(dict(healthy, feed_status="exited", local_feed=False))
    assert feed_down["actions"] == ["restart-feed"] and feed_down["kind"] == "feed"
    unhealthy = diagnose(dict(healthy, feed_health="unhealthy", local_feed=False))
    assert unhealthy["actions"] == ["restart-feed"]
    assert diagnose(dict(healthy, feed_health="starting", local_feed=False))["actions"] == []
    tunnel_down = diagnose(dict(healthy, tunnel_status="exited"))
    assert tunnel_down["actions"] == ["restart-tunnel"] and tunnel_down["kind"] == "tunnel"
    cloudflare = diagnose(dict(healthy, public_feed=False, public_status=530, internet=True))
    assert cloudflare["actions"] == [] and cloudflare["kind"] == "cloudflare"
    offline = diagnose(dict(healthy, public_feed=False, public_status=0, internet=False))
    assert offline["actions"] == [] and offline["kind"] == "internet"
    disconnected = diagnose(dict(healthy, tunnel_ready=503, public_feed=False, public_status=0, internet=True))
    assert disconnected["actions"] == ["restart-tunnel"] and disconnected["kind"] == "tunnel"
    offline_connector = diagnose(dict(healthy, tunnel_ready=503, public_feed=False, internet=False))
    assert offline_connector["actions"] == [] and offline_connector["kind"] == "internet"
    unmeasured = diagnose(dict(healthy, tunnel_ready=0, public_feed=False, public_status=530))
    assert unmeasured["actions"] == [] and unmeasured["kind"] == "cloudflare"
    recent = {"restarted": {FEED: _now().isoformat()}}
    waiting = diagnose(dict(healthy, feed_status="exited", local_feed=False), recent)
    assert waiting["actions"] == [] and waiting["kind"] == "starting"
    expired = {"restarted": {FEED: (_now() - timedelta(minutes=5)).isoformat()}}
    assert diagnose(dict(healthy, feed_status="exited", local_feed=False), expired)["actions"] == ["restart-feed"]
    for bad in (
        dict(healthy, public_feed=False, public_status=530),
        dict(healthy, public_feed=False, public_status=0, internet=False),
        dict(healthy, feed_health="starting", local_feed=False),
        dict(healthy, tunnel_ready=503, internet=False),
        dict(healthy, engine=None),
    ):
        assert _blocks_production(bad, diagnose(bad))
    assert not _blocks_production(healthy, diagnose(healthy))
    print("decision tests passed")


def protection_tests() -> None:
    """Lock, atomic state, notification keys, timeouts, and the no-audio stop."""
    import tempfile

    temporary = Path(tempfile.mkdtemp(prefix="brief-infra-"))
    previous = {
        name: os.environ.get(name)
        for name in ("BRIEF_INFRA_STATE", "BRIEF_INFRA_LOG", "BRIEF_INFRA_ALERTS", "BRIEF_INFRA_LOCK", "BRIEF_INFRA_NOTIFY")
    }
    os.environ["BRIEF_INFRA_STATE"] = str(temporary / "state.json")
    os.environ["BRIEF_INFRA_LOG"] = str(temporary / "watchdog.log")
    os.environ["BRIEF_INFRA_ALERTS"] = str(temporary / "alerts.log")
    os.environ["BRIEF_INFRA_LOCK"] = str(temporary / "infra.lock")
    os.environ["BRIEF_INFRA_NOTIFY"] = "log"
    try:
        _save({"attempts": 1, "notices": {}})
        saved = json.loads(_state_path().read_text(encoding="utf-8"))
        assert saved["attempts"] == 1
        assert not (_state_path().parent / f"{_state_path().name}.tmp").exists()

        assert notify("feed", "feed down") is True
        assert notify("tunnel", "tunnel down") is True
        assert notify("feed", "feed down again") is False
        notices = _load()["notices"]
        assert "feed" in notices and "tunnel" in notices

        held = threading.Event()
        release = threading.Event()

        def holder() -> None:
            with _guard(2) as acquired:
                assert acquired
                held.set()
                release.wait(5)

        thread = threading.Thread(target=holder)
        thread.start()
        assert held.wait(5)
        with _guard(0) as acquired:
            assert acquired is False
        release.set()
        thread.join(5)

        child = subprocess.Popen(
            [sys.executable, "-c", "import time, infra\nwith infra._guard(2) as ok:\n    assert ok\n    time.sleep(1.2)\n"],
            cwd=ROOT,
        )
        time.sleep(0.4)
        with _guard(0) as acquired:
            assert acquired is False
        child.wait(5)
        assert child.returncode == 0
        with _guard(2) as acquired:
            assert acquired is True

        def explode(args, timeout=20, capture_output=True, text=True, check=False, creationflags=0):
            assert creationflags == WINDOWLESS_FLAGS
            raise subprocess.TimeoutExpired(args, timeout)

        original_run = subprocess.run
        try:
            subprocess.run = explode  # type: ignore[assignment]
            completed = _run(["docker", "info"], timeout=12)
            assert completed.returncode == 124
            assert engine_up() is None
        finally:
            subprocess.run = original_run  # type: ignore[assignment]

        calls = {"recover": 0}

        def forbidden(_actions: list[str]) -> list[str]:
            calls["recover"] += 1
            raise AssertionError("recover must not run")

        original_snapshot = snapshot
        original_recover = recover
        try:
            globals()["snapshot"] = lambda public_feed=PUBLIC_FEED: dict(
                _healthy_report(), public_feed=False, public_status=530, internet=True,
            )
            globals()["recover"] = forbidden
            report = ensure_serving("watchdog")
            assert calls["recover"] == 0
            assert report["public_status"] == 530
            try:
                ensure_serving("produce")
            except SystemExit as exc:
                assert "No audio was generated." in str(exc)
            else:
                raise AssertionError("public outage must block production")
        finally:
            globals()["snapshot"] = original_snapshot
            globals()["recover"] = original_recover

        _save({"attempts": 3, "last_attempt": _now().isoformat(), "notices": {}})

        def down_snapshot(public_feed=PUBLIC_FEED) -> dict:
            return {
                "engine": False, "feed_status": "missing", "feed_health": "none",
                "tunnel_status": "missing", "tunnel_health": "none",
                "local_feed": False, "public_feed": False, "public_status": 0,
                "tunnel_ready": 0, "internet": None,
            }

        try:
            globals()["snapshot"] = down_snapshot
            globals()["recover"] = forbidden
            try:
                ensure_serving("produce")
            except SystemExit as exc:
                assert "No audio was generated." in str(exc)
            else:
                raise AssertionError("produce should have stopped")
            assert calls["recover"] == 0
        finally:
            globals()["snapshot"] = original_snapshot
            globals()["recover"] = original_recover
    finally:
        for name, value in previous.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
    print("protection tests passed")


def self_test() -> None:
    decision_tests()
    protection_tests()
    print("self-test passed")


def main() -> None:
    command = sys.argv[1] if len(sys.argv) > 1 else "watchdog"
    if command == "self-test":
        self_test()
    elif command == "check":
        report = snapshot()
        if _needs_probe(report):
            report["internet"] = internet_up()
        finding = diagnose(report)
        print(json.dumps({**report, **finding}, indent=2))
    elif command == "watchdog":
        ensure_serving("watchdog")
    elif command == "preflight":
        ensure_serving("produce")
    else:
        raise SystemExit(f"Unknown command {command}")


if __name__ == "__main__":
    main()
