import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for path in (str(ROOT), str(ROOT / "backend")):
    if path not in sys.path:
        sys.path.insert(0, path)

from app.schemas.ws_messages import ServerMessage
from contracts.zone_events import Event as ContractEvent
from scripts.mock_publisher import build_message


def test_build_message_matches_event_contract():
    message = build_message("cam-01", 3)
    event = ContractEvent.model_validate(message)
    assert event.camera_id == "cam-01"
    assert event.type == "event"
    assert event.payload.event_id == "mock-0003"
    assert event.payload.track_id == 3


def test_build_message_matches_server_envelope():
    message = build_message("cam-07", 0)
    envelope = ServerMessage.model_validate(message)
    assert envelope.camera_id == "cam-07"
    assert envelope.type == "event"
    assert envelope.payload["event_id"] == "mock-0000"


def test_build_message_sequence_ids_unique_and_ordered():
    first = ContractEvent.model_validate(build_message("cam-01", 0))
    second = ContractEvent.model_validate(build_message("cam-01", 1))
    assert first.payload.event_id != second.payload.event_id
    assert first.payload.track_id == 0
    assert second.payload.track_id == 1
