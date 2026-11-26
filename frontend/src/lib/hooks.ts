import { useQuery } from "@tanstack/react-query";
import { get } from "../api/client";
import type { SettingsResponse } from "../api/types";

export function useSettings() {
  return useQuery({ queryKey: ["settings"], queryFn: () => get<SettingsResponse>("/api/settings"), staleTime: 60_000 });
}

export function useAgentName() {
  return useSettings().data?.values.agent_name ?? "Agent";
}
