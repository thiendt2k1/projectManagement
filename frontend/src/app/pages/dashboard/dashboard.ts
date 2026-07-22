import { Component, inject, signal, OnDestroy, OnInit, HostListener } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormBuilder, FormsModule, ReactiveFormsModule, Validators } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { AuthService } from '../../services/auth.service';
import { TaskService, Task, Comment } from '../../services/task.service';
import { HttpEventType } from '@angular/common/http';

@Component({
  selector: 'app-dashboard',
  standalone: true,
  imports: [CommonModule, FormsModule, ReactiveFormsModule, RouterLink],
  templateUrl: './dashboard.html',
  styleUrl: './dashboard.css'
})
export class DashboardComponent implements OnInit, OnDestroy {
  readonly authService = inject(AuthService);
  private readonly taskService = inject(TaskService);
  private readonly router = inject(Router);
  private readonly fb = inject(FormBuilder);

  // Theme state
  readonly isLightTheme = signal<boolean>(false);

  // Tab state: 'board' or 'admin'
  readonly activeTab = signal<'board' | 'admin'>('board');

  // Signals for state management
  readonly tasks = signal<Task[]>([]);
  readonly users = signal<any[]>([]);
  readonly activeView = signal<string>('active');
  readonly viewMode = signal<'list' | 'kanban' | 'calendar'>('list');
  readonly sortBy = signal<'id' | 'deadline'>('id');
  readonly calendarMode = signal<'month-from-today' | 'current-month' | 'prev-month' | 'current-week'>('month-from-today');
  readonly calendarDays = signal<Date[]>([]);
  readonly selectedTask = signal<Task | null>(null);
  readonly comments = signal<Comment[]>([]);
  readonly isCreatingTask = signal<boolean>(false);
  readonly isEditingTask = signal<boolean>(false);
  readonly errorMessage = signal<string | null>(null);
  readonly successMessage = signal<string | null>(null);

  // Notification state
  readonly notifications = signal<any[]>([]);
  readonly activeToastNotifications = signal<any[]>([]);
  readonly showNotifDropdown = signal<boolean>(false);

  // Admin User Panel state
  readonly adminUsers = signal<any[]>([]);
  readonly todayDate = new Date();
  adminSearchText = '';
  selectedManagerId: number | null = null;
  adminCodeInput = '';
  newPasswordInput = '';
  showPasswordResetModal = signal<number | null>(null);
  generatedPasswordDisplay = signal<string | null>(null);
  showUserDeleteModal = signal<number | null>(null);

  // Forms
  readonly taskForm = this.fb.group({
    name: ['', [Validators.required, Validators.minLength(3)]],
    start_date: ['', Validators.required],
    end_date: ['', Validators.required],
    assignee_id: [0, Validators.required],
    parent_id: [null as number | null],
    notes: [''],
    co_assignee_ids: [[] as number[]]
  });

  readonly editForm = this.fb.group({
    name: ['', [Validators.required, Validators.minLength(3)]],
    start_date: ['', Validators.required],
    end_date: ['', Validators.required],
    notes: [''],
    progress: [0, [Validators.required, Validators.min(0), Validators.max(100)]],
    assignee_id: [0, Validators.required],
    parent_id: [null as number | null],
    co_assignee_ids: [[] as number[]]
  });

  // File rename state
  editingFileId = signal<number | null>(null);
  renameInputText = '';

  // Staged files for task creation modal
  selectedFilesToUpload: File[] = [];

  // Upload progress queue status states
  isUploading = signal<boolean>(false);
  uploadProgress = signal<number>(0);
  uploadSpeed = signal<string>('0.00 MB/s');
  uploadEta = signal<string>('estimating...');
  currentFileName = signal<string>('');
  uploadTotalFiles = signal<number>(0);
  uploadCurrentIndex = signal<number>(0);

  newCommentText = '';
  selectedFile: File | null = null;
  adminCode = '';
  deleteSubtasks: 'yes' | 'no' = 'no';
  showDeleteConfirm = signal<number | null>(null);

  // Drag and Drop state
  isDraggingFile = false;

  private pollSub: any = null;
  private maxCommentId = 0;

