variable "docker_host" {
  description = "How Terraform reaches Docker. Docker Desktop on Windows listens on this named pipe."
  type        = string
  default     = "npipe:////./pipe/docker_engine"
}

variable "container_name" {
  description = "Name of the Azurite container"
  type        = string
  default     = "islandmart-azurite"
}

variable "blob_port" {
  description = "Port on your PC for Azurite's Blob storage (the same as BlobEndpoint in .env)"
  type        = number
  default     = 10000
}