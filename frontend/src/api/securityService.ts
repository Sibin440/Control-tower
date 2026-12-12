import { apiClient } from "./client";
import type { SecurityEvent, ShieldScanResponse } from "../types/security";

export const securityService = {
  async listEvents(eventType?: string): Promise<SecurityEvent[]> {
    const response = await apiClient.get<SecurityEvent[]>("/api/security/events", {
      params: eventType ? { event_type: eventType } : {},
    });
    return response.data;
  },

  async listQuarantined(): Promise<SecurityEvent[]> {
    const response = await apiClient.get<SecurityEvent[]>(
      "/api/security/quarantined"
    );
    return response.data;
  },

  async listPiiEvents(): Promise<SecurityEvent[]> {
    const response = await apiClient.get<SecurityEvent[]>(
      "/api/security/pii-events"
    );
    return response.data;
  },

  async scanText(
    text: string,
    sourceName = "security_center_test"
  ): Promise<ShieldScanResponse> {
    const response = await apiClient.post<ShieldScanResponse>(
      "/api/security/scan",
      { text, source_name: sourceName }
    );
    return response.data;
  },

  async scanPdf(file: File): Promise<ShieldScanResponse> {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("source_name", file.name);
    const response = await apiClient.post<ShieldScanResponse>(
      "/api/security/scan",
      fd,
      { headers: { "Content-Type": "multipart/form-data" } }
    );
    return response.data;
  },
};
