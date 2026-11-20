"""Load a camera and its analytics rules from the existing backend API."""

import json
import logging
from dataclasses import dataclass, field
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen

from contracts.zone_events import ALERT_RULE_TYPES, RuleType, ZoneConfig

logger = logging.getLogger(__name__)

SUPPORTED_RULES = {
    RuleType.LINE_CROSSING,
    RuleType.ZONE_ENTRY,
    RuleType.ZONE_EXIT,
    RuleType.DWELL_TIME,
    RuleType.COUNT_THRESHOLD,
    RuleType.UNUSUAL_COUNT,
    RuleType.OCCUPANCY_THRESHOLD,
    RuleType.SPEED_LIMIT,
}


@dataclass
class CameraConfig:
    source: str | None = None
    rules: list[ZoneConfig] = field(default_factory=list)
    percent_rule_ids: set[str] = field(default_factory=set)
    backend_url: str | None = None
    token: str | None = None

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


def _get_json_value(
    base_url: str,
    path: str,
    *,
    token: str | None = None,
    body: dict[str, str] | None = None,
) -> Any:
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
            return json.load(response)
    except HTTPError as error:
        error.close()
        raise RuntimeError(f"Backend {path} returned HTTP {error.code}.") from None
    except (URLError, TimeoutError, ValueError) as error:
        raise RuntimeError(f"Could not read backend response for {path}.") from error


def _get_json(
    base_url: str,
    path: str,
    *,
    token: str | None = None,
    body: dict[str, str] | None = None,
) -> dict[str, Any]:
    value = _get_json_value(base_url, path, token=token, body=body)
    if not isinstance(value, dict):
        raise TypeError(f"Backend {path} did not return a JSON object.")
    return value


def _implicit_rule(
    record: dict[str, Any],
    *,
    id_field: str,
    geometry_type: str,
    default_rule: RuleType,
    camera_id: str,
) -> tuple[ZoneConfig, bool] | None:
    if record.get("camera_id") != camera_id or not record.get("enabled", True):
        return None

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
            id_field,
            rule_id,
            camera_id,
            error,
        )
        return None

    return rule, space == "percent"


def _configured_rule(
    record: dict[str, Any],
    *,
    camera_id: str,
    geometry_by_id: dict[str, tuple[dict[str, Any], str, bool]],
) -> tuple[ZoneConfig, bool] | None:
    if record.get("camera_id") != camera_id or not record.get("enabled", True):
        return None

    zone_id = record.get("zone_id")
    if not isinstance(zone_id, str) or not zone_id:
        logger.warning("Ignoring rule %r without a zone_id.", record.get("name"))
        return None

    geometry_info = geometry_by_id.get(zone_id)
    if geometry_info is None:
        logger.warning(
            "Ignoring rule %r: zone/line %r is unavailable.",
            record.get("name"),
            zone_id,
        )
        return None
    geometry, geometry_type, is_percent = geometry_info

    try:
        rule_type = RuleType(record.get("rule_type"))
    except ValueError:
        logger.warning(
            "Ignoring rule %r: unknown rule type %r.",
            record.get("name"),
            record.get("rule_type"),
        )
        return None
    if rule_type not in ALERT_RULE_TYPES:
        logger.warning(
            "Ignoring rule %r: rule type %s has no alert implementation.",
            record.get("name"),
            rule_type.value,
        )
        return None

    metadata = record.get("metadata")
    if not isinstance(metadata, dict):
        metadata = {}
    severity = record.get("severity")
    if isinstance(severity, str):
        metadata = {**metadata, "severity": severity}

    try:
        rule = ZoneConfig(
            zone_id=zone_id,
            camera_id=camera_id,
            name=record.get("name") or f"Rule {zone_id}",
            geometry={"type": geometry_type, **geometry},
            rule_type=rule_type,
            enabled=True,
            threshold=record.get("threshold"),
            cooldown_ms=record.get("cooldown_ms"),
            metadata=metadata,
        )
    except (TypeError, ValueError) as error:
        logger.warning(
            "Ignoring invalid rule %r for camera %s: %s",
            record.get("name"),
            camera_id,
            error,
        )
        return None

    return rule, is_percent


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

    zones_response = _get_json(base_url, "/zones", token=token).get("zones")
    lines_response = _get_json(base_url, "/lines", token=token).get("lines")
    if not isinstance(zones_response, list) or not isinstance(lines_response, list):
        raise TypeError("Backend /zones or /lines did not return a list.")

    geometry_by_id: dict[str, tuple[dict[str, Any], str, bool]] = {}
    implicit_rules: list[ZoneConfig] = []
    implicit_percent_ids: set[str] = set()

    for records, id_field, geometry_type, default_rule in (
        (zones_response, "zone_id", "polygon", RuleType.ZONE_ENTRY),
        (lines_response, "line_id", "line", RuleType.LINE_CROSSING),
    ):
        for record in records:
            if not isinstance(record, dict):
                logger.warning("Ignoring a malformed entry from %s.", id_field)
                continue
            built = _implicit_rule(
                record,
                id_field=id_field,
                geometry_type=geometry_type,
                default_rule=default_rule,
                camera_id=camera_id,
            )
            if built is None:
                continue
            rule, is_percent = built
            implicit_rules.append(rule)
            geometry_by_id[rule.zone_id] = (
                rule.geometry.model_dump(),
                rule.geometry.type,
                is_percent,
            )
            if is_percent:
                implicit_percent_ids.add(rule.zone_id)

    try:
        rules_response = _get_json_value(
            base_url,
            f"/rules?camera_id={quote(camera_id, safe='')}",
            token=token,
        )
    except RuntimeError as error:
        logger.warning("Could not load configured rules; using implicit rules: %s", error)
        rules_response = []

    if isinstance(rules_response, dict):
        rule_records = rules_response.get("rules", [])
    elif isinstance(rules_response, list):
        rule_records = rules_response
    else:
        rule_records = []
    if not isinstance(rule_records, list):
        logger.warning("Backend /rules did not return a list; using implicit rules.")
        rule_records = []

    configured_rules: list[ZoneConfig] = []
    configured_percent_ids: set[str] = set()
    for record in rule_records:
        if not isinstance(record, dict):
            logger.warning("Ignoring a malformed entry from /rules.")
            continue
        built = _configured_rule(
            record,
            camera_id=camera_id,
            geometry_by_id=geometry_by_id,
        )
        if built is None:
            continue
        rule, is_percent = built
        configured_rules.append(rule)
        if is_percent:
            configured_percent_ids.add(rule.zone_id)

    if configured_rules:
        logger.info(
            "Camera %s loaded %d configured rules.", camera_id, len(configured_rules)
        )
        return CameraConfig(
            config.source,
            configured_rules,
            configured_percent_ids,
            base_url,
            token,
        )

    return CameraConfig(config.source, implicit_rules, implicit_percent_ids, base_url, token)
