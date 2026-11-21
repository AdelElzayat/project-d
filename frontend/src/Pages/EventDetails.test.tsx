import { render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import {
  EventSnapshotNotFoundError,
  fetchEvent,
  fetchEventSnapshot,
  type EventRecord,
} from '../Services/api';
import EventDetails from './EventDetails';

vi.mock('../Services/api', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../Services/api')>();
  return {
    ...actual,
    fetchEvent: vi.fn(),
    fetchEventSnapshot: vi.fn(),
  };
});

vi.mock('../state/CameraContext', () => ({
  useCameras: () => ({ cameras: [] }),
}));

const revokeObjectURL = vi.fn();

function makeEvent(overrides: Partial<EventRecord> = {}): EventRecord {
  return {
    event_id: 'evt-1',
    camera_id: 'cam-1',
    timestamp: '2026-11-21T10:00:00Z',
    event_type: 'person_detected',
    zone_id: null,
    rule_type: null,
    track_id: 3,
    class_id: 0,
    confidence: 0.91,
    bbox: [1, 2, 3, 4],
    point: [2, 3],
    snapshot_path: '/var/snapshots/evt-1.jpg',
    event_metadata: {},
    created_at: '2026-11-21T10:00:01Z',
    ...overrides,
  };
}

function renderDetails() {
  return render(
    <MemoryRouter initialEntries={['/events/evt-1']}>
      <Routes>
        <Route path="/events/:eventId" element={<EventDetails />} />
      </Routes>
    </MemoryRouter>,
  );
}

describe('EventDetails snapshot', () => {
  beforeEach(() => {
    vi.mocked(fetchEvent).mockReset();
    vi.mocked(fetchEventSnapshot).mockReset();
    revokeObjectURL.mockReset();
    Object.defineProperty(URL, 'createObjectURL', {
      configurable: true,
      writable: true,
      value: vi.fn(() => 'blob:snapshot-1'),
    });
    Object.defineProperty(URL, 'revokeObjectURL', {
      configurable: true,
      writable: true,
      value: revokeObjectURL,
    });
  });

  afterEach(() => {
    Reflect.deleteProperty(URL, 'createObjectURL');
    Reflect.deleteProperty(URL, 'revokeObjectURL');
  });

  it('renders the authenticated snapshot blob URL and revokes it on unmount', async () => {
    vi.mocked(fetchEvent).mockResolvedValue(makeEvent());
    vi.mocked(fetchEventSnapshot).mockResolvedValue('blob:snapshot-1');

    const { unmount } = renderDetails();

    const image = await screen.findByAltText('Snapshot for evt-1');
    expect(image).toHaveAttribute('src', 'blob:snapshot-1');
    expect(fetchEventSnapshot).toHaveBeenCalledWith('evt-1');
    expect(revokeObjectURL).not.toHaveBeenCalled();

    unmount();

    expect(revokeObjectURL).toHaveBeenCalledWith('blob:snapshot-1');
  });

  it('keeps the placeholder when the event has no snapshot', async () => {
    vi.mocked(fetchEvent).mockResolvedValue(
      makeEvent({ snapshot_path: null }),
    );

    renderDetails();

    expect(
      await screen.findByText('No snapshot recorded for this event'),
    ).toBeInTheDocument();
    expect(fetchEventSnapshot).not.toHaveBeenCalled();
    expect(screen.queryByAltText('Snapshot for evt-1')).not.toBeInTheDocument();
  });

  it('keeps the placeholder when the API has no snapshot file', async () => {
    vi.mocked(fetchEvent).mockResolvedValue(makeEvent());
    vi.mocked(fetchEventSnapshot).mockRejectedValue(
      new EventSnapshotNotFoundError(),
    );

    renderDetails();

    expect(
      await screen.findByText('Snapshot file is not available through the API'),
    ).toBeInTheDocument();
    expect(screen.getByText('/var/snapshots/evt-1.jpg')).toBeInTheDocument();
  });
});
