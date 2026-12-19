
import os
import time
import requests
from urllib.parse import urljoin, urlsplit
from dotenv import load_dotenv

load_dotenv()

class HTTPExecutor:

    ALLOWED_METHODS = {
        "GET", "POST", "PUT", "PATCH", "DELETE"
    }

    def __init__(self, base_url, timeout=10):

        self.base_url = base_url.rstrip("/") + "/"
        self.timeout = timeout

        parsed = urlsplit(self.base_url)

        if parsed.scheme not in ("http", "https"):
            raise ValueError("Invalid base URL scheme.")

        if parsed.hostname not in (
            "localhost", "127.0.0.1", "::1"
        ):
            raise ValueError(
                "only supports localhost "
            )

        if parsed.username or parsed.password:
            raise ValueError(
                "Credentials must not be embedded in URLs."
            )

        self.session = requests.Session()

        self.session.headers.update({
            "Accept": "application/json"
        })

        token = os.getenv("SENTINEL_API_TOKEN")

        if token:
            self.session.headers.update({
                "Authorization": f"Bearer {token}"
            })

    def execute_test_case(self, test_case):

        method = test_case["method"].upper()
        path = test_case["path"]

        if method not in self.ALLOWED_METHODS:
            raise ValueError("Unsupported HTTP method.")

        if not path.startswith("/") or path.startswith("//"):
            raise ValueError("Invalid API path.")

        parsed_path = urlsplit(path)

        if parsed_path.scheme or parsed_path.netloc:
            raise ValueError("Absolute URLs are not allowed.")

        url = urljoin(
            self.base_url,
            path.lstrip("/")
        )

        parsed_url = urlsplit(url)
        parsed_base = urlsplit(self.base_url)

        if (
            parsed_url.scheme != parsed_base.scheme
            or parsed_url.netloc != parsed_base.netloc
        ):
            raise ValueError("Request target is outside the base URL.")

        body = test_case.get("body")

        if body is None and test_case.get("body_json"):
            import json
            body = json.loads(test_case["body_json"])

        if body is not None and not isinstance(body, dict):
            raise ValueError("Request body must be a JSON object.")

        start_time = time.perf_counter()

        try:

            response = self.session.request(
                method=method,
                url=url,
                json=body,
                timeout=self.timeout,
                allow_redirects=False
            )

            elapsed_ms = (
                time.perf_counter() - start_time
            ) * 1000

            return {
                "test_id": test_case["test_id"],
                "method": method,
                "path": path,
                "actual_status": response.status_code,
                "elapsed_ms": round(elapsed_ms, 2),
                "response_body": response.text[:2000],
                "content_type": response.headers.get(
                    "Content-Type", ""
                ),
                "execution_error": None
            }

        except requests.RequestException as error:

            elapsed_ms = (
                time.perf_counter() - start_time
            ) * 1000

            return {
                "test_id": test_case["test_id"],
                "method": method,
                "path": path,
                "actual_status": None,
                "elapsed_ms": round(elapsed_ms, 2),
                "response_body": None,
                "content_type": None,
                "execution_error": str(error)
            }

    def execute_all(self, test_cases, allow_mutations=False):

        results = []

        for test_case in test_cases:
            method = test_case["method"].upper()
            if (
                method in {"POST", "PUT", "PATCH", "DELETE"}
                and not allow_mutations
            ):
                results.append({
                    "test_id": test_case["test_id"],
                    "method": method,
                    "path": test_case["path"],
                    "actual_status": None,
                    "elapsed_ms": 0,
                    "response_body": None,
                    "content_type": None,
                    "execution_error": "Skipped: mutation approval required."
                })
                continue
            result = self.execute_test_case(test_case)
            results.append(result)
        return results

    def close(self):
        self.session.close()