  @HostListener('document:keydown.escape')
  onEscapePressed() {
    if (this.isCreatingTask()) {
      this.isCreatingTask.set(false);
    } else if (this.isEditingTask()) {
      this.isEditingTask.set(false);
    } else if (this.showPasswordResetModal()) {
      this.showPasswordResetModal.set(null);
    } else if (this.showUserDeleteModal()) {
      this.showUserDeleteModal.set(null);
    } else if (this.showDeleteConfirm()) {
      this.showDeleteConfirm.set(null);
    } else if (this.selectedTask()) {
      this.selectedTask.set(null);
    }
  }

  @HostListener('document:click')
  closeDropdowns() {
    this.showNotifDropdown.set(false);
  }

  toggleNotifDropdown(event: Event) {
    event.stopPropagation();
    this.showNotifDropdown.update(v => !v);
  }

  getUnreadCount(): number {
    return this.notifications().filter(n => !n.read_at).length;
  }

  markAllNotificationsRead() {
    this.notifications().forEach(n => {
      if (!n.read_at) {
        this.taskService.readNotification(n.id).subscribe();
      }
    });
    this.notifications.update(old => old.map(n => ({ ...n, read_at: new Date().toISOString() })));
  }

  selectTaskFromNotification(notif: any) {
    this.showNotifDropdown.set(false);
    const foundTask = this.tasks().find(t => t.id === notif.task_id);
    if (foundTask) {
      this.selectTask(foundTask);
    } else {
      this.taskService.getTaskDetails(notif.task_id).subscribe({
        next: (details) => {
          this.selectedTask.set({
            id: notif.task_id,
            name: notif.task_name,
            ...details
          } as any);
          this.loadComments(notif.task_id);
        }
      });
    }
  }

  ngOnInit() {
    if (!this.authService.isLoggedIn()) {
      this.router.navigate(['/login']);
      return;
    }
    
    // Load theme setting
    const savedTheme = localStorage.getItem('theme');
    const isLight = savedTheme === 'light';
    if (isLight) {
      document.body.classList.add('light-theme');
    } else {
      document.body.classList.remove('light-theme');
    }
    this.isLightTheme.set(isLight);

    this.loadTasks();
    this.loadUsers();
    this.startCommentPolling();
    this.pollNotifications();
  }

  ngOnDestroy() {
    if (this.pollSub) {
      clearInterval(this.pollSub);
    }
  }

  toggleTheme() {
    const isLight = document.body.classList.toggle('light-theme');
    this.isLightTheme.set(isLight);
    localStorage.setItem('theme', isLight ? 'light' : 'dark');
  }

  setTab(tab: 'board' | 'admin') {
    this.activeTab.set(tab);
    if (tab === 'admin') {
      this.loadAdminUsers();
    } else {
      this.loadTasks();
    }
  }

  loadTasks() {
    this.taskService.getTasksList(this.activeView()).subscribe({
      next: (res) => this.tasks.set(res),
      error: () => this.setError('Failed to load tasks.')
    });
  }

  loadUsers() {
    this.taskService.getUsers().subscribe({
      next: (res) => {
        this.users.set(res);
        if (res.length > 0 && !this.taskForm.value.assignee_id) {
          this.taskForm.patchValue({ assignee_id: res[0].id });
        }
      }
    });
  }

  // Filter out Admins and Managers from assignees if current user is Staff
  getAssignableUsers() {
    const allUsers = this.users();
    if (this.authService.currentUser()?.role === 'Staff') {
      return allUsers.filter(u => u.role === 'Staff');
    }
    return allUsers;
  }

  setView(view: string) {
    this.activeView.set(view);
    this.selectedTask.set(null);
    this.loadTasks();
  }

  // Dashboard Task Stats
  getCompletedCount(): number {
    return this.tasks().filter(t => t.status === 'Done').length;
  }

  getPendingCount(): number {
    return this.tasks().filter(t => t.status !== 'Done' && t.is_deleted === 0 && t.assignment_status !== 'Rejected').length;
  }

  getUpcomingCount(): number {
    const now = new Date();
    return this.tasks().filter(t => 
      t.status !== 'Done' && t.is_deleted === 0 &&
      (t.assignment_status === 'Pending' || new Date(t.start_date) > now)
    ).length;
  }

  // Kanban view mapping (Pending, Working, Done, Incomplete)
  getKanbanTasks(status: string): Task[] {
    return this.tasks().filter(t => t.status === status && t.is_deleted === 0);
  }

  // Sorting by deadline flat listing (3A constraint: keep relationships, only sort visually)
  getSortedTasks(): Task[] {
    let list = [...this.tasks()];
    if (this.sortBy() === 'deadline') {
      list.sort((a, b) => new Date(a.end_date).getTime() - new Date(b.end_date).getTime());
    }
    return list;
  }

