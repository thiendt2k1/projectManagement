import { Component, OnDestroy, OnInit, inject, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Chart, registerables } from 'chart.js';
import { OrgService } from '../../services/org.service';

Chart.register(...registerables);

interface Summary {
  total_created: number;
  total_done: number;
  on_time_pct: number;
  overdue_count: number;
  avg_completion_days: number;
}

@Component({
  selector: 'app-kpis',
  imports: [FormsModule, DatePipe],
  templateUrl: './kpis.html',
  styleUrl: './kpis.css',
})
export class KpisComponent implements OnInit, OnDestroy {
  readonly org = inject(OrgService);

  readonly summary = signal<Summary | null>(null);
  readonly throughput = signal<{ labels: string[]; created: number[]; completed: number[] } | null>(null);
  readonly distribution = signal<Record<string, number>>({});
  readonly deptRollup = signal<{ id: number; name: string; total: number; done: number; completion_pct: number }[]>([]);

  readonly from = signal(firstDayOfYear());
  readonly to = signal(todayIso());
  readonly departmentId = signal<string>('');

  private throughputChart?: Chart;
  private distributionChart?: Chart;
  private deptChart?: Chart;

  ngOnInit(): void {
    void this.org.loadTree();
    void this.org.loadUsers();
    void this.refresh();
  }

  ngOnDestroy(): void {
    this.throughputChart?.destroy();
    this.distributionChart?.destroy();
    this.deptChart?.destroy();
  }

  async refresh(): Promise<void> {
    const params: Record<string, string> = { from: this.from(), to: this.to() };
    if (this.departmentId()) params['department_id'] = this.departmentId();

    const [summary, throughput, distribution, depts] = await Promise.all([
      this.org.kpi('summary', params),
      this.org.kpi('throughput', params),
      this.org.kpi('status_distribution', params),
      this.org.kpi('departments', { from: this.from(), to: this.to() }),
    ]);

    this.summary.set(summary);
    this.throughput.set(throughput);
    this.distribution.set(distribution);
    this.deptRollup.set(depts);

    this.renderCharts(throughput, distribution, depts);
  }

  private renderCharts(
    throughput: { labels: string[]; created: number[]; completed: number[] },
    distribution: Record<string, number>,
    depts: { name: string; done: number }[],
  ): void {
    const accent = getComputedStyle(document.documentElement).getPropertyValue('--accent').trim() || '#2563eb';
    const danger = getComputedStyle(document.documentElement).getPropertyValue('--danger').trim() || '#dc2626';

    if (this.throughputChart) this.throughputChart.destroy();
    if (this.distributionChart) this.distributionChart.destroy();
    if (this.deptChart) this.deptChart.destroy();

    const tpCanvas = document.getElementById('tp-chart') as HTMLCanvasElement | null;
    if (tpCanvas) {
      this.throughputChart = new Chart(tpCanvas, {
        type: 'line',
        data: {
          labels: throughput.labels,
          datasets: [
            { label: 'Created', data: throughput.created, borderColor: accent, tension: 0.3 },
            { label: 'Completed', data: throughput.completed, borderColor: '#16a34a', tension: 0.3 },
          ],
        },
        options: { maintainAspectRatio: false },
      });
    }

    const distCanvas = document.getElementById('dist-chart') as HTMLCanvasElement | null;
    if (distCanvas) {
      this.distributionChart = new Chart(distCanvas, {
        type: 'doughnut',
        data: {
          labels: Object.keys(distribution),
          datasets: [{
            data: Object.values(distribution),
            backgroundColor: ['#94a3b8', '#2563eb', '#16a34a', '#dc2626'],
          }],
        },
        options: { maintainAspectRatio: false },
      });
    }

    const deptCanvas = document.getElementById('dept-chart') as HTMLCanvasElement | null;
    if (deptCanvas) {
      this.deptChart = new Chart(deptCanvas, {
        type: 'bar',
        data: {
          labels: depts.map((d: any) => d.name),
          datasets: [{ label: 'Completed', data: depts.map((d: any) => d.done), backgroundColor: accent }],
        },
        options: {
          indexAxis: 'y',
          maintainAspectRatio: false,
        },
      });
    }
  }

  exportCsv(): void {
    const rows = this.deptRollup();
    const header = 'department,total,done,completion_pct';
    const lines = rows.map(r => `${r.name},${r.total},${r.done},${r.completion_pct}`);
    const blob = new Blob([`\uFEFF${header}\n${lines.join('\n')}`], { type: 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `kpi_departments_${todayIso()}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  }

  statusClass(status: string): string {
    return `badge-${status.toLowerCase()}`;
  }
}

function todayIso(): string {
  return new Date().toISOString().slice(0, 10);
}

function firstDayOfYear(): string {
  return `${new Date().getFullYear()}-01-01`;
}
