"""Rate limiter and quota watcher for the Volcano leg.

Transport layer only. Three jobs:

  1. hold the concurrency (the request rate is not fixed; the plan windows are
     the only pacing rule),
  2. watch the three Coding Plan windows (5 hours, week, month). The counters are
     an ESTIMATE only - the plan charges by price, not by call count - so they are
     recorded and reported but never used to block a request. Only a 429 or an
     explicit quota-exhausted response pauses the run, and it resumes by itself
     when the window resets,
  3. treat a 429 as a quota signal: pause, wait for the window to recover, retry the
     same job. No job is ever skipped.

The 429 pause does not consume the two permitted resubmissions (frozen
`transport_retry`); those remain for 5xx and transport failures.

State (window counters and their anchors) is kept in a JSON file beside the
records, so a restart continues the same accounting.
"""

from __future__ import annotations

import datetime as dt
import json
import threading
import time
from pathlib import Path

# Coding Plan Pro (config volcano.coding_plan.quotas)
QUOTA_LIMITS = {"5h": 6000, "week": 45000, "month": 90000}
WINDOW_SECONDS = {"5h": 5 * 3600}
BACKOFF_BASE = 60.0
BACKOFF_CAP = 900.0


def now_local() -> dt.datetime:
    return dt.datetime.now()


def week_start(moment: dt.datetime) -> dt.datetime:
    start = moment.replace(hour=0, minute=0, second=0, microsecond=0)
    return start - dt.timedelta(days=moment.weekday())


def month_start(moment: dt.datetime) -> dt.datetime:
    return moment.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


