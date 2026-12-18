output "cloud_run_service_uri" {
  description = "HTTPS endpoint of the deployed SentinelOps Cloud Run service."
  value       = google_cloud_run_v2_service.sentinelops.uri
}

output "runtime_service_account_email" {
  description = "Least-privilege service account email bound to SentinelOps."
  value       = google_service_account.agent_runtime.email
}

output "artifact_registry_repository" {
  description = "Artifact Registry repository name for container builds."
  value       = google_artifact_registry_repository.sentinelops.name
}

output "cloud_sql_connection_name" {
  description = "Cloud SQL instance connection name backing persistent ADK sessions."
  value       = google_sql_database_instance.sessions.connection_name
}

output "runbooks_bucket_name" {
  description = "GCS bucket storing synthetic incident runbooks."
  value       = google_storage_bucket.runbooks.name
}

output "secret_manager_ids" {
  description = "Secret Manager secret IDs injected into SentinelOps at runtime."
  value = [
    google_secret_manager_secret.ticketing_token.secret_id,
    google_secret_manager_secret.session_db_url.secret_id,
  ]
}
