# Entity Diagram

Entity relationship diagram for the application data model: Users, Cameras, Zones, Sessions, Events, Alerts, and Aggregates.

> Reviewed against the Event contract (`contracts/zone_events.py`), which defines the shared
> wire-format `Event` and `Alert` models between the CV worker, backend, and WebSocket consumers.

## Diagram

```mermaid
erDiagram
    USER {
        string user_id PK
        string username
        string email
        string password_hash
        string role
        datetime created_at
        datetime updated_at
    }
    CAMERA {
        string camera_id PK
        string user_id FK
        string name
        string location
        string stream_url
        string status
        datetime created_at
        datetime updated_at
    }
    ZONE {
        string zone_id PK
        string camera_id FK
        string name
        string geometry
        string rule_type
        boolean enabled
        string threshold
        string cooldown_ms
        datetime created_at
        datetime updated_at
    }
    SESSION {
        string session_id PK
        string user_id FK
        string camera_id FK
        datetime start_time
        datetime end_time
        string status
        datetime created_at
    }
    EVENT {
        string event_id PK
        string camera_id FK
        datetime timestamp
        string event_type
        string zone_id FK
        string rule_type
        int track_id
        int class_id
        float confidence
        string bbox
        string point
        string metadata
    }
    ALERT {
        string alert_id PK
        string camera_id FK
        string event_id FK
        string zone_id FK
        string rule_type
        string event_type
        string severity
        string title
        string description
        string status
        datetime triggered_at
        datetime resolved_at
        int track_id
        int class_id
        float value
        float threshold
        string source
        string metadata
    }
    AGGREGATE {
        string aggregate_id PK
        string session_id FK
        string metric_name
        float value
        datetime timestamp
        string granularity
    }
    USER ||--o{ CAMERA : owns
    USER ||--o{ SESSION : participates_in
    CAMERA ||--o{ ZONE : contains
    CAMERA ||--o{ EVENT : publishes
    ZONE ||--o{ EVENT : generates
    CAMERA ||--o{ ALERT : triggers

    SESSION ||--o{ EVENT : aggregates
    EVENT ||--o{ AGGREGATE : feeds
```


## Entities

### User

| Field | Type | Notes |
|---|---|---|
| `user_id` | PK | |
| `username` | string | |
| `email` | string | |
| `password_hash` | string | |
| `role` | string | |
| `created_at` | datetime | |
| `updated_at` | datetime | |

A user owns many cameras and participates in many sessions.

### Camera

| Field | Type | Notes |
|---|---|---|
| `camera_id` | PK | |
| `user_id` | FK | |
| `name` | string | |
| `location` | string | |
| `stream_url` | string | |
| `status` | string | |
| `created_at` | datetime | |
| `updated_at` | datetime | |

A camera belongs to a user and contains many zones; it publishes many events and triggers many alerts.

### Zone

| Field | Type | Notes |
|---|---|---|
| `zone_id` | PK | |
| `camera_id` | FK | |
| `name` | string | |
| `geometry` | string | polygon vertices or line endpoints |
| `rule_type` | string | enum (see Event contract) |
| `enabled` | boolean | |
| `threshold` | string | numeric or time-based |
| `cooldown_ms` | string | |
| `created_at` | datetime | |
| `updated_at` | datetime | |

A zone belongs to a camera and generates many events.

### Session

| Field | Type | Notes |
|---|---|---|
| `session_id` | PK | |
| `user_id` | FK | |
| `camera_id` | FK | |
| `start_time` | datetime | |
| `end_time` | datetime | |
| `status` | string | |
| `created_at` | datetime | |

A session ties a user and a camera together and aggregates the events produced in that window.

### Event

| Field | Type | Notes |
|---|---|---|
| `event_id` | PK | |
| `camera_id` | FK | |
| `timestamp` | datetime | |
| `event_type` | string | enum (see Event contract) |
| `zone_id` | FK | nullable |
| `rule_type` | string | nullable, enum (see Event contract) |
| `track_id` | int | nullable |
| `class_id` | int | nullable, >= 0 |
| `confidence` | float | nullable, 0-1 |
| `bbox` | string | nullable, 4-float tuple |
| `point` | string | nullable, 2-float point |
| `metadata` | string | free-form JSON |

### Alert

| Field | Type | Notes |
|---|---|---|
| `alert_id` | PK | |
| `camera_id` | FK | |
| `event_id` | FK | nullable, references `EVENT.event_id` |
| `zone_id` | FK | nullable |
| `rule_type` | string | enum (see Alert contract) |
| `event_type` | string | enum (see Alert contract) |
| `severity` | string | info / warning / critical |
| `title` | string | |
| `description` | string | |
| `status` | string | active / acknowledged / resolved |
| `triggered_at` | datetime | |
## Review against the Event contract

The Event contract is defined in `contracts/zone_events.py`. It ships two wire-format
models, `Event` and `Alert`, each with an envelope (`type`, `camera_id`, `timestamp`) and a
`payload` object. The diagram was reviewed field-by-field against those contracts.

### Event entity vs Event contract

