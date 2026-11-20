import { useCallback, useEffect, useState } from 'react';

import { Link } from 'react-router-dom';

import {
  fetchEvents,
  getApiBaseUrl,
  type EventRecord,
} from '../Services/api';
import { connectWebSocket, type ServerMessage } from '../Services/websocket';

type FilterState = {
  event_type: string;
  camera_id: string;
  zone_id: string;
  track_id: string;
  since: string;
  until: string;
};

export default function Events() {
  const [events, setEvents] = useState<EventRecord[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [filters, setFilters] = useState<FilterState>({
    event_type: '',
    camera_id: '',
    zone_id: '',
    track_id: '',
    since: '',
    until: '',
  });
  const [counters, setCounters] = useState<Record<string, number>>({});
  const [total, setTotal] = useState(0);

  const loadEvents = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchEvents({
        event_type: filters.event_type || undefined,
        camera_id: filters.camera_id || undefined,
        zone_id: filters.zone_id || undefined,
        track_id: filters.track_id ? parseInt(filters.track_id, 10) : undefined,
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
  }, [filters]);

  useEffect(() => {
    loadEvents();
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

  const handleFilterChange = (key: keyof FilterState, value: string) => {
    setFilters((prev) => ({ ...prev, [key]: value }));
  };

  const handleReset = () => {
    setFilters({
      event_type: '',
      camera_id: '',
      zone_id: '',
      track_id: '',
      since: '',
      until: '',
    });
  };

  const typeList = Array.from(new Set(events.map((e) => e.event_type)));
  const cameraList = Array.from(new Set(events.map((e) => e.camera_id)));

  return (
    <div className="page">
      <div className="page-header">
        <div>
          <h2>Events</h2>
          <p>View detected events from your cameras.</p>
        </div>
      </div>

      {error && <div className="error-banner">{error}</div>}

      <section className="panel">
        <div className="panel-header">
          <h3>Live Counters</h3>
        </div>
        <div className="counters-grid">
          <div className="counter-card">
            <span className="counter-label">Total Events</span>
            <span className="counter-value">{total}</span>
          </div>
          {typeList.map((type) => (
            <div key={type} className="counter-card">
              <span className="counter-label">{type}</span>
              <span className="counter-value">{counters[type] || 0}</span>
            </div>
          ))}
        </div>
      </section>

      <section className="panel">
        <div className="panel-header">
          <h3>Filters</h3>
        </div>
        <div className="filters-grid">
          <div className="filter-field">
            <label>Event Type</label>
            <select value={filters.event_type} onChange={(e) => handleFilterChange('event_type', e.target.value)}>
              <option value="">All</option>
              {typeList.map((type) => <option key={type} value={type}>{type}</option>)}
            </select>
          </div>
          <div className="filter-field">
            <label>Camera</label>
            <select value={filters.camera_id} onChange={(e) => handleFilterChange('camera_id', e.target.value)}>
              <option value="">All</option>
              {cameraList.map((cam) => <option key={cam} value={cam}>{cam}</option>)}
            </select>
          </div>
          <div className="filter-field">
            <label>Zone ID</label>
            <input value={filters.zone_id} onChange={(e) => handleFilterChange('zone_id', e.target.value)} placeholder="All zones" />
          </div>
          <div className="filter-field">
            <label>Track ID</label>
            <input value={filters.track_id} onChange={(e) => handleFilterChange('track_id', e.target.value)} placeholder="All tracks" />
          </div>
          <div className="filter-field">
            <label>From</label>
            <input type="datetime-local" value={filters.since} onChange={(e) => handleFilterChange('since', e.target.value)} />
          </div>
          <div className="filter-field">
            <label>To</label>
            <input type="datetime-local" value={filters.until} onChange={(e) => handleFilterChange('until', e.target.value)} />
          </div>
          <div className="filter-actions">
            <button className="secondary-button" onClick={loadEvents}>Apply</button>
            <button className="secondary-button" onClick={handleReset}>Reset</button>
          </div>
        </div>
      </section>

      <section className="panel">
        <div className="panel-header">
          <h3>Event Log</h3>
          {loading && <span className="loading-badge">Loading...</span>}
        </div>
        <div className="table-wrapper">
          <table>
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
              {events.length === 0 ? (
                <tr>
                  <td colSpan={7} className="empty-row">No events found</td>
                </tr>
              ) : (
                events.map((event) => (
                  <tr key={event.event_id}>
                    <td>{event.event_id}</td>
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
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}