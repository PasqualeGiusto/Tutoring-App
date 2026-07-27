"use client";

import { useEffect, useState } from "react";

// Stage 0 placeholder -- proves the frontend shell can reach the backend
// shell. Replaced by the real whiteboard in Stage 5 (see
// /regents_reviewer_build_plan.md).

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

type HealthState =
  | { status: "loading" }
  | { status: "ok"; verifierVersion: string }
  | { status: "error"; message: string };

export default function Home() {
  const [health, setHealth] = useState<HealthState>({ status: "loading" });

  useEffect(() => {
    fetch(`${API_URL}/health`)
      .then((res) => res.json())
      .then((data: { ok: boolean; verifier_version: string }) =>
        setHealth({ status: "ok", verifierVersion: data.verifier_version })
      )
      .catch((err: Error) => setHealth({ status: "error", message: err.message }));
  }, []);

  return (
    <main style={{ fontFamily: "system-ui, sans-serif", padding: 40 }}>
      <h1>Regents Tutor</h1>
      <p>Stage 0 shell. Backend at {API_URL}:</p>
      {health.status === "loading" && <p>Checking backend...</p>}
      {health.status === "ok" && (
        <p>Backend healthy -- verifier v{health.verifierVersion}</p>
      )}
      {health.status === "error" && (
        <p>Backend unreachable: {health.message}</p>
      )}
    </main>
  );
}
