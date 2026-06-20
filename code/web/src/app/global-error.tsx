"use client";

import { useEffect } from "react";

/**
 * Root error boundary (Next.js convention). Replaces the framework's built-in
 * `global-error` — which the dev RSC bundler can fail to resolve in its client
 * manifest — with our own, and gives a branded dark fallback. Must render its
 * own <html>/<body> because it takes over when the root layout itself throws.
 */
export default function GlobalError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    // eslint-disable-next-line no-console
    console.error(error);
  }, [error]);

  return (
    <html lang="en">
      <body
        style={{
          margin: 0,
          minHeight: "100vh",
          display: "grid",
          placeItems: "center",
          background: "#120f1c",
          color: "#ece9fb",
          fontFamily: "ui-sans-serif, system-ui, -apple-system, sans-serif",
        }}
      >
        <div style={{ maxWidth: 420, padding: 24, textAlign: "center" }}>
          <h2 style={{ margin: "0 0 8px", fontSize: 18, fontWeight: 700 }}>
            Something went wrong
          </h2>
          <p style={{ margin: "0 0 18px", fontSize: 14, color: "#a39fc9" }}>
            An unexpected error occurred. You can try again, or reload the page.
          </p>
          <button
            type="button"
            onClick={() => reset()}
            style={{
              border: "none",
              borderRadius: 9999,
              padding: "10px 18px",
              fontSize: 14,
              fontWeight: 600,
              color: "#fff",
              cursor: "pointer",
              background: "linear-gradient(135deg, #7c5cff 0%, #ab9ff2 100%)",
            }}
          >
            Try again
          </button>
        </div>
      </body>
    </html>
  );
}
