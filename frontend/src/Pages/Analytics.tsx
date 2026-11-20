import { useCallback, useEffect, useMemo, useState } from 'react';

import {
  Activity,
  BarChart3,
  Clock3,
  RefreshCw,
} from 'lucide-react';

import {
  Card,
  EmptyState,
  ErrorBanner,
  Field,
  PageHeader,
  StatCard,
} from '../components/ui';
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
      <PageHeader
        eyebrow="ANALYTICS"
        title="Analytics"
        subtitle="Event counts by time, class, and zone."
        actions={
          <button
            type="button"
            className="button secondary"
            disabled={loading}
            onClick={() => void load()}
          >
            <RefreshCw size={15} />
            {loading ? 'Refreshing...' : 'Refresh'}
          </button>
        }
      />

      {error && <ErrorBanner message={error} />}

      <Card className="filter-panel" flush>
        <div className="filter-grid">
          <Field label="Camera" htmlFor="analytics-camera">
            <select
              id="analytics-camera"
              className="select"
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
          </Field>

          <Field label="Bucket" htmlFor="analytics-bucket">
            <select
              id="analytics-bucket"
              className="select"
              value={filters.bucket}
              onChange={(event) =>
                handleFilterChange('bucket', event.target.value)
              }
            >
              <option value="minute">Minute</option>
              <option value="hour">Hour</option>
              <option value="day">Day</option>
            </select>
          </Field>

          <Field label="From" htmlFor="analytics-since">
            <input
              id="analytics-since"
              className="input"
              type="datetime-local"
              value={filters.since}
              onChange={(event) =>
                handleFilterChange('since', event.target.value)
              }
            />
          </Field>

          <Field label="To" htmlFor="analytics-until">
            <input
              id="analytics-until"
              className="input"
              type="datetime-local"
              value={filters.until}
              onChange={(event) =>
                handleFilterChange('until', event.target.value)
              }
            />
          </Field>

          <div className="filter-actions">
            <button
              type="button"
              className="button primary"
              onClick={() => setApplied(filters)}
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

      <div className="stats-grid analytics-summary">
        <StatCard
          label="Total events"
          value={total}
          hint="Events in the selected range"
          icon={<Activity size={19} />}
          tone="violet"
        />
        <StatCard
          label="Time buckets"
          value={buckets.length}
          hint={`${applied.bucket} intervals with events`}
          icon={<Clock3 size={19} />}
          tone="cyan"
        />
        <StatCard
          label="Classes"
          value={classes.length}
          hint="Distinct detected classes"
          icon={<BarChart3 size={19} />}
          tone="green"
        />
        <StatCard
          label="Zones"
          value={zones.length}
          hint="Zones with recorded events"
          icon={<BarChart3 size={19} />}
          tone="orange"
        />
      </div>

      <div className="analytics-charts">
        <Card
          className="chart-card"
          title="Counts over time"
          meta={`${applied.bucket}ly buckets`}
          flush
        >
          {timeData.length === 0 ? (
            <EmptyState title="No events in the selected range." />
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
        </Card>

        <Card
          className="chart-card"
          title="Counts per class"
          meta={`${classes.length} classes`}
          flush
        >
          {classData.length === 0 ? (
            <EmptyState title="No classified events recorded." />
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
        </Card>

        <Card
          className="chart-card"
          title="Counts per zone"
          meta={`${zones.length} zones`}
          flush
        >
          {zoneData.length === 0 ? (
            <EmptyState title="No zone events recorded." />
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
        </Card>
      </div>
    </div>
  );
}
