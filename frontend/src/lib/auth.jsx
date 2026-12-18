import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { api, setToken, setUnauthorizedHandler } from "./api";

const Ctx = createContext(null);
export const useAuth = () => useContext(Ctx);

const KEY = "irisvote.session";
const read = () => { try { return sessionStorage.getItem(KEY); } catch { return null; } };
const write = (v) => { try { v ? sessionStorage.setItem(KEY, v) : sessionStorage.removeItem(KEY); } catch { /* ignore */ } };

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(!!read());
  // Single-use biometric authorisation. Memory only: never persisted.
  const [vote, setVote] = useState(null); // { token, expiresAt }

  const logout = useCallback(() => {
    setToken(null); write(null); setUser(null); setVote(null);
  }, []);

  const signIn = useCallback((tokenOut) => {
    setToken(tokenOut.access_token); write(tokenOut.access_token); setUser(tokenOut.user); setVote(null);
  }, []);

  const refresh = useCallback(async () => {
    const me = await api("/api/auth/me");
    setUser(me);
    return me;
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(logout);
    const t = read();
    if (!t) return;
    setToken(t);
    api("/api/auth/me").then(setUser).catch(logout).finally(() => setLoading(false));
  }, [logout]);

  const grantVote = useCallback((token, expiresIn) => setVote({ token, expiresAt: Date.now() + expiresIn * 1000 }), []);
  const clearVote = useCallback(() => setVote(null), []);
  const activeVote = vote && vote.expiresAt > Date.now() ? vote : null;

  const value = useMemo(
    () => ({ user, loading, signIn, logout, refresh, vote: activeVote, grantVote, clearVote }),
    [user, loading, signIn, logout, refresh, activeVote, grantVote, clearVote],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
