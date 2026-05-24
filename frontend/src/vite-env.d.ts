/// <reference types="vite/client" />

declare module "react-plotly.js/factory" {
  import { ComponentType } from "react";
  interface PlotParams {
    data: any[];
    layout?: Record<string, any>;
    config?: Record<string, any>;
    style?: React.CSSProperties;
    useResizeHandler?: boolean;
    [key: string]: any;
  }
  export default function createPlotlyComponent(plotly: any): ComponentType<PlotParams>;
}

declare module "plotly.js-dist-min" {
  const Plotly: any;
  export default Plotly;
}
