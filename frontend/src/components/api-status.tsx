"use client";

import { useEffect, useState } from "react";

type Status = "checking" | "connected" | "unavailable";

const colors = {
  checking: "bg-slate-400",
  connected: "bg-emerald-500",
  unavailable: "bg-amber-500",
};

export function ApiStatus() {
  const [status, setStatus] = useState<Status>("checking");

  useEffect(() => {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 5000);
    let active = true;

    async function checkHealth() {
      try {
        const response = await fetch(
          `${process.env.NEXT_PUBLIC_API_URL}/health`,
          { cache: "no-store", signal: controller.signal },
        );
        const healthy = response.ok && (await response.json()).status === "healthy";
        if (active) setStatus(healthy ? "connected" : "unavailable");
      } catch {
        if (active) setStatus("unavailable");
      } finally {
        clearTimeout(timeout);
      }
    }

    void checkHealth();
    return () => {
      active = false;
      clearTimeout(timeout);
      controller.abort();
    };
  }, []);

  return (
    <span role="status" className="flex items-center gap-2 text-sm font-medium text-slate-600">
      <span className={`size-2 rounded-full ${colors[status]}`} />
      {status === "checking" ? "Checking API" : `API ${status}`}
    </span>
  );
}
