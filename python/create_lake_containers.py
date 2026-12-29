"""Create the bronze, silver and gold containers in the local Azurite lake (safe to run again)."""
import json
import os

from azure.core.exceptions import ResourceExistsError
from azure.storage.blob import BlobServiceClient
from dotenv import load_dotenv

load_dotenv()
LAYERS = ["bronze", "silver", "gold"]


def connection_string():
    return json.loads(os.environ["DESTINATION__FILESYSTEM__KWARGS"])["connection_string"]


def create_containers(client, layers=LAYERS):
    """Create each layer's container; return the ones that were new."""
    created = []
    for name in layers:
        try:
            client.create_container(name)
            created.append(name)
        except ResourceExistsError:
            pass
    return created


if __name__ == "__main__":
    client = BlobServiceClient.from_connection_string(connection_string())
    created = create_containers(client)
    print(f"Created: {created or 'none'}. The lake now has: {[c.name for c in client.list_containers()]}")