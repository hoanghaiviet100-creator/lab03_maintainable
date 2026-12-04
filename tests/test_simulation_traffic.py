from dataclasses import replace

from scripts.simulate_traffic import Scenario, simulate


def test_seed_is_reproducible():
    assert simulate(Scenario(), seed=42) == simulate(Scenario(), seed=42)


def test_zero_arrivals():
    result = simulate(Scenario(arrivals=0))
    assert result.total == result.blocked == result.stale == result.unavailable == 0
    assert result.mean_latency_ms == result.blocked_rate == result.stale_rate == result.unavailable_rate == 0


def test_burst_exceeds_rate_limit():
    scenario = Scenario(arrivals=150, minutes=1, weather_fraction=0)
    result = simulate(scenario)
    assert result.chat == 150
    assert result.blocked == 120
    assert simulate(replace(scenario, rate_limit_per_min=60)).blocked == 90


def test_stale_cache_fallback():
    scenario = Scenario(arrivals=30, minutes=2, weather_fraction=1, cache_ttl_s=0, upstream_fail_prob=0.5)
    cached = simulate(scenario, seed=42)
    uncached = simulate(replace(scenario, cache_enabled=False), seed=42)
    assert cached.stale > 0
    assert uncached.stale == 0
    assert uncached.unavailable == cached.unavailable + cached.stale


def test_outage_without_cached_value_returns_503():
    result = simulate(Scenario(arrivals=10, minutes=1, weather_fraction=1, upstream_fail_prob=1))
    assert result.unavailable == result.weather == 10
    assert result.stale == 0
