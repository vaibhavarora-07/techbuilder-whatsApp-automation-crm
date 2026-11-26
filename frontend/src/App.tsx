import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import type { ReactNode } from "react";
import Layout from "./components/Layout";
import { PageLoader } from "./components/ui";
import { useAuth } from "./lib/auth";
import Account from "./pages/Account";
import ContactDetail from "./pages/ContactDetail";
import Contacts from "./pages/Contacts";
import Dashboard from "./pages/Dashboard";
import Inbox from "./pages/Inbox";
import Knowledge from "./pages/Knowledge";
import Login from "./pages/Login";
import Meetings from "./pages/Meetings";
import Pipeline from "./pages/Pipeline";
import Playground from "./pages/Playground";
import SettingsPage from "./pages/Settings";
import Team from "./pages/Team";

function RequireAuth({ children, admin }: { children: ReactNode; admin?: boolean }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) return <PageLoader />;
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  if (admin && user.role !== "admin") return <Navigate to="/" replace />;
  return <>{children}</>;
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route
        element={
          <RequireAuth>
            <Layout />
          </RequireAuth>
        }
      >
        <Route index element={<Dashboard />} />
        <Route path="inbox" element={<Inbox />} />
        <Route path="inbox/:conversationId" element={<Inbox />} />
        <Route path="contacts" element={<Contacts />} />
        <Route path="contacts/:contactId" element={<ContactDetail />} />
        <Route path="pipeline" element={<Pipeline />} />
        <Route path="meetings" element={<Meetings />} />
        <Route path="playground" element={<Playground />} />
        <Route path="knowledge" element={<Knowledge />} />
        <Route path="account" element={<Account />} />
        <Route path="settings" element={<RequireAuth admin><SettingsPage /></RequireAuth>} />
        <Route path="team" element={<RequireAuth admin><Team /></RequireAuth>} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