  // Calendar View Helpers
  setViewMode(mode: 'list' | 'kanban' | 'calendar') {
    this.viewMode.set(mode);
    if (mode === 'calendar') {
      this.generateCalendarDays();
    }
  }

  setCalendarMode(mode: 'month-from-today' | 'current-month' | 'prev-month' | 'current-week') {
    this.calendarMode.set(mode);
    this.generateCalendarDays();
  }

  generateCalendarDays() {
    const days: Date[] = [];
    const today = new Date();
    
    let start = new Date();
    let durationDays = 30;

    if (this.calendarMode() === 'month-from-today') {
      start = new Date(today.getFullYear(), today.getMonth(), today.getDate());
      durationDays = 30;
    } else if (this.calendarMode() === 'current-month') {
      start = new Date(today.getFullYear(), today.getMonth(), 1);
      const lastDay = new Date(today.getFullYear(), today.getMonth() + 1, 0).getDate();
      durationDays = lastDay;
    } else if (this.calendarMode() === 'prev-month') {
      start = new Date(today.getFullYear(), today.getMonth() - 1, 1);
      const lastDay = new Date(today.getFullYear(), today.getMonth(), 0).getDate();
      durationDays = lastDay;
    } else if (this.calendarMode() === 'current-week') {
      start = new Date(today.getFullYear(), today.getMonth(), today.getDate());
      durationDays = 7;
    }

    for (let i = 0; i < durationDays; i++) {
      const current = new Date(start);
      current.setDate(start.getDate() + i);
      days.push(current);
    }
    this.calendarDays.set(days);
  }

  getTasksForDay(date: Date): Task[] {
    const dStr = date.getFullYear() + '-' + String(date.getMonth() + 1).padStart(2, '0') + '-' + String(date.getDate()).padStart(2, '0');
    return this.tasks().filter(t => {
      const startStr = t.start_date.split('T')[0];
      const endStr = t.end_date.split('T')[0];
      return dStr >= startStr && dStr <= endStr && t.is_deleted === 0;
    });
  }

  // Google Calendar Integration (OAuth user consent 2A)
  readonly showCalendarMenu = signal<boolean>(false);

  toggleCalendarMenu(event: MouseEvent) {
    event.stopPropagation();
    this.showCalendarMenu.set(!this.showCalendarMenu());
  }

  @HostListener('document:click', ['$event'])
  onDocumentClick(event: MouseEvent) {
    this.showCalendarMenu.set(false);
  }

  handleGoogleSyncClick() {
    this.showCalendarMenu.set(false);
    if (this.authService.currentUser()?.google_connected) {
      this.syncGoogleCalendar();
    } else {
      this.connectGoogleCalendar();
    }
  }

  connectGoogleCalendar() {
    window.location.href = '/api/auth/google';
  }

  syncGoogleCalendar() {
    this.successMessage.set('Syncing with Google Calendar...');
    this.taskService.syncGoogleCalendar().subscribe({
      next: (res: any) => {
        this.setSuccess(`Successfully synced ${res.synced_count} tasks to Google Calendar!`);
      },
      error: (err) => {
        this.setError(err.error?.error || 'Failed to sync with Google Calendar. Connect first.');
      }
    });
  }

  disconnectGoogleCalendar() {
    this.showCalendarMenu.set(false);
    this.taskService.disconnectGoogleCalendar().subscribe({
      next: () => {
        this.setSuccess('Disconnected Google Account.');
        this.authService.checkAuthStatus().subscribe();
      },
      error: (err) => {
        this.setError(err.error?.error || 'Failed to disconnect Google Account.');
      }
    });
  }

  // Local calendar export
  downloadCalendarIcs() {
    this.showCalendarMenu.set(false);
    window.open('/api/calendar/export', '_blank');
  }

  selectTask(task: Task) {
    this.taskService.getTaskDetails(task.id).subscribe({
      next: (details) => {
        const updatedTask = { ...task, ...details };
        this.selectedTask.set(updatedTask);
        this.isEditingTask.set(false);
        this.isCreatingTask.set(false);
        this.loadComments(task.id);
      },
      error: () => this.setError('Failed to fetch task details.')
    });
  }

