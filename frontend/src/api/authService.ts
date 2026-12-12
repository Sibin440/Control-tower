import { axiosClient, setAuthToken } from "./axiosClient";
import type { OperatorProfile, OperatorTokenResponse } from "../types/approvals";

export const authService = {
  async login(username: string, password: string): Promise<OperatorTokenResponse> {
    const response = await axiosClient.post<OperatorTokenResponse>(
      "/api/auth/login",
      { username, password }
    );
    setAuthToken(response.data.token);
    return response.data;
  },

  async getMe(): Promise<OperatorProfile> {
    const response = await axiosClient.get<OperatorProfile>("/api/auth/me");
    return response.data;
  },

  async listOperators(): Promise<OperatorProfile[]> {
    const response = await axiosClient.get<OperatorProfile[]>("/api/auth/operators");
    return response.data;
  },

  async authenticateOperator(username: string): Promise<OperatorTokenResponse> {
    const response = await axiosClient.post<OperatorTokenResponse>(
      "/api/auth/operator-token",
      { username }
    );
    setAuthToken(response.data.token);
    return response.data;
  },
};
