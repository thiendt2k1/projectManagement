import { Injectable, signal } from '@angular/core';

@Injectable({
  providedIn: 'root'
})
export class CsrfService {
  private readonly token = signal<string | null>(null);

  setToken(val: string) {
    this.token.set(val);
    localStorage.setItem('csrf_token', val);
  }

  getToken(): string | null {
    if (!this.token()) {
      const stored = localStorage.getItem('csrf_token');
      if (stored) {
        this.token.set(stored);
      }
    }
    return this.token();
  }

  clearToken() {
    this.token.set(null);
    localStorage.removeItem('csrf_token');
  }
}
