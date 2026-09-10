import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { CdkDragDrop, DragDropModule, moveItemInArray } from '@angular/cdk/drag-drop';
import { DatePipe } from '@angular/common';
import { TaskStore, STATUSES } from '../../services/task.store';
import { OrgService } from '../../services/org.service';
import { Task } from '../../services/task.service';

type Swimlane = 'none' | 'assignee' | 'priority';

@Component({
  selector: 'app-kanban',
  imports: [DragDropModule, DatePipe],
  templateUrl: './kanban.html',
  styleUrl: './kanban.css',
})
export class KanbanComponent implements OnInit {
  readonly store = inject(TaskStore);
  readonly org = inject(OrgService);
  readonly statuses = STATUSES;

  readonly swimlane = signal<Swimlane>('none');
  readonly filterAssignee = signal<number | null>(null);

  readonly users = computed(() => this.org.users());

  readonly lanes = computed(() => {
    const mode = this.swimlane();
    const tasks = this.store.filtered();
    if (mode === 'none') return [{ key: '', label: '', tasks }];

    if (mode === 'assignee') {
      const byUser = new Map<number, { key: string; label: string; tasks: Task[] }>();
      for (const t of tasks) {
        const id = t.assignee_id ?? 0;
        const label = t.assignee ?? 'Unassigned';
        if (!byUser.has(id)) byUser.set(id, { key: String(id), label, tasks: [] });
        byUser.get(id)!.tasks.push(t);
      }
      return [...byUser.values()].sort((a, b) => a.label.localeCompare(b.label));
    }

    // priority = overdue vs on-track vs done
    const now = Date.now();
    const groups = [
      { key: 'overdue', label: 'Overdue', tasks: [] as Task[] },
      { key: 'ontrack', label: 'On track', tasks: [] as Task[] },
      { key: 'later', label: 'Upcoming', tasks: [] as Task[] },
    ];
    for (const t of tasks) {
      const end = new Date(t.end_date).getTime();
      if (t.status === 'Done') groups[1].tasks.push(t);
      else if (end < now) groups[0].tasks.push(t);
      else groups[2].tasks.push(t);
    }
    return groups.filter(g => g.tasks.length > 0);
  });

  ngOnInit(): void {
    void this.store.load();
    void this.org.loadUsers();
  }

  setSwimlane(mode: Swimlane): void {
    this.swimlane.set(mode);
  }

  onDrop(event: CdkDragDrop<Task[]>, status: string): void {
    if (event.previousContainer === event.container) {
      moveItemInArray(event.container.data, event.previousIndex, event.currentIndex);
      return;
    }
    const task = event.previousContainer.data[event.previousIndex];
    const idx = event.currentIndex;
    event.container.data.splice(idx, 0, task);
    event.previousContainer.data.splice(event.previousIndex, 1);
    task.status = status;
    void this.store.updateStatus(task.id, status);
  }

  wipCount(tasks: Task[], status: string): number {
    return tasks.filter(t => t.status === status).length;
  }

  statusClass(status: string): string {
    return `badge-${status.toLowerCase()}`;
  }

  isOverdue(task: Task): boolean {
    return task.status !== 'Done' && new Date(task.end_date).getTime() < Date.now();
  }

  initials(name: string | null): string {
    return (name ?? '?').charAt(0).toUpperCase();
  }
}
