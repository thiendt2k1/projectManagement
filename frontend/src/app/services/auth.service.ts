import { Injectable, inject, signal } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { tap } from 'rxjs/operators';
import { CsrfService } from './csrf.service';
import { Observable } from 'rxjs';

export interface User {
  id: number;
  username: string;
  role: string;
  email: string;
  google_connected?: boolean;
}

export interface LoginResponse {
  status: string;
  user: User;
  csrf_token: string;
}

@Injectable({
  providedIn: 'root'
})
export class AuthService {
  private readonly http = inject(HttpClient);
  private readonly csrfService = inject(CsrfService);

  readonly currentUser = signal<User | null>(null);

  constructor() {
    const storedUser = localStorage.getItem('current_user');
    if (storedUser) {
      try {
        this.currentUser.set(JSON.parse(storedUser));
      } catch {
        localStorage.removeItem('current_user');
      }
    }
    // Perform async auth check on startup to validate and refresh JWT
    if (localStorage.getItem('jwt_token')) {
      this.checkAuthStatus().subscribe({
        error: () => {}
      });
    }
  }

  private parseJwt(token: string): any {
    try {
      const base64Url = token.split('.')[1];
      const base64 = base64Url.replace(/-/g, '+').replace(/_/g, '/');
      const jsonPayload = decodeURIComponent(atob(base64).split('').map(c => {
        return '%' + ('00' + c.charCodeAt(0).toString(16)).slice(-2);
      }).join(''));
      return JSON.parse(jsonPayload);
    } catch {
      return null;
    }
  }

  isTokenExpired(): boolean {
    const token = localStorage.getItem('jwt_token');
    if (!token) return true;
    const payload = this.parseJwt(token);
    if (!payload || !payload.exp) return true;
    const now = Math.floor(Date.now() / 1000);
    return payload.exp < now;
  }

  checkAuthStatus(): Observable<any> {
    return this.http.get<any>('/api/auth/status').pipe(
      tap(res => {
        if (res.isAuthenticated) {
          this.currentUser.set(res.user);
          localStorage.setItem('current_user', JSON.stringify(res.user));
          if (res.jwt_token) {
            localStorage.setItem('jwt_token', res.jwt_token);
          }
          this.csrfService.setToken(res.csrf_token);
        } else {
          this.clearSession();
        }
      }, () => {
        this.clearSession();
      })
    );
  }

  clearSession() {
    this.currentUser.set(null);
    localStorage.removeItem('current_user');
    localStorage.removeItem('jwt_token');
    this.csrfService.clearToken();
  }

  login(username: string, password: string): Observable<LoginResponse> {
    return this.http.post<LoginResponse>('/login', { username, password }).pipe(
      tap(res => {
        if (res.status === 'success') {
          this.currentUser.set(res.user);
          localStorage.setItem('current_user', JSON.stringify(res.user));
          if ((res as any).jwt_token) {
            localStorage.setItem('jwt_token', (res as any).jwt_token);
          }
          this.csrfService.setToken(res.csrf_token);
        }
      })
    );
  }

  register(username: string, email: string, password: string, admin_code?: string): Observable<any> {
    return this.http.post('/register', { username, email, password, admin_code });
  }

  logout(): Observable<any> {
    return this.http.get('/logout').pipe(
      tap(() => {
        this.clearSession();
      })
    );
  }

  isLoggedIn(): boolean {
    if (this.isTokenExpired()) {
      this.clearSession();
      return false;
    }
    return this.currentUser() !== null;
  }

  isAdmin(): boolean {
    const u = this.currentUser();
    return u?.role === 'Admin';
  }

  isManager(): boolean {
    const u = this.currentUser();
    return u?.role === 'Manager';
  }

  isStaff(): boolean {
    const u = this.currentUser();
    return u?.role === 'Staff';
  }
}