  loadComments(taskId: number) {
    this.taskService.getComments(taskId).subscribe({
      next: (res) => {
        this.comments.set(res);
        this.maxCommentId = res.length > 0 ? Math.max(...res.map(c => c.id)) : 0;
      }
    });
  }

  submitComment() {
    const task = this.selectedTask();
    if (!task || !this.newCommentText.trim()) return;

    this.taskService.addComment(task.id, this.newCommentText.trim()).subscribe({
      next: (comment) => {
        this.comments.update(old => [...old, comment]);
        this.newCommentText = '';
        if (comment.id > this.maxCommentId) {
          this.maxCommentId = comment.id;
        }
      },
      error: () => this.setError('Failed to post comment.')
    });
  }

  pollNotifications() {
    this.taskService.getNotifications().subscribe({
      next: (notifs) => {
        const unread = notifs.filter(n => !n.read_at);
        unread.forEach(n => {
          if (!this.activeToastNotifications().some(t => t.id === n.id)) {
            // Add to active toast list
            this.activeToastNotifications.update(old => [...old, n]);
            // Auto remove toast and mark read in 20s
            setTimeout(() => {
              this.activeToastNotifications.update(old => old.filter(t => t.id !== n.id));
              this.taskService.readNotification(n.id).subscribe();
            }, 20000);
          }
        });
        this.notifications.set(notifs);
      }
    });
  }

  dismissToast(notif: any) {
    this.activeToastNotifications.update(old => old.filter(t => t.id !== notif.id));
    this.taskService.readNotification(notif.id).subscribe();
  }

  startCommentPolling() {
    this.pollSub = setInterval(() => {
      const task = this.selectedTask();
      if (task) {
        this.taskService.getNewComments(this.maxCommentId).subscribe({
          next: (newComments) => {
            const filtered = newComments.filter(c => c.task_id === task.id);
            if (filtered.length > 0) {
              const parsedComments: Comment[] = filtered.map(c => ({
                id: c.id,
                username: c.username,
                role: 'Staff',
                content: c.content,
                timestamp: c.timestamp
              }));
              this.comments.update(old => [...old, ...parsedComments]);
              this.maxCommentId = Math.max(...newComments.map(c => c.id), this.maxCommentId);
            }
          }
        });
      }
      this.pollNotifications();
    }, 4000);
  }

  // File Upload Handlers (including Drag and Drop & Paste)
  onFileSelected(event: any) {
    if (event.target.files && event.target.files.length > 0) {
      this.selectedFile = event.target.files[0];
    }
  }

  uploadFile() {
    const task = this.selectedTask();
    if (!task || !this.selectedFile) return;

    this.uploadFileDirect(this.selectedFile);
  }

  uploadFileDirect(file: File) {
    const task = this.selectedTask();
    if (!task) return;

    this.taskService.uploadDocument(task.id, file).subscribe({
      next: (res) => {
        this.setSuccess('File uploaded successfully.');
        this.selectTask(task);
        this.selectedFile = null;
        const fileInput = document.getElementById('fileUploadInput') as HTMLInputElement;
        if (fileInput) fileInput.value = '';
      },
      error: () => this.setError('Failed to upload file. Size might exceed 20MB limit.')
    });
  }

  deleteFile(fileId: number) {
    const task = this.selectedTask();
    if (!task) return;

    this.taskService.deleteTaskFile(task.id, fileId).subscribe({
      next: () => {
        this.setSuccess('File deleted successfully.');
        this.selectTask(task);
      },
      error: (err) => this.setError(err.error?.error || 'Failed to delete file.')
    });
  }

  // Drag and drop listeners
  onDragOver(event: DragEvent) {
    event.preventDefault();
    this.isDraggingFile = true;
  }

  onDragLeave() {
    this.isDraggingFile = false;
  }

  onDrop(event: DragEvent) {
    event.preventDefault();
    this.isDraggingFile = false;
    if (event.dataTransfer?.files && event.dataTransfer.files.length > 0) {
      const file = event.dataTransfer.files[0];
      this.uploadFileDirect(file);
    }
  }

  // Paste from clipboard listener
  onPaste(event: ClipboardEvent) {
    const items = event.clipboardData?.items;
    if (!items) return;
    for (let i = 0; i < items.length; i++) {
      if (items[i].type.indexOf('image') !== -1) {
        const blob = items[i].getAsFile();
        if (blob) {
          const file = new File([blob], `screenshot_${Date.now()}.png`, { type: blob.type });
          this.uploadFileDirect(file);
        }
      }
    }
  }

