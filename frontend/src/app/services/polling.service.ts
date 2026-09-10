import { Injectable, OnDestroy } from '@angular/core';

interface PollEntry {
  fn: () => void | Promise<void>;
  intervalMs: number;
  lastRun: number;
}

@Injectable({ providedIn: 'root' })
export class PollingService implements OnDestroy {
  private entries = new Map<string, PollEntry>();
  private timer: ReturnType<typeof setInterval> | null = null;
  private readonly tickMs = 1000;

  register(key: string, fn: () => void | Promise<void>, intervalMs = 5000): void {
    this.entries.set(key, { fn, intervalMs, lastRun: 0 });
    this.ensureTimer();
  }

  unregister(key: string): void {
    this.entries.delete(key);
  }

  private ensureTimer(): void {
    if (this.timer !== null) return;
    this.timer = setInterval(() => this.tick(), this.tickMs);
  }

  private tick(): void {
    if (typeof document !== 'undefined' && document.hidden) return; // pause when tab hidden
    const now = Date.now();
    for (const e of this.entries.values()) {
      if (now - e.lastRun >= e.intervalMs) {
        e.lastRun = now;
        void e.fn();
      }
    }
  }

  ngOnDestroy(): void {
    if (this.timer !== null) clearInterval(this.timer);
  }
}
