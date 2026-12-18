# RB-DB-POOL-001: Checkout API Database Connection Pool Exhaustion

- **Runbook ID:** RB-DB-POOL-001
- **Service:** checkout-api
- **Symptoms:** HTTP 503 / 5xx spikes, p99 latency > 3000ms, `QueuePool limit reached`, `db_pool_saturation_pct` near 100%, occurring shortly after a new deployment.

## Root Cause Pattern
Release regressions that remove async pool bounds or introduce unclosed DB sessions rapidly saturate the connection pool in high-QPS regions.

## Recommended Remediation Steps
1. Verify error logs confirm `QueuePool` exhaustion tied to the latest release SHA.
2. Check deployment release history to identify the previous stable release (e.g., `v2.13.4`).
3. Create a SEV1 incident ticket documenting the regression commit and impact metrics.
4. Request human-in-the-loop approval to execute `execute_service_release_rollback` back to the last stable release rather than draining traffic, because the bug lives in the application binary.
