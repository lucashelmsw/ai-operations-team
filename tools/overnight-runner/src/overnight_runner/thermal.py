"""Thermal guard.

Rules (all thresholds configurable):

* start a job only when temp <= ``start_max_c`` and there is no OS thermal warning
* cut the in-flight call when temp >= ``cut_c``
* count a trip when temp >= ``trip_c`` or the OS reports a thermal warning
  (a trip also cuts the call)
* stop the whole night after ``max_trips`` trips

Temperature readers are pluggable: ``PowermetricsReader`` (needs sudo), then
``PmsetReader`` (OS thermal warning only), or ``MockReader`` for tests.
"""

import enum
import re
import subprocess
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, List, Optional, Sequence, Tuple

from .log import log_event
import logging


class ThermalReadError(RuntimeError):
    pass


@dataclass
class ThermalReading:
    temp_c: Optional[float] = None  # None when the source only reports a warning flag
    warning: bool = False  # OS-level thermal warning
    source: str = "unknown"


@dataclass
class ThermalConfig:
    start_max_c: float = 70.0
    cut_c: float = 85.0
    trip_c: float = 90.0
    max_trips: int = 6
    poll_seconds: float = 30.0  # how often to re-check while waiting to start
    max_wait_seconds: float = 3600.0  # give up waiting for a cool-down after this long
    monitor_interval_seconds: float = 5.0  # how often to sample during a call
    require_reading: bool = False  # if True, no reading at all is treated as "too hot"

    @classmethod
    def from_dict(cls, data):
        data = data or {}
        known = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        unknown = set(data) - set(known)
        if unknown:
            raise ValueError(f"unknown thermal settings: {sorted(unknown)}")
        return cls(**known)


# ---------------------------------------------------------------- readers

class Reader:
    name = "reader"

    def read(self) -> ThermalReading:  # pragma: no cover - interface
        raise NotImplementedError


_TEMP_RE = re.compile(r"(?i)(?:cpu|gpu|soc)?\s*die\s+temperature\s*[:=]\s*([\d.]+)\s*C")


def parse_powermetrics(text: str) -> Optional[float]:
    temps = [float(m.group(1)) for m in _TEMP_RE.finditer(text)]
    return max(temps) if temps else None


def parse_pmset_therm(text: str) -> bool:
    """True if `pmset -g therm` reports any thermal warning or CPU speed limit."""
    for line in text.splitlines():
        low = line.lower().strip()
        if "thermal warning level" in low and "no thermal warning" not in low:
            return True
        m = re.search(r"cpu_speed_limit\s*=\s*(\d+)", low)
        if m and int(m.group(1)) < 100:
            return True
    return False


class PowermetricsReader(Reader):
    """`sudo -n powermetrics --samplers smc -n 1 -i 1000` (needs passwordless sudo)."""

    name = "powermetrics"

    def __init__(self, command: Optional[Sequence[str]] = None, timeout: float = 15.0, runner=subprocess.run):
        self.command = list(command or ["sudo", "-n", "powermetrics", "--samplers", "smc", "-n", "1", "-i", "1000"])
        self.timeout = timeout
        self._run = runner

    def read(self) -> ThermalReading:
        try:
            proc = self._run(self.command, capture_output=True, text=True, timeout=self.timeout)
        except (OSError, subprocess.SubprocessError) as exc:
            raise ThermalReadError(f"powermetrics unavailable: {exc}") from exc
        if proc.returncode != 0:
            raise ThermalReadError(f"powermetrics exited {proc.returncode}")
        temp = parse_powermetrics(proc.stdout)
        if temp is None:
            raise ThermalReadError("powermetrics output had no temperature")
        return ThermalReading(temp_c=temp, warning=False, source=self.name)


class PmsetReader(Reader):
    """`pmset -g therm`: no temperature, only the OS thermal warning state."""

    name = "pmset"

    def __init__(self, command: Optional[Sequence[str]] = None, timeout: float = 10.0, runner=subprocess.run):
        self.command = list(command or ["pmset", "-g", "therm"])
        self.timeout = timeout
        self._run = runner

    def read(self) -> ThermalReading:
        try:
            proc = self._run(self.command, capture_output=True, text=True, timeout=self.timeout)
        except (OSError, subprocess.SubprocessError) as exc:
            raise ThermalReadError(f"pmset unavailable: {exc}") from exc
        if proc.returncode != 0:
            raise ThermalReadError(f"pmset exited {proc.returncode}")
        return ThermalReading(temp_c=None, warning=parse_pmset_therm(proc.stdout), source=self.name)


