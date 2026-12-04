# Lab 8: Peak load, rate limit and weather cache

## Question

What happens to response latency, HTTP 429 responses and stale/503 weather responses
when student traffic increases from 60 to 150 requests per minute? How do a higher
chat rate limit and different weather cache settings affect the results when the
upstream weather service has a 30% failure probability per attempt?

## Model

The simulation advances a virtual clock through discrete request arrivals over 20
minutes. It generates an exact number of arrivals each minute at random times,
and assigns each request to chat or weather. No network calls are made.

### Variables

| Variable | Values |
|---|---|
| Arrivals per minute | 60 or 150 |
| Chat rate limit per minute | 30 or 60 |
| Upstream failure probability per attempt | 0.30 |
| Weather cache TTL (seconds) | 600 or 30 |
| Weather cache enabled | Yes or no |
| Fraction of weather requests | 20% |
| Outputs | Mean latency, blocked (429), stale and unavailable (503) counts and rates |

### Rules

- Chat requests from the shared client IP use a rolling 60-second window. When
  the limit is reached, the request is rejected immediately with 429.
- Weather has a separate endpoint and does not consume chat rate-limit capacity.
- A fresh cached weather result is returned without calling upstream. On expiry,
  the simulated upstream is tried twice at most (one retry). If both attempts fail,
  an existing cached result is returned as stale or a 503 is returned if no cache
  exists. Stale responses do not reset the TTL. Disabling the cache prevents both
  fresh hits and stale fallback; a zero TTL alone would still allow stale fallback.
- Accepted chat and weather requests share one FIFO worker. Blocked chat requests
  take 5 ms outside the worker. The latency includes waiting time and service time.

### Ignore

Question content, AI answer quality, UI rendering, real network traffic, database
operations, additional worker processes and student authentication are omitted.

### Assumptions

- One shared client IP represents a campus NAT. Real IP distribution changes the
  effect of the per-client rate limiter.
- Chat takes 100 ms. Weather cache handling takes 5 ms and a successful upstream
  attempt adds 200 ms. Each simulated failure takes the full 3-second timeout plus
  a backoff of 200 ms on the first attempt and 400 ms on the second.
- The cache begins empty and is shared by the worker. Upstream failures are
  independent Bernoulli events; real outages can be correlated or fail faster.
- Each of the five scenarios uses the same 12 seeds (42 through 53), with a separate
  seeded random stream for weather failures. The settings and timing assumptions
  are illustrative, not calibrated against measured production latency.

## Results

Run `python scripts/simulate_traffic.py` from the repository root to reproduce
the following averages from 12 runs per scenario (60 total runs).

| Scenario | Mean ms | 429 (% chat) | Stale (% weather) | 503 (% weather) |
|---|---:|---:|---:|---:|
| Normal, limit 30 | 59.11 | 40.18 | 0.00 | 0.00 |
| Peak, limit 30 | 30.78 | 75.09 | 0.00 | 0.00 |
| Peak, limit 60 | 51.88 | 50.44 | 0.00 | 0.00 |
| Peak, cache off | 2928.90 | 75.09 | 0.00 | 9.07 |
| Peak, short TTL | 111.07 | 75.09 | 0.71 | 0.00 |

The table averages per-run rates. The 429 denominator is chat requests, and the
stale and 503 denominators are weather requests. Mean latency includes all requests,
including quickly rejected ones. This explains why the default-limit peak scenario
has a lower overall mean latency despite rejecting a much larger fraction of chat.

## What this simulation CAN tell us

- Under the shared-IP assumption, peak traffic increases chat throttling from
  about 40% to 75%. Raising the limit to 60 reduces it to roughly 50% but allows
  more work into the queue.
- Disabling the cache increases weather 503 responses and simulated mean latency.
  A short TTL requires more upstream calls, making stale fallback visible.
- The default TTL protects weather availability under these seeds. The observed
  zero 503 rate does not guarantee zero failures on every seed or during a cold start.

## What this simulation CANNOT tell us

It cannot predict real production response times, exact capacity, real IP-level
traffic distribution or outage patterns. The results depend on the assumed service
times, one-worker queue, request mix and failure distribution. Real load tests,
monitoring and usability tests are required before choosing production settings.

## Verification

The unit tests cover seed reproducibility, zero arrivals, a burst that exceeds
the rate limit, stale-cache fallback, and a complete outage with no cached data.
