import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api } from "../lib/http";

const TOKEN_KEY = "skillgreen_token";
const AuthContext = createContext(null);

export function AuthProvider({ children }) {
    const [token, setToken] = useState(() => localStorage.getItem(TOKEN_KEY));
    const [email, setEmail] = useState(null);
    const [loading, setLoading] = useState(() => !!localStorage.getItem(TOKEN_KEY));

    const clearSession = useCallback(() => {
        localStorage.removeItem(TOKEN_KEY);
        setToken(null);
        setEmail(null);
    }, []);

    const persistToken = useCallback(async (accessToken, fallbackEmail = null) => {
        localStorage.setItem(TOKEN_KEY, accessToken);
        setToken(accessToken);
        try {
            const me = await api("/me", { token: accessToken });
            setEmail(me.email);
        } catch {
            if (fallbackEmail) setEmail(fallbackEmail);
            else clearSession();
        }
    }, [clearSession]);

    useEffect(() => {
        if (!token) {
            setLoading(false);
            return;
        }
        let cancelled = false;
        api("/me", { token })
            .then((me) => {
                if (!cancelled) setEmail(me.email);
            })
            .catch(() => {
                if (!cancelled) clearSession();
            })
            .finally(() => {
                if (!cancelled) setLoading(false);
            });
        return () => {
            cancelled = true;
        };
        // Only validate once on initial load; login/register/google update state directly
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, []);

    async function login(userEmail, password) {
        const data = await api("/auth/login", {
            method: "POST",
            body: { email: userEmail, password },
        });
        await persistToken(data.access_token, userEmail);
    }

    async function register(userEmail, password) {
        const data = await api("/auth/register", {
            method: "POST",
            body: { email: userEmail, password },
        });
        await persistToken(data.access_token, userEmail);
    }

    async function loginWithGoogle(credential) {
        const data = await api("/auth/google", {
            method: "POST",
            body: { credential },
        });
        await persistToken(data.access_token);
    }

    function logout() {
        clearSession();
    }

    const value = {
        token,
        email,
        isAuthenticated: !!token,
        loading,
        login,
        register,
        loginWithGoogle,
        logout,
    };

    return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
    const ctx = useContext(AuthContext);
    if (!ctx) throw new Error("useAuth must be used within an AuthProvider");
    return ctx;
}
