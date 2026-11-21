import { render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { fetchSettings, type SettingRecord } from '../Services/api';
import Settings from './Settings';

let currentRole = 'admin';

vi.mock('../auth/AuthContext', () => ({
  useAuth: () => ({ role: currentRole }),
}));

vi.mock('../Services/api', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../Services/api')>();
  return { ...actual, fetchSettings: vi.fn() };
});

const settings: SettingRecord[] = [
  {
    key: 'zone_entry_cooldown_ms',
    value: 5000,
    description: 'Cooldown between zone events',
    updated_at: '2026-11-20T10:00:00Z',
  },
  {
    key: 'detector_enabled',
    value: true,
    description: null,
    created_at: '2026-11-01T10:00:00Z',
  },
];

describe('Settings page', () => {
  beforeEach(() => {
    currentRole = 'admin';
    vi.mocked(fetchSettings).mockReset();
    vi.mocked(fetchSettings).mockResolvedValue(settings);
  });

  it('renders settings returned by the API with admin controls', async () => {
    render(<Settings />);

    expect(await screen.findByText('zone_entry_cooldown_ms')).toBeInTheDocument();
    expect(screen.getByText('detector_enabled')).toBeInTheDocument();
    expect(screen.getByText('5000')).toBeInTheDocument();
    expect(screen.getByText('true')).toBeInTheDocument();
    expect(screen.getByText('Cooldown between zone events')).toBeInTheDocument();

    const keyCard = screen
      .getByText('Configured keys')
      .closest('.stat-card');
    expect(keyCard).toHaveTextContent('2');

    expect(
      screen.getByRole('button', { name: 'Add setting' }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole('button', { name: 'Edit zone_entry_cooldown_ms' }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole('button', { name: 'Delete detector_enabled' }),
    ).toBeInTheDocument();
    expect(fetchSettings).toHaveBeenCalledTimes(1);
  });

  it('hides editing controls for viewers', async () => {
    currentRole = 'viewer';

    render(<Settings />);

    expect(await screen.findByText('zone_entry_cooldown_ms')).toBeInTheDocument();
    expect(
      screen.getByText(
        'Viewer access is read-only. Ask an administrator to change settings.',
      ),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: 'Add setting' }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: 'Edit zone_entry_cooldown_ms' }),
    ).not.toBeInTheDocument();
  });
});
