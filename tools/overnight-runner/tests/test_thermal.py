import pytest

from overnight_runner.thermal import (
    AutoReader, MockReader, PmsetReader, PowermetricsReader, ThermalConfig, ThermalGuard,
    ThermalReadError, ThermalReading, ThermalMonitor, Verdict, parse_pmset_therm, parse_powermetrics,
)
from conftest import make_guard


def R(t=None, warn=False):
    return ThermalReading(temp_c=t, warning=warn, source="mock")


@pytest.mark.parametrize("temp,ok", [(40, True), (70, True), (70.1, False), (85, False)])
def test_start_threshold_is_inclusive_at_70(temp, ok):
    assert make_guard().can_start(R(temp)) is ok


def test_os_warning_blocks_start_even_when_temp_unknown():
    g = make_guard()
    assert g.can_start(R(None, warn=True)) is False
    assert g.can_start(R(None)) is True  # pmset-only, no warning


@pytest.mark.parametrize("temp,verdict", [
    (84.9, Verdict.OK), (85, Verdict.CUT), (89.9, Verdict.CUT), (90, Verdict.TRIP), (99, Verdict.TRIP),
])
def test_verdict_bands(temp, verdict):
    assert make_guard().verdict(R(temp)) is verdict


def test_os_warning_is_a_trip():
    assert make_guard().verdict(R(None, warn=True)) is Verdict.TRIP


def test_cut_does_not_count_a_trip():
    g = make_guard()
    g.observe(R(86))
    assert g.trips == 0 and g.peak_c == 86


def test_one_excursion_counts_one_trip_until_it_clears():
    g = make_guard()
    for t in (91, 92, 93):  # same hot spell
        g.observe(R(t))
    assert g.trips == 1
    g.observe(R(60))
    g.observe(R(91))
    assert g.trips == 2


def test_night_stops_after_six_trips():
    g = make_guard()
    for _ in range(5):
        g.observe(R(95)); g.observe(R(50))
    assert not g.should_stop_night
    g.observe(R(95))
    assert g.trips == 6 and g.should_stop_night


def test_thresholds_are_configurable():
    g = ThermalGuard(ThermalConfig(start_max_c=60, cut_c=70, trip_c=75, max_trips=2), MockReader([50]))
    assert g.can_start(R(60)) and not g.can_start(R(61))
    assert g.verdict(R(70)) is Verdict.CUT and g.verdict(R(75)) is Verdict.TRIP
    g.observe(R(80)); g.observe(R(40)); g.observe(R(80))
    assert g.should_stop_night


def test_peak_is_tracked():
    g = make_guard()
    for t in (55, 78, 66):
        g.observe(R(t))
    assert g.peak_c == 78


def test_wait_until_cool_polls_until_cool():
    g = make_guard(temps=[80, 75, 69])
    sleeps = []
    assert g.wait_until_cool(sleep=sleeps.append) is True
    assert len(sleeps) == 2


def test_wait_until_cool_times_out():
    g = make_guard(temps=[80], max_wait_seconds=10)
    t = {"now": 0.0}
    def sleep(s): t["now"] += 6
    assert g.wait_until_cool(sleep=sleep, clock=lambda: t["now"]) is False


def test_wait_until_cool_returns_false_when_night_is_over():
    g = make_guard(temps=[95, 50] * 10, max_trips=2)
    g.trips = 2
    assert g.wait_until_cool(sleep=lambda s: None) is False


def test_monitor_sets_cancel_on_cut():
    g = make_guard(temps=[60, 60, 86])
    with ThermalMonitor(g) as mon:
        assert mon.cancel.wait(timeout=3)
    assert mon.last_verdict is Verdict.CUT and g.trips == 0


def test_monitor_counts_trip_on_90():
    g = make_guard(temps=[60, 91])
    with ThermalMonitor(g) as mon:
        assert mon.cancel.wait(timeout=3)
    assert g.trips == 1


# ---- readers / parsing

def test_parse_powermetrics_takes_hottest_die():
    text = "CPU die temperature: 61.25 C\nGPU die temperature: 58.00 C\n"
    assert parse_powermetrics(text) == 61.25
    assert parse_powermetrics("nothing here") is None


def test_parse_pmset():
    assert parse_pmset_therm("Note: No thermal warning level has been recorded\n") is False
    assert parse_pmset_therm("CPU_Speed_Limit = 100\n") is False
    assert parse_pmset_therm("CPU_Speed_Limit = 70\n") is True
    assert parse_pmset_therm("Thermal warning level: 2\n") is True


class _P:
    def __init__(self, out="", rc=0): self.stdout, self.returncode = out, rc


def test_powermetrics_reader_with_fake_runner():
    r = PowermetricsReader(runner=lambda *a, **k: _P("CPU die temperature: 66.0 C"))
    assert r.read().temp_c == 66.0


def test_auto_falls_back_to_pmset_when_powermetrics_fails():
    pm = PowermetricsReader(runner=lambda *a, **k: _P("", rc=1))
    ps = PmsetReader(runner=lambda *a, **k: _P("CPU_Speed_Limit = 80"))
    reading = AutoReader([pm, ps]).read()
    assert reading.source == "pmset" and reading.warning and reading.temp_c is None


def test_auto_returns_unavailable_reading_when_all_fail():
    def boom(*a, **k): raise OSError("no such command")
    reading = AutoReader([PowermetricsReader(runner=boom), PmsetReader(runner=boom)]).read()
    assert reading.source == "unavailable" and reading.temp_c is None


def test_require_reading_blocks_start_when_unavailable():
    g = ThermalGuard(ThermalConfig(require_reading=True), MockReader([50]))
    assert g.can_start(ThermalReading(None, False, "unavailable")) is False


def test_mock_reader_repeats_last_and_raises_errors():
    m = MockReader([50, 60])
    assert [m.read().temp_c for _ in range(3)] == [50, 60, 60]
    with pytest.raises(ThermalReadError):
        MockReader([ThermalReadError("x")]).read()


def test_unknown_config_key_is_rejected():
    with pytest.raises(ValueError):
        ThermalConfig.from_dict({"start_max": 70})
