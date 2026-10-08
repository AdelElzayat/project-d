import { Navigate, Route, Routes } from "react-router-dom";

import MainLayout from "./Layouts/Layout";

import Dashboard from "./Pages/Dashboard";
import Cameras from "./Pages/Cameras";
import Events from "./Pages/Events";
import Alerts from "./Pages/Alerts";
import Sessions from "./Pages/Sessions";
import Live from "./Pages/Live";

function App() {
  return (
    <Routes>
      <Route path="/" element={<MainLayout />}>
        <Route index element={<Navigate to="/dashboard" replace />} />

        <Route path="dashboard" element={<Dashboard />} />
        <Route path="cameras" element={<Cameras />} />
        <Route path="events" element={<Events />} />
        <Route path="alerts" element={<Alerts />} />
        <Route path="sessions" element={<Sessions />} />
        <Route path="live" element={<Live />} />
      </Route>

      <Route path="*" element={<Navigate to="/dashboard" replace />} />
    </Routes>
  );
}

export default App;