import { Component, OnInit, ViewChild, inject, signal } from '@angular/core';
import { FormsModule, Validators, NonNullableFormBuilder, ReactiveFormsModule } from '@angular/forms';
import { DatePipe } from '@angular/common';
import { firstValueFrom } from 'rxjs';
import { TaskStore } from '../../services/task.store';
import { Task, TaskService } from '../../services/task.service';
import { OrgService } from '../../services/org.service';
import { PollingService } from '../../services/polling.service';
import { TaskDrawerComponent } from '../../shared/task-drawer/task-drawer';

@Component({
  selector: 'app-dashboard',
  standalone: true,
  imports: [FormsModule, DatePipe, ReactiveFormsModule, TaskDrawerComponent],
  templateUrl: './dashboard.html',
  styleUrl: './dashboard.css'
})
export class DashboardComponent implements OnInit {
  readonly store = inject(TaskStore);
  readonly org = inject(OrgService);
  readonly taskService = inject(TaskService);
  private readonly polling = inject(PollingService);

  @ViewChild(TaskDrawerComponent) drawer?: TaskDrawerComponent;

  readonly showCreate = signal(false);
  readonly createError = signal<string | null>(null);
  readonly view = signal('active');

  readonly form = inject(NonNullableFormBuilder).group({
    name: ['', [Validators.required, Validators.minLength(3)]],
    start_date: ['', Validators.required],
    end_date: ['', Validators.required],
    assignee_id: [0, Validators.required],
    notes: [''],
  });

  ngOnInit(): void {
    void this.org.loadUsers();
    void this.refresh();
    this.polling.register('dashboard-tasks', () => void this.refresh(), 15000);
  }

  setView(view: string): void {
    this.view.set(view);
    this.store.setFilters({ view });
    void this.refresh();
  }

  refresh(): Promise<void> {
    return this.store.load();
  }

  rows(): Task[] {
    return this.store.filtered();
  }

  statusClass(status: string): string {
    return `badge-${status.toLowerCase()}`;
  }

  isOverdue(task: Task): boolean {
    return task.status !== 'Done' && new Date(task.end_date).getTime() < Date.now();
  }

  openDrawer(task: Task): void {
    void this.drawer?.show(task);
  }

  async submitCreate(): Promise<void> {
    if (this.form.invalid) {
      this.createError.set('Please fill all required fields');
      return;
    }
    const v = this.form.getRawValue();
    try {
      await firstValueFrom(this.taskService.createTask({
        name: v.name,
        start_date: v.start_date.replace('T', ' '),
        end_date: v.end_date.replace('T', ' '),
        assignee_id: v.assignee_id || 0,
        notes: v.notes,
      }));
      this.form.reset();
      this.showCreate.set(false);
      await this.refresh();
    } catch (e: any) {
      this.createError.set(e?.error?.message || 'Create failed');
    }
  }

  async deleteTask(task: Task): Promise<void> {
    if (!confirm(`Delete task "${task.name}"?`)) return;
    await firstValueFrom(this.taskService.deleteTask(task.id, 'no'));
    await this.refresh();
  }

  async toggleDone(task: Task): Promise<void> {
    await firstValueFrom(this.taskService.toggleDone(task.id));
    await this.refresh();
  }
}

