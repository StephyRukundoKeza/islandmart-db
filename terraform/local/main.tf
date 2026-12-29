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


resource "docker_image" "redpanda" {
  name         = "docker.redpanda.com/redpandadata/redpanda:v26.3.2"
  keep_locally = true
}

resource "docker_volume" "redpanda" {
  name = "islandmart_redpanda"
}

resource "docker_container" "redpanda" {
  name    = "islandmart-redpanda"
  image   = docker_image.redpanda.image_id
  restart = "unless-stopped"
  command = [
    "redpanda", "start",
    "--mode", "dev-container",
    "--smp", "1",
    "--kafka-addr", "internal://0.0.0.0:9092,external://0.0.0.0:29092",
    "--advertise-kafka-addr", "internal://islandmart-redpanda:9092,external://127.0.0.1:29092",
  ]

  ports {
    internal = 29092
    external = 29092
  }

  volumes {
    volume_name    = docker_volume.redpanda.name
    container_path = "/var/lib/redpanda/data"
  }

  networks_advanced {
    name = docker_network.islandmart.name
  }
}