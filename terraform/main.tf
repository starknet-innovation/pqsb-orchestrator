terraform {
  backend "gcs" {
    bucket = "pqsb-orchestrator-tfstate"
    prefix = "runtime/main"
  }
  required_providers {
    google = { source = "hashicorp/google", version = "~> 8.12" }
  }
}
provider "google" {
  project = "pqsb-orchestrator"
  region  = "europe-west2"
}
variable "image" {
  type = string
  validation {
    condition     = can(regex("^europe-west2-docker.pkg.dev/pqsb-orchestrator/orchestrator/api@sha256:[0-9a-f]{64}$", var.image))
    error_message = "Deployment requires an immutable orchestrator API digest."
  }
}
resource "google_cloud_run_v2_service" "api" {
  name                 = "pqsb-orchestrator"
  location             = "europe-west2"
  deletion_protection  = true
  invoker_iam_disabled = true
  template {
    service_account = "orchestrator-runtime@pqsb-orchestrator.iam.gserviceaccount.com"
    scaling {
      min_instance_count = 0
      max_instance_count = 2
    }
    containers {
      image = var.image
      env {
        name  = "JOURNAL_URL"
        value = google_cloud_run_v2_service.journal.uri
      }
      resources {
        cpu_idle = true
        limits   = { cpu = "1", memory = "256Mi" }
      }
    }
  }
}
output "url" { value = google_cloud_run_v2_service.api.uri }

# This service has its own identity and requires Cloud Run IAM authentication.
resource "google_cloud_run_v2_service" "journal" {
  name                = "pqsb-spend-journal"
  location            = "europe-west2"
  deletion_protection = true
  template {
    service_account = "spend-journal@pqsb-orchestrator.iam.gserviceaccount.com"
    scaling {
      min_instance_count = 0
      max_instance_count = 2
    }
    containers {
      image   = var.image
      command = ["node", "service/journal-server.mjs"]
      resources {
        cpu_idle = true
        limits   = { cpu = "1", memory = "256Mi" }
      }
    }
  }
}
resource "google_cloud_run_v2_service_iam_member" "journal_client" {
  project  = "pqsb-orchestrator"
  location = google_cloud_run_v2_service.journal.location
  name     = google_cloud_run_v2_service.journal.name
  role     = "roles/run.invoker"
  member   = "serviceAccount:orchestrator-runtime@pqsb-orchestrator.iam.gserviceaccount.com"
}