| Contract field | Diagram entity field | Match |
|---|---|---|
| `Event.type` = `"event"` | `EVENT.event_id` PK + envelope `type` | Envelope lives on the wire; the DB entity does not need to store `type` |
| `Event.camera_id` (str, non-empty) | `EVENT.camera_id` FK | Match |
| `Event.timestamp` (datetime) | `EVENT.timestamp` | Match |
| `EventPayload.event_id` (str) | `EVENT.event_id` PK | Match |
| `EventPayload.event_type` (EventType enum) | `EVENT.event_type` | Match enum values: `track_created`, `track_updated`, `track_lost`, `line_crossed`, `entered_zone`, `exited_zone`, `count_increment`, `occupancy_changed`, `dwell_started`, `dwell_ended`, `stopped` |
| `EventPayload.zone_id` (str|null) | `EVENT.zone_id` FK nullable | Match |
| `EventPayload.rule_type` (RuleType|null) | `EVENT.rule_type` nullable | Match |
| `EventPayload.track_id` (int|null) | `EVENT.track_id` | Match |
| `EventPayload.class_id` (int, >= 0) | `EVENT.class_id` | Match |
| `EventPayload.confidence` (float, 0-1) | `EVENT.confidence` | Match |
| `EventPayload.bbox` (4-float tuple) | `EVENT.bbox` | Match as nullable JSON tuple |
| `EventPayload.point` (Point) | `EVENT.point` | Match as nullable JSON object |
| `EventPayload.metadata` (dict) | `EVENT.metadata` | Match as free-form JSON |

### Alert entity vs Alert contract

| Contract field | Diagram entity field | Match |
|---|---|---|
| `Alert.type` = `"alert"` | `ALERT.alert_id` PK + envelope `type` | Envelope lives on the wire |
| `Alert.camera_id` (str) | `ALERT.camera_id` FK | Match |
| `Alert.timestamp` (datetime) | `ALERT.timestamp` | Match |
| `AlertPayload.alert_id` (str) | `ALERT.alert_id` PK | Match |
| `AlertPayload.zone_id` (str|null) | `ALERT.zone_id` FK nullable | Match |
| `AlertPayload.event_id` (str|null) | `ALERT.event_id` FK nullable → `EVENT.event_id` | Match; links the alert to the event that triggered it |
| `AlertPayload.rule_type` (RuleType) | `ALERT.rule_type` | Match |
| `AlertPayload.event_type` (EventType) | `ALERT.event_type` | Match |
| `AlertPayload.severity` (info/warning/critical) | `ALERT.severity` | Match |
| `AlertPayload.title` / `description` (str) | `ALERT.title`, `ALERT.description` | Match |
| `AlertPayload.status` (active/acknowledged/resolved) | `ALERT.status` | Match |

### Relationship review

- `EVENT.camera_id` → `CAMERA.camera_id`: the contract `Event.camera_id` is the same FK.
- `ALERT.event_id` → `EVENT.event_id`: an alert references the event that triggered it.
- `ALERT.zone_id` → `ZONE.zone_id`: an alert belongs to a zone.
- `ZONE.camera_id` → `CAMERA.camera_id`: zones live on cameras.

### Points of divergence to resolve

1. `sessions`, `aggregates`, `users`, `cameras`, and `zones` are application-domain
   entities. The Event contract only defines `Event` and `Alert`; the diagram keeps the
   other entities because the contract does not define the DB schema, but this layering
   should be explicit so no track invents contract fields for them.
2. The contract's `type` and `payload` are wire-protocol only. The diagram shows them as
   envelope fields; the DB schema should not persist `type` unless it is used as a
   discriminator.
3. `EventPayload.event_type` and `rule_type` are enum values, not free text. The DB column
   (or app-side validation) must enforce the enum values from the contract.
4. `EventPayload.zone_id`, `rule_type`, `track_id`, `class_id`, `confidence`, `bbox`,
   `point`, and `metadata` are nullable; the diagram marks them accordingly as optional FKs
   and nullable attributes.
5. `Aggregates` is derived from `events`/`sessions` and is not part of the Event contract.
   It is a read-side/analytical model; the contract does not define its fields.

- `SESSION.user_id` / `SESSION.camera_id` → `USER.user_id` / `CAMERA.camera_id`.
- `AGGREGATE.session_id` → `SESSION.session_id`.

| `AlertPayload.triggered_at` / `resolved_at` (datetime) | `ALERT.triggered_at`, `ALERT.resolved_at` | Match |
| `AlertPayload.track_id` / `class_id` (int|null) | `ALERT.track_id`, `ALERT.class_id` | Match |
| `AlertPayload.value` / `threshold` (float|int|null) | `ALERT.value`, `ALERT.threshold` | Match |
| `AlertPayload.source` (cv_worker/rule_engine/api) | `ALERT.source` | Match |
| `AlertPayload.metadata` (dict) | `ALERT.metadata` | Match |

| `resolved_at` | datetime | nullable |
| `track_id` | int | nullable |
| `class_id` | int | nullable, >= 0 |
| `value` | float | nullable |
| `threshold` | float | nullable |
| `source` | string | cv_worker / rule_engine / api |
| `metadata` | string | free-form JSON |

### Aggregate

| Field | Type | Notes |
|---|---|---|
| `aggregate_id` | PK | |
| `session_id` | FK | |
| `metric_name` | string | |
| `value` | float | |
| `timestamp` | datetime | |
| `granularity` | string | e.g. minute, hour, day |

A aggregate is derived from events within a session and is a read-side/analytical model.

    EVENT ||--o{ ALERT : referenced_by
    SESSION ||--o{ EVENT : aggregates
    EVENT ||--o{ AGGREGATE : feeds
```
