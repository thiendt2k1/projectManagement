import { Component, inject, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { firstValueFrom } from 'rxjs';
import { TaskService, Task, Comment } from '../../services/task.service';
import { OrgService } from '../../services/org.service';

@Component({
  selector: 'app-task-drawer',
  imports: [DatePipe, FormsModule],
  templateUrl: './task-drawer.html',
  styleUrl: './task-drawer.css',
})
export class TaskDrawerComponent {
  readonly taskService = inject(TaskService);
  readonly org = inject(OrgService);

  users() {
    return this.org.users();
  }

  readonly open = signal(false);
  readonly task = signal<Task | null>(null);
  readonly comments = signal<Comment[]>([]);
  readonly newComment = signal('');
  readonly error = signal<string | null>(null);

  editName = '';
  editNotes = '';
  editProgress = 0;
  editAssigneeId = 0;
  editStart = '';
  editEnd = '';

  async show(task: Task): Promise<void> {
    this.task.set(task);
    this.open.set(true);
    this.error.set(null);
    const d: any = await firstValueFrom(this.taskService.getTaskDetails(task.id));
    this.editName = d.name;
    this.editNotes = d.notes ?? '';
    this.editProgress = d.progress;
    this.editAssigneeId = d.assignee_id ?? 0;
    this.editStart = (d.start || '').slice(0, 16);
    this.editEnd = (d.end || '').slice(0, 16);
    const c = await firstValueFrom(this.taskService.getComments(task.id));
    this.comments.set(c);
  }

  close(): void {
    this.open.set(false);
  }

  async save(): Promise<void> {
    const t = this.task();
    if (!t) return;
    try {
      await firstValueFrom(this.taskService.editTask(t.id, {
        name: this.editName,
        start_date: this.editStart.replace('T', ' '),
        end_date: this.editEnd.replace('T', ' '),
        notes: this.editNotes,
        progress: Number(this.editProgress) || 0,
        assignee_id: Number(this.editAssigneeId) || 0,
      }));
      this.close();
      window.location.reload();
    } catch (e: any) {
      this.error.set(e?.error?.message || 'Save failed');
    }
  }

  async addComment(): Promise<void> {
    const t = this.task();
    const content = this.newComment().trim();
    if (!t || !content) return;
    const c = await firstValueFrom(this.taskService.addComment(t.id, content));
    this.comments.update(list => [...list, c]);
    this.newComment.set('');
  }

  async deleteTask(): Promise<void> {
    const t = this.task();
    if (!t) return;
    if (!confirm('Delete this task?')) return;
    await firstValueFrom(this.taskService.deleteTask(t.id, 'no'));
    this.close();
    window.location.reload();
  }

  async uploadFile(event: Event): Promise<void> {
    const t = this.task();
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    if (!t || !file) return;
    await firstValueFrom(this.taskService.uploadDocument(t.id, file));
    await this.show(t);
  }

  async deleteFile(fileId: number): Promise<void> {
    const t = this.task();
    if (!t) return;
    await firstValueFrom(this.taskService.deleteTaskFile(t.id, fileId));
    await this.show(t);
  }

  files(): any[] {
    return this.task()?.files ?? [];
  }

  displayName(f: any): string {
    return f.display_name || f.filename;
  }

  downloadUrl(filename: string): string {
    return `/uploads/${filename}`;
  }

  statusClass(status: string): string {
    return `badge-${status.toLowerCase()}`;
  }
}