  // Create Task
  openCreateTask() {
    this.isCreatingTask.set(true);
    this.isEditingTask.set(false);
    this.selectedTask.set(null);

    const start = new Date();
    const end = new Date(start.getTime() + 4 * 60 * 60 * 1000); // 4 hours later

    this.taskForm.reset({
      name: '',
      start_date: this.formatDateLocal(start),
      end_date: this.formatDateLocal(end),
      assignee_id: this.getAssignableUsers().length > 0 ? this.getAssignableUsers()[0].id : 0,
      parent_id: null,
      notes: '',
      co_assignee_ids: []
    });
  }

  submitCreateTask() {
    if (this.taskForm.invalid) {
      this.taskForm.markAllAsTouched();
      return;
    }

    const val: any = this.taskForm.value;
    
    // Start date check (1 week past limit)
    const start = new Date(val.start_date);
    const now = new Date();
    const oneWeekAgo = new Date(now.getTime() - 7 * 24 * 60 * 60 * 1000);
    if (start < oneWeekAgo) {
      this.setError('Start date cannot be more than 1 week in the past.');
      return;
    }

    const taskPayload = {
      name: val.name!,
      start_date: val.start_date!.replace('T', ' '),
      end_date: val.end_date!.replace('T', ' '),
      assignee_id: Number(val.assignee_id),
      parent_id: val.parent_id ? Number(val.parent_id) : null,
      notes: val.notes || '',
      co_assignee_ids: (val.co_assignee_ids || []).map(Number)
    };

    this.taskService.createTask(taskPayload).subscribe({
      next: (res: any) => {
        this.isCreatingTask.set(false);
        const newTaskId = res.task_id;
        if (newTaskId && this.selectedFilesToUpload.length > 0) {
          this.uploadStagedFilesQueue(newTaskId);
        } else {
          this.setSuccess('Task created successfully.');
          this.loadTasks();
        }
      },
      error: (err) => this.setError(err.error?.error || 'Failed to create task.')
    });
  }

  // Staged Files Selection & Removal
  onCreationFilesSelected(event: any) {
    if (event.target.files && event.target.files.length > 0) {
      for (let i = 0; i < event.target.files.length; i++) {
        this.selectedFilesToUpload.push(event.target.files[i]);
      }
    }
  }

  removeStagedFile(index: number) {
    this.selectedFilesToUpload.splice(index, 1);
  }

  // Upload Queue Engine
  uploadStagedFilesQueue(taskId: number) {
    this.isUploading.set(true);
    this.uploadTotalFiles.set(this.selectedFilesToUpload.length);
    this.uploadCurrentIndex.set(0);
    this.uploadProgress.set(0);
    
    const files = [...this.selectedFilesToUpload];
    this.selectedFilesToUpload = []; // Clear queue
    
    this.uploadNextInQueue(taskId, files, 0);
  }

  private uploadNextInQueue(taskId: number, files: File[], index: number) {
    if (index >= files.length) {
      this.isUploading.set(false);
      this.setSuccess('Task created and all documents uploaded successfully.');
      this.loadTasks();
      return;
    }

    this.uploadCurrentIndex.set(index);
    const file = files[index];
    this.currentFileName.set(file.name);

    const startTime = Date.now();
    this.taskService.uploadDocumentWithProgress(taskId, file).subscribe({
      next: (event: any) => {
        if (event.type === HttpEventType.UploadProgress && event.total) {
          const elapsed = (Date.now() - startTime) / 1000 || 0.001;
          const speedBytes = event.loaded / elapsed;
          const speedMB = speedBytes / (1024 * 1024);
          this.uploadSpeed.set(speedMB.toFixed(2) + ' MB/s');

          const remaining = event.total - event.loaded;
          const etaSecs = remaining / speedBytes;
          this.uploadEta.set(etaSecs > 0 ? Math.ceil(etaSecs) + 's' : '0s');

          const currentProgress = (event.loaded / event.total);
          const totalProgress = ((index + currentProgress) / files.length) * 100;
          this.uploadProgress.set(Math.round(totalProgress));
        } else if (event.type === HttpEventType.Response) {
          this.uploadNextInQueue(taskId, files, index + 1);
        }
      },
      error: (err) => {
        console.error('Queue upload failed for', file.name, err);
        this.uploadNextInQueue(taskId, files, index + 1);
      }
    });
  }

