import { apiClient } from "./client";
import type { GraphHealthResult, HealthStatus } from "../types/health";

export async function fetchHealthStatus(): Promise<HealthStatus> {
  const response = await apiClient.get<HealthStatus>("/health");
  return response.data;
}

export async function runGraphHealthCheck(): Promise<GraphHealthResult> {
  const response = await apiClient.post<GraphHealthResult>("/health/graph");
  return response.data;
}
