import { Routes } from '@angular/router';
import { LoginComponent } from './pages/login/login';
import { RegisterComponent } from './pages/register/register';
import { DashboardComponent } from './pages/dashboard/dashboard';
import { GanttComponent } from './pages/gantt/gantt';
import { Shell } from './shell/shell';
import { authGuard } from './services/auth.guard';

export const routes: Routes = [
  { path: '', redirectTo: 'dashboard', pathMatch: 'full' },
  { path: 'login', component: LoginComponent },
  { path: 'register', component: RegisterComponent },
  {
    path: '',
    component: Shell,
    canActivate: [authGuard],
    children: [
      { path: 'dashboard', component: DashboardComponent },
      { path: 'gantt', component: GanttComponent },
      { path: 'kanban', loadComponent: () => import('./pages/kanban/kanban').then(m => m.KanbanComponent) },
      { path: 'table', loadComponent: () => import('./pages/table/table').then(m => m.TableComponent) },
      { path: 'kpis', loadComponent: () => import('./pages/kpis/kpis').then(m => m.KpisComponent) },
      { path: 'admin', loadComponent: () => import('./pages/admin/admin').then(m => m.AdminComponent) },
    ],
  },
  { path: '**', redirectTo: 'dashboard' }
];