class AutoReader(Reader):
    """Try readers in order; return the first that works."""

    name = "auto"

    def __init__(self, readers: Optional[Sequence[Reader]] = None):
        self.readers = list(readers) if readers is not None else [PowermetricsReader(), PmsetReader()]
        self._warned = False

    def read(self) -> ThermalReading:
        errors = []
        for reader in self.readers:
            try:
                return reader.read()
            except ThermalReadError as exc:
                errors.append(str(exc))
        if not self._warned:
            self._warned = True
            log_event(logging.WARNING, "thermal_unavailable", errors=errors)
        return ThermalReading(temp_c=None, warning=False, source="unavailable")


class MockReader(Reader):
    """Scripted readings for tests. Numbers are temps; ThermalReading objects pass through.

    The last value repeats once the script is exhausted.
    """

    name = "mock"

    def __init__(self, script: Sequence = (50.0,)):
        self._script: List = list(script) or [50.0]
        self._i = 0
        self._lock = threading.Lock()

    def read(self) -> ThermalReading:
        with self._lock:
            item = self._script[min(self._i, len(self._script) - 1)]
            self._i += 1
        if isinstance(item, ThermalReading):
            return item
        if isinstance(item, Exception):
            raise item
        return ThermalReading(temp_c=float(item), warning=False, source=self.name)


# ---------------------------------------------------------------- guard

class Verdict(enum.Enum):
    OK = "ok"
    CUT = "cut"  # stop the current call
    TRIP = "trip"  # stop the current call and count a trip


@dataclass
class ThermalGuard:
    config: ThermalConfig = field(default_factory=ThermalConfig)
    reader: Reader = field(default_factory=AutoReader)
    trips: int = 0
    peak_c: Optional[float] = None
    warnings_seen: int = 0
    _in_trip: bool = False
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    # -- pure decisions -------------------------------------------------
    def can_start(self, reading: ThermalReading) -> bool:
        if reading.warning:
            return False
        if reading.temp_c is None:
            return not self.config.require_reading or reading.source != "unavailable"
        return reading.temp_c <= self.config.start_max_c

    def verdict(self, reading: ThermalReading) -> Verdict:
        if reading.warning or (reading.temp_c is not None and reading.temp_c >= self.config.trip_c):
            return Verdict.TRIP
        if reading.temp_c is not None and reading.temp_c >= self.config.cut_c:
            return Verdict.CUT
        return Verdict.OK

    @property
    def should_stop_night(self) -> bool:
        return self.trips >= self.config.max_trips

    # -- stateful: records peaks and counts each excursion once ---------
    def observe(self, reading: ThermalReading) -> Verdict:
        v = self.verdict(reading)
        with self._lock:
            if reading.temp_c is not None and (self.peak_c is None or reading.temp_c > self.peak_c):
                self.peak_c = reading.temp_c
            if reading.warning:
                self.warnings_seen += 1
            if v is Verdict.TRIP:
                if not self._in_trip:  # edge-triggered: one trip per excursion
                    self._in_trip = True
                    self.trips += 1
                    log_event(logging.WARNING, "thermal_trip", trips=self.trips,
                              temp_c=reading.temp_c, os_warning=reading.warning)
            else:
                self._in_trip = False
        return v

    def sample(self) -> Tuple[ThermalReading, Verdict]:
        reading = self.reader.read()
        return reading, self.observe(reading)

    def wait_until_cool(self, sleep: Callable[[float], None] = time.sleep,
                        clock: Callable[[], float] = time.monotonic) -> bool:
        """Block until a job may start. False if the night should end instead."""
        waited_from = clock()
        while True:
            if self.should_stop_night:
                return False
            reading, _ = self.sample()
            if self.should_stop_night:
                return False
            if self.can_start(reading):
                return True
            if clock() - waited_from >= self.config.max_wait_seconds:
                log_event(logging.ERROR, "cooldown_timeout", temp_c=reading.temp_c)
                return False
            log_event(logging.INFO, "too_hot_to_start", temp_c=reading.temp_c,
                      limit_c=self.config.start_max_c, os_warning=reading.warning)
            sleep(self.config.poll_seconds)


class ThermalMonitor:
    """Background sampler for the duration of one call. Sets ``cancel`` on CUT/TRIP."""

    def __init__(self, guard: ThermalGuard, cancel: Optional[threading.Event] = None):
        self.guard = guard
        self.cancel = cancel or threading.Event()
        self.last_verdict = Verdict.OK
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, daemon=True)

    def _loop(self):
        interval = self.guard.config.monitor_interval_seconds
        while not self._stop.wait(interval):
            try:
                _, v = self.guard.sample()
            except Exception as exc:  # never let the monitor thread die silently
                log_event(logging.WARNING, "monitor_error", error=str(exc))
                continue
            if v is not Verdict.OK:
                self.last_verdict = v
                self.cancel.set()
                return

    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, *exc):
        self._stop.set()
        self._thread.join(timeout=5)
        return False

    @property
    def was_cut(self) -> bool:
        return self.cancel.is_set()
