# Final 60-Minute KPI Benchmark Comparison (Simulation Only)

- **Benchmark ID:** `bench_6f6a24fae3`
- **Scenario:** `sim_scenario_01` (`60` ticks, `3600s`, seed `42`)
- **Generated At:** `2026-12-02T06:51:01.055231+00:00`

| KPI | Strategy A (Naive Greedy) | Strategy B (ML + Hazard + Greedy) | Strategy C (Full Pipeline) |
|---|---:|---:|---:|
| Mean time to dispatch (s) | 340.0 | 103.64 | 81.82 |
| Average response time (s) | 810.0 | 975.0 | 809.23 |
| Critical demand fulfillment (%) | 34.65 | 66.36 | 47.2 |
| Jain's equity index | 0.3147 | 0.432 | 0.6439 |
| Starvation score | 299.83 | 9.83 | 9.83 |
| Reallocation latency P50 (ms) | 0.01 | 6.31 | 2007.25 |
| Reallocation latency P95 (ms) | 4.8 | 7.18 | 2015.75 |
| Vehicle utilization (%) | 94.58 | 78.75 | 37.36 |
| Payload utilization (%) | 30.57 | 36.76 | 19.6 |
| Stranded stock ratio (%) | 52.65 | 27.82 | 37.99 |
| Hard constraint violations | 0.0 | 0.0 | 0.0 |
