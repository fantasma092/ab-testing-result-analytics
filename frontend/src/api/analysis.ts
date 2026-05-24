import apiClient from "./client";
import type { AnalysisResponse } from "../types";

export async function runAnalysis(
  experimentId: number,
  alpha: number = 0.05
): Promise<AnalysisResponse> {
  const resp = await apiClient.post<AnalysisResponse>("/analysis/run", {
    experiment_id: experimentId,
    alpha,
  });
  return resp.data;
}

export async function getAnalysis(
  experimentId: number
): Promise<AnalysisResponse> {
  const resp = await apiClient.get<AnalysisResponse>(
    `/analysis/${experimentId}`
  );
  return resp.data;
}
