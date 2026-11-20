import { useEffect } from 'react';

import {
  Navigate,
  Route,
  Routes,
  useLocation,
} from 'react-router-dom';

import { AuthProvider } from './auth/AuthContext';
import ProtectedRoute from './components/ProtectedRoute';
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

import { AlertNotificationsProvider } from './state/AlertContext';
import { CameraProvider } from './state/CameraContext';

function ScrollToTop() {
  const { pathname } = useLocation();

  useEffect(() => {
    window.scrollTo(0, 0);
  }, [pathname]);

  return null;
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

                <Route path="/alerts" element={<Alerts />} />

                <Route path="/sessions" element={<Sessions />} />

                <Route path="/live" element={<Live />} />

                <Route path="/editor" element={<ZoneEditor />} />
              </Route>
            </Route>
          </Route>

          <Route
            path="/"
            element={
              <Navigate to="/dashboard" replace />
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