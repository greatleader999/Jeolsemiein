/**
 * Global Enterprise Command Palette (Ctrl+K / Cmd+K) for Jeolsemiein ERP.
 * Searches across all 11 RBAC-filtered ERP domains and triggers deep-links or JeolseAI queries.
 */

export interface ErpDeepLinkAction {
  tab: string;
  subTab?: string;
  entityId?: string;
  label: string;
  subtitle?: string;
  badge?: string;
  badgeTone?: string;
}

export interface GlobalSearchItem {
  id: string;
  domain: string;
  domainLabel: string;
  code: string;
  title: string;
  subtitle: string;
  badge: string;
  badgeTone: string;
  action: ErpDeepLinkAction;
}

export interface CommandPaletteHost {
  apiGet: <T = any>(url: string) => Promise<T>;
  escHtml: (str: any) => string;
  isAppReady: () => boolean;
  getQuickTabs: () => Array<{ id: string; label: string; meta: string }>;
  onNavigate: (action: ErpDeepLinkAction) => void;
  onAskAi: (question: string) => void;
}

type PaletteEntry =
  | { kind: 'record'; item: GlobalSearchItem }
  | { kind: 'tab'; id: string; label: string; meta: string }
  | { kind: 'ai'; question: string };

export class CommandPaletteController {
  private host: CommandPaletteHost;
  private isOpen = false;
  private query = '';
  private entries: PaletteEntry[] = [];
  private activeIdx = 0;
  private debounceTimer: number | null = null;
  private loading = false;
  private reqSeq = 0;

  constructor(host: CommandPaletteHost) {
    this.host = host;
    this.bindGlobalShortcut();
  }

