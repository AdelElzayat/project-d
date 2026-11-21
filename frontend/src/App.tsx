import { useEffect } from 'react';

import {
  Navigate,
  Outlet,
  Route,
  Routes,
  useLocation,
} from 'react-router-dom';

import { AuthProvider, useAuth } from './auth/AuthContext';
import ProtectedRoute from './components/ProtectedRoute';
import { LoadingState } from './components/ui';
import Layout from './Layouts/Layout';

import Login from './Pages/Login';
import Overview from './Pages/Overview';
import SystemHealth from './Pages/SystemHealth';
import Dashboard from './Pages/Dashboard';
import Cameras from './Pages/Cameras';
import CameraDetails from './Pages/CameraDetails';
import Events from './Pages/Events';
import Alerts from './Pages/Alerts';
import Sessions from './Pages/Sessions';
import Live from './Pages/Live';
import ZoneEditor from './Pages/ZoneEditor';
import Analytics from './Pages/Analytics';
import EventDetails from './Pages/EventDetails';
import Users from './Pages/Users';
import Settings from './Pages/Settings';

import { AlertNotificationsProvider } from './state/AlertContext';
import { CameraProvider } from './state/CameraContext';

function ScrollToTop() {
  const { pathname } = useLocation();

  useEffect(() => {
    window.scrollTo(0, 0);
  }, [pathname]);

  return null;
}

export function AdminRoute() {
  const { role } = useAuth();

  if (role === null) {
    return <LoadingState label="Checking permissions..." />;
  }

  if (role !== 'admin') {
    return <Navigate to="/overview" replace />;
  }

  return <Outlet />;
}

export default function App() {
  return (
    <AuthProvider>
      <CameraProvider>
        <ScrollToTop />

        <Routes>
          <Route path="/login" element={<Login />} />

          <Route element={<ProtectedRoute />}>
            <Route element={<AlertNotificationsProvider />}>
              <Route element={<Layout />}>
                <Route path="/overview" element={<Overview />} />

                <Route
                  path="/system-health"
                  element={<SystemHealth />}
                />

                <Route path="/dashboard" element={<Dashboard />} />

                <Route path="/cameras" element={<Cameras />} />

                <Route path="/cameras/:cameraId" element={<CameraDetails />} />

                <Route path="/events" element={<Events />} />

                <Route path="/events/:eventId" element={<EventDetails />} />

                <Route path="/analytics" element={<Analytics />} />

                <Route path="/alerts" element={<Alerts />} />

                <Route path="/sessions" element={<Sessions />} />

                <Route path="/live" element={<Live />} />

                <Route path="/editor" element={<ZoneEditor />} />

                <Route path="/settings" element={<Settings />} />

                <Route element={<AdminRoute />}>
                  <Route path="/users" element={<Users />} />
                </Route>
              </Route>
            </Route>
          </Route>

          <Route
            path="/"
            element={
              <Navigate to="/overview" replace />
            }
          />

          <Route
            path="*"
            element={<Navigate to="/" replace />}
          />
        </Routes>
      </CameraProvider>
    </AuthProvider>
  );
}