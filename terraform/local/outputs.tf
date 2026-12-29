output "lake_endpoint" {
  description = "Azurite Blob endpoint, the BlobEndpoint used in .env"
  value       = "http://127.0.0.1:${var.blob_port}/devstoreaccount1"
}

output "network" {
  value = docker_network.islandmart.name
}


output "kafka_bootstrap" {
  description = "Where Python scripts on this PC connect to Redpanda"
  value       = "127.0.0.1:29092"
}