  private bindGlobalShortcut(): void {
    window.addEventListener('keydown', (e: KeyboardEvent) => {
      if (!this.host.isAppReady()) return;
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        if (this.isOpen) this.close();
        else this.open();
        return;
      }
      if (!this.isOpen) return;
      if (e.key === 'Escape') {
        e.preventDefault();
        this.close();
      } else if (e.key === 'ArrowDown') {
        e.preventDefault();
        if (this.entries.length > 0) {
          this.activeIdx = (this.activeIdx + 1) % this.entries.length;
          this.renderList();
        }
      } else if (e.key === 'ArrowUp') {
        e.preventDefault();
        if (this.entries.length > 0) {
          this.activeIdx = (this.activeIdx - 1 + this.entries.length) % this.entries.length;
          this.renderList();
        }
      } else if (e.key === 'Enter') {
        const active = this.entries[this.activeIdx];
        if (active) {
          e.preventDefault();
          this.activateEntry(active);
        }
      }
    });
  }

  public open(initialQuery = ''): void {
    const modal = document.getElementById('cmd-palette-modal');
    if (!modal) return;
    this.isOpen = true;
    this.query = initialQuery;
    this.activeIdx = 0;
    modal.classList.remove('hidden');
    modal.classList.add('flex');

    const inp = document.getElementById('cmd-palette-input') as HTMLInputElement | null;
    if (inp) {
      inp.value = this.query;
      inp.oninput = () => {
        this.query = inp.value;
        this.scheduleFetch();
      };
      setTimeout(() => inp.focus(), 20);
    }
    void this.fetchResults(this.query);
  }

  public close(): void {
    const modal = document.getElementById('cmd-palette-modal');
    if (!modal) return;
    this.isOpen = false;
    modal.classList.add('hidden');
    modal.classList.remove('flex');
  }

  private scheduleFetch(): void {
    if (this.debounceTimer !== null) window.clearTimeout(this.debounceTimer);
    this.debounceTimer = window.setTimeout(() => {
      void this.fetchResults(this.query);
    }, 150);
  }

  private async fetchResults(q: string): Promise<void> {
    const seq = ++this.reqSeq;
    this.loading = true;
    this.renderList();
    let records: GlobalSearchItem[] = [];
    try {
      const res = await this.host.apiGet<{ results: GlobalSearchItem[] }>(
        `/api/search?q=${encodeURIComponent(q.trim())}&limit=16`
      );
      if (seq !== this.reqSeq) return;
      records = res.results || [];
    } catch {
      if (seq !== this.reqSeq) return;
      records = [];
    } finally {
      if (seq === this.reqSeq) this.loading = false;
    }

    const ql = q.trim().toLowerCase();
    const tabMatches = this.host
      .getQuickTabs()
      .filter((t) => !ql || t.label.toLowerCase().includes(ql) || t.meta.toLowerCase().includes(ql) || t.id.includes(ql))
      .slice(0, q.trim() ? 4 : 5);

    const nextEntries: PaletteEntry[] = [
      ...records.map((item) => ({ kind: 'record', item }) as const),
      ...tabMatches.map((t) => ({ kind: 'tab', ...t }) as const),
    ];
    if (q.trim()) {
      nextEntries.push({ kind: 'ai', question: q.trim() });
    }
    this.entries = nextEntries;
    this.activeIdx = 0;
    this.renderList();
  }

  private badgeClasses(tone: string): string {
    if (tone === 'error') return 'bg-[var(--error)]/15 text-[var(--error)]';
    if (tone === 'warning') return 'bg-[var(--warning)]/15 text-[var(--warning)]';
    if (tone === 'success') return 'bg-[var(--success)]/15 text-[var(--success)]';
    return 'bg-[var(--primary)]/15 text-[var(--primary)]';
  }

  private renderList(): void {
    const box = document.getElementById('cmd-palette-results');
    const status = document.getElementById('cmd-palette-status');
    if (!box) return;
    const e = this.host.escHtml;

    if (status) {
      status.textContent = this.loading
        ? '전사 ERP 데이터베이스 검색 중...'
        : `${this.entries.length}개 항목 · ↑↓ 이동 · Enter 실행 · ESC 닫기`;
    }

    if (this.entries.length === 0) {
      box.innerHTML = `<div class="p-6 text-center text-xs text-[var(--muted-foreground)]">${
        this.loading ? '검색 중...' : '일치하는 ERP 문서·품목·거래처가 없습니다.'
      }</div>`;
      return;
    }

    box.innerHTML = this.entries
      .map((entry, idx) => {
        const selected = idx === this.activeIdx;
        const rowCls = `w-full text-left px-3.5 py-2.5 flex items-center justify-between gap-3 rounded-xl border transition-colors ${
          selected
            ? 'bg-[var(--primary)]/12 border-[var(--primary)]'
            : 'bg-transparent border-transparent hover:bg-[var(--content)]'
        }`;

        if (entry.kind === 'record') {
          const it = entry.item;
          return `<button type="button" data-cmd-idx="${idx}" class="${rowCls}">
            <div class="min-w-0">
              <div class="flex items-center gap-2 text-xs">
                <span class="px-1.5 py-0.5 rounded bg-[var(--content)] border border-[var(--border)] text-[10px] font-semibold text-[var(--muted-foreground)] shrink-0">${e(it.domainLabel)}</span>
                <span class="font-mono font-bold text-[var(--primary)] shrink-0">${e(it.code)}</span>
                <span class="font-medium truncate">${e(it.title)}</span>
              </div>
              <div class="text-[11px] text-[var(--muted-foreground)] mt-0.5 truncate">${e(it.subtitle)}</div>
            </div>
            <span class="px-2 py-0.5 rounded text-[10px] font-semibold shrink-0 ${this.badgeClasses(it.badgeTone)}">${e(it.badge)}</span>
          </button>`;
        }

        if (entry.kind === 'tab') {
          return `<button type="button" data-cmd-idx="${idx}" class="${rowCls}">
            <div class="min-w-0">
              <div class="flex items-center gap-2 text-xs">
                <span class="px-1.5 py-0.5 rounded bg-[var(--content)] border border-[var(--border)] text-[10px] font-semibold text-[var(--muted-foreground)]">메뉴 이동</span>
                <span class="font-semibold">${e(entry.label)}</span>
              </div>
              <div class="text-[11px] text-[var(--muted-foreground)] mt-0.5 truncate">${e(entry.meta)}</div>
            </div>
            <span class="text-[11px] text-[var(--primary)] shrink-0">열기 ›</span>
          </button>`;
        }

        return `<button type="button" data-cmd-idx="${idx}" class="${rowCls} border-[var(--primary)]/30 bg-[var(--primary)]/5">
          <div class="min-w-0">
            <div class="flex items-center gap-2 text-xs font-semibold text-[var(--primary)]">
              <span>절세AI에게 "${e(entry.question)}" 통합 분석 질문하기</span>
            </div>
            <div class="text-[11px] text-[var(--muted-foreground)] mt-0.5">전사 ERP·원장·세무 데이터를 교차 분석해 답변합니다</div>
          </div>
          <span class="px-2 py-0.5 rounded bg-[var(--primary)] text-[var(--primary-foreground)] text-[10px] font-semibold shrink-0">질문</span>
        </button>`;
      })
      .join('');

    box.querySelectorAll<HTMLButtonElement>('[data-cmd-idx]').forEach((btn) => {
      btn.onclick = () => {
        const idx = Number(btn.dataset.cmdIdx);
        const entry = this.entries[idx];
        if (entry) this.activateEntry(entry);
      };
    });
  }

  private activateEntry(entry: PaletteEntry): void {
    this.close();
    if (entry.kind === 'record') {
      this.host.onNavigate(entry.item.action);
    } else if (entry.kind === 'tab') {
      this.host.onNavigate({ tab: entry.id, label: entry.label });
    } else {
      this.host.onAskAi(entry.question);
    }
  }
}
