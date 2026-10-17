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
import Dashboard from './Pages/Dashboard';
import Cameras from './Pages/Cameras';
import ZoneEditor from './Pages/ZoneEditor';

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
            <Route element={<Layout />}>
              <Route
                path="/dashboard"
                element={<Dashboard />}
              />

              <Route
                path="/cameras"
                element={<Cameras />}
              />

              <Route
                path="/editor"
                element={<ZoneEditor />}
              />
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