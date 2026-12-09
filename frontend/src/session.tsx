import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api, type Me } from "./api";
import { AR } from "./ar";

interface SessionValue {
  me: Me | null;
  loading: boolean;
  lang: "en" | "ar";
  setLang: (l: "en" | "ar") => void;
  login: (username: string, password: string) => Promise<void>;
  ssoLogin: (token: string) => Promise<void>;
  logout: () => void;
  refresh: () => Promise<void>;
  t: (text: string, vars?: Record<string, string | number>) => string;
}

const SessionContext = createContext<SessionValue | null>(null);

function tokenUser(token: string | null): string | null {
  try {
    return JSON.parse(atob(token!.split(".")[1].replace(/-/g, "+").replace(/_/g, "/"))).sub ?? null;
  } catch {
    return null;
  }
}

export function SessionProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const [loading, setLoading] = useState(() => !!localStorage.getItem("token") && window.location.pathname !== "/sso");
  const [lang, setLangState] = useState<"en" | "ar">(() => (localStorage.getItem("lang") === "ar" ? "ar" : "en"));

  useEffect(() => {
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === "ar" ? "rtl" : "ltr";
    localStorage.setItem("lang", lang);
  }, [lang]);

  const refresh = useCallback(async () => {
    if (!localStorage.getItem("token") || window.location.pathname === "/sso") return;
    try {
      setMe(await api.get<Me>("/api/auth/me"));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { void refresh(); }, [refresh]);

  useEffect(() => {
    const onStorage = (e: StorageEvent) => {
      if (e.key === "token" && tokenUser(e.newValue) !== tokenUser(e.oldValue)) window.location.reload();
    };
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, []);

  const setLang = useCallback((l: "en" | "ar") => {
    setLangState(l);
    if (localStorage.getItem("token")) api.put("/api/auth/me", { language: l }).catch(() => undefined);
  }, []);

  const login = useCallback(async (username: string, password: string) => {
    const res = await api.post<{ token: string; user: Me }>("/api/auth/login", { username, password });
    localStorage.setItem("token", res.token);
    setMe(res.user);
    setLangState(res.user.language === "ar" ? "ar" : "en");
  }, []);

  const ssoLogin = useCallback(async (token: string) => {
    const res = await api.post<{ token: string; user: Me }>("/api/auth/sso", { token });
    localStorage.setItem("token", res.token);
    setMe(res.user);
  }, []);

  const logout = useCallback(() => {
    localStorage.removeItem("token");
    setMe(null);
  }, []);

  const t = useCallback((text: string, vars?: Record<string, string | number>) => {
    let s = lang === "ar" ? AR[text] ?? text : text;
    if (vars) for (const [k, v] of Object.entries(vars)) s = s.replace(`{${k}}`, String(v));
    return s;
  }, [lang]);

  return (
    <SessionContext.Provider value={{ me, loading, lang, setLang, login, ssoLogin, logout, refresh, t }}>
      {children}
    </SessionContext.Provider>
  );
}

// eslint-disable-next-line react-refresh/only-export-components
export function useSession() {
  const ctx = useContext(SessionContext);
  if (!ctx) throw new Error("useSession outside provider");
  return ctx;
}