  // Document renaming methods
  startRenameFile(file: any) {
    this.editingFileId.set(file.id);
    this.renameInputText = file.display_name || file.filename.split('_').slice(1).join('_');
  }

  submitRenameFile(file: any) {
    const task = this.selectedTask();
    if (!task || !this.renameInputText.trim()) return;

    this.taskService.renameTaskFile(task.id, file.id, this.renameInputText).subscribe({
      next: (res: any) => {
        this.setSuccess('File renamed successfully.');
        this.editingFileId.set(null);
        this.selectTask(task); // Refresh task details
      },
      error: (err) => this.setError(err.error?.error || 'Failed to rename file.')
    });
  }

  cancelRenameFile() {
    this.editingFileId.set(null);
    this.renameInputText = '';
  }

  // Edit Task
  openEditTask() {
    const task = this.selectedTask();
    if (!task) return;

    this.isEditingTask.set(true);
    this.isCreatingTask.set(false);

    const coIds = task.co_assignees ? task.co_assignees.map((u: any) => u.id) : [];

    this.editForm.patchValue({
      name: task.name,
      start_date: task.start_date,
      end_date: task.end_date,
      notes: task.notes,
      progress: task.progress,
      assignee_id: task.assignee_id,
      parent_id: task.parent_id,
      co_assignee_ids: coIds
    });
  }

  submitEditTask() {
    const task = this.selectedTask();
    if (!task) return;

    if (this.editForm.invalid) {
      this.editForm.markAllAsTouched();
      return;
    }

    const val = this.editForm.value;

    // Start date check (1 week past limit)
    const start = new Date(val.start_date!);
    const now = new Date();
    const oneWeekAgo = new Date(now.getTime() - 7 * 24 * 60 * 60 * 1000);
    if (start < oneWeekAgo) {
      this.setError('Start date cannot be more than 1 week in the past.');
      return;
    }

    const editPayload = {
      name: val.name!,
      start_date: val.start_date!.replace('T', ' '),
      end_date: val.end_date!.replace('T', ' '),
      notes: val.notes || '',
      progress: Number(val.progress),
      assignee_id: Number(val.assignee_id),
      parent_id: val.parent_id ? Number(val.parent_id) : null,
      co_assignee_ids: (val.co_assignee_ids || []).map(Number)
    };

    this.taskService.editTask(task.id, editPayload).subscribe({
      next: () => {
        this.setSuccess('Task updated successfully.');
        this.isEditingTask.set(false);
        this.loadTasks();
        this.selectTask(task);
      },
      error: (err) => this.setError(err.error?.error || 'Failed to update task.')
    });
  }

  // Task Actions
  toggleDone(task: Task) {
    this.taskService.toggleDone(task.id).subscribe({
      next: () => {
        this.loadTasks();
        if (this.selectedTask()?.id === task.id) {
          this.selectTask(task);
        }
      }
    });
  }

  acceptAssignment(task: Task) {
    this.taskService.assignmentAction(task.id, 'accept').subscribe({
      next: () => {
        this.loadTasks();
        if (this.selectedTask()?.id === task.id) {
          this.selectTask(task);
        }
      }
    });
  }

  rejectAssignment(task: Task) {
    this.taskService.assignmentAction(task.id, 'reject').subscribe({
      next: () => {
        this.loadTasks();
        if (this.selectedTask()?.id === task.id) {
          this.selectTask(task);
        }
      }
    });
  }

  confirmDelete(taskId: number) {
    this.showDeleteConfirm.set(taskId);
    this.adminCode = '';
    this.deleteSubtasks = 'no';
  }

  cancelDelete() {
    this.showDeleteConfirm.set(null);
  }

  deleteTask(taskId: number) {
    this.taskService.deleteTask(taskId, this.deleteSubtasks, this.adminCode).subscribe({
      next: () => {
        this.setSuccess('Task deleted successfully.');
        this.showDeleteConfirm.set(null);
        this.selectedTask.set(null);
        this.loadTasks();
      },
      error: (err) => {
        this.setError(err.error?.error || 'Failed to delete task. Invalid security code.');
      }
    });
  }

  restoreTask(task: Task) {
    this.taskService.restoreTask(task.id).subscribe({
      next: () => {
        this.setSuccess('Task restored successfully.');
        this.loadTasks();
      }
    });
  }

