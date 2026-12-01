"""SIECIOR TV PRO - shared EPG runtime."""

import threading

from pathlib import Path
from epg_cache_pro import EPGCachePRO
from epg_worker_pro import EPGWorkerPRO


_LOCK = threading.Lock()
_RUNTIME = None


def get_runtime(data_dir):
    global _RUNTIME

    with _LOCK:
        if _RUNTIME is None:
            cache = EPGCachePRO(
                Path(data_dir) / "epg_cache_pro.sqlite3"
            )

            worker = EPGWorkerPRO(cache)

            _RUNTIME = (cache, worker)

            print("[SIECIOR_EPG_PRO] RUNTIME READY")

        return _RUNTIME


def fetch_service(
    data_dir,
    profiles,
    sref,
    fetch,
    priority=0,
    force=False,
):
    profiles = list(profiles)

    if not profiles:
        return [], None, "NO_PROFILE"

    try:
        cache, worker = get_runtime(data_dir)
    except Exception as exc:
        print(
            "[SIECIOR_EPG_PRO] CACHE_INIT_ERROR",
            type(exc).__name__
        )
        cache = worker = None

    fallback = None

    for profile in profiles:
        try:
            if worker is None:
                events = fetch(profile, sref)

                if events:
                    return events, profile, "NETWORK_DIRECT"

                continue

            source = cache.source_key(profile)

            result = worker.submit(
                source,
                sref,
                lambda p=profile: fetch(p, sref),
                priority=priority,
                force=force,
            ).result()

            events = result["events"]
            status = result["status"]

            print(
                "[SIECIOR_EPG_PRO]",
                status,
                "events=" + str(len(events))
            )

            if not events:
                continue

            if status in ("CACHE_HIT", "NETWORK_OK"):
                return events, profile, status

            if fallback is None:
                fallback = (events, profile, status)

        except Exception as exc:
            print(
                "[SIECIOR_EPG_PRO] REQUEST_ERROR",
                type(exc).__name__
            )

    if fallback is not None:
        return fallback

    return [], None, "NETWORK_ERROR"


import time
from collections import OrderedDict


_BOUQUET_LOCK = threading.Lock()
_BOUQUET_CACHE = OrderedDict()
_BOUQUET_TTL = 30.0
_BOUQUET_LIMIT = 8


def _copy_events(events):
    return [dict(event) for event in events]


def _event_alive(event, now):
    try:
        begin = int(event.get("begin_timestamp") or 0)
        duration = int(event.get("duration_sec") or 0)
        return begin > 0 and duration > 0 and begin + duration > now
    except (ValueError, TypeError, OverflowError):
        return False


def clear_bouquet_cache():
    with _BOUQUET_LOCK:
        _BOUQUET_CACHE.clear()


def fetch_bouquet_pair(profile, bref, fetch_one, force=False):
    key = (EPGCachePRO.source_key(profile), bref)

    # This function must only run outside the GUI thread.
    with _BOUQUET_LOCK:
        now = time.time()
        cached = _BOUQUET_CACHE.get(key)

        if cached is not None and not force:
            stamp, events_now, events_next = cached

            valid = (
                time.monotonic() - stamp < _BOUQUET_TTL
                and all(_event_alive(e, now) for e in events_now)
                and all(_event_alive(e, now) for e in events_next)
            )

            if valid:
                _BOUQUET_CACHE.move_to_end(key)

                print("[SIECIOR_EPG_PRO] BOUQUET_HIT")

                return (
                    _copy_events(events_now),
                    _copy_events(events_next),
                )

        result = {}
        errors = []

        for kind in ("now", "next"):
            try:
                events = fetch_one(profile, bref, kind)

                if not isinstance(events, list):
                    raise ValueError("Invalid EPG snapshot")

                result[kind] = [
                    dict(e) for e in events
                    if isinstance(e, dict)
                ]

            except Exception as exc:
                errors.append(exc)

        if not result:
            raise errors[-1]

        events_now = result.get("now", [])
        events_next = result.get("next", [])

        # Never cache an incomplete network response.
        if not errors and events_now and events_next:
            _BOUQUET_CACHE[key] = (
                time.monotonic(),
                _copy_events(events_now),
                _copy_events(events_next),
            )

            _BOUQUET_CACHE.move_to_end(key)

            while len(_BOUQUET_CACHE) > _BOUQUET_LIMIT:
                _BOUQUET_CACHE.popitem(last=False)

        status = "BOUQUET_PARTIAL" if errors else "BOUQUET_NETWORK"

        print(
            "[SIECIOR_EPG_PRO]",
            status,
            "now=" + str(len(events_now)),
            "next=" + str(len(events_next)),
        )

        return events_now, events_next


def read_bouquet_local(cache, profile, refs, now=None):
    started = time.perf_counter()

    now = int(time.time() if now is None else now)

    source = cache.source_key(profile)

    refs = tuple(dict.fromkeys(
        r for r in refs if r
    ))

    bulk = cache.read_now_next_bulk(
        source, refs, now
    )

    events_now = []
    events_next = []

    fresh = bool(refs)

    for ref in refs:
        current, upcoming, age = bulk.get(
            ref, (None, None, None)
        )

        if current is None or upcoming is None:
            fresh = False

        if age is None or age < 0 or age >= cache.TTL:
            fresh = False

        if current is not None:
            events_now.append(current)

        if upcoming is not None:
            events_next.append(upcoming)

    elapsed = (time.perf_counter() - started) * 1000

    print(
        "[SIECIOR_EPG_PRO] BOUQUET_BULK",
        "channels=" + str(len(refs)),
        "now=" + str(len(events_now)),
        "next=" + str(len(events_next)),
        "read_ms=%.2f" % elapsed,
    )

    return events_now, events_next, fresh


def fetch_bouquet_pro(
    data_dir,
    profile,
    bref,
    refs,
    fetch_one,
    force=False,
    on_local=None,
):
    local_now, local_next = [], []

    try:
        cache, _ = get_runtime(data_dir)

        local_now, local_next, fresh = read_bouquet_local(
            cache, profile, refs
        )

        if fresh and not force:
            print(
                "[SIECIOR_EPG_PRO] BOUQUET_SQLITE_HIT",
                "channels=" + str(len(local_now))
            )

            return local_now, local_next

    except Exception as exc:
        print(
            "[SIECIOR_EPG_PRO] BOUQUET_SQLITE_ERROR",
            type(exc).__name__,
        )

    if on_local is not None and not force:
        if local_now or local_next:
            on_local(
                _copy_events(local_now),
                _copy_events(local_next),
            )

            print(
                "[SIECIOR_EPG_PRO] BOUQUET_LOCAL_FIRST",
                "now=" + str(len(local_now)),
                "next=" + str(len(local_next)),
            )

    try:
        net_now, net_next = fetch_bouquet_pair(
            profile,
            bref,
            fetch_one,
            force=force,
        )

    except Exception:
        if local_now or local_next:
            print("[SIECIOR_EPG_PRO] BOUQUET_OFFLINE")
            return local_now, local_next

        raise

    if not net_now and not net_next:
        if local_now or local_next:
            print("[SIECIOR_EPG_PRO] BOUQUET_OFFLINE")
            return local_now, local_next

        return [], []

    # Keep network events authoritative.
    # Local events fill only missing service references.

    def merge(network, local):
        result = {
            ev["sref"]: dict(ev)
            for ev in local
            if ev.get("sref")
        }

        for ev in network:
            ref = ev.get("sref")

            if ref:
                result[ref] = dict(ev)

        return list(result.values())

    return (
        merge(net_now, local_now),
        merge(net_next, local_next),
    )
