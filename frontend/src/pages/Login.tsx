import { useState } from "react";
import { useSession } from "../session";
import { ErrorText } from "../ui";

export default function Login() {
  const { login, t, lang, setLang } = useSession();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(username, password);
    } catch (err) {
      setError(t((err as Error).message));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-brand-900 p-4">
      <form onSubmit={submit} className="card w-full max-w-sm p-7">
        <div className="mb-6 text-center">
          <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-xl bg-brand-900">
            <img src="/logo-mark-white.png" alt="" className="h-7" />
          </div>
          <h1 className="text-lg font-semibold text-gray-900">Nexera {t("Inventory")}</h1>
          <p className="text-xs text-gray-500">{t("Raw material stock for stones and fabrics")}</p>
        </div>
        <label className="label" htmlFor="u">{t("Username")}</label>
        <input id="u" className="input mb-3" autoComplete="username" value={username} onChange={(e) => setUsername(e.target.value)} required />
        <label className="label" htmlFor="p">{t("Password")}</label>
        <input id="p" className="input" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required />
        <ErrorText error={error} />
        <button className="btn-primary mt-5 w-full" disabled={busy}>{t("Sign in")}</button>
        <button type="button" className="mt-3 w-full text-xs text-gray-500 hover:text-gray-700" onClick={() => setLang(lang === "en" ? "ar" : "en")}>
          {lang === "en" ? "العربية" : "English"}
        </button>
      </form>
    </div>
  );
}
