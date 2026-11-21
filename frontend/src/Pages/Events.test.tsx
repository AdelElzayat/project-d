import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { fetchEvents, type EventRecord } from '../Services/api';
import { connectWebSocket, type ServerMessage } from '../Services/websocket';
import Events, { matchesEventFilters, type FilterState } from './Events';

vi.mock('../Services/api', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../Services/api')>();
  return { ...actual, fetchEvents: vi.fn() };
});

vi.mock('../Services/websocket', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../Services/websocket')>();
  return { ...actual, connectWebSocket: vi.fn() };
});

const emptyFilters: FilterState = {
  event_type: '',
  camera_id: '',
  zone_id: '',
  track_id: '',
  since: '',
  until: '',
};

function makeEvent(overrides: Partial<EventRecord> = {}): EventRecord {
  return {
    event_id: 'evt-1',
    camera_id: 'cam-1',
    timestamp: '2026-11-21T10:00:00Z',
    event_type: 'person',
    zone_id: 'zone-1',
    rule_type: null,
    track_id: 4,
    class_id: 0,
    confidence: 0.9,
    bbox: null,
    point: null,
    event_metadata: {},
    created_at: '2026-11-21T10:00:00Z',
    ...overrides,
  };
}

function liveMessage(eventId: string, zoneId: string): ServerMessage {
  return {
    type: 'event',
    camera_id: 'cam-1',
    timestamp: '2026-11-21T10:01:00Z',
    payload: {
      event_id: eventId,
      event_type: 'person',
      zone_id: zoneId,
    },
  };
}

let messageHandler: ((message: ServerMessage) => void) | undefined;
let closeMock = vi.fn();

function renderEvents() {
  return render(
    <MemoryRouter>
      <Events />
    </MemoryRouter>,
  );
}

describe('event filter predicate', () => {
  const event = makeEvent();

  it('matches every event when no filters are applied', () => {
    expect(matchesEventFilters(event, emptyFilters)).toBe(true);
  });

  it('matches the same fields used by the API query', () => {
    expect(
      matchesEventFilters(event, { ...emptyFilters, event_type: 'person' }),
    ).toBe(true);
    expect(
      matchesEventFilters(event, { ...emptyFilters, event_type: 'vehicle' }),
    ).toBe(false);
    expect(
      matchesEventFilters(event, { ...emptyFilters, camera_id: 'cam-2' }),
    ).toBe(false);
    expect(
      matchesEventFilters(event, { ...emptyFilters, zone_id: 'zone-1' }),
    ).toBe(true);
    expect(
      matchesEventFilters(event, { ...emptyFilters, track_id: '4' }),
    ).toBe(true);
    expect(
      matchesEventFilters(event, { ...emptyFilters, track_id: '5' }),
    ).toBe(false);
  });

  it('applies inclusive time boundaries', () => {
    expect(
      matchesEventFilters(event, {
        ...emptyFilters,
        since: '2026-11-21T10:00:00Z',
        until: '2026-11-21T10:00:00Z',
      }),
    ).toBe(true);
    expect(
      matchesEventFilters(event, {
        ...emptyFilters,
        since: '2026-11-21T10:00:01Z',
      }),
    ).toBe(false);
    expect(
      matchesEventFilters(event, {
        ...emptyFilters,
        until: '2026-11-21T09:59:59Z',
      }),
    ).toBe(false);
  });
});

describe('Events page filtering', () => {
  beforeEach(() => {
    vi.mocked(fetchEvents).mockReset();
    vi.mocked(fetchEvents).mockResolvedValue([makeEvent()]);
    messageHandler = undefined;
    closeMock = vi.fn();
    vi.mocked(connectWebSocket).mockImplementation((_url, onMessage) => {
      messageHandler = onMessage;
      return { close: closeMock } as unknown as WebSocket;
    });
  });

  it('fetches only on mount, Apply, and Reset', async () => {
    const { unmount } = renderEvents();

    expect(await screen.findByText('evt-1')).toBeInTheDocument();
    expect(fetchEvents).toHaveBeenCalledTimes(1);

    fireEvent.change(screen.getByLabelText('Zone ID'), {
      target: { value: 'zone-1' },
    });
    expect(fetchEvents).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole('button', { name: 'Apply' }));
    await waitFor(() => expect(fetchEvents).toHaveBeenCalledTimes(2));
    expect(vi.mocked(fetchEvents).mock.calls[1][0]).toMatchObject({
      zone_id: 'zone-1',
      limit: 100,
    });

    fireEvent.click(screen.getByRole('button', { name: 'Reset' }));
    await waitFor(() => expect(fetchEvents).toHaveBeenCalledTimes(3));
    expect(vi.mocked(fetchEvents).mock.calls[2][0]).toMatchObject({
      zone_id: undefined,
      event_type: undefined,
    });
    expect(screen.getByLabelText('Zone ID')).toHaveValue('');

    unmount();
    expect(closeMock).toHaveBeenCalled();
  });

  it('drops live events that do not match the applied filters', async () => {
    renderEvents();
    expect(await screen.findByText('evt-1')).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText('Zone ID'), {
      target: { value: 'zone-1' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Apply' }));
    await waitFor(() => expect(fetchEvents).toHaveBeenCalledTimes(2));

    expect(messageHandler).toBeDefined();
    act(() => {
      messageHandler?.(liveMessage('evt-ignored', 'zone-2'));
      messageHandler?.(liveMessage('evt-live', 'zone-1'));
    });

    expect(screen.getByText('evt-live')).toBeInTheDocument();
    expect(screen.queryByText('evt-ignored')).not.toBeInTheDocument();

    const counterCard = screen.getByText('Live Counters').closest('.card');
    expect(counterCard).toHaveTextContent('2 total');
    const typeCard = within(counterCard as HTMLElement)
      .getByText('person')
      .closest('.stat-card');
    expect(typeCard).toHaveTextContent('2');
  });
});
