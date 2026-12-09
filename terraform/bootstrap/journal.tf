resource "google_service_account" "journal" {
  account_id = "spend-journal"
}
resource "google_service_account_iam_member" "journal_deployer" {
  service_account_id = google_service_account.journal.name
  role               = "roles/iam.serviceAccountUser"
  member             = google_service_account.deploy.member
}
resource "google_storage_bucket" "journal" {
  name                        = "pqsb-orchestrator-spend-journal"
  location                    = local.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  versioning { enabled = true }
  lifecycle { prevent_destroy = true }
}
resource "google_project_iam_custom_role" "journal_records" {
  role_id     = "journalRecords"
  title       = "Create and read immutable spend records"
  permissions = ["storage.objects.create", "storage.objects.get"]
}
resource "google_storage_bucket_iam_member" "journal_records" {
  bucket = google_storage_bucket.journal.name
  role   = google_project_iam_custom_role.journal_records.name
  member = google_service_account.journal.member
}
resource "google_kms_key_ring" "journal" {
  name     = "spend-journal"
  location = local.region
}
resource "google_kms_crypto_key" "receipt" {
  name     = "receipt-v1"
  key_ring = google_kms_key_ring.journal.id
  purpose  = "ASYMMETRIC_SIGN"
  version_template {
    algorithm = "EC_SIGN_P256_SHA256"
  }
  lifecycle { prevent_destroy = true }
}
resource "google_kms_crypto_key_iam_member" "signer" {
  crypto_key_id = google_kms_crypto_key.receipt.id
  role          = "roles/cloudkms.signer"
  member        = google_service_account.journal.member
}
resource "google_kms_crypto_key" "hash_receipt" {
  name     = "receipt-slh-v1"
  key_ring = google_kms_key_ring.journal.id
  purpose  = "ASYMMETRIC_SIGN"
  version_template { algorithm = "PQ_SIGN_SLH_DSA_SHA2_128S" }
  lifecycle { prevent_destroy = true }
}
resource "google_kms_crypto_key_iam_member" "hash_signer" {
  crypto_key_id = google_kms_crypto_key.hash_receipt.id
  role          = "roles/cloudkms.signer"
  member        = google_service_account.journal.member
}
