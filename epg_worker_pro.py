"""SIECIOR TV PRO - bounded background EPG worker."""

import threading
import time
from urllib.error import URLError, HTTPError

from collections import OrderedDict
from concurrent.futures import Future


class EPGWorkerPRO:
    PRIORITY_ACTIVE = 0
    PRIORITY_VISIBLE = 10
    PRIORITY_BACKGROUND = 20

    EMPTY_RETRY = 3600
    INVALID_RETRY = 300

    def __init__(
        self,
        cache,
        max_pending=64,
        retry_delay=60,
        min_interval=0.15,
    ):
        self.cache = cache
        self.max_pending = max(1, int(max_pending))
        self.retry_delay = max(0, float(retry_delay))
        self.min_interval = max(0, float(min_interval))

        self._condition = threading.Condition()
        self._pending = {}
        self._inflight = {}
        self._retry = OrderedDict()
        self._sequence = 0
        self._closed = False
        self._last_request = 0.0

        self._stats = {
            "submitted": 0,
            "deduplicated": 0,
            "cache_hits": 0,
            "network_requests": 0,
            "offline_hits": 0,
            "failures": 0,
            "empty_responses": 0,
            "invalid_responses": 0,
            "transport_failures": 0,
            "rejected": 0,
        }

        self._thread = threading.Thread(
            target=self._run,
            name="SIECIOR-EPG-WORKER",
            daemon=True,
        )
        self._thread.start()

    def submit(
        self,
        source,
        sref,
        fetch,
        priority=PRIORITY_VISIBLE,
        force=False,
    ):
        if not source or not sref:
            raise ValueError("Invalid EPG cache key")

        if not callable(fetch):
            raise TypeError("EPG fetch must be callable")

        key = (source, sref)

        with self._condition:
            if self._closed:
                raise RuntimeError("EPG worker closed")

            self._stats["submitted"] += 1

            if key in self._inflight:
                self._stats["deduplicated"] += 1

                if key in self._pending:
                    job = self._pending[key]
                    job["priority"] = min(
                        job["priority"], priority
                    )
                    job["force"] = job["force"] or bool(force)

                return self._inflight[key]

            if len(self._pending) >= self.max_pending:
                self._stats["rejected"] += 1
                raise RuntimeError("EPG queue full")

            future = Future()

            # Shared requests must not be cancelled
            # by an individual consumer.
            future.set_running_or_notify_cancel()

            self._sequence += 1

            self._pending[key] = {
                "priority": priority,
                "sequence": self._sequence,
                "force": bool(force),
                "fetch": fetch,
                "future": future,
            }

            self._inflight[key] = future
            self._condition.notify()

            return future

    def _inc(self, name):
        with self._condition:
            self._stats[name] += 1

    def _result(self, events, status, error=""):
        return {
            "events": events,
            "status": status,
            "error": error,
        }

    def _set_retry(self, key, delay=None):
        delay = self.retry_delay if delay is None else delay

        self._retry[key] = (
            time.monotonic() + delay
        )
        self._retry.move_to_end(key)

        while len(self._retry) > 512:
            self._retry.popitem(last=False)

    def _execute(self, key, job):
        source, sref = key
        now = int(time.time())

        cached = self.cache.read(source, sref, now)
        age = self.cache.age(source, sref, now)

        current, upcoming = self.cache.now_next(
            cached, now
        )

        fresh = (
            age is not None
            and 0 <= age < self.cache.TTL
            and current is not None
            and upcoming is not None
        )

        if fresh and not job["force"]:
            self._inc("cache_hits")
            return self._result(cached, "CACHE_HIT")

        retry_until = self._retry.get(key, 0)

        if (
            not job["force"]
            and time.monotonic() < retry_until
        ):
            if cached:
                self._inc("offline_hits")

            return self._result(
                cached,
                "RETRY_COOLDOWN",
            )

        delay = self.min_interval - (
            time.monotonic() - self._last_request
        )

        if delay > 0:
            time.sleep(delay)

        self._last_request = time.monotonic()
        self._inc("network_requests")

        try:
            events = job["fetch"]()

        except Exception as exc:
            transport = isinstance(
                exc, (URLError, ConnectionError, TimeoutError)
            )

            if isinstance(exc, HTTPError):
                transport = (
                    exc.code in (401, 403, 408, 429)
                    or 500 <= exc.code < 600
                )

            self._inc("failures")

            if transport:
                self._inc("transport_failures")
                self._set_retry(key)
                status = "TRANSPORT_ERROR"
            else:
                self._inc("invalid_responses")
                self._set_retry(key, self.INVALID_RETRY)
                status = "INVALID_RESPONSE"

            if cached:
                self._inc("offline_hits")

            return self._result(
                cached,
                status,
                type(exc).__name__,
            )

        if not isinstance(events, list):
            self._inc("failures")
            self._inc("invalid_responses")
            self._set_retry(key, self.INVALID_RETRY)

            return self._result(
                cached, "INVALID_RESPONSE"
            )

        if not events:
            self._inc("empty_responses")
            self._set_retry(key, self.EMPTY_RETRY)

            return self._result(
                cached, "NO_EPG"
            )

        count = self.cache.store(
            source, sref, events
        )

        if count <= 0:
            self._inc("invalid_responses")
            self._set_retry(key, self.INVALID_RETRY)

            return self._result(
                self.cache.read(source, sref),
                "INVALID_RESPONSE",
            )

        self._retry.pop(key, None)

        return self._result(
            self.cache.read(source, sref),
            "NETWORK_OK",
        )


    def _run(self):
        while True:
            with self._condition:
                while not self._pending:
                    if self._closed:
                        return
                    self._condition.wait()

                key = min(
                    self._pending,
                    key=lambda k: (
                        self._pending[k]["priority"],
                        self._pending[k]["sequence"],
                    ),
                )

                job = self._pending.pop(key)

            try:
                result = self._execute(key, job)
                error = None

            except Exception as exc:
                result = None
                error = exc
                self._inc("failures")

            with self._condition:
                self._inflight.pop(key, None)

            if error is None:
                job["future"].set_result(result)
            else:
                job["future"].set_exception(error)

    def stats(self):
        with self._condition:
            return {
                **self._stats,
                "pending": len(self._pending),
                "inflight": len(self._inflight),
            }

    def close(self, timeout=5):
        with self._condition:
            self._closed = True
            self._condition.notify_all()

        self._thread.join(timeout)
        return not self._thread.is_alive()
