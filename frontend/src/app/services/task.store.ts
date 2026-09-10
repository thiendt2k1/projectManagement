import { Injectable, computed, inject, signal } from '@angular/core';
import { HttpParams } from '@angular/common/http';
import { firstValueFrom } from 'rxjs';
import { TaskService, Task } from './task.service';

export interface TaskFilters {
  departmentId?: number | null;
  roomId?: number | null;
  assigneeId?: number | null;
  status?: string | null;
  search?: string | null;
  from?: string | null;
  to?: string | null;
  view?: string;
}

export const STATUSES = ['Pending', 'Working', 'Done', 'Incomplete'] as const;

@Injectable({ providedIn: 'root' })
export class TaskStore {
  private readonly taskService = inject(TaskService);

  readonly tasks = signal<Task[]>([]);
  readonly loading = signal(false);
  readonly filters = signal<TaskFilters>({ view: 'active' });

  readonly byStatus = computed(() => {
    const map: Record<string, Task[]> = { Pending: [], Working: [], Done: [], Incomplete: [] };
    for (const t of this.filtered()) map[t.status] = [...(map[t.status] ?? []), t];
    return map;
  });

  readonly filtered = computed(() => {
    const f = this.filters();
    return this.tasks().filter(t => {
      if (f.status && t.status !== f.status) return false;
      if (f.assigneeId && t.assignee_id !== f.assigneeId) return false;
      if (f.search && !t.name.toLowerCase().includes(f.search.toLowerCase())) return false;
      return true;
    });
  });

  async load(): Promise<void> {
    this.loading.set(true);
    try {
      const view = this.filters().view ?? 'active';
      const tasks = await firstValueFrom(this.taskService.getTasksList(view));
      this.tasks.set(tasks);
    } finally {
      this.loading.set(false);
    }
  }

  setFilters(patch: Partial<TaskFilters>): void {
    this.filters.update(f => ({ ...f, ...patch }));
  }

  applyLoadedFiltering(): Task[] {
    return this.filtered();
  }

  async updateField(taskId: number, field: string, value: unknown): Promise<void> {
    await firstValueFrom(this.taskService.updateTaskField(taskId, field, value));
    this.tasks.update(list =>
      list.map(t => (t.id === taskId ? { ...t, [field === 'status' ? 'status' : field]: value } : t))
    );
  }

  async updateStatus(taskId: number, status: string): Promise<void> {
    await firstValueFrom(this.taskService.updateTaskField(taskId, 'status', status));
    this.tasks.update(list =>
      list.map(t => (t.id === taskId ? { ...t, status, progress: status === 'Done' ? 100 : t.progress } : t))
    );
  }
}
