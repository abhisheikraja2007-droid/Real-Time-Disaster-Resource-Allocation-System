# Final 60-Minute KPI Benchmark Comparison (Simulation Only)

- **Benchmark ID:** `bench_8a56a5de25`
- **Scenario:** `sim_scenario_01` (`60` ticks, `3600s`, seed `42`)
- **Generated At:** `2026-12-02T09:08:56.366215+00:00`

| KPI | Strategy A (Naive Greedy) | Strategy B (ML + Hazard + Greedy) | Strategy C (Full Pipeline) |
|---|---:|---:|---:|
| Mean time to dispatch (s) | 340.0 | 103.64 | 81.82 |
| Average response time (s) | 810.0 | 975.0 | 809.23 |
| Critical demand fulfillment (%) | 34.65 | 66.36 | 47.2 |
| Jain's equity index | 0.3147 | 0.432 | 0.6439 |
| Starvation score | 299.83 | 9.83 | 9.83 |
| Reallocation latency P50 (ms) | 0.02 | 7.02 | 2026.11 |
| Reallocation latency P95 (ms) | 9.34 | 9.67 | 2296.52 |
| Vehicle utilization (%) | 94.58 | 78.75 | 37.36 |
| Payload utilization (%) | 30.57 | 36.76 | 19.6 |
| Stranded stock ratio (%) | 52.65 | 27.82 | 37.99 |
| Hard constraint violations | 0.0 | 0.0 | 0.0 |
