terraform {
  backend "gcs" {
    bucket = "pqsb-orchestrator-tfstate"
    prefix = "bootstrap/main"
  }
}
