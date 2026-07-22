import { Injectable, inject } from '@angular/core';
import { HttpClient, HttpParams, HttpRequest, HttpEvent, HttpEventType } from '@angular/common/http';
import { Observable } from 'rxjs';

export interface Task {
  id: number;
  name: string;
  start_date: string;
  end_date: string;
  original_end_date: string;
  status: string;
  progress: number;
  notes: string;
  is_deleted: number;
  assignment_status: string;
  assignee_id: number;
  assignee: string | null;
  co_assignees?: { id: number; username: string }[];
  assigner_id: number;
  parent_id: number | null;
  parent_name: string | null;
  tree_depth?: number;
  files: { id: number; filename: string; display_name?: string; uploader?: string }[];
  uuid?: string;
  created_at?: string | null;
  created_by?: string | null;
  modified_at?: string | null;
  modified_by?: string | null;
}

export interface GanttTask {
  id: string;
  name: string;
  start: string;
  end: string;
  progress: number;
  custom_class: string;
  dependencies: string;
  custom_data: {
    original_deadline: string;
  };
}

export interface Comment {
  id: number;
  username: string;
  role: string;
  content: string;
  timestamp: string;
}

@Injectable({
  providedIn: 'root'
})
export class TaskService {
  private readonly http = inject(HttpClient);

  getTasksList(view: string = 'active'): Observable<Task[]> {
    return this.http.get<Task[]>('/api/tasks/list', {
      params: new HttpParams().set('view', view)
    });
  }

  getGanttTasks(): Observable<GanttTask[]> {
    return this.http.get<GanttTask[]>('/api/tasks');
  }

  getTaskDetails(taskId: number): Observable<any> {
    return this.http.get<any>(`/api/tasks/${taskId}`);
  }

  createTask(taskData: {
    name: string;
    start_date: string;
    end_date: string;
    assignee_id: number;
    parent_id?: number | null;
    notes?: string;
    co_assignee_ids?: number[];
  }): Observable<any> {
    return this.http.post<any>('/create_task', taskData);
  }

  editTask(taskId: number, taskData: {
    name: string;
    start_date: string;
    end_date: string;
    notes?: string;
    progress: number;
    assignee_id?: number;
    parent_id?: number | null;
    co_assignee_ids?: number[];
  }): Observable<any> {
    return this.http.post<any>(`/edit_task/${taskId}`, taskData);
  }

  toggleDone(taskId: number): Observable<any> {
    return this.http.post<any>(`/toggle_done/${taskId}`, {});
  }

  assignmentAction(taskId: number, action: 'accept' | 'reject'): Observable<any> {
    return this.http.post<any>(`/assignment_action/${taskId}/${action}`, {});
  }

  deleteTask(taskId: number, deleteSubtasks: 'yes' | 'no', adminCode?: string): Observable<any> {
    return this.http.post<any>(`/delete_task/${taskId}`, {
      delete_subtasks: deleteSubtasks,
      admin_code: adminCode || ''
    });
  }

  restoreTask(taskId: number): Observable<any> {
    return this.http.post<any>(`/restore_task/${taskId}`, {});
  }

  getComments(taskId: number): Observable<Comment[]> {
    return this.http.get<Comment[]>(`/api/tasks/${taskId}/comments`);
  }

  addComment(taskId: number, content: string): Observable<Comment> {
    return this.http.post<Comment>(`/api/tasks/${taskId}/comments`, { content });
  }

  updateTaskField(taskId: number, field: string, value: any): Observable<any> {
    return this.http.post<any>(`/api/tasks/${taskId}/update_field`, { field, value });
  }

  uploadDocument(taskId: number, file: File): Observable<any> {
    const formData = new FormData();
    formData.append('file', file);
    return this.http.post<any>(`/api/tasks/${taskId}/upload_document`, formData);
  }

  deleteTaskFile(taskId: number, fileId: number): Observable<any> {
    return this.http.post<any>(`/api/tasks/${taskId}/delete_file/${fileId}`, {});
  }

  updateDates(taskId: number, start: string, end: string): Observable<any> {
    return this.http.post<any>('/update_dates', {
      task_id: taskId,
      start: start,
      end: end
    });
  }

  getNewComments(sinceId: number): Observable<any[]> {
    return this.http.get<any[]>('/api/comments/new', {
      params: new HttpParams().set('since_id', sinceId.toString())
    });
  }

  getUsers(): Observable<any[]> {
    return this.http.get<any[]>('/api/users');
  }

  getChatMessages(): Observable<any[]> {
    return this.http.get<any[]>('/api/chat');
  }

  sendChatMessage(content: string): Observable<any> {
    return this.http.post<any>('/api/chat', { content });
  }

  // Notification endpoints
  getNotifications(): Observable<any[]> {
    return this.http.get<any[]>('/api/notifications');
  }

  readNotification(notifId: number): Observable<any> {
    return this.http.post<any>(`/api/notifications/${notifId}/read`, {});
  }

  // Admin user panel endpoints
  adminGetUsers(): Observable<any[]> {
    return this.http.get<any[]>('/api/admin/users');
  }

  adminResetPassword(userId: number, data: { admin_code: string; password?: string }): Observable<any> {
    return this.http.post<any>(`/api/admin/users/${userId}/reset_password`, data);
  }

  adminDeleteUser(userId: number, data: { admin_code: string }): Observable<any> {
    return this.http.post<any>(`/api/admin/users/${userId}/delete`, data);
  }

  adminAssignSubordinates(managerId: number, data: { admin_code: string; subordinate_ids: number[] }): Observable<any> {
    return this.http.post<any>(`/api/admin/users/${managerId}/assign_subordinates`, data);
  }

  syncGoogleCalendar(): Observable<any> {
    return this.http.post<any>('/api/calendar/sync', {});
  }

  disconnectGoogleCalendar(): Observable<any> {
    return this.http.post<any>('/api/auth/google/disconnect', {});
  }

  renameTaskFile(taskId: number, fileId: number, newName: string): Observable<any> {
    return this.http.post<any>(`/api/tasks/${taskId}/rename_file/${fileId}`, { new_name: newName });
  }

  uploadDocumentWithProgress(taskId: number, file: File): Observable<HttpEvent<any>> {
    const formData = new FormData();
    formData.append('file', file);
    const req = new HttpRequest('POST', `/api/tasks/${taskId}/upload_document`, formData, {
      reportProgress: true
    });
    return this.http.request(req);
  }
}
