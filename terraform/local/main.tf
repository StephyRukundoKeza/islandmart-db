terraform {
  required_version = ">= 1.6"

  required_providers {
    docker = {
      source  = "kreuzwerker/docker"
      version = "~> 3.0"
    }
  }
}

provider "docker" {
  host = var.docker_host
}

resource "docker_network" "islandmart" {
  name = "islandmart-net"
}

resource "docker_volume" "lake" {
  name = "islandmart_lake"
}

resource "docker_image" "azurite" {
  name         = "mcr.microsoft.com/azure-storage/azurite:latest"
  keep_locally = true
}

resource "docker_container" "azurite" {
  name    = var.container_name
  image   = docker_image.azurite.image_id
  restart = "unless-stopped"
  command = ["azurite-blob", "--blobHost", "0.0.0.0", "--blobPort", "10000", "--location", "/data", "--loose", "--skipApiVersionCheck"]

  ports {
    internal = 10000
    external = var.blob_port
  }

  volumes {
    volume_name    = docker_volume.lake.name
    container_path = "/data"
  }

  networks_advanced {
    name = docker_network.islandmart.name
  }
}