import { Injectable, inject, signal } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { firstValueFrom } from 'rxjs';

export interface OrgUser {
  id: number;
  username: string;
  email: string;
  role: string;
  department_id: number | null;
  room_id: number | null;
  manager_id?: number | null;
  manager_username?: string | null;
  department_name?: string | null;
  room_name?: string | null;
}

export interface Room {
  id: number;
  name: string;
  department_id: number;
  lead: { id: number; username: string } | null;
  user_count: number;
}

export interface Department {
  id: number;
  name: string;
  head: { id: number; username: string } | null;
  rooms: Room[];
  user_count: number;
}

@Injectable({ providedIn: 'root' })
export class OrgService {
  private readonly http = inject(HttpClient);

  readonly departments = signal<Department[]>([]);
  readonly users = signal<OrgUser[]>([]);

  async loadTree(): Promise<Department[]> {
    const tree = await firstValueFrom(this.http.get<Department[]>('/api/departments'));
    this.departments.set(tree);
    return tree;
  }

  async loadUsers(): Promise<OrgUser[]> {
    const users = await firstValueFrom(this.http.get<OrgUser[]>('/api/users'));
    this.users.set(users);
    return users;
  }

  createDepartment(name: string): Promise<unknown> {
    return firstValueFrom(this.http.post('/api/departments', { name }));
  }

  updateDepartment(id: number, data: { name?: string; head_user_id?: number | null }): Promise<unknown> {
    return firstValueFrom(this.http.put(`/api/departments/${id}`, data));
  }

  deleteDepartment(id: number): Promise<unknown> {
    return firstValueFrom(this.http.delete(`/api/departments/${id}`));
  }

  setHead(deptId: number, userId: number): Promise<unknown> {
    return firstValueFrom(this.http.post(`/api/departments/${deptId}/head`, { user_id: userId }));
  }

  createRoom(deptId: number, name: string): Promise<unknown> {
    return firstValueFrom(this.http.post(`/api/departments/${deptId}/rooms`, { name }));
  }

  updateRoom(id: number, data: { name?: string; lead_user_id?: number | null }): Promise<unknown> {
    return firstValueFrom(this.http.put(`/api/rooms/${id}`, data));
  }

  deleteRoom(id: number): Promise<unknown> {
    return firstValueFrom(this.http.delete(`/api/rooms/${id}`));
  }

  assignUserToRoom(roomId: number, userId: number): Promise<unknown> {
    return firstValueFrom(this.http.post(`/api/rooms/${roomId}/users`, { user_id: userId }));
  }

  assignUserToDepartment(deptId: number, userId: number): Promise<unknown> {
    return firstValueFrom(this.http.post(`/api/departments/${deptId}/users`, { user_id: userId }));
  }

  adminUsers(): Promise<OrgUser[]> {
    return firstValueFrom(this.http.get<OrgUser[]>('/api/admin/users'));
  }

  adminCreateUser(data: { username: string; email: string; password: string; role: string; department_id?: number | null; room_id?: number | null }): Promise<unknown> {
    return firstValueFrom(this.http.post('/api/admin/users', data));
  }

  adminUpdateUser(id: number, data: { role?: string; department_id?: number | null; room_id?: number | null; manager_id?: number | null; email?: string }): Promise<unknown> {
    return firstValueFrom(this.http.put(`/api/admin/users/${id}`, data));
  }

  adminDeleteUser(id: number, adminCode: string): Promise<unknown> {
    return firstValueFrom(this.http.post(`/api/admin/users/${id}/delete`, { admin_code: adminCode }));
  }

  adminResetPassword(id: number, data: { admin_code: string; password?: string }): Promise<any> {
    return firstValueFrom(this.http.post(`/api/admin/users/${id}/reset_password`, data));
  }

  kpi(path: string, params: Record<string, string> = {}): Promise<any> {
    return firstValueFrom(this.http.get(`/api/kpi/${path}`, { params: params as any }));
  }
}
