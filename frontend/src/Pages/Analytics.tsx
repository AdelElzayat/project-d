import { useCallback, useEffect, useMemo, useState } from 'react';

import {
  Activity,
  BarChart3,
  Clock3,
  RefreshCw,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

import {
  fetchCountsOverTime,
  fetchCountsPerClass,
  fetchCountsPerZone,
  fetchZones,
  type AnalyticsFilters,
  type ClassCount,
  type CountBucket,
  type ZoneCount,
  type ZoneRecord,
} from '../Services/api';
import { useCameras } from '../state/CameraContext';

type Bucket = 'minute' | 'hour' | 'day';

type FilterState = {
  camera_id: string;
  since: string;
  until: string;
  bucket: Bucket;
};

const defaultFilters: FilterState = {
  camera_id: '',
  since: '',
  until: '',
  bucket: 'hour',
};

function toIso(value: string): string | undefined {
  if (!value) {
    return undefined;
  }

  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? undefined : date.toISOString();
}

function formatBucket(value: string, bucket: Bucket): string {
  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return value;
  }

  if (bucket === 'day') {
    return date.toLocaleDateString();
  }

  return date.toLocaleString([], {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: bucket === 'minute' ? '2-digit' : undefined,
  });
}

export default function Analytics() {
  const { cameras } = useCameras();
  const [filters, setFilters] = useState<FilterState>(defaultFilters);
  const [applied, setApplied] = useState<FilterState>(defaultFilters);
  const [buckets, setBuckets] = useState<CountBucket[]>([]);
  const [classes, setClasses] = useState<ClassCount[]>([]);
  const [zones, setZones] = useState<ZoneCount[]>([]);
  const [zoneRecords, setZoneRecords] = useState<ZoneRecord[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);

    const common: AnalyticsFilters = {
      camera_id: applied.camera_id || undefined,
      since: toIso(applied.since),
      until: toIso(applied.until),
    };

    try {
      const [bucketData, classData, zoneData, zoneList] = await Promise.all([
        fetchCountsOverTime({ ...common, bucket: applied.bucket }),
        fetchCountsPerClass(common),
        fetchCountsPerZone(common),
        fetchZones(),
      ]);

      setBuckets(bucketData);
      setClasses(classData);
      setZones(zoneData);
      setZoneRecords(zoneList);
    } catch (loadError) {
      setError(
        loadError instanceof Error
          ? loadError.message
          : 'Could not load analytics data.',
      );
    } finally {
      setLoading(false);
    }
  }, [applied]);

  useEffect(() => {
    void load();
  }, [load]);

  const zoneNames = useMemo(() => {
    const names: Record<string, string> = {};
    for (const zone of zoneRecords) {
      names[zone.zone_id] = zone.name;
    }
    return names;
  }, [zoneRecords]);

  const timeData = useMemo(
    () =>
      buckets.map((item) => ({
        label: formatBucket(item.bucket_start, applied.bucket),
        count: item.count,
      })),
    [buckets, applied.bucket],
  );

  const classData = useMemo(
    () =>
      classes.map((item) => ({
        label: `Class ${item.class_id}`,
        count: item.count,
      })),
    [classes],
  );

  const zoneData = useMemo(
    () =>
      zones.map((item) => ({
        label: zoneNames[item.zone_id] ?? item.zone_id,
        count: item.count,
      })),
    [zones, zoneNames],
  );

  const total = buckets.reduce((sum, item) => sum + item.count, 0);

  function handleFilterChange(key: keyof FilterState, value: string) {
    setFilters((previous) => ({ ...previous, [key]: value }));
  }

  function handleReset() {
    setFilters(defaultFilters);
    setApplied(defaultFilters);
  }

  return (
    <div>
      <div className="page-heading">
        <div>
          <div className="eyebrow">ANALYTICS</div>
          <h1>Analytics</h1>
          <p>Event counts by time, class, and zone.</p>
        </div>

        <button
          type="button"
          className="secondary-button"
          disabled={loading}
          onClick={() => void load()}
        >
          <RefreshCw size={15} />
          {loading ? 'Refreshing...' : 'Refresh'}
        </button>
      </div>

      {error && <p className="form-error">{error}</p>}

      <section className="detail-panel filter-panel">
        <div className="filter-grid">
          <div className="filter-field">
            <label htmlFor="analytics-camera">Camera</label>
            <select
              id="analytics-camera"
              value={filters.camera_id}
              onChange={(event) =>
                handleFilterChange('camera_id', event.target.value)
              }
            >
              <option value="">All cameras</option>
              {cameras.map((camera) => (
                <option key={camera.camera_id} value={camera.camera_id}>
                  {camera.name}
                </option>
              ))}
            </select>
          </div>

          <div className="filter-field">
            <label htmlFor="analytics-bucket">Bucket</label>
            <select
              id="analytics-bucket"
              value={filters.bucket}
              onChange={(event) =>
                handleFilterChange('bucket', event.target.value)
              }
            >
              <option value="minute">Minute</option>
              <option value="hour">Hour</option>
              <option value="day">Day</option>
            </select>
          </div>

          <div className="filter-field">
            <label htmlFor="analytics-since">From</label>
            <input
              id="analytics-since"
              type="datetime-local"
              value={filters.since}
              onChange={(event) =>
                handleFilterChange('since', event.target.value)
              }
            />
          </div>

          <div className="filter-field">
            <label htmlFor="analytics-until">To</label>
            <input
              id="analytics-until"
              type="datetime-local"
              value={filters.until}
              onChange={(event) =>
                handleFilterChange('until', event.target.value)
              }
            />
          </div>

          <div className="filter-actions">
            <button
              type="button"
              className="primary-button"
              onClick={() => setApplied(filters)}
            >
              Apply
            </button>
            <button
              type="button"
              className="secondary-button"
              onClick={handleReset}
            >
              Reset
            </button>
          </div>
        </div>
      </section>

      <div className="stats-grid analytics-summary">
        <div className="stat-card">
          <div className="stat-top">
            <span>Total events</span>
            <div className="stat-icon purple">
              <Activity size={19} />
            </div>
          </div>
          <strong>{total}</strong>
          <small>Events in the selected range</small>
        </div>

        <div className="stat-card">
          <div className="stat-top">
            <span>Time buckets</span>
            <div className="stat-icon blue">
              <Clock3 size={19} />
            </div>
          </div>
          <strong>{buckets.length}</strong>
          <small>{applied.bucket} intervals with events</small>
        </div>

        <div className="stat-card">
          <div className="stat-top">
            <span>Classes</span>
            <div className="stat-icon green">
              <BarChart3 size={19} />
            </div>
          </div>
          <strong>{classes.length}</strong>
          <small>Distinct detected classes</small>
        </div>

        <div className="stat-card">
          <div className="stat-top">
            <span>Zones</span>
            <div className="stat-icon orange">
              <BarChart3 size={19} />
            </div>
          </div>
          <strong>{zones.length}</strong>
          <small>Zones with recorded events</small>
        </div>
      </div>

      <div className="analytics-charts">
        <section className="detail-panel chart-card">
          <div className="detail-panel-head">
            <h3>Counts over time</h3>
            <span>{applied.bucket}ly buckets</span>
          </div>

          {timeData.length === 0 ? (
            <div className="tracks-empty">No events in the selected range.</div>
          ) : (
            <div className="chart-body">
              <ResponsiveContainer width="100%" height={260}>
                <LineChart data={timeData}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} />
                  <XAxis dataKey="label" fontSize={11} />
                  <YAxis allowDecimals={false} fontSize={11} />
                  <Tooltip />
                  <Line
                    type="monotone"
                    dataKey="count"
                    stroke="#7564f4"
                    strokeWidth={2}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
        </section>

        <section className="detail-panel chart-card">
          <div className="detail-panel-head">
            <h3>Counts per class</h3>
            <span>{classes.length} classes</span>
          </div>

          {classData.length === 0 ? (
            <div className="tracks-empty">No classified events recorded.</div>
          ) : (
            <div className="chart-body">
              <ResponsiveContainer width="100%" height={260}>
                <BarChart data={classData}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} />
                  <XAxis dataKey="label" fontSize={11} />
                  <YAxis allowDecimals={false} fontSize={11} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#7564f4" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </section>

        <section className="detail-panel chart-card">
          <div className="detail-panel-head">
            <h3>Counts per zone</h3>
            <span>{zones.length} zones</span>
          </div>

          {zoneData.length === 0 ? (
            <div className="tracks-empty">No zone events recorded.</div>
          ) : (
            <div className="chart-body">
              <ResponsiveContainer width="100%" height={260}>
                <BarChart data={zoneData}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} />
                  <XAxis dataKey="label" fontSize={11} />
                  <YAxis allowDecimals={false} fontSize={11} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#1ea879" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
