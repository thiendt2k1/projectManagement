import { Component, inject } from '@angular/core';
import { RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';

interface NavItem {
  path: string;
  label: string;
  icon: string;
}

@Component({
  selector: 'app-shell',
  imports: [RouterOutlet, RouterLink, RouterLinkActive],
  templateUrl: './shell.html',
  styleUrl: './shell.css',
})
export class Shell {
  readonly navItems: NavItem[] = [
    { path: '/dashboard', label: 'Tasks', icon: '📋' },
    { path: '/table', label: 'Table', icon: '🗂' },
    { path: '/kanban', label: 'Kanban', icon: '📌' },
    { path: '/gantt', label: 'Gantt', icon: '📊' },
    { path: '/kpis', label: 'KPIs', icon: '🎯' },
    { path: '/admin', label: 'Admin', icon: '⚙' },
  ];

  readonly mobileNav: NavItem[] = [
    { path: '/dashboard', label: 'Tasks', icon: '📋' },
    { path: '/table', label: 'Table', icon: '🗂' },
    { path: '/kanban', label: 'Kanban', icon: '📌' },
    { path: '/kpis', label: 'KPIs', icon: '🎯' },
    { path: '/admin', label: 'Admin', icon: '⚙' },
  ];

  readonly username = localStorage.getItem('username') || 'User';

  logout(): void {
    window.location.href = '/logout';
  }
}
