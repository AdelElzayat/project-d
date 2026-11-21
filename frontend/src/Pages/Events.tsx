import { useCallback, useEffect, useRef, useState } from 'react';

import { Link } from 'react-router-dom';

import {
  Card,
  EmptyState,
  ErrorBanner,
  Field,
  PageHeader,
  StatCard,
} from '../components/ui';
import {
  fetchEvents,
  getApiBaseUrl,
  type EventRecord,
} from '../Services/api';
import { connectWebSocket, type ServerMessage } from '../Services/websocket';

export type FilterState = {
  event_type: string;
  camera_id: string;
  zone_id: string;
  track_id: string;
  since: string;
  until: string;
};

const emptyFilters: FilterState = {
  event_type: '',
  camera_id: '',
  zone_id: '',
  track_id: '',
  since: '',
  until: '',
};

function parseTrackId(value: string): number | undefined {
  if (!value.trim()) {
    return undefined;
  }

  const parsed = Number.parseInt(value, 10);
  return Number.isNaN(parsed) ? undefined : parsed;
}

function parseTimestamp(value: string): number | undefined {
  if (!value) {
    return undefined;
  }

  const parsed = Date.parse(value);
  return Number.isNaN(parsed) ? undefined : parsed;
}

/** The same filtering rules are used for live events and API queries. */
export function matchesEventFilters(
  event: EventRecord,
  filters: FilterState,
): boolean {
  if (filters.event_type && event.event_type !== filters.event_type) {
    return false;
  }

  if (filters.camera_id && event.camera_id !== filters.camera_id) {
    return false;
  }

  if (filters.zone_id && event.zone_id !== filters.zone_id) {
    return false;
  }

  const trackId = parseTrackId(filters.track_id);
  if (trackId !== undefined && event.track_id !== trackId) {
    return false;
  }

  const eventTime = parseTimestamp(event.timestamp);
  const since = parseTimestamp(filters.since);
  if (since !== undefined && (eventTime === undefined || eventTime < since)) {
    return false;
  }

  const until = parseTimestamp(filters.until);
  if (until !== undefined && (eventTime === undefined || eventTime > until)) {
    return false;
  }

  return true;
}

