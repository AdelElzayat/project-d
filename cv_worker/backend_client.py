import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class BackendClient:
    def __init__(self, base_url: str, token: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.token = token

    def post_aggregate(self, payload: dict[str, object]) -> None:
        request = Request(
            self.base_url + "/aggregates",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Accept": "application/json",
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.token}",
            },
            method="POST",
        )
        try:
            with urlopen(request, timeout=5) as response:
                response.read()
        except HTTPError as error:
            error.close()
            raise RuntimeError(
                f"Backend /aggregates returned HTTP {error.code}."
            ) from None
        except (URLError, TimeoutError, ValueError) as error:
            raise RuntimeError("Could not post aggregate to backend.") from error
