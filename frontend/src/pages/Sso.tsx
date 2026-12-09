import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useSession } from "../session";

export default function Sso() {
  const { ssoLogin, t } = useSession();
  const navigate = useNavigate();
  const [token] = useState(() => new URLSearchParams(window.location.hash.slice(1)).get("token"));
  const [error, setError] = useState<string | null>(
    token ? null : "Sign-in link is invalid or has expired. Open Inventory again from HRM.");
  const started = useRef(false);

  useEffect(() => {
    if (started.current || !token) return;
    started.current = true;
    window.history.replaceState(null, "", "/sso");
    localStorage.removeItem("token");
    ssoLogin(token)
      .then(() => navigate("/", { replace: true }))
      .catch((err) => setError((err as Error).message));
  }, [ssoLogin, navigate, token]);

  return (
    <div className="flex min-h-screen items-center justify-center bg-brand-900 p-4">
      <div className="card w-full max-w-sm p-7 text-center">
        <h1 className="mb-2 text-lg font-semibold text-gray-900">Nexera {t("Inventory")}</h1>
        {error
          ? <p className="text-sm text-red-600">{t(error)}</p>
          : <p className="text-sm text-gray-500">{t("Signing you in…")}</p>}
      </div>
    </div>
  );
}
