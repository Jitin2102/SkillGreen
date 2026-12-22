import { useEffect, useRef, useState } from "react";

const GOOGLE_CLIENT_ID = import.meta.env.VITE_GOOGLE_CLIENT_ID;

let scriptLoadPromise = null;

function loadGoogleScript() {
    if (window.google?.accounts?.id) return Promise.resolve();
    if (scriptLoadPromise) return scriptLoadPromise;
    scriptLoadPromise = new Promise((resolve, reject) => {
        const script = document.createElement("script");
        script.src = "https://accounts.google.com/gsi/client";
        script.async = true;
        script.defer = true;
        script.onload = () => resolve();
        script.onerror = () => {
            scriptLoadPromise = null;   // allow a retry
            script.remove();
            reject(new Error("Failed to load Google Sign-In script."));
        };
        document.head.appendChild(script);
    });
    return scriptLoadPromise;
}

export default function GoogleSignInButton({ onCredential, onError, text = "continue_with" }) {
    const buttonRef = useRef(null);
    const onCredentialRef = useRef(onCredential);
    const onErrorRef = useRef(onError);
    const [error, setError] = useState(null);

    // Always call the latest callbacks without re-running the effect below.
    useEffect(() => {
        onCredentialRef.current = onCredential;
        onErrorRef.current = onError;
    });

    useEffect(() => {
        if (!GOOGLE_CLIENT_ID) {
            setError("Google sign-in is not configured (missing VITE_GOOGLE_CLIENT_ID).");
            return;
        }

        let cancelled = false;

        loadGoogleScript()
            .then(() => {
                if (cancelled || !buttonRef.current) return;

                window.google.accounts.id.initialize({
                    client_id: GOOGLE_CLIENT_ID,
                    callback: (response) => {
                        if (response?.credential) {
                            onCredentialRef.current?.(response.credential);
                        } else {
                            onErrorRef.current?.("No credential returned from Google.");
                        }
                    },
                });

                window.google.accounts.id.renderButton(buttonRef.current, {
                    theme: "outline",
                    size: "large",
                    width: 320,
                    text,
                });
            })
            .catch((err) => {
                if (!cancelled) {
                    setError(err.message);
                    onErrorRef.current?.(err.message);
                }
            });

        return () => {
            cancelled = true;
        };
    }, [text]);

    if (error) {
        return <p className="text-xs text-ink/50 text-center">{error}</p>;
    }

    return <div ref={buttonRef} className="flex justify-center" />;
}
