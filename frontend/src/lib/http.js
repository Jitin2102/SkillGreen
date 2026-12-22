import { API_BASE, REQUEST_TIMEOUT_MS } from "../config.js";

function message(d) {
    if (!d) return undefined;
    if (Array.isArray(d.detail)) {
        return d.detail.map((x) => `${x.loc?.slice(-1)}: ${x.msg}`).join("; ");
    }
    return d.detail || d.error;
}

export async function api(path, { method = "GET", body, form, token } = {}) {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), REQUEST_TIMEOUT_MS);
    try {
        const upperMethod = method.toUpperCase();
        const allowsBody = upperMethod !== "GET" && upperMethod !== "HEAD";
        const payload = allowsBody
            ? form || (body ? JSON.stringify(body) : undefined)
            : undefined;

        const options = {
            method: upperMethod,
            signal: ctrl.signal,
            headers: {
                ...(allowsBody && body && !form && { "Content-Type": "application/json" }),
                ...(token && { Authorization: `Bearer ${token}` }),
            },
        };
        if (payload !== undefined) {
            options.body = payload; // FormData sets its own content type
        }

        const res = await fetch(API_BASE + path, options);
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
            const err = new Error(message(data) || `Server returned ${res.status}`);
            err.status = res.status;
            throw err;
        }
        return data;
    } catch (err) {
        if (err.name === "AbortError") {
            throw new Error("The server took too long to respond. Try again in a moment.");
        }
        if (err instanceof TypeError) {
            throw new Error("Could not reach the server.");
        }
        throw err;
    } finally {
        clearTimeout(timer);
    }
}
