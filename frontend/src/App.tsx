import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import Layout from "./Layout";
import Dashboard from "./pages/Dashboard";
import ItemDetail, { ItemByCode } from "./pages/ItemDetail";
import Items from "./pages/Items";
import Login from "./pages/Login";
import More from "./pages/More";
import Movements from "./pages/Movements";
import Reports from "./pages/Reports";
import Requests from "./pages/Requests";
import Scan from "./pages/Scan";
import Settings from "./pages/Settings";
import StockCount from "./pages/StockCount";
import Sso from "./pages/Sso";
import { useSession } from "./session";

export default function App() {
  const { me, loading } = useSession();
  const location = useLocation();
  if (location.pathname === "/sso") return <Sso />;
  if (loading) return <div className="flex h-screen items-center justify-center text-gray-400">…</div>;
  if (!me) {
    if (location.pathname === "/login") return <Login />;
    return <Navigate to={`/login?next=${encodeURIComponent(location.pathname + location.search)}`} replace />;
  }
  const manager = me.role === "owner" || me.role === "purchasing";
  return (
    <Layout>
      <Routes>
        <Route path="/" element={<Dashboard />} />
        <Route path="/items" element={<Items />} />
        <Route path="/items/:id" element={<ItemDetail />} />
        <Route path="/i/:code" element={<ItemByCode />} />
        <Route path="/scan" element={<Scan />} />
        <Route path="/scan/:id" element={<Scan />} />
        <Route path="/more" element={<More />} />
        <Route path="/requests" element={<Requests />} />
        <Route path="/movements" element={<Movements />} />
        {manager && <Route path="/count" element={<StockCount />} />}
        {manager && <Route path="/reports" element={<Reports />} />}
        <Route path="/settings" element={<Settings />} />
        <Route path="/login" element={<LoginRedirect />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Layout>
  );
}

function LoginRedirect() {
  const next = new URLSearchParams(useLocation().search).get("next");
  return <Navigate to={next && next.startsWith("/") ? next : "/"} replace />;
}
