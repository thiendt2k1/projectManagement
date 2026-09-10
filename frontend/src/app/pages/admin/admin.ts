import { Component, OnInit, inject, signal } from '@angular/core';
import { OrgService, Department, OrgUser } from '../../services/org.service';

@Component({
  selector: 'app-admin',
  imports: [],
  templateUrl: './admin.html',
  styleUrl: './admin.css',
})
export class AdminComponent implements OnInit {
  readonly org = inject(OrgService);

  readonly users = signal<OrgUser[]>([]);
  readonly isRole = (localStorage.getItem('role') || 'Staff') === 'Admin';

  readonly newUser = signal({ username: '', email: '', password: '', role: 'Staff' });
  readonly newDeptName = signal('');
  readonly newRoomName = signal('');
  readonly roomForDept = signal<number | null>(null);

  readonly editing = signal<number | null>(null);
  readonly editForm = signal<{ role: string; department_id: number | null; room_id: number | null; manager_id: number | null }>({
    role: 'Staff', department_id: null, room_id: null, manager_id: null,
  });
  readonly message = signal('');

  readonly roomsOf = (deptId: number) =>
    this.org.departments().find(d => d.id === deptId)?.rooms ?? [];

  readonly deptName = (id: number | null | undefined) =>
    this.org.departments().find(d => d.id === id)?.name ?? '—';

  readonly roomName = (id: number | null | undefined) => {
    for (const d of this.org.departments()) {
      const room = d.rooms.find(r => r.id === id);
      if (room) return room.name;
    }
    return '—';
  };

  ngOnInit(): void {
    void this.org.loadTree();
    void this.org.loadUsers();
    void this.org.adminUsers().then(u => this.users.set(u));
  }

  async createDepartment(): Promise<void> {
    if (!this.newDeptName().trim()) return;
    await this.org.createDepartment(this.newDeptName().trim());
    this.newDeptName.set('');
    await this.org.loadTree();
    this.flash('Department created');
  }

  async createRoom(): Promise<void> {
    const deptId = this.roomForDept();
    if (!deptId || !this.newRoomName().trim()) return;
    await this.org.createRoom(deptId, this.newRoomName().trim());
    this.newRoomName.set('');
    await this.org.loadTree();
    this.flash('Room created');
  }

  async deleteDepartment(id: number): Promise<void> {
    if (!confirm('Delete this department? Rooms and assignments will be cleared.')) return;
    await this.org.deleteDepartment(id);
    await this.org.loadTree();
    this.flash('Department deleted');
  }

  async deleteRoom(id: number): Promise<void> {
    if (!confirm('Delete this room?')) return;
    await this.org.deleteRoom(id);
    await this.org.loadTree();
    this.flash('Room deleted');
  }

  async setHead(dept: Department, userId: string): Promise<void> {
    await this.org.setHead(dept.id, Number(userId));
    await this.org.loadTree();
    this.flash('Department head updated');
  }

  async setLead(room: { id: number }, userId: string): Promise<void> {
    await this.org.updateRoom(room.id, { lead_user_id: userId ? Number(userId) : null });
    await this.org.loadTree();
    this.flash('Room lead updated');
  }

  async assignUserToDept(event: Event, deptId: number): Promise<void> {
    const select = event.target as HTMLSelectElement;
    const userId = Number(select.value);
    if (!userId) return;
    await this.org.assignUserToDepartment(deptId, userId);
    await this.org.loadTree();
    await this.org.adminUsers().then(u => this.users.set(u));
    select.value = '';
    this.flash('User assigned to department');
  }

  async assignUserToRoom(event: Event, roomId: number): Promise<void> {
    const select = event.target as HTMLSelectElement;
    const userId = Number(select.value);
    if (!userId) return;
    await this.org.assignUserToRoom(roomId, userId);
    await this.org.loadTree();
    await this.org.adminUsers().then(u => this.users.set(u));
    select.value = '';
    this.flash('User assigned to room');
  }

  startEdit(user: OrgUser): void {
    this.editing.set(user.id);
    this.editForm.set({
      role: user.role,
      department_id: user.department_id,
      room_id: user.room_id,
      manager_id: user.manager_id ?? null,
    });
  }

  async saveEdit(user: OrgUser): Promise<void> {
    await this.org.adminUpdateUser(user.id, this.editForm());
    this.editing.set(null);
    await this.org.adminUsers().then(u => this.users.set(u));
    this.flash('User updated');
  }

  async deleteUser(user: OrgUser): Promise<void> {
    const code = prompt('Admin security code to confirm deletion:');
    if (!code) return;
    try {
      await this.org.adminDeleteUser(user.id, code);
      await this.org.adminUsers().then(u => this.users.set(u));
      this.flash('User deleted');
    } catch (e: any) {
      this.flash(e?.error?.error || 'Delete failed');
    }
  }

  async resetPassword(user: OrgUser): Promise<void> {
    const code = prompt('Admin security code:');
    if (!code) return;
    try {
      const res: any = await this.org.adminResetPassword(user.id, { admin_code: code });
      this.flash(res.message || 'Password reset' + (res.password ? ` — new: ${res.password}` : ''));
    } catch (e: any) {
      this.flash(e?.error?.error || 'Reset failed');
    }
  }

  async createUser(): Promise<void> {
    const un = prompt('Username:');
    if (!un) return;
    const email = prompt('Email:');
    const password = prompt('Password (leave empty to cancel):');
    if (!email || !password) return;
    try {
      await this.org.adminCreateUser({ username: un.trim(), email: email.trim(), password, role: 'Staff' });
      await this.org.adminUsers().then(u => this.users.set(u));
      this.flash('User created');
    } catch (e: any) {
      this.flash(e?.error?.error || 'Create failed');
    }
  }

  private flash(msg: string): void {
    this.message.set(msg);
    setTimeout(() => this.message.set(''), 4000);
  }
}
