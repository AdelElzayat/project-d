import { render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import ProtectedRoute from './ProtectedRoute';

let isAuthenticated = false;

vi.mock('../auth/AuthContext', () => ({
  useAuth: () => ({ isAuthenticated }),
}));

function renderProtectedRoute() {
  return render(
    <MemoryRouter initialEntries={['/overview']}>
      <Routes>
        <Route path="/login" element={<div>Login page</div>} />
        <Route element={<ProtectedRoute />}>
          <Route path="/overview" element={<div>Protected overview</div>} />
        </Route>
      </Routes>
    </MemoryRouter>,
  );
}

describe('ProtectedRoute', () => {
  beforeEach(() => {
    isAuthenticated = false;
  });

  it('redirects an unauthenticated user to the login page', () => {
    renderProtectedRoute();

    expect(screen.getByText('Login page')).toBeInTheDocument();
    expect(screen.queryByText('Protected overview')).not.toBeInTheDocument();
  });

  it('renders the protected page for an authenticated user', () => {
    isAuthenticated = true;

    renderProtectedRoute();

    expect(screen.getByText('Protected overview')).toBeInTheDocument();
    expect(screen.queryByText('Login page')).not.toBeInTheDocument();
  });
});
