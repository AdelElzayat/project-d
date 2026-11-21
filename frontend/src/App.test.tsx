import { render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { AdminRoute } from './App';

let currentRole: string | null = null;

vi.mock('./auth/AuthContext', async (importOriginal) => {
  const actual = await importOriginal<typeof import('./auth/AuthContext')>();
  return {
    ...actual,
    useAuth: () => ({ role: currentRole }),
  };
});

function renderAdminRoute() {
  return render(
    <MemoryRouter initialEntries={['/users']}>
      <Routes>
        <Route path="/overview" element={<div>Overview page</div>} />
        <Route element={<AdminRoute />}>
          <Route path="/users" element={<div>Users page</div>} />
        </Route>
      </Routes>
    </MemoryRouter>,
  );
}

describe('AdminRoute', () => {
  beforeEach(() => {
    currentRole = null;
  });

  it('shows a loading state without rendering the outlet while role is unknown', () => {
    renderAdminRoute();

    expect(screen.getByText('Checking permissions...')).toBeInTheDocument();
    expect(screen.queryByText('Users page')).not.toBeInTheDocument();
    expect(screen.queryByText('Overview page')).not.toBeInTheDocument();
  });

  it('renders the outlet for an admin', () => {
    currentRole = 'admin';

    renderAdminRoute();

    expect(screen.getByText('Users page')).toBeInTheDocument();
    expect(screen.queryByText('Overview page')).not.toBeInTheDocument();
  });

  it('redirects a viewer to the overview page', () => {
    currentRole = 'viewer';

    renderAdminRoute();

    expect(screen.getByText('Overview page')).toBeInTheDocument();
    expect(screen.queryByText('Users page')).not.toBeInTheDocument();
  });
});