  // Admin Panel logic
  loadAdminUsers() {
    this.taskService.adminGetUsers().subscribe({
      next: (res) => {
        this.adminUsers.set(res);
        // Default select first Manager/Admin in selection list
        const managers = res.filter(u => u.role === 'Admin' || u.role === 'Manager');
        if (managers.length > 0) {
          this.selectedManagerId = managers[0].id;
        }
      },
      error: () => this.setError('Failed to load admin user list.')
    });
  }

  getFilteredAdminUsers() {
    const search = this.adminSearchText.toLowerCase().trim();
    if (!search) return this.adminUsers();
    return this.adminUsers().filter(u => 
      u.username.toLowerCase().includes(search) || 
      u.email.toLowerCase().includes(search) || 
      u.role.toLowerCase().includes(search)
    );
  }

  getManagers() {
    return this.adminUsers().filter(u => u.role === 'Admin' || u.role === 'Manager');
  }

  // Check if a user is subordinate to the selected manager
  isSubordinate(userId: number): boolean {
    if (!this.selectedManagerId) return false;
    const user = this.adminUsers().find(u => u.id === userId);
    return user ? user.manager_id === this.selectedManagerId : false;
  }

  toggleSubordinate(userId: number, event: any) {
    if (!this.selectedManagerId) return;
    const checked = event.target.checked;
    
    // Optimistic UI update
    this.adminUsers.update(old => old.map(u => {
      if (u.id === userId) {
        return { ...u, manager_id: checked ? this.selectedManagerId : null };
      }
      return u;
    }));
  }

  saveSubordinates() {
    if (!this.selectedManagerId || !this.adminCodeInput) {
      this.setError('Admin Code and Manager are required.');
      return;
    }

    const subordinateIds = this.adminUsers()
      .filter(u => u.manager_id === this.selectedManagerId && u.id !== this.selectedManagerId)
      .map(u => u.id);

    this.taskService.adminAssignSubordinates(this.selectedManagerId, {
      admin_code: this.adminCodeInput,
      subordinate_ids: subordinateIds
    }).subscribe({
      next: (res) => {
        this.setSuccess(res.message);
        this.adminCodeInput = '';
        this.loadAdminUsers();
      },
      error: (err) => this.setError(err.error?.error || 'Failed to assign subordinates.')
    });
  }

  openPasswordReset(userId: number) {
    this.showPasswordResetModal.set(userId);
    this.adminCodeInput = '';
    this.newPasswordInput = '';
    this.generatedPasswordDisplay.set(null);
  }

  submitPasswordReset() {
    const userId = this.showPasswordResetModal();
    if (!userId || !this.adminCodeInput) return;

    this.taskService.adminResetPassword(userId, {
      admin_code: this.adminCodeInput,
      password: this.newPasswordInput || undefined
    }).subscribe({
      next: (res) => {
        this.setSuccess(res.message);
        if (res.password) {
          // If auto generated, show it to the admin
          this.generatedPasswordDisplay.set(res.password);
        } else {
          this.showPasswordResetModal.set(null);
        }
        this.adminCodeInput = '';
        this.newPasswordInput = '';
      },
      error: (err) => this.setError(err.error?.error || 'Failed to reset password.')
    });
  }

  openUserDelete(userId: number) {
    this.showUserDeleteModal.set(userId);
    this.adminCodeInput = '';
  }

  submitUserDelete() {
    const userId = this.showUserDeleteModal();
    if (!userId || !this.adminCodeInput) return;

    this.taskService.adminDeleteUser(userId, {
      admin_code: this.adminCodeInput
    }).subscribe({
      next: (res) => {
        this.setSuccess(res.message);
        this.showUserDeleteModal.set(null);
        this.loadAdminUsers();
      },
      error: (err) => this.setError(err.error?.error || 'Failed to delete user.')
    });
  }

  // Formatter helpers
  formatChatMessage(content: string): string {
    return content.replace(/@(\w+)/g, '<span class="chat-tag">@$1</span>');
  }

  formatDateLocal(date: Date): string {
    const pad = (num: number) => String(num).padStart(2, '0');
    return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
  }

  logout() {
    this.authService.logout().subscribe({
      next: () => this.router.navigate(['/login'])
    });
  }

  private setError(msg: string) {
    this.errorMessage.set(msg);
    setTimeout(() => this.errorMessage.set(null), 5000);
  }

  private setSuccess(msg: string) {
    this.successMessage.set(msg);
    setTimeout(() => this.successMessage.set(null), 4000);
  }
}
