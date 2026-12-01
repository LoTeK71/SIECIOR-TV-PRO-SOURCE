"""SIECIOR TV PRO - sequential bouquet synchronization."""

import threading
import time
from collections import OrderedDict

from epg_runtime_pro import get_runtime


class EPGSyncPRO:

    CHECK_INTERVAL = 60
    CLEANUP_INTERVAL = 3600
    MAX_TRANSPORT_ERRORS = 3
    SOURCE_RETRY = 60

    def __init__(self, interval=0.5):
        self.interval = max(0, float(interval))
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._closed = False
        self._generation = 0
        self._job = None
        self._signature = None
        self._running = False
        self._last_scan = 0.0
        self._last_cleanup = 0.0
        self._source_retry = OrderedDict()

        self._thread = threading.Thread(
            target=self._run,
            name="SIECIOR-EPG-SYNC",
            daemon=True,
        )
        self._thread.start()

    def submit(self, data_dir, profiles, refs, fetch):
        profiles = tuple(dict(p) for p in profiles)
        refs = tuple(dict.fromkeys(r for r in refs if r))

        if not profiles or not refs:
            self.cancel()
            return False

        signature = (
            str(data_dir),
            profiles,
            refs,
        )

        with self._lock:
            if self._closed:
                return False

            same = signature == self._signature

            if same and self._running:
                return False

            if (
                same
                and self._job is not None
            ):
                return False

            if (
                same
                and time.monotonic() - self._last_scan
                < self.CHECK_INTERVAL
            ):
                return False

            self._generation += 1
            self._signature = signature

            self._job = (
                self._generation,
                data_dir,
                profiles,
                refs,
                fetch,
            )

            self._wake.set()

        return True

    def cancel(self):
        with self._lock:
            self._generation += 1
            self._job = None
            self._signature = None

    def _valid(self, generation):
        with self._lock:
            return (
                not self._closed
                and generation == self._generation
            )

    def _sync(self, generation, data_dir, profiles, refs, fetch):
        cache, worker = get_runtime(data_dir)

        # Background sync uses the preferred decoder.
        # Foreground requests retain normal failover.

        profile = profiles[0]
        source = cache.source_key(profile)

        now_mono = time.monotonic()

        if now_mono < self._source_retry.get(source, 0):
            print(
                "[SIECIOR_EPG_SYNC] SOURCE_COOLDOWN"
            )
            return

        if (
            not self._last_cleanup
            or now_mono - self._last_cleanup
            >= self.CLEANUP_INTERVAL
        ):
            removed = cache.cleanup()
            self._last_cleanup = now_mono

            print(
                "[SIECIOR_EPG_SYNC] CLEANUP",
                "removed=" + str(removed)
            )

        checked = downloaded = skipped = errors = 0
        no_epg = cooldown = invalid = transport = 0
        consecutive_transport = 0
        reason = "COMPLETE"

        # One bulk SQLite snapshot instead of hundreds
        # of individual cache connections.
        now = int(time.time())

        bulk = cache.read_now_next_bulk(
            source, refs, now
        )

        print(
            "[SIECIOR_EPG_SYNC] START",
            "channels=" + str(len(refs))
        )

        for ref in refs:
            if not self._valid(generation):
                reason = "CANCELLED"
                break

            checked += 1

            current, upcoming, age = bulk.get(
                ref, (None, None, None)
            )

            if (
                current is not None
                and upcoming is not None
                and age is not None
                and 0 <= age < cache.TTL
                and current["begin_timestamp"]
                    + current["duration_sec"] > time.time()
            ):
                skipped += 1
                continue

            try:
                result = worker.submit(
                    source,
                    ref,
                    lambda p=profile, r=ref: fetch(p, r),
                    priority=worker.PRIORITY_BACKGROUND,
                ).result()

            except Exception as exc:
                errors += 1
                reason = "WORKER_ERROR"

                print(
                    "[SIECIOR_EPG_SYNC] WORKER_ERROR",
                    type(exc).__name__,
                )

                break

            status = result["status"]

            if status == "NETWORK_OK":
                downloaded += 1
                consecutive_transport = 0

            elif status == "CACHE_HIT":
                skipped += 1

            elif status == "NO_EPG":
                no_epg += 1
                consecutive_transport = 0

            elif status == "RETRY_COOLDOWN":
                cooldown += 1

            elif status == "INVALID_RESPONSE":
                invalid += 1
                errors += 1

            elif status == "TRANSPORT_ERROR":
                transport += 1
                errors += 1
                consecutive_transport += 1

            else:
                errors += 1
                reason = "UNKNOWN_STATUS"

                print(
                    "[SIECIOR_EPG_SYNC] UNKNOWN_STATUS",
                    status,
                )

                break

            if not self._valid(generation):
                reason = "CANCELLED"
                break

            if consecutive_transport >= self.MAX_TRANSPORT_ERRORS:
                self._source_retry[source] = (
                    time.monotonic() + self.SOURCE_RETRY
                )

                self._source_retry.move_to_end(source)

                while len(self._source_retry) > 16:
                    self._source_retry.popitem(last=False)

                reason = "CIRCUIT_OPEN"

                print(
                    "[SIECIOR_EPG_SYNC] CIRCUIT_OPEN",
                    "retry_sec=" + str(self.SOURCE_RETRY),
                )

                break

            # Only slow actual request attempts.
            if self.interval and status not in (
                "CACHE_HIT", "RETRY_COOLDOWN"
            ):
                time.sleep(self.interval)

        print(
            "[SIECIOR_EPG_SYNC] END",
            "checked=" + str(checked),
            "downloaded=" + str(downloaded),
            "skipped=" + str(skipped),
            "no_epg=" + str(no_epg),
            "cooldown=" + str(cooldown),
            "invalid=" + str(invalid),
            "transport=" + str(transport),
            "errors=" + str(errors),
            "reason=" + reason,
        )


    def _run(self):
        while True:
            self._wake.wait()

            with self._lock:
                if self._closed:
                    return

                job = self._job
                self._job = None
                self._wake.clear()

                if job is None:
                    continue

                self._running = True

            try:
                self._sync(*job)

            except Exception as exc:
                print(
                    "[SIECIOR_EPG_SYNC] SCAN_ERROR",
                    type(exc).__name__
                )

            finally:
                with self._lock:
                    self._running = False
                    self._last_scan = time.monotonic()

    def idle(self):
        with self._lock:
            return (
                not self._running
                and self._job is None
            )

    def close(self, timeout=15):
        with self._lock:
            self._closed = True
            self._generation += 1
            self._job = None
            self._wake.set()

        self._thread.join(timeout)
        return not self._thread.is_alive()
