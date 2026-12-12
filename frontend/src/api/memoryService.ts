import { apiClient } from "./client";
import type { MemoryAccessEvent, MemoryRecord } from "../types/memory";

export const memoryService = {
  async listMemory(
    ownerId: string,
    team: string,
    includeExpired = false
  ): Promise<MemoryRecord[]> {
    const response = await apiClient.get<MemoryRecord[]>("/api/memory", {
      params: { owner_id: ownerId, team, include_expired: includeExpired },
    });
    return response.data;
  },

  async expireMemory(
    memoryId: string,
    ownerId: string,
    team: string
  ): Promise<{ result: { memory_id: string; expired: boolean } }> {
    const response = await apiClient.post<{
      result: { memory_id: string; expired: boolean };
    }>(`/api/memory/${memoryId}/expire`, {
      owner_id: ownerId,
      team,
    });
    return response.data;
  },

  async listAccessHistory(limit = 30): Promise<MemoryAccessEvent[]> {
    const response = await apiClient.get<MemoryAccessEvent[]>(
      "/api/memory/access-history",
      { params: { limit } }
    );
    return response.data;
  },
};
