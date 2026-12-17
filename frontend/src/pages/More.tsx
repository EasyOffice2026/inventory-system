import { BarChart3, ChevronRight, ClipboardCheck, ClipboardList, Languages, LogOut, Settings } from "lucide-react";
import { Link } from "react-router-dom";
import { isManager } from "../api";
import { roleLabel } from "../Layout";
import { useSession } from "../session";
import { PageHeader } from "../ui";

export default function More() {
  const { t, me, lang, setLang, logout } = useSession();
  const manager = isManager(me);
  const links = [
    { to: "/requests", label: manager ? "Approvals" : "My requests", icon: ClipboardList },
    ...(manager ? [{ to: "/count", label: "Stock count", icon: ClipboardCheck }, { to: "/reports", label: "Reports", icon: BarChart3 }] : []),
    { to: "/settings", label: "Settings", icon: Settings },
  ];
  const row = "flex min-h-14 w-full items-center gap-3 px-4 text-start text-sm font-medium text-gray-800 hover:bg-gray-50";
  return (
    <div className="mx-auto max-w-xl">
      <PageHeader title={t("More")} />
      <div className="card mb-4 p-4">
        <div className="font-semibold">{me?.name}</div>
        <div className="text-xs text-gray-500">{t(roleLabel(me?.role))} · {lang === "ar" && me?.company.name_ar ? me.company.name_ar : me?.company.name}</div>
      </div>
      <div className="card divide-y divide-gray-100 overflow-hidden">
        {links.map((l) => (
          <Link key={l.to} to={l.to} className={row}><l.icon size={20} className="text-brand-600" /><span className="flex-1">{t(l.label)}</span><ChevronRight size={18} className="text-gray-300 rtl:rotate-180" /></Link>
        ))}
        <button className={row} onClick={() => setLang(lang === "en" ? "ar" : "en")}><Languages size={20} className="text-brand-600" /><span className="flex-1">{lang === "en" ? "العربية" : "English"}</span></button>
        <button className={`${row} text-red-600`} onClick={logout}><LogOut size={20} /><span className="flex-1">{t("Log out")}</span></button>
      </div>
    </div>
  );
}
