# RB-ROLLBACK-004: Safe Release Rollback Verification Policy

- **Runbook ID:** RB-ROLLBACK-004
- **Service:** all
- **Symptoms:** Post-deployment latency regression, elevated 5xx error rate, crash loops after rollout.

## Policy Guardrails
1. Never roll back to the currently active version or a version missing from deployment history.
2. Always file an incident ticket with root cause evidence before executing a rollback.
3. Release rollbacks mutate production traffic state and strictly require explicit Human-in-the-Loop confirmation summarizing target version and blast radius.
