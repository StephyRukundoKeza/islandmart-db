"""Tests for create_lake_containers.py with a fake storage client: no Azurite needed."""
from azure.core.exceptions import ResourceExistsError

from create_lake_containers import create_containers


class FakeBlobClient:
    """Pretends to be Azure storage: remembers containers and refuses duplicates like the real one."""

    def __init__(self, existing=()):
        self.containers = set(existing)

    def create_container(self, name):
        if name in self.containers:
            raise ResourceExistsError(f"{name} already exists")
        self.containers.add(name)


def test_creates_all_layers_in_an_empty_lake():
    client = FakeBlobClient()

    assert create_containers(client) == ["bronze", "silver", "gold"]
    assert client.containers == {"bronze", "silver", "gold"}


def test_running_again_creates_nothing():
    client = FakeBlobClient(existing={"bronze", "silver", "gold"})

    assert create_containers(client) == []