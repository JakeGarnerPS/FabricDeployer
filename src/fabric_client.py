"""Small Fabric REST client: auth, pagination, retries, and LRO polling."""
import logging
import time
from urllib.parse import urlparse
import requests

BASE = "https://api.fabric.microsoft.com/v1"
LOG = logging.getLogger(__name__)

class FabricError(RuntimeError):
    pass

class FabricClient:
    def __init__(self):
        # Works with `az login` locally and workload identity / service principal in CI.
        from azure.identity import DefaultAzureCredential
        self.credential = DefaultAzureCredential(exclude_interactive_browser_credential=True)
        self.session = requests.Session()

    def request(self, method, path, payload=None, params=None, wait=True):
        url = path if path.startswith("https://") else BASE + path
        if not url.startswith(BASE) or urlparse(url).hostname != "api.fabric.microsoft.com":
            raise FabricError("Refusing request outside Fabric API")
        for attempt in range(6):
            token = self.credential.get_token("https://api.fabric.microsoft.com/.default").token
            response = self.session.request(method, url, json=payload, params=params,
                headers={"Authorization": "Bearer " + token}, timeout=60)
            if response.status_code in (429, 500, 502, 503, 504) and attempt < 5:
                delay = min(int(response.headers.get("Retry-After", 2 ** attempt)), 60)
                LOG.warning("Fabric returned %s; retrying in %ss", response.status_code, delay)
                time.sleep(delay)
                continue
            if not response.ok:
                raise FabricError(f"{method} {url} -> {response.status_code}: {response.text[:1200]}")
            if response.status_code == 202 and wait:
                
                operation_id = response.headers.get("x-ms-operation-id")

                if not operation_id:
                    raise FabricError(
                        "202 response missing x-ms-operation-id"
                    )

                operation_url = f"/operations/{operation_id}"

                return self.poll(operation_url)
            return response.json() if response.content else {}
        raise FabricError("Retry limit exceeded")

    def poll(self, location):
        # Poll operation state, not the final result URL. Timeout after 5 minutes.
        deadline = time.monotonic() + 300
        while time.monotonic() < deadline:
            time.sleep(3)
            result = self.request("GET", location, wait=False)
            state = result.get("status", "")
            if state == "Succeeded":
                return result
            if state in ("Failed", "Cancelled"):
                raise FabricError(f"Fabric operation {state}: {result}")
        raise FabricError("Fabric operation timed out; inspect the operation in Fabric")

    def list_all(self, path):
        # Fabric paginates list endpoints via continuationToken.
        token = None
        items = []
        while True:
            page = self.request("GET", path, params={"continuationToken": token} if token else None)
            items.extend(page.get("value", []))
            token = page.get("continuationToken")
            if not token:
                return items
