locals {
  service_name = "sentinelops-agent-${var.environment}"
  required_apis = [
    "aiplatform.googleapis.com",
    "artifactregistry.googleapis.com",
    "cloudtrace.googleapis.com",
    "dlp.googleapis.com",
    "logging.googleapis.com",
    "monitoring.googleapis.com",
    "run.googleapis.com",
    "secretmanager.googleapis.com",
    "sqladmin.googleapis.com",
  ]
  runtime_iam_roles = [
    "roles/aiplatform.user",
    "roles/cloudsql.client",
    "roles/cloudtrace.agent",
    "roles/dlp.user",
    "roles/logging.logWriter",
    "roles/monitoring.metricWriter",
    "roles/secretmanager.secretAccessor",
  ]
}

# 1. Enable required Google Cloud APIs
resource "google_project_service" "apis" {
  for_each           = toset(local.required_apis)
  service            = each.value
  disable_on_destroy = false
}

# 2. Dedicated least-privilege runtime Service Account (zero ambient admin authority)
resource "google_service_account" "agent_runtime" {
  account_id   = "sentinelops-agent-${var.environment}"
  display_name = "SentinelOps ADK Agent Runtime (${var.environment})"
  depends_on   = [google_project_service.apis]
}

resource "google_project_iam_member" "agent_runtime_roles" {
  for_each = toset(local.runtime_iam_roles)
  project  = var.project_id
  role     = each.value
  member   = "serviceAccount:${google_service_account.agent_runtime.email}"
}

# 3. Artifact Registry repository for SentinelOps container images
resource "google_artifact_registry_repository" "sentinelops" {
  location      = var.region
  repository_id = "sentinelops-${var.environment}"
  description   = "Container images for SentinelOps ADK multi-agent service"
  format        = "DOCKER"
  depends_on    = [google_project_service.apis]
}

# 4. Secret Manager containers (secret versions populated out-of-band; zero hardcoded keys)
resource "google_secret_manager_secret" "ticketing_token" {
  secret_id = "sentinelops-ticketing-token"

  replication {
    auto {}
  }

  depends_on = [google_project_service.apis]
}

resource "google_secret_manager_secret" "session_db_url" {
  secret_id = "sentinelops-session-db-url"

  replication {
    auto {}
  }

  depends_on = [google_project_service.apis]
}

# 5. Persistent Cloud SQL (PostgreSQL) for ADK DatabaseSessionService
resource "google_sql_database_instance" "sessions" {
  name                = "sentinelops-sessions-${var.environment}"
  database_version    = "POSTGRES_16"
  region              = var.region
  deletion_protection = true

  settings {
    tier = "db-f1-micro"

    backup_configuration {
      enabled = true
    }

    ip_configuration {
      ipv4_enabled = true
    }
  }

  depends_on = [google_project_service.apis]
}

resource "google_sql_database" "sessions_db" {
  name     = "sentinelops_sessions"
  instance = google_sql_database_instance.sessions.name
}

# 6. GCS bucket storing synthetic runbooks for Vertex AI Search / RAG indexing
resource "google_storage_bucket" "runbooks" {
  name                        = "${var.project_id}-sentinelops-runbooks-${var.environment}"
  location                    = var.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"

  versioning {
    enabled = true
  }

  depends_on = [google_project_service.apis]
}

resource "google_storage_bucket_iam_member" "runbooks_reader" {
  bucket = google_storage_bucket.runbooks.name
  role   = "roles/storage.objectViewer"
  member = "serviceAccount:${google_service_account.agent_runtime.email}"
}

# 7. Cloud Run v2 runtime serving SentinelOps with Secret Manager injection & Cloud Trace
resource "google_cloud_run_v2_service" "sentinelops" {
  name     = local.service_name
  location = var.region
  ingress  = "INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER"

  template {
    service_account = google_service_account.agent_runtime.email

    scaling {
      min_instance_count = 0
      max_instance_count = 5
    }

    volumes {
      name = "cloudsql"
      cloud_sql_instance {
        instances = [google_sql_database_instance.sessions.connection_name]
      }
    }

    containers {
      image = var.container_image

      ports {
        container_port = 8080
      }

      volume_mounts {
        name       = "cloudsql"
        mount_path = "/cloudsql"
      }

      env {
        name  = "SENTINELOPS_ENV"
        value = var.environment
      }
      env {
        name  = "GOOGLE_GENAI_USE_VERTEXAI"
        value = "TRUE"
      }
      env {
        name  = "GCP_PROJECT_ID"
        value = var.project_id
      }
      env {
        name  = "GCP_LOCATION"
        value = var.region
      }
      env {
        name  = "SENTINELOPS_PLANNER_MODEL"
        value = var.planner_model
      }
      env {
        name  = "SENTINELOPS_FAST_MODEL"
        value = var.fast_model
      }
      env {
        name  = "SENTINELOPS_LITE_MODEL"
        value = var.lite_model
      }
      env {
        name  = "SENTINELOPS_COMPACTION_INTERVAL"
        value = tostring(var.compaction_interval)
      }
      env {
        name  = "SENTINELOPS_USE_SECRET_MANAGER"
        value = "TRUE"
      }
      env {
        name  = "SENTINELOPS_ENABLE_CLOUD_DLP"
        value = "TRUE"
      }
      env {
        name  = "SENTINELOPS_OTEL_EXPORTER"
        value = "cloud_trace"
      }
      env {
        name = "SENTINELOPS_TICKETING_TOKEN"
        value_source {
          secret_key_ref {
            secret  = google_secret_manager_secret.ticketing_token.secret_id
            version = "latest"
          }
        }
      }
      env {
        name = "SENTINELOPS_SESSION_DB_URL"
        value_source {
          secret_key_ref {
            secret  = google_secret_manager_secret.session_db_url.secret_id
            version = "latest"
          }
        }
      }

      resources {
        limits = {
          cpu    = "2"
          memory = "2Gi"
        }
      }
    }
  }

  depends_on = [
    google_project_iam_member.agent_runtime_roles,
    google_secret_manager_secret.ticketing_token,
    google_secret_manager_secret.session_db_url,
  ]
}

# 8. Operational SRE Alert Policy (Cloud Monitoring)
resource "google_monitoring_alert_policy" "high_error_rate" {
  display_name = "SentinelOps High 5xx Error Rate (${var.environment})"
  combiner     = "OR"

  conditions {
    display_name = "Cloud Run 5xx responses > 5 per minute"
    condition_threshold {
      filter          = "resource.type=\"cloud_run_revision\" AND resource.labels.service_name=\"${local.service_name}\" AND metric.type=\"run.googleapis.com/request_count\" AND metric.labels.response_code_class=\"5xx\""
      comparison      = "COMPARISON_GT"
      threshold_value = 5
      duration        = "300s"

      aggregations {
        alignment_period   = "60s"
        per_series_aligner = "ALIGN_RATE"
      }
    }
  }

  depends_on = [google_cloud_run_v2_service.sentinelops]
}
