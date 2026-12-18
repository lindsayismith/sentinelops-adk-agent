# RB-CACHE-002: Auth Gateway Regional Redis Cache Stampede

- **Runbook ID:** RB-CACHE-002
- **Service:** auth-gateway
- **Symptoms:** Sharp drop in `cache_hit_ratio_pct` (< 30%), Redis shard connection resets, HTTP 503 spikes isolated to a single region with no recent code rollout.

## Root Cause Pattern
A regional Redis shard failure causes concurrent token validation cache misses to overwhelm the upstream identity provider in that single region.

## Recommended Remediation Steps
1. Confirm the issue is localized to one region while sibling regions remain healthy (> 95% cache hit ratio).
2. Create a SEV2 incident ticket tracking the degraded Redis shard.
3. Request human-in-the-loop approval to run `drain_regional_service_traffic` shifting traffic from the degraded region to the nearest healthy failover region (`us-central1` for `us-east1`). Do not roll back the service release unless a deployment preceded the fault.
