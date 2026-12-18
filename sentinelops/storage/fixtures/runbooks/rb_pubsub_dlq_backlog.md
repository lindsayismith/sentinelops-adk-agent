# RB-DLQ-003: Inventory Worker Pub/Sub DLQ Backlog Surge

- **Runbook ID:** RB-DLQ-003
- **Service:** inventory-worker
- **Symptoms:** `SchemaValidationError` on incoming Pub/Sub messages, growing `dlq_message_count` (> 5,000), moderate error rate in a single region.

## Root Cause Pattern
Strict schema validation deployed ahead of upstream producers causes non-conforming legacy payloads to route continuously into the dead-letter queue.

## Recommended Remediation Steps
1. Confirm error logs show `SchemaValidationError` referencing newly required fields from the latest release (`v1.19.0`).
2. Check release history for the last dual-schema tolerant version (`v1.18.5`).
3. File a SEV3 incident ticket notifying fulfillment-oncall; if backlog continues climbing, request human confirmation to roll back to the dual-schema release before replaying the DLQ.
