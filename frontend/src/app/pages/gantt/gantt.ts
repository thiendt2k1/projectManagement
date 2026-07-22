import { Component, inject, signal, OnInit, AfterViewInit, ViewEncapsulation } from '@angular/core';
import { CommonModule } from '@angular/common';
import { Router, RouterLink } from '@angular/router';
import { AuthService } from '../../services/auth.service';
import { TaskService } from '../../services/task.service';

// @ts-ignore
import Gantt from 'frappe-gantt';

@Component({
  selector: 'app-gantt',
  standalone: true,
  imports: [CommonModule, RouterLink],
  templateUrl: './gantt.html',
  styleUrl: './gantt.css',
  encapsulation: ViewEncapsulation.None
})
export class GanttComponent implements OnInit, AfterViewInit {
  readonly authService = inject(AuthService);
  private readonly taskService = inject(TaskService);
  private readonly router = inject(Router);

  readonly viewMode = signal<string>('Day');
  readonly isLightTheme = signal<boolean>(false);
  
  private ganttInstance: any = null;
  private tasksData: any[] = [];

  ngOnInit() {
    if (!this.authService.isLoggedIn()) {
      this.router.navigate(['/login']);
      return;
    }
    
    // Load theme setting
    const savedTheme = localStorage.getItem('theme');
    let isLight = false;
    if (savedTheme) {
      isLight = savedTheme === 'light';
    } else {
      isLight = window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches;
    }
    if (isLight) {
      document.body.classList.add('light-theme');
    } else {
      document.body.classList.remove('light-theme');
    }
    this.isLightTheme.set(isLight);
  }

  ngAfterViewInit() {
    this.loadGanttData();
  }

  loadGanttData() {
    this.taskService.getGanttTasks().subscribe({
      next: (res) => {
        this.tasksData = res.map(t => {
          // Format dependency as comma separated string of IDs
          const deps = t.dependencies ? String(t.dependencies) : "";
          
          return {
            id: String(t.id),
            name: t.name,
            start: t.start.replace(' ', 'T'), // Parseable by Gantt
            end: t.end.replace(' ', 'T'),
            progress: t.progress,
            dependencies: deps,
            custom_class: t.custom_class // 'bar-danger' or 'bar-working'
          };
        });

        this.renderGantt();
      },
      error: () => {
        // Handle error silently
      }
    });
  }

  renderGantt() {
    if (this.tasksData.length === 0) {
      return;
    }

    try {
      // Clear SVG container before rendering to prevent duplication bugs in Angular
      const svgElement = document.getElementById('gantt-svg');
      if (svgElement) {
        svgElement.innerHTML = '';
      }

      this.ganttInstance = new Gantt("#gantt-svg", this.tasksData, {
        view_mode: this.viewMode(),
        language: 'en',
        custom_popup_html: (task: any) => {
          return `
            <div class="gantt-tooltip-content glass-panel" style="padding: 10px; border-radius: 8px;">
              <h5>${task.name}</h5>
              <p style="margin: 2px 0;">📅 Start: ${task.start}</p>
              <p style="margin: 2px 0;">📅 End: ${task.end}</p>
              <p style="margin: 2px 0;">🚀 Progress: ${task.progress}%</p>
            </div>
          `;
        },
        on_click: (task: any) => {
          this.router.navigate(['/dashboard'], { queryParams: { taskId: task.id } });
        }
      });
    } catch (e) {
      console.error("Gantt Render error:", e);
    }
  }

  changeViewMode(mode: string) {
    this.viewMode.set(mode);
    if (this.ganttInstance) {
      this.ganttInstance.change_view_mode(mode);
    } else {
      this.renderGantt();
    }
  }

  toggleTheme() {
    const isLight = document.body.classList.toggle('light-theme');
    this.isLightTheme.set(isLight);
    localStorage.setItem('theme', isLight ? 'light' : 'dark');
  }

  logout() {
    this.authService.logout().subscribe({
      next: () => this.router.navigate(['/login'])
    });
  }
}
