import { ArrowLeftRight, BarChart3, ClipboardCheck, ClipboardList, Gem, LayoutDashboard, LogOut, Menu, ScanLine, Settings } from "lucide-react";
import type { ReactNode } from "react";
import { NavLink, useLocation } from "react-router-dom";
import { isManager } from "./api";
import { useSession } from "./session";

export default function Layout({ children }: { children: ReactNode }) {
  const { me, t, lang, setLang, logout } = useSession();
  const manager = isManager(me);
  const location = useLocation();
  const nav = [
    { to: "/", label: "Dashboard", icon: LayoutDashboard },
    { to: "/items", label: "Items", icon: Gem },
    { to: "/scan", label: "Scan", icon: ScanLine },
    { to: "/requests", label: manager ? "Approvals" : "My requests", icon: ClipboardList },
    { to: "/movements", label: "Movements", icon: ArrowLeftRight },
    ...(manager ? [{ to: "/count", label: "Stock count", icon: ClipboardCheck },
      { to: "/reports", label: "Reports", icon: BarChart3 }] : []),
    { to: "/settings", label: "Settings", icon: Settings },
  ];
  const mobileNav = [
    { to: "/", label: "Dashboard", icon: LayoutDashboard },
    { to: "/items", label: "Items", icon: Gem },
    { to: "/scan", label: "Scan", icon: ScanLine },
    { to: "/movements", label: "Movements", icon: ArrowLeftRight },
    { to: "/more", label: "More", icon: Menu },
  ];
  const moreActive = ["/more", "/requests", "/count", "/reports", "/settings"].some((p) => location.pathname.startsWith(p));
  const company = lang === "ar" && me?.company.name_ar ? me.company.name_ar : me?.company.name;
  const linkCls = ({ isActive }: { isActive: boolean }) =>
    `flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium ${isActive ? "bg-white/15 text-white" : "text-white/70 hover:bg-white/10 hover:text-white"}`;
  return (
    <div className="min-h-screen md:flex">
      <aside className="hidden md:flex md:w-60 md:flex-col bg-brand-900 text-white fixed inset-y-0 start-0">
        <div className="px-5 py-5 border-b border-white/10">
          <img src="/logo-white.png" alt="Nexera" className="h-7" />
          <div className="mt-2 text-xs text-white/60">{t("Inventory")} · {company}</div>
        </div>
        <nav className="flex-1 space-y-1 p-3">
          {nav.map((n) => <NavLink key={n.to} to={n.to} end={n.to === "/"} className={linkCls}><n.icon size={18} />{t(n.label)}</NavLink>)}
        </nav>
        <div className="border-t border-white/10 p-3 text-sm">
          <div className="px-3 text-white">{me?.name}</div>
          <div className="px-3 text-xs text-white/50">{t(roleLabel(me?.role))}</div>
          <div className="mt-2 flex gap-2 px-1">
            <button className="rounded px-2 py-1 text-xs text-white/80 hover:bg-white/10" onClick={() => setLang(lang === "en" ? "ar" : "en")}>
              {lang === "en" ? "العربية" : "English"}
            </button>
            <button className="flex items-center gap-1 rounded px-2 py-1 text-xs text-white/80 hover:bg-white/10" onClick={logout}>
              <LogOut size={14} />{t("Log out")}
            </button>
          </div>
        </div>
      </aside>

      <header className="md:hidden sticky top-0 z-30 flex items-center justify-between bg-brand-900 px-4 py-1 pt-[max(0.25rem,env(safe-area-inset-top))] text-white">
        <div className="flex items-center gap-2">
          <img src="/logo-mark-white.png" alt="" className="h-6" />
          <span className="text-sm font-semibold">{company}</span>
        </div>
        <button className="flex h-11 min-w-11 items-center justify-center rounded px-2 text-sm hover:bg-white/10" onClick={() => setLang(lang === "en" ? "ar" : "en")}>{lang === "en" ? "ع" : "EN"}</button>
      </header>

      <main className="flex-1 min-w-0 md:ms-60 p-3 pb-[calc(5.5rem+env(safe-area-inset-bottom))] sm:p-4 md:p-8 md:pb-8 max-w-7xl">{children}</main>

      <nav className="md:hidden fixed bottom-0 inset-x-0 z-30 grid grid-cols-5 border-t border-gray-200 bg-white pb-[env(safe-area-inset-bottom)]">
        {mobileNav.map((n) => (
          <NavLink key={n.to} to={n.to} end={n.to === "/"}
            className={({ isActive }) => `flex min-h-14 flex-col items-center justify-center gap-0.5 py-1.5 text-[11px] ${isActive || (n.to === "/more" && moreActive) ? "text-brand-600" : "text-gray-500"}`}>
            <n.icon size={20} />{t(n.label)}
          </NavLink>
        ))}
      </nav>
    </div>
  );
}

// eslint-disable-next-line react-refresh/only-export-components
export function roleLabel(role?: string) {
  return { owner: "Owner / Admin", purchasing: "Purchasing manager", workshop: "Workshop staff", viewer: "Viewer" }[role ?? ""] ?? "";
}
