import apiClient from "./client";
import type {
  ColumnSuggestions,
  DataPreview,
  Experiment,
  ExperimentListItem,
} from "../types";

export async function detectColumns(file: File): Promise<ColumnSuggestions> {
  const formData = new FormData();
  formData.append("file", file);
  const resp = await apiClient.post<ColumnSuggestions>(
    "/experiments/detect-columns",
    formData,
    { headers: { "Content-Type": "multipart/form-data" } }
  );
  return resp.data;
}

export async function uploadCSV(
  file: File,
  metadata: {
    name: string;
    description?: string;
    metric_name: string;
    group_column: string;
    control_label?: string;
    treatment_label?: string;
    remove_nulls?: boolean;
  }
): Promise<Experiment> {
  const formData = new FormData();
  formData.append("file", file);
  formData.append("name", metadata.name);
  formData.append("description", metadata.description || "");
  formData.append("metric_name", metadata.metric_name);
  formData.append("group_column", metadata.group_column);
  if (metadata.control_label)
    formData.append("control_label", metadata.control_label);
  if (metadata.treatment_label)
    formData.append("treatment_label", metadata.treatment_label);
  if (metadata.remove_nulls) {
    formData.append("remove_nulls", String(metadata.remove_nulls));
  }

  const resp = await apiClient.post<Experiment>(
    "/experiments/upload-csv",
    formData,
    { headers: { "Content-Type": "multipart/form-data" } }
  );
  return resp.data;
}

export async function createManualExperiment(data: {
  name: string;
  description?: string;
  metric_type: "proportion" | "continuous";
  proportions?: {
    control_size: number;
    control_conversions: number;
    treatment_size: number;
    treatment_conversions: number;
  };
  continuous?: {
    control_size: number;
    control_mean: number;
    control_std: number;
    treatment_size: number;
    treatment_mean: number;
    treatment_std: number;
  };
}): Promise<Experiment> {
  const resp = await apiClient.post<Experiment>("/experiments/manual", data);
  return resp.data;
}

export async function listExperiments(): Promise<ExperimentListItem[]> {
  const resp = await apiClient.get<ExperimentListItem[]>("/experiments/");
  return resp.data;
}

export async function getExperiment(id: number): Promise<Experiment> {
  const resp = await apiClient.get<Experiment>(`/experiments/${id}`);
  return resp.data;
}

export async function getPreview(id: number): Promise<DataPreview> {
  const resp = await apiClient.get<DataPreview>(`/experiments/${id}/preview`);
  return resp.data;
}

export async function deleteExperiment(id: number): Promise<void> {
  await apiClient.delete(`/experiments/${id}`);
}
