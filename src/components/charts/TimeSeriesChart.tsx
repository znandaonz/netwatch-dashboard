import Chart, {type ChartDataset} from 'chart.js/auto';
import {useEffect, useRef} from 'react';

export interface ChartSeries {
  label: string;
  data: (number | null)[];
  color: string;
  fillColor?: string;
  dashed?: boolean;
  yAxisID?: 'y' | 'y1';
}

interface TimeSeriesChartProps {
  labels: string[];
  series: ChartSeries[];
  yUnit?: string;
  yMax?: number;
  y1Unit?: string;
  y1Max?: number;
  heightClass?: string;
}

export function TimeSeriesChart({
  labels,
  series,
  yUnit = '%',
  yMax,
  y1Unit,
  y1Max,
  heightClass = 'h-60',
}: TimeSeriesChartProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const chartRef = useRef<Chart<'line', (number | null)[], string> | null>(null);

  const hasY1 = Boolean(y1Unit) || series.some((s) => s.yAxisID === 'y1');

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const datasets: ChartDataset<'line', (number | null)[]>[] = series.map((s) => ({
      label: s.label,
      data: s.data,
      borderColor: s.color,
      backgroundColor: s.fillColor ?? 'transparent',
      borderWidth: s.dashed ? 1.5 : 2,
      borderDash: s.dashed ? [4, 4] : undefined,
      pointRadius: labels.length <= 24 ? 2 : 0,
      pointHoverRadius: 4,
      tension: 0.28,
      fill: Boolean(s.fillColor),
      spanGaps: false,
      yAxisID: s.yAxisID ?? 'y',
    }));

    const scalesConfig = {
      x: {
        grid: {color: 'rgba(148, 163, 184, 0.07)'},
        ticks: {
          color: '#64748b',
          maxTicksLimit: 6,
          maxRotation: 0,
          autoSkip: true,
          font: {family: '"IBM Plex Mono", monospace', size: 10},
        },
      },
      y: {
        min: 0,
        suggestedMax: yMax,
        grid: {color: 'rgba(148, 163, 184, 0.07)'},
        ticks: {
          color: '#64748b',
          maxTicksLimit: 5,
          font: {family: '"IBM Plex Mono", monospace', size: 10},
          callback: (val: string | number) => `${val}${yUnit ? ` ${yUnit}` : ''}`,
        },
      },
      ...(hasY1
        ? {
            y1: {
              position: 'right' as const,
              min: 0,
              suggestedMax: y1Max ?? 100,
              grid: {drawOnChartArea: false},
              ticks: {
                color: '#94a3b8',
                maxTicksLimit: 5,
                font: {family: '"IBM Plex Mono", monospace', size: 10},
                callback: (val: string | number) => `${val}${y1Unit ? ` ${y1Unit}` : ''}`,
              },
            },
          }
        : {}),
    };

    if (chartRef.current) {
      const chart = chartRef.current;
      chart.data.labels = labels;
      chart.data.datasets = datasets;
      chart.options.scales = scalesConfig;
      chart.update('none');
      return;
    }

    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    chartRef.current = new Chart<'line', (number | null)[], string>(ctx, {
      type: 'line',
      data: {labels, datasets},
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: {mode: 'index', intersect: false},
        plugins: {
          legend: {
            position: 'top',
            align: 'end',
            labels: {
              color: '#94a3b8',
              boxWidth: 10,
              boxHeight: 2,
              padding: 10,
              font: {family: '"IBM Plex Mono", monospace', size: 10},
            },
          },
          tooltip: {
            backgroundColor: '#0b101b',
            titleColor: '#f1f5f9',
            bodyColor: '#cbd5e1',
            borderColor: '#1e293b',
            borderWidth: 1,
            padding: 10,
            titleFont: {family: '"IBM Plex Mono", monospace', size: 11},
            bodyFont: {family: '"IBM Plex Mono", monospace', size: 11},
          },
        },
        scales: scalesConfig,
      },
    });
  }, [labels, series, yUnit, yMax, y1Unit, y1Max, hasY1]);

  useEffect(() => {
    return () => {
      if (chartRef.current) {
        chartRef.current.destroy();
        chartRef.current = null;
      }
    };
  }, []);

  return (
    <div className={`relative w-full min-w-0 overflow-hidden ${heightClass}`}>
      <canvas ref={canvasRef} />
    </div>
  );
}
