terraform {
  required_providers {
    google = { source = "hashicorp/google", version = "~> 8.12" }
  }
}
locals {
  project = "pqsb-orchestrator"
  region  = "europe-west2"
}
provider "google" {
  project = local.project
  region  = local.region
}
resource "google_storage_bucket" "state" {
  name                        = "pqsb-orchestrator-tfstate"
  location                    = local.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  versioning { enabled = true }
  lifecycle { prevent_destroy = true }
}
resource "google_artifact_registry_repository" "images" {
  location      = local.region
  repository_id = "orchestrator"
  format        = "DOCKER"
}
resource "google_service_account" "runtime" {
  account_id = "orchestrator-runtime"
}
resource "google_service_account" "deploy" {
  account_id = "github-deploy"
}
resource "google_iam_workload_identity_pool" "github" {
  workload_identity_pool_id = "github-actions"
}
resource "google_iam_workload_identity_pool_provider" "github" {
  workload_identity_pool_id          = google_iam_workload_identity_pool.github.workload_identity_pool_id
  workload_identity_pool_provider_id = "github"
  attribute_mapping = {
    "google.subject" = "assertion.repository_id"
  }
  attribute_condition = "assertion.repository_id == '1490190678' && assertion.repository_owner_id == '258895906' && assertion.ref == 'refs/heads/main' && assertion.workflow_ref == 'starknet-innovation/pqsb-orchestrator/.github/workflows/deploy.yml@refs/heads/main' && assertion.event_name in ['push','workflow_dispatch']"
  oidc { issuer_uri = "https://token.actions.githubusercontent.com" }
}
resource "google_service_account_iam_member" "federation" {
  service_account_id = google_service_account.deploy.name
  role               = "roles/iam.workloadIdentityUser"
  member             = "principal://iam.googleapis.com/${google_iam_workload_identity_pool.github.name}/subject/1490190678"
}
resource "google_service_account_iam_member" "runtime_user" {
  service_account_id = google_service_account.runtime.name
  role               = "roles/iam.serviceAccountUser"
  member             = google_service_account.deploy.member
}
resource "google_project_iam_member" "run" {
  project = local.project
  role    = "roles/run.admin"
  member  = google_service_account.deploy.member
}
resource "google_artifact_registry_repository_iam_member" "writer" {
  repository = google_artifact_registry_repository.images.name
  location   = local.region
  role       = "roles/artifactregistry.writer"
  member     = google_service_account.deploy.member
}
resource "google_storage_bucket_iam_member" "state" {
  bucket = google_storage_bucket.state.name
  role   = "roles/storage.objectAdmin"
  member = google_service_account.deploy.member
  condition {
    title      = "runtime-state"
    expression = "resource.name.startsWith('projects/_/buckets/pqsb-orchestrator-tfstate/objects/runtime/')"
  }
}
resource "google_storage_bucket_iam_member" "list_state" {
  bucket = google_storage_bucket.state.name
  role   = "roles/storage.legacyBucketReader"
  member = google_service_account.deploy.member
}
resource "google_artifact_registry_repository" "gpu" {
  location      = local.region
  repository_id = "public-workers"
  format        = "DOCKER"
}
resource "google_artifact_registry_repository_iam_member" "gpu_writer" {
  repository = google_artifact_registry_repository.gpu.name
  location   = local.region
  role       = "roles/artifactregistry.writer"
  member     = google_service_account.deploy.member
}
resource "google_artifact_registry_repository_iam_member" "gpu_reader" {
  repository = google_artifact_registry_repository.gpu.name
  location   = local.region
  role       = "roles/artifactregistry.reader"
  member     = "allUsers"
}
