"""Feed reliability for the Morning Brief. No audio and no ElevenLabs.

  python infra.py check
  python infra.py watchdog
  python infra.py self-test

The watchdog and the pre-production check share one state file so a restart
loop cannot form between them.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "out"
STATE = Path(os.environ.get("BRIEF_INFRA_STATE", OUT / "infra-state.json"))
LOG = Path(os.environ.get("BRIEF_INFRA_LOG", OUT / "watchdog.log"))
ALERTS = Path(os.environ.get("BRIEF_INFRA_ALERTS", OUT / "alerts.log"))

FEED = "morning-brief-feed"
TUNNEL = "morning-brief-tunnel"
LOCAL_FEED = "http://127.0.0.1:8765/feed.xml"
PUBLIC_FEED = "https://brief.mydailybrief.us/feed.xml"
TUNNEL_READY = "http://127.0.0.1:20241/ready"
DOCKER_DESKTOP = Path(r"C:\Program Files\Docker\Docker\Docker Desktop.exe")

MAX_ATTEMPTS = 3
COOLDOWN = timedelta(minutes=15)
NOTICE_COOLDOWN = timedelta(hours=6)
DOCKER_WAIT = timedelta(seconds=90)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _stamp(moment: datetime | None = None) -> str:
    return (moment or _now()).astimezone().strftime("%Y-%m-%d %H:%M:%S")


def _log(text: str) -> None:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as handle:
        handle.write(f"{_stamp()} {text}\n")


def _load() -> dict:
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _save(state: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, indent=2), encoding="utf-8")


def _parse(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def http_status(url: str, timeout: float = 8, require_rss: bool = False) -> int:
    # Cloudflare answers Python's default client with 403 while the feed is public.
    request = urllib.request.Request(
        url, headers={"User-Agent": "MorningBriefWatchdog/1.0"}
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read(512)
            if require_rss and b"<rss" not in body.lower():
                return 0
            return int(response.status)
    except urllib.error.HTTPError as exc:
        return int(exc.code)
    except (urllib.error.URLError, TimeoutError, OSError):
        return 0


def _run(args: list[str], timeout: float = 20) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args, capture_output=True, text=True, timeout=timeout, check=False,
    )


def engine_up() -> bool:
    completed = _run(["docker", "info"], timeout=15)
    return completed.returncode == 0


def container_state(name: str) -> tuple[str, str]:
    """Return (status, health). Health is none when the container has no check."""
    completed = _run(
        [
            "docker", "inspect", "-f",
            "{{.State.Status}} {{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}",
            name,
        ],
        timeout=15,
    )
    if completed.returncode != 0:
        return "missing", "none"
    parts = (completed.stdout or "").split()
    status = parts[0] if parts else "missing"
    health = parts[1] if len(parts) > 1 else "none"
    return status, health


def snapshot(public_feed: str = PUBLIC_FEED) -> dict:
    engine = engine_up()
    feed_status, feed_health = ("missing", "none")
    tunnel_status, tunnel_health = ("missing", "none")
    if engine:
        feed_status, feed_health = container_state(FEED)
        tunnel_status, tunnel_health = container_state(TUNNEL)
    local_ok = engine and http_status(LOCAL_FEED, require_rss=True) == 200
    public_ok = http_status(public_feed, require_rss=True) == 200
    ready = http_status(TUNNEL_READY)
    return {
        "engine": engine,
        "feed_status": feed_status,
        "feed_health": feed_health,
        "tunnel_status": tunnel_status,
        "tunnel_health": tunnel_health,
        "local_feed": local_ok,
        "public_feed": public_ok,
        "tunnel_ready": ready,  # 200 ready, 0 not exposed, other not ready
    }


def plan(report: dict) -> list[str]:
    """Actions for this report. Empty means leave every container alone."""
    if not report["engine"]:
        return ["start-docker"]
    actions: list[str] = []
    feed_bad = report["feed_status"] != "running" or report["feed_health"] == "unhealthy" or not report["local_feed"]
    if feed_bad:
        actions.append("restart-feed")
    tunnel_bad = report["tunnel_status"] != "running" or report["tunnel_health"] == "unhealthy"
    # Public RSS is the tunnel signal. /ready is recorded for diagnosis, but a
    # missing metrics port must not bounce a tunnel that is already serving.
    if tunnel_bad or (not feed_bad and not report["public_feed"]):
        actions.append("restart-tunnel")
    return actions


def _restart(name: str) -> str:
    state, _health = container_state(name)
    if state == "missing":
        return f"{name} is not a container on this machine"
    command = "start" if state in {"exited", "created", "dead"} else "restart"
    completed = _run(["docker", command, name], timeout=60)
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip()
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
                if engine_up():
                    notes.append("Docker Desktop started")
                    break
                time.sleep(3)
            else:
                notes.append("Docker Desktop did not become ready within 90 seconds")
            if engine_up():
                for name in (FEED, TUNNEL):
                    notes.append(_restart(name))
        elif action == "restart-feed":
            notes.append(_restart(FEED))
        elif action == "restart-tunnel":
            notes.append(_restart(TUNNEL))
    return notes


def notify(key: str, message: str) -> bool:
    """Notify once per key per six hours. Returns whether a notice was sent."""
    state = _load()
    last = _parse(state.get("last_notice"))
    if state.get("last_notice_key") == key and last and _now() - last < NOTICE_COOLDOWN:
        _log(f"notice suppressed ({key})")
        return False
    ALERTS.parent.mkdir(parents=True, exist_ok=True)
    with ALERTS.open("a", encoding="utf-8") as handle:
        handle.write(f"{_stamp()} {message}\n")
    if os.environ.get("BRIEF_INFRA_NOTIFY", "toast") == "toast":
        _toast(message)
    state["last_notice"] = _now().isoformat()
    state["last_notice_key"] = key
    _save(state)
    _log(f"notice sent ({key})")
    return True


def _toast(message: str) -> None:
    safe = message.replace("'", "''")
    script = (
        "Add-Type -AssemblyName System.Windows.Forms; "
        "Add-Type -AssemblyName System.Drawing; "
        "$n = New-Object System.Windows.Forms.NotifyIcon; "
        "$n.Icon = [System.Drawing.SystemIcons]::Warning; "
        "$n.Visible = $true; "
        f"$n.ShowBalloonTip(12000, 'Morning Brief', '{safe}', 'Warning'); "
        "Start-Sleep -Seconds 8; $n.Dispose()"
    )
    subprocess.Popen(
        ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", script],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def _allowed(state: dict) -> bool:
    attempts = int(state.get("attempts") or 0)
    last = _parse(state.get("last_attempt"))
    if attempts >= MAX_ATTEMPTS and last and _now() - last < COOLDOWN:
        return False
    if last and _now() - last < timedelta(minutes=2) and attempts:
        return False
    return True


def ensure_serving(purpose: str = "watchdog", public_feed: str = PUBLIC_FEED) -> dict:
    """Check the feed. Recover within the cooldown. Notify if it stays down."""
    report = snapshot(public_feed)
    actions = plan(report)
    state = _load()
    if not actions:
        state["attempts"] = 0
        state["last_ok"] = _now().isoformat()
        _save(state)
        _log(f"{purpose} ok")
        return report
    reason = ", ".join(actions)
    if not _allowed(state):
        _log(f"{purpose} down ({reason}); recovery cooling down")
        notify(f"{purpose}:{reason}", f"Morning Brief is still down ({reason}). Recovery is cooling down.")
        if purpose == "produce":
            raise SystemExit(f"Feed is not serving ({reason}). No audio was generated.")
        return report
    state["attempts"] = int(state.get("attempts") or 0) + 1
    state["last_attempt"] = _now().isoformat()
    _save(state)
    notes = recover(actions)
    _log(f"{purpose} recovery {state['attempts']}/{MAX_ATTEMPTS}: {'; '.join(notes)}")
    deadline = time.monotonic() + 20
    while True:
        report = snapshot(public_feed)
        if not plan(report) or time.monotonic() >= deadline:
            break
        time.sleep(3)
    if plan(report):
        detail = "; ".join(notes) or reason
        notify(f"{purpose}:{reason}", f"Morning Brief could not be restored. {detail}")
        if purpose == "produce":
            raise SystemExit(f"Feed is not serving ({detail}). No audio was generated.")
    else:
        state = _load()
        state["attempts"] = 0
        state["last_ok"] = _now().isoformat()
        _save(state)
        _log(f"{purpose} restored")
    return report


def self_test() -> None:
    """Decision tests only. They do not call Docker or the network."""
    healthy = {
        "engine": True, "feed_status": "running", "feed_health": "healthy",
        "tunnel_status": "running", "tunnel_health": "healthy",
        "local_feed": True, "public_feed": True, "tunnel_ready": 200,
    }
    assert plan(healthy) == []
    stopped = dict(healthy, engine=False)
    assert plan(stopped) == ["start-docker"]
    feed_down = dict(healthy, feed_status="exited", local_feed=False)
    assert plan(feed_down) == ["restart-feed"]
    unhealthy = dict(healthy, feed_health="unhealthy", local_feed=False)
    assert plan(unhealthy) == ["restart-feed"]
    public_down = dict(healthy, public_feed=False)
    assert plan(public_down) == ["restart-tunnel"]
    tunnel_down = dict(healthy, tunnel_status="exited")
    assert plan(tunnel_down) == ["restart-tunnel"]
    starting = dict(healthy, feed_health="starting")
    assert plan(starting) == []
    metrics_unknown = dict(healthy, tunnel_ready=0)
    assert plan(metrics_unknown) == []
    print("self-test passed")


def main() -> None:
    command = sys.argv[1] if len(sys.argv) > 1 else "watchdog"
    if command == "self-test":
        self_test()
    elif command == "check":
        report = snapshot()
        print(json.dumps(report, indent=2))
        print("actions:", ", ".join(plan(report)) or "none")
    elif command == "watchdog":
        ensure_serving("watchdog")
    elif command == "preflight":
        ensure_serving("produce")
    else:
        raise SystemExit(f"Unknown command {command}")


if __name__ == "__main__":
    main()
