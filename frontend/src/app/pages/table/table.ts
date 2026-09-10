import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { DatePipe, KeyValuePipe } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { TaskStore, STATUSES } from '../../services/task.store';
import { OrgService } from '../../services/org.service';
import { Task } from '../../services/task.service';

type SortKey = 'name' | 'status' | 'progress' | 'assignee' | 'end_date';
type SortDir = 'asc' | 'desc';

interface ColDef { key: string; label: string; }

@Component({
  selector: 'app-table',
  imports: [FormsModule, DatePipe, KeyValuePipe],
  templateUrl: './table.html',
  styleUrl: './table.css',
})
export class TableComponent implements OnInit {
  readonly store = inject(TaskStore);
  readonly org = inject(OrgService);
  readonly statuses = STATUSES;

  readonly sortKey = signal<SortKey | null>(null);
  readonly sortDir = signal<SortDir>('asc');
  readonly search = signal('');
  readonly colDefs: ColDef[] = [
    { key: 'status', label: 'Status' },
    { key: 'progress', label: 'Progress' },
    { key: 'assignee', label: 'Assignee' },
    { key: 'dates', label: 'Dates' },
  ];

  readonly colList = computed(() =>
    this.colDefs.map(c => ({ ...c, visible: this.visibleCols()[c.key] !== false }))
  );

  toggleCol(key: string): void {
    this.visibleCols.update(c => ({ ...c, [key]: !c[key] }));
  }

  visibleCols = signal<Record<string, boolean>>({
    status: true,
    progress: true,
    assignee: true,
    dates: true,
  });
  readonly showColMenu = signal(false);

  readonly rows = computed(() => {
    const key = this.sortKey();
    const dir = this.sortDir() === 'asc' ? 1 : -1;
    const list = [...this.store.filtered()];
    if (!key) return list;
    return list.sort((a, b) => {
      const av = (a as any)[key] ?? '';
      const bv = (b as any)[key] ?? '';
      if (typeof av === 'number' && typeof bv === 'number') return (av - bv) * dir;
      return String(av).localeCompare(String(bv)) * dir;
    });
  });

  readonly totalPages = signal(1);
  readonly page = signal(1);
  readonly perPage = 50;

  readonly pagedRows = computed(() => {
    const start = (this.page() - 1) * this.perPage;
    return this.rows().slice(start, start + this.perPage);
  });

  ngOnInit(): void {
    void this.store.load();
    void this.org.loadUsers();
  }

  setSort(key: SortKey): void {
    if (this.sortKey() === key) {
      this.sortDir.update(d => (d === 'asc' ? 'desc' : 'asc'));
    } else {
      this.sortKey.set(key);
      this.sortDir.set('asc');
    }
  }

  onSearch(value: string): void {
    this.search.set(value);
    this.store.setFilters({ search: value });
  }

  updateStatus(task: Task, status: string): void {
    void this.store.updateStatus(task.id, status);
  }

  updateProgress(task: Task, value: string): void {
    const progress = Math.min(Math.max(Number(value) || 0, 0), 100);
    void this.store.updateField(task.id, 'progress', progress);
  }

  updateAssignee(task: Task, value: string): void {
    const assigneeId = value ? Number(value) : null;
    void this.store.updateField(task.id, 'assignee_id', assigneeId);
  }

  goToPage(p: number): void {
    this.page.set(Math.min(Math.max(p, 1), Math.ceil(this.rows().length / this.perPage)));
  }

  exportCsv(): void {
    const cols = ['id', 'name', 'status', 'progress', 'assignee', 'start_date', 'end_date'];
    const header = cols.join(',');
    const lines = this.rows().map(t =>
      cols.map(c => {
        const v = (t as any)[c];
        return `"${String(v ?? '').replace(/"/g, '""')}"`;
      }).join(',')
    );
    const blob = new Blob([`\uFEFF${header}\n${lines.join('\n')}`], { type: 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `tasks_${new Date().toISOString().slice(0, 10)}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  }

  statusClass(status: string): string {
    return `badge-${status.toLowerCase()}`;
  }

  isOverdue(task: Task): boolean {
    return task.status !== 'Done' && new Date(task.end_date).getTime() < Date.now();
  }
}
