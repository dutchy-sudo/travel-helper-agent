output "artifact_registry_repository" {
  description = "Docker repository for Travel Helper agent container images."
  value       = google_artifact_registry_repository.agent_repo.name
}

output "runtime_service_account_email" {
  description = "Service account email used by the deployed agent runtime."
  value       = google_service_account.agent_runtime.email
}

output "secret_manager_secret_id" {
  description = "Secret Manager resource ID for optional external API keys."
  value       = google_secret_manager_secret.agent_api_key.secret_id
}
