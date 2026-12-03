"""Offline what-if model of chat traffic and weather API failures."""

from __future__ import annotations

import random
from collections import deque
from dataclasses import dataclass, replace
from statistics import mean


@dataclass(frozen=True)
class Scenario:
    arrivals: int = 60  # requests per minute
    rate_limit_per_min: int = 30
    upstream_fail_prob: float = 0.30
    cache_ttl_s: float = 600
    cache_enabled: bool = True
    weather_fraction: float = 0.20
    minutes: int = 20


@dataclass(frozen=True)
class Result:
    total: int
    chat: int
    weather: int
    blocked: int
    stale: int
    unavailable: int
    mean_latency_ms: float

    @property
    def blocked_rate(self) -> float:
        return self.blocked / self.chat if self.chat else 0.0

    @property
    def stale_rate(self) -> float:
        return self.stale / self.weather if self.weather else 0.0

    @property
    def unavailable_rate(self) -> float:
        return self.unavailable / self.weather if self.weather else 0.0


def simulate(scenario: Scenario, seed: int = 42) -> Result:
    """Simulate requests with a virtual clock; never call the real API."""
    rng = random.Random(seed)
    upstream_rng = random.Random(seed + 1)
    hits: deque[float] = deque()
    cache_time: float | None = None
    free_at = latency = 0.0
    chat = weather = blocked = stale = unavailable = 0

    for minute in range(scenario.minutes):
        arrivals = sorted(60 * (minute + rng.random()) for _ in range(scenario.arrivals))
        for arrival in arrivals:
            start = max(arrival, free_at)
            if rng.random() >= scenario.weather_fraction:
                chat += 1
                # One shared client IP, as in a campus NAT; rolling window like RateLimiter.
                while hits and arrival - hits[0] > 60:
                    hits.popleft()
                if len(hits) >= scenario.rate_limit_per_min:
                    blocked += 1
                    latency += 0.005
                    continue
                hits.append(arrival)
                duration = 0.10
            else:
                weather += 1
                duration = 0.005
                fresh = cache_time is not None and start - cache_time < scenario.cache_ttl_s
                if not fresh:
                    # One retry, timeout 3s, and the same backoff as WeatherClient.
                    for attempt in range(2):
                        if upstream_rng.random() >= scenario.upstream_fail_prob:
                            duration += 0.20
                            if scenario.cache_enabled:
                                cache_time = start + duration
                            break
                        duration += 3.0 + 0.2 * (attempt + 1)
                    else:
                        if cache_time is not None:
                            stale += 1
                        else:
                            unavailable += 1
            free_at = start + duration
            latency += free_at - arrival

    total = chat + weather
    return Result(total, chat, weather, blocked, stale, unavailable, 1000 * latency / total if total else 0.0)


def main() -> None:
    normal = Scenario()
    peak = replace(normal, arrivals=150)
    scenarios = {
        "Normal, limit 30": normal,
        "Peak, limit 30": peak,
        "Peak, limit 60": replace(peak, rate_limit_per_min=60),
        "Peak, cache off": replace(peak, cache_enabled=False),
        "Peak, short TTL": replace(peak, cache_ttl_s=30),
    }
    seeds = range(42, 54)
    print("12 runs per scenario (seeds 42-53)")
    print("| Scenario | Mean ms | 429 (% chat) | Stale (% weather) | 503 (% weather) |")
    print("|---|---:|---:|---:|---:|")
    for label, scenario in scenarios.items():
        runs = [simulate(scenario, seed) for seed in seeds]
        print(
            f"| {label} | {mean(r.mean_latency_ms for r in runs):.2f} | "
            f"{100 * mean(r.blocked_rate for r in runs):.2f} | "
            f"{100 * mean(r.stale_rate for r in runs):.2f} | "
            f"{100 * mean(r.unavailable_rate for r in runs):.2f} |"
        )


if __name__ == "__main__":
    main()
