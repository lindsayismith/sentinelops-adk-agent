variable "project_id" {
  description = "GCP Project ID where SentinelOps resources will be provisioned."
  type        = string
}

variable "region" {
  description = "Primary GCP region for Cloud Run, Cloud SQL, and Artifact Registry."
  type        = string
  default     = "us-central1"
}

variable "environment" {
  description = "Deployment environment name (development, staging, or production)."
  type        = string
  default     = "staging"

  validation {
    condition     = contains(["development", "staging", "production"], var.environment)
    error_message = "environment must be one of: development, staging, production."
  }
}

variable "container_image" {
  description = "Full Artifact Registry container image URI for SentinelOps."
  type        = string
}

variable "planner_model" {
  description = "Pinned frontier reasoning model for remediation_planner and policy_and_safety_critic."
  type        = string
  default     = "gemini-4-carbon"
}

variable "fast_model" {
  description = "Pinned fast execution model for coordinator, investigator, and executor."
  type        = string
  default     = "gemini-3.8-flash"
}

variable "lite_model" {
  description = "Pinned ultra-fast model for compaction, memory extraction, and semantic policy checks."
  type        = string
  default     = "gemini-3.5-flash-lite"
}

variable "compaction_interval" {
  description = "Number of conversation turns between automatic ADK history compaction runs."
  type        = number
  default     = 4
}
