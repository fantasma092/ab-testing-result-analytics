import apiClient from "./client";

export interface ChartsResponse {
  distribution: PlotlyFigure;
  boxplot?: PlotlyFigure;
  confidence_intervals: PlotlyFigure;
  power_curve: PlotlyFigure;
  bayesian_posterior: PlotlyFigure;
}

export interface PlotlyFigure {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  data: any[];
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  layout: Record<string, any>;
}

export async function getCharts(
  experimentId: number
): Promise<ChartsResponse> {
  const resp = await apiClient.get<ChartsResponse>(
    `/visualization/${experimentId}/charts`
  );
  return resp.data;
}
