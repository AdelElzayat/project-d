"""Load a camera and its analytics rules from the existing backend API."""

import json
import logging
from dataclasses import dataclass, field
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen

from contracts.zone_events import RuleType, ZoneConfig

logger = logging.getLogger(__name__)

SUPPORTED_RULES = {
    RuleType.LINE_CROSSING,
    RuleType.ZONE_ENTRY,
    RuleType.ZONE_EXIT,
    RuleType.DWELL_TIME,
}


@dataclass
class CameraConfig:
    source: str | None = None
    rules: list[ZoneConfig] = field(default_factory=list)
    percent_rule_ids: set[str] = field(default_factory=set)

    def rules_in_pixels(self, width: int, height: int) -> list[ZoneConfig]:
        rules = []
        for rule in self.rules:
            if rule.zone_id in self.percent_rule_ids:
                points = [
                    (x * width / 100, y * height / 100)
                    for x, y in rule.geometry.points
                ]
                rule = ZoneConfig.model_validate({
                    **rule.model_dump(),
                    "geometry": {**rule.geometry.model_dump(), "points": points},
                })
            rules.append(rule)
        return rules


def _get_json(
    base_url: str,
    path: str,
    *,
    token: str | None = None,
    body: dict[str, str] | None = None,
) -> dict:
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if body is not None:
        headers["Content-Type"] = "application/json"

    request = Request(
        base_url + path,
        data=json.dumps(body).encode() if body is not None else None,
        headers=headers,
    )

    try:
        with urlopen(request, timeout=5) as response:
            value = json.load(response)
    except HTTPError as error:
        error.close()
        raise RuntimeError(f"Backend {path} returned HTTP {error.code}.") from None
    except (URLError, TimeoutError, ValueError) as error:
        raise RuntimeError(f"Could not read backend response for {path}.") from error

    if not isinstance(value, dict):
        raise TypeError(f"Backend {path} did not return a JSON object.")
    return value


def load_camera_config(
    base_url: str,
    camera_id: str,
    username: str,
    password: str,
) -> CameraConfig:
    base_url = base_url.rstrip("/")
    url = urlsplit(base_url)
    if (
        url.scheme not in {"http", "https"}
        or not url.hostname
        or url.username is not None
        or url.query
        or url.fragment
    ):
        raise ValueError("Set a valid HTTP(S) worker backend URL without credentials.")

    login = _get_json(
        base_url,
        "/auth/login",
        body={"username": username, "password": password},
    )
    token = login.get("access_token")
    if not isinstance(token, str) or not token:
        raise RuntimeError("The backend did not return an access token.")

    camera = _get_json(base_url, f"/cameras/{quote(camera_id, safe='')}", token=token)
    if camera.get("camera_id") != camera_id:
        raise RuntimeError("The backend returned a different camera ID.")

    source = camera.get("stream_url")
    config = CameraConfig(source if isinstance(source, str) and source.strip() else None)

    for endpoint, id_field, geometry_type, default_rule in (
        ("zones", "zone_id", "polygon", RuleType.ZONE_ENTRY),
        ("lines", "line_id", "line", RuleType.LINE_CROSSING),
    ):
        records = _get_json(base_url, f"/{endpoint}", token=token).get(endpoint)
        if not isinstance(records, list):
            raise TypeError(f"Backend /{endpoint} did not return a list of {endpoint}.")

        for record in records:
            if not isinstance(record, dict):
                logger.warning("Ignoring a malformed entry from /%s.", endpoint)
                continue
            if record.get("camera_id") != camera_id or not record.get("enabled", True):
                continue

            rule_id = record.get(id_field)
            try:
                geometry = record.get("geometry")
                if not isinstance(geometry, dict):
                    raise TypeError("missing geometry")

                # Older editor entries store percentage coordinates with only points.
                space = geometry.get(
                    "coordinate_space", "pixels" if "type" in geometry else "percent"
                )
                if space not in {"pixels", "percent"}:
                    raise ValueError("unsupported coordinate space")

                rule = ZoneConfig(
                    zone_id=rule_id,
                    camera_id=camera_id,
                    name=record.get("name"),
                    geometry={"type": geometry_type, **geometry},
                    rule_type=record.get("rule_type") or default_rule,
                    threshold=record.get("threshold"),
                    cooldown_ms=record.get("cooldown_ms"),
                )
                if rule.geometry.type != geometry_type or rule.rule_type not in SUPPORTED_RULES:
                    raise ValueError("unsupported geometry or rule")
                if space == "percent" and any(max(x, y) > 100 for x, y in rule.geometry.points):
                    raise ValueError("percentage coordinates are outside 0-100")
            except (TypeError, ValueError) as error:
                logger.warning(
                    "Ignoring invalid %s %r for camera %s: %s",
                    id_field, rule_id, camera_id, error,
                )
                continue

            config.rules.append(rule)
            if space == "percent":
                config.percent_rule_ids.add(rule.zone_id)

    return config