export default function Events() {
  const [events, setEvents] = useState<EventRecord[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [draftFilters, setDraftFilters] = useState<FilterState>(emptyFilters);
  const [appliedFilters, setAppliedFilters] =
    useState<FilterState>(emptyFilters);
  const appliedFiltersRef = useRef<FilterState>(emptyFilters);
  const [counters, setCounters] = useState<Record<string, number>>({});
  const [total, setTotal] = useState(0);

  const loadEvents = useCallback(async (filters: FilterState) => {
    setLoading(true);
    setError(null);

    try {
      const data = await fetchEvents({
        event_type: filters.event_type || undefined,
        camera_id: filters.camera_id || undefined,
        zone_id: filters.zone_id || undefined,
        track_id: parseTrackId(filters.track_id),
        since: filters.since || undefined,
        until: filters.until || undefined,
        limit: 100,
        offset: 0,
      });
      setEvents(data);
      setTotal(data.length);
      const counts: Record<string, number> = {};
      for (const event of data) {
        counts[event.event_type] = (counts[event.event_type] || 0) + 1;
      }
      setCounters(counts);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load events');
    } finally {
      setLoading(false);
    }
  }, []);

  // Only the initial mount, Apply, and Reset cause a fetch. Editing a draft
  // filter must not trigger a request.
  useEffect(() => {
    void loadEvents(emptyFilters);
  }, [loadEvents]);

  useEffect(() => {
    const apiBase = getApiBaseUrl();
    const wsBase = apiBase.startsWith('https')
      ? apiBase.replace(/^https/, 'wss')
      : apiBase.replace(/^http/, 'ws');
    const socket = connectWebSocket(
      `${wsBase}/ws`,
      (message: ServerMessage) => {
        if (message.type === 'event') {
          const payload = message.payload as Record<string, unknown>;
          const liveEvent: EventRecord = {
            event_id: String(payload.event_id ?? ''),
            camera_id: message.camera_id,
            timestamp: message.timestamp,
            event_type: String(payload.event_type ?? 'unknown'),
            zone_id: (payload.zone_id as string | null) ?? null,
            rule_type: (payload.rule_type as string | null) ?? null,
            track_id: (payload.track_id as number | null) ?? null,
            class_id: (payload.class_id as number | null) ?? null,
            confidence: (payload.confidence as number | null) ?? null,
            bbox: payload.bbox ?? null,
            point: payload.point ?? null,
            event_metadata: (payload.metadata as Record<string, unknown>) ?? {},
            created_at: message.timestamp,
          };

          if (!matchesEventFilters(liveEvent, appliedFiltersRef.current)) {
            return;
          }

          setEvents((prev) => [liveEvent, ...prev].slice(0, 100));
          setTotal((prev) => prev + 1);
          setCounters((prev) => {
            const type = liveEvent.event_type;
            return { ...prev, [type]: (prev[type] || 0) + 1 };
          });
        }
      },
      () => console.log('WebSocket connected'),
    );
    return () => {
      socket.close();
    };
  }, []);

  function handleFilterChange(key: keyof FilterState, value: string) {
    setDraftFilters((prev) => ({ ...prev, [key]: value }));
  }

  function applyFilters() {
    appliedFiltersRef.current = draftFilters;
    setAppliedFilters(draftFilters);
    void loadEvents(draftFilters);
  }

  function handleReset() {
    appliedFiltersRef.current = emptyFilters;
    setDraftFilters(emptyFilters);
    setAppliedFilters(emptyFilters);
    void loadEvents(emptyFilters);
  }

  const typeList = Array.from(new Set(events.map((e) => e.event_type)));
  const cameraList = Array.from(new Set(events.map((e) => e.camera_id)));

  return (
    <div className="page">
      <PageHeader
        title="Events"
        subtitle="View detected events from your cameras."
      />

      {error && <ErrorBanner message={error} />}

      <div className="analytics-charts">
        <Card title="Live Counters" meta={`${total} total`}>
          <div className="stats-grid">
            <StatCard
              label="Total Events"
              value={total}
              hint="Events in the current log"
            />
            {typeList.map((type) => (
              <StatCard
                key={type}
                label={type}
                value={counters[type] || 0}
                tone="cyan"
              />
            ))}
          </div>
        </Card>

        <Card
          title="Filters"
          meta={
            Object.values(appliedFilters).some(Boolean)
              ? 'Filters applied'
              : undefined
          }
        >
          <div className="filter-grid">
            <Field label="Event Type" htmlFor="events-type">
              <select
                id="events-type"
                className="select"
                value={draftFilters.event_type}
                onChange={(e) => handleFilterChange('event_type', e.target.value)}
              >
                <option value="">All</option>
                {typeList.map((type) => (
                  <option key={type} value={type}>
                    {type}
                  </option>
                ))}
              </select>
            </Field>

            <Field label="Camera" htmlFor="events-camera">
              <select
                id="events-camera"
                className="select"
                value={draftFilters.camera_id}
                onChange={(e) => handleFilterChange('camera_id', e.target.value)}
              >
                <option value="">All</option>
                {cameraList.map((cam) => (
                  <option key={cam} value={cam}>
                    {cam}
                  </option>
                ))}
              </select>
            </Field>

            <Field label="Zone ID" htmlFor="events-zone">
              <input
                id="events-zone"
                className="input"
                value={draftFilters.zone_id}
                onChange={(e) => handleFilterChange('zone_id', e.target.value)}
                placeholder="All zones"
              />
            </Field>

            <Field label="Track ID" htmlFor="events-track">
              <input
                id="events-track"
                className="input"
                value={draftFilters.track_id}
                onChange={(e) => handleFilterChange('track_id', e.target.value)}
                placeholder="All tracks"
              />
            </Field>

            <Field label="From" htmlFor="events-since">
              <input
                id="events-since"
                className="input"
                type="datetime-local"
                value={draftFilters.since}
                onChange={(e) => handleFilterChange('since', e.target.value)}
              />
            </Field>

            <Field label="To" htmlFor="events-until">
              <input
                id="events-until"
                className="input"
                type="datetime-local"
                value={draftFilters.until}
                onChange={(e) => handleFilterChange('until', e.target.value)}
              />
            </Field>

            <div className="filter-actions">
              <button
                type="button"
                className="button primary"
                onClick={applyFilters}
              >
                Apply
              </button>
              <button
                type="button"
                className="button secondary"
                onClick={handleReset}
              >
                Reset
              </button>
            </div>
          </div>
        </Card>

        <Card
          title="Event Log"
          meta={
            loading ? <span className="loading-badge">Loading...</span> : undefined
          }
          flush
        >
          {events.length === 0 ? (
            <EmptyState title="No events found" />
          ) : (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Event ID</th>
                    <th>Type</th>
                    <th>Camera</th>
                    <th>Zone</th>
                    <th>Track</th>
                    <th>Time</th>
                    <th>Details</th>
                  </tr>
                </thead>
                <tbody>
                  {events.map((event) => (
                    <tr key={event.event_id}>
                      <td className="cell-mono">{event.event_id}</td>
                      <td>{event.event_type}</td>
                      <td>{event.camera_id}</td>
                      <td>{event.zone_id || '—'}</td>
                      <td>{event.track_id !== null ? event.track_id : '—'}</td>
                      <td>{new Date(event.timestamp).toLocaleString()}</td>
                      <td>
                        <Link
                          className="text-link"
                          to={`/events/${encodeURIComponent(event.event_id)}`}
                        >
                          View
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
