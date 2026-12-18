# RB-FAILOVER-005: Regional Traffic Drain and Failover Policy

- **Runbook ID:** RB-FAILOVER-005
- **Service:** all
- **Symptoms:** Regional infrastructure outage, zone partition, regional cache or database degradation while peer regions remain healthy.

## Policy Guardrails
1. Verify the candidate failover region is currently `healthy` and differs from the degraded `source_region`.
2. Never drain a region when all regions are degraded (escalate to incident commander instead).
3. Regional traffic drains require explicit Human-in-the-Loop confirmation specifying source region, failover region, and capacity impact.
