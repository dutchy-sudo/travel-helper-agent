variable "project_id" {
  description = "Target GCP sandbox project ID (override in local tfvars; never commit real IDs)."
  type        = string
}

variable "region" {
  description = "Primary GCP deployment region."
  type        = string
  default     = "us-central1"
}

variable "artifact_registry_id" {
  description = "Artifact Registry Docker repository ID."
  type        = string
  default     = "travel-helper-agent"
}