class QuotaPacer:
    """Concurrency-limited request launcher with a plan-quota watchdog."""

    def __init__(self, rpm: float | None, concurrency: int, state_path: Path,
                 limits: dict | None = None, log=print,
                 window_seconds: int | None = None,
                 backoff_base: float = BACKOFF_BASE) -> None:
        self.rpm = float(rpm) if rpm else None
        self.min_interval = (60.0 / self.rpm) if self.rpm else 0.0
        self.concurrency = int(concurrency)
        self.window_seconds = window_seconds or WINDOW_SECONDS["5h"]
        self.limits = limits or QUOTA_LIMITS
        self.state_path = state_path
        self.log = log
        self.lock = threading.Lock()
        self.next_slot = 0.0
        self.pause_until = 0.0
        self.pause_reason = None
        self.backoff_level = 0
        self.backoff_base = float(backoff_base)
        self.state = self._load()
        self.counters = self.state.setdefault("counters", {})
        for key in ("5h", "week", "month"):
            self.counters.setdefault(key, {"start": None, "count": 0})

    # ------------------------------------------------------------------ state
    def _load(self) -> dict:
        if self.state_path.exists():
            try:
                return json.loads(self.state_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                pass
        return {"schema": "volcano_quota_state/v1", "counters": {}}

    def _save(self) -> None:
        self.state["updated_utc"] = dt.datetime.now(dt.timezone.utc).isoformat(
            timespec="seconds")
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.state_path.with_name(self.state_path.name + ".tmp")
        tmp.write_text(json.dumps(self.state, ensure_ascii=False, indent=2) + "\n",
                       encoding="utf-8", newline="\n")
        tmp.replace(self.state_path)

    # ---------------------------------------------------------------- windows
    def _window_start(self, key: str, moment: dt.datetime) -> dt.datetime:
        if key == "week":
            return week_start(moment)
        if key == "month":
            return month_start(moment)
        anchor = self.counters["5h"]["start"]
        if anchor is None:
            return moment
        return anchor

    def _reset_if_expired(self, key: str, moment: dt.datetime) -> None:
        entry = self.counters[key]
        if key == "5h":
            anchor = entry["start"]
            if anchor is None:
                return
            if (moment - dt.datetime.fromisoformat(anchor)).total_seconds() \
                    >= self.window_seconds:
                entry["start"] = moment.isoformat()
                entry["count"] = 0
                self.log(f"[quota] 5h window reset at {entry['start']}")
        else:
            start = self._window_start(key, moment)
            if entry["start"] != start.isoformat():
                had = entry["count"] or 0
                entry["start"] = start.isoformat()
                entry["count"] = 0
                if had:
                    self.log(f"[quota] {key} window reset at {entry['start']}")

    def exhausted(self, moment: dt.datetime | None = None) -> dict | None:
        """Advisory: return the first window whose estimated count is at the limit.

        Nothing is blocked on this value. It is logged and used only to pick a
        wait time when the service itself reports a quota problem.
        """
        moment = moment or now_local()
        with self.lock:
            for key in ("5h", "week", "month"):
                self._reset_if_expired(key, moment)
                entry = self.counters[key]
                limit = self.limits.get(key)
                if limit is None:
                    continue
                if entry["count"] >= limit:
                    start = dt.datetime.fromisoformat(entry["start"])
                    if key == "5h":
                        resets = start + dt.timedelta(seconds=self.window_seconds)
                    elif key == "week":
                        resets = start + dt.timedelta(days=7)
                    else:
                        resets = (start + dt.timedelta(days=32)).replace(day=1)
                    return {"window": key, "count": entry["count"], "limit": limit,
                            "resets_at": resets.isoformat(),
                            "wait_seconds": max((resets - moment).total_seconds(), 0.0)}
        return None

    def pause_for_quota(self, reason: str = "") -> None:
        """Sleep until the (estimated) exhausted window resets, then continue.

        Only called after the service reported a quota problem - never on the
        strength of the local counters alone.
        """
        while True:
            hit = self.exhausted()
            if hit is None:
                return
            wait = hit["wait_seconds"]
            self.log(f"[quota] {hit['window']} window exhausted "
                     f"({hit['count']}/{hit['limit']}); pausing {wait / 60:.1f} min, "
                     f"resets at {hit['resets_at']} {reason}")
            # sleep in slices so a long pause still logs and stays interruptible
            remaining = wait
            while remaining > 0:
                time.sleep(min(60.0, remaining))
                remaining -= 60.0
            self.log(f"[quota] window recovered, resuming")

    # ------------------------------------------------------------------- slot
    def pause_all(self, seconds: float, reason: str) -> None:
        """Hold every worker until the pause expires (quota signal or 429)."""
        with self.lock:
            self.pause_until = max(self.pause_until, time.monotonic() + seconds)
            self.pause_reason = reason
        self.log(f"[pause] {reason}; all workers hold for {seconds:.0f}s "
                 f"(until {dt.datetime.now().isoformat(timespec='seconds')})")

    def wait_for_pause(self) -> None:
        while True:
            with self.lock:
                remaining = self.pause_until - time.monotonic()
                reason = self.pause_reason
            if remaining <= 0:
                return
            time.sleep(min(5.0, remaining))
            if remaining <= 0:
                self.log("[pause] resumed")
                return

    def backoff_pause(self, reason: str) -> float:
        """Exponential cooldown after a 429; returns the seconds waited."""
        with self.lock:
            self.backoff_level += 1
            delay = min(self.backoff_base * (2 ** (self.backoff_level - 1)),
                        BACKOFF_CAP)
        self.pause_all(delay, reason)
        self.wait_for_pause()
        return delay

    def reset_backoff(self) -> None:
        with self.lock:
            self.backoff_level = 0

    def slot(self) -> None:
        """Block until this request may start.

        A window that is already exhausted pauses the run before the request is
        sent, so the plan quota is never overrun.
        """
        self.wait_for_pause()
        if self.min_interval:
            with self.lock:
                now = time.monotonic()
                wait = self.next_slot - now
                if wait > 0:
                    time.sleep(wait)
                self.next_slot = max(self.next_slot, time.monotonic()) + self.min_interval

    def reserve(self) -> bool:
        """Record one dispatched request against the three windows.

        Advisory only: the Coding Plan charges by price, the call count is an
        estimate, so nothing is blocked here. The method keeps the old name so
        the driver reads the same way; it always returns True.
        """
        with self.lock:
            moment = now_local()
            for key in ("5h", "week", "month"):
                self._reset_if_expired(key, moment)
                entry = self.counters[key]
                if entry["start"] is None:
                    entry["start"] = moment.isoformat()
                entry["count"] += 1
            self._save()
            return True

    def snapshot(self) -> dict:
        with self.lock:
            return {"rpm_target": self.rpm, "concurrency": self.concurrency,
                    "window_seconds": self.window_seconds,
                    "limits": dict(self.limits),
                    "counters": {k: dict(v) for k, v in self.counters.items()}}
