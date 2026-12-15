/**
 * TechMentor-grade Interactive Visual Workflow Studio (Vanilla TS + SVG).
 * Supports palette drag-and-drop onto canvas or edges (splice), box dragging
 * with localStorage persistence + topological auto-layout, port-to-node linking,
 * edge endpoint rewiring, Delete-key removal, Dual List view, and PeoplePicker.
 */

export type StudioNodeType = 'REVIEW' | 'APPROVE' | 'CONSENSUS' | 'CC';
export type StudioCompletion = 'ALL' | 'ANY' | 'QUORUM';

export interface StudioReworkRule {
  after_node_key: string;
  label: string;
}

export interface StudioStep {
  key: string;
  title: string;
  role: string;
  dept: string;
  type: StudioNodeType;
  after: string[];
  sla_hours: number;
  system: 'JEOLSEMIEIN' | 'TECHMENTOR';
  completion: StudioCompletion;
  quorum?: number;
  assignee_ids?: number[];
  when?: string;
  rework?: StudioReworkRule[];
}

export interface StudioBlueprint {
  id: string;
  code: string;
  category: string;
  name: string;
  description: string;
  version: number;
  state: 'DRAFT' | 'PUBLISHED' | 'RETIRED' | string;
  publishedVersionId: string | null;
  definition: {
    nodes: StudioStep[];
    required_documents?: string[];
    layout?: LayoutMap;
  };
  updatedAt?: string;
}

export interface DirectoryUser {
  id: number;
  name: string;
  email: string;
  role: string;
  kind: string;
  avatarColor?: string;
}

export interface Pos {
  x: number;
  y: number;
}

export type LayoutMap = Record<string, Pos>;

export interface Edge {
  from: string;
  to: string;
}

export const BOX = {
  width: 178,
  height: 76,
  columnGap: 72,
  rowGap: 28,
  marginX: 112,
  marginY: 46,
};

const START_WIDTH = 64;
const END_WIDTH = 64;

const NODE_TYPE_META: Record<
  StudioNodeType,
  { label: string; short: string; accent: string; badgeBg: string; badgeText: string }
> = {
  REVIEW: {
    label: '검토',
    short: '검토',
    accent: 'var(--primary)',
    badgeBg: 'rgba(20, 184, 166, 0.14)',
    badgeText: 'var(--primary)',
  },
  APPROVE: {
    label: '승인',
    short: '승인',
    accent: 'var(--success)',
    badgeBg: 'rgba(16, 185, 129, 0.16)',
    badgeText: 'var(--success)',
  },
  CONSENSUS: {
    label: '합의',
    short: '합의',
    accent: 'var(--warning)',
    badgeBg: 'rgba(245, 158, 11, 0.16)',
    badgeText: 'var(--warning)',
  },
  CC: {
    label: '참조(CC)',
    short: '참조',
    accent: '#64748b',
    badgeBg: 'rgba(100, 116, 139, 0.18)',
    badgeText: 'var(--muted-foreground)',
  },
};

const DEPT_OPTIONS = ['공통', '영업', '설계', '생산', '자재', '품질', '구매', 'AS', '경영'];

// ==================== Pure Graph Math (TechMentor workflowGraph parity) ====================

export function edgesOf(steps: StudioStep[]): Edge[] {
  const out: Edge[] = [];
  for (const s of steps) {
    for (const p of s.after || []) {
      out.push({ from: p, to: s.key });
    }
  }
  return out;
}

export function autoLayout(steps: StudioStep[]): LayoutMap {
  const map = new Map(steps.map((s) => [s.key, s]));
  const level = new Map<string, number>();

  const computeLevel = (key: string, stack = new Set<string>()): number => {
    if (level.has(key)) return level.get(key)!;
    if (stack.has(key)) return 0;
    const step = map.get(key);
    if (!step || !step.after.length) {
      level.set(key, 0);
      return 0;
    }
    stack.add(key);
    let maxP = 0;
    for (const p of step.after) {
      if (map.has(p)) {
        maxP = Math.max(maxP, computeLevel(p, stack) + 1);
      }
    }
    stack.delete(key);
    level.set(key, maxP);
    return maxP;
  };

  for (const s of steps) computeLevel(s.key);

  const byCol = new Map<number, StudioStep[]>();
  for (const s of steps) {
    const col = level.get(s.key) || 0;
    const arr = byCol.get(col) || [];
    arr.push(s);
    byCol.set(col, arr);
  }

  const maxRows = Math.max(1, ...Array.from(byCol.values()).map((a) => a.length));
  const totalHeight = Math.max(260, maxRows * (BOX.height + BOX.rowGap) + BOX.marginY * 2);

  const layout: LayoutMap = {};
  for (const [col, arr] of byCol.entries()) {
    const colH = arr.length * BOX.height + Math.max(0, arr.length - 1) * BOX.rowGap;
    const startY = Math.max(BOX.marginY, (totalHeight - colH) / 2);
    arr.forEach((s, idx) => {
      layout[s.key] = {
        x: BOX.marginX + col * (BOX.width + BOX.columnGap),
        y: startY + idx * (BOX.height + BOX.rowGap),
      };
    });
  }
  return layout;
}

export function placed(
  steps: StudioStep[],
  saved: LayoutMap
): { pos: LayoutMap; w: number; h: number; start: Pos; end: Pos } {
  const auto = autoLayout(steps);
  const pos: LayoutMap = {};
  let maxX = BOX.marginX + BOX.width;
  let maxY = 260;

  for (const s of steps) {
    const p = saved[s.key] || auto[s.key] || { x: BOX.marginX, y: BOX.marginY };
    const x = Math.max(88, Math.round(p.x));
    const y = Math.max(28, Math.round(p.y));
    pos[s.key] = { x, y };
    maxX = Math.max(maxX, x + BOX.width);
    maxY = Math.max(maxY, y + BOX.height + 54);
  }

  const reworkExtra = steps.some((s) => (s.rework || []).length > 0) ? 56 : 16;
  const h = Math.max(290, maxY + reworkExtra);
  const centerY = Math.round(h / 2 - 18);
  const w = Math.max(660, maxX + 124);

  return {
    pos,
    w,
    h,
    start: { x: 16, y: centerY },
    end: { x: maxX + 46, y: centerY },
  };
}

export function freeSpot(steps: StudioStep[], pos: LayoutMap): Pos {
  if (!steps.length) return { x: BOX.marginX, y: BOX.marginY };
  let rightMost = BOX.marginX;
  let sumY = 0;
  for (const s of steps) {
    const p = pos[s.key];
    if (p) {
      rightMost = Math.max(rightMost, p.x);
      sumY += p.y;
    }
  }
  const avgY = Math.round(sumY / steps.length);
  const candidate = { x: rightMost + BOX.width + BOX.columnGap, y: Math.max(BOX.marginY, avgY) };
  const collides = (c: Pos) =>
    Object.values(pos).some(
      (p) => Math.abs(p.x - c.x) < BOX.width - 12 && Math.abs(p.y - c.y) < BOX.height - 10
    );
  let attempt = 0;
  while (collides(candidate) && attempt < 12) {
    candidate.y += BOX.height + BOX.rowGap;
    attempt++;
  }
  return candidate;
}

export function reaches(steps: StudioStep[], fromKey: string, toKey: string): boolean {
  if (fromKey === toKey) return true;
  const children = new Map<string, string[]>();
  for (const s of steps) {
    for (const p of s.after) {
      const list = children.get(p) || [];
      list.push(s.key);
      children.set(p, list);
    }
  }
  const visited = new Set<string>();
  const queue = [fromKey];
  while (queue.length) {
    const cur = queue.shift()!;
    if (cur === toKey) return true;
    for (const nxt of children.get(cur) || []) {
      if (!visited.has(nxt)) {
        visited.add(nxt);
        queue.push(nxt);
      }
    }
  }
  return false;
}

export function connect(
  steps: StudioStep[],
  fromKey: string,
  toKey: string
): { steps: StudioStep[]; error?: string } {
  if (fromKey === toKey) return { steps, error: '자기 자신과 연결할 수 없습니다.' };
  const target = steps.find((s) => s.key === toKey);
  if (!target) return { steps, error: '대상 노드를 찾을 수 없습니다.' };
  if (target.after.includes(fromKey)) return { steps, error: '이미 연결된 경로입니다.' };
  if (reaches(steps, toKey, fromKey)) {
    return { steps, error: '순환 참조(Cycle)가 발생하므로 연결할 수 없습니다.' };
  }
  return {
    steps: steps.map((s) => (s.key === toKey ? { ...s, after: [...s.after, fromKey] } : s)),
  };
}

export function disconnect(steps: StudioStep[], fromKey: string, toKey: string): StudioStep[] {
  return steps.map((s) =>
    s.key === toKey ? { ...s, after: s.after.filter((k) => k !== fromKey) } : s
  );
}

export function reconnect(
  steps: StudioStep[],
  oldEdge: Edge,
  newFrom: string,
  newTo: string
): { steps: StudioStep[]; error?: string } {
  const withoutOld = disconnect(steps, oldEdge.from, oldEdge.to);
  return connect(withoutOld, newFrom, newTo);
}

export function insertStep(
  steps: StudioStep[],
  layout: LayoutMap,
  step: StudioStep,
  ontoEdge: Edge | null,
  dropPos?: Pos
): { steps: StudioStep[]; layout: LayoutMap } {
  const nextLayout: LayoutMap = { ...layout };
  let nextSteps: StudioStep[];

  if (ontoEdge) {
    const pFrom = nextLayout[ontoEdge.from];
    const pTo = nextLayout[ontoEdge.to];
    if (pFrom && pTo) {
      nextLayout[step.key] = {
        x: Math.round((pFrom.x + pTo.x) / 2),
        y: Math.round((pFrom.y + pTo.y) / 2),
      };
    } else if (dropPos) {
      nextLayout[step.key] = dropPos;
    }
    const inserted: StudioStep = { ...step, after: [ontoEdge.from] };
    nextSteps = steps.map((s) => {
      if (s.key !== ontoEdge.to) return s;
      const replaced = s.after.map((k) => (k === ontoEdge.from ? inserted.key : k));
      return { ...s, after: Array.from(new Set(replaced)) };
    });
    const toIdx = nextSteps.findIndex((s) => s.key === ontoEdge.to);
    if (toIdx >= 0) nextSteps.splice(toIdx, 0, inserted);
    else nextSteps.push(inserted);
  } else {
    const curPlaced = placed(steps, nextLayout).pos;
    nextLayout[step.key] = dropPos || freeSpot(steps, curPlaced);
    const terminals = steps.filter(
      (s) => !steps.some((other) => other.after.includes(s.key)) && s.type !== 'CC'
    );
    const defaultAfter = terminals.length === 1 ? [terminals[0].key] : [];
    const inserted: StudioStep = {
      ...step,
      after: step.after.length ? step.after : defaultAfter,
    };
    nextSteps = [...steps, inserted];
  }
  return { steps: nextSteps, layout: nextLayout };
}

export function removeStep(
  steps: StudioStep[],
  layout: LayoutMap,
  key: string
): { steps: StudioStep[]; layout: LayoutMap; error?: string } {
  if (steps.length <= 1) {
    return { steps, layout, error: '최소 1개 이상의 노드가 필요합니다.' };
  }
  const target = steps.find((s) => s.key === key);
  if (!target) return { steps, layout };
  const parents = target.after || [];
  const nextSteps = steps
    .filter((s) => s.key !== key)
    .map((s) => {
      let nextAfter = s.after;
      if (s.after.includes(key)) {
        const stitched: string[] = [];
        for (const dep of s.after) {
          if (dep === key) {
            for (const p of parents) {
              if (p !== s.key && !stitched.includes(p)) stitched.push(p);
            }
          } else if (!stitched.includes(dep)) {
            stitched.push(dep);
          }
        }
        nextAfter = stitched;
      }
      const nextRework = (s.rework || []).filter((r) => r.after_node_key !== key);
      return {
        ...s,
        after: nextAfter,
        rework: nextRework.length ? nextRework : undefined,
      };
    });

  const nextLayout = { ...layout };
  delete nextLayout[key];
  return { steps: nextSteps, layout: nextLayout };
}

export function newStep(steps: StudioStep[], kind: StudioNodeType): StudioStep {
  const used = new Set(steps.map((s) => s.key));
  const prefix = kind === 'APPROVE' ? 'approve' : kind === 'CONSENSUS' ? 'consensus' : kind === 'CC' ? 'cc' : 'review';
  let idx = steps.length + 1;
  let key = `${prefix}_${idx}`;
  while (used.has(key)) {
    idx++;
    key = `${prefix}_${idx}`;
  }
  const meta = NODE_TYPE_META[kind];
  return {
    key,
    title: `${meta.label} ${idx}`,
    role: kind === 'APPROVE' ? '최종 승인자' : `${meta.label} 담당`,
    dept: kind === 'APPROVE' ? '경영' : '공통',
    type: kind,
    after: [],
    sla_hours: kind === 'APPROVE' ? 12 : 24,
    system: 'JEOLSEMIEIN',
    completion: 'ALL',
  };
}

// ==================== Geometry Helpers ====================

function distToSegment(p: Pos, a: Pos, b: Pos): number {
  const dx = b.x - a.x;
  const dy = b.y - a.y;
  const lenSq = dx * dx + dy * dy;
  if (lenSq === 0) return Math.hypot(p.x - a.x, p.y - a.y);
  const t = Math.max(0, Math.min(1, ((p.x - a.x) * dx + (p.y - a.y) * dy) / lenSq));
  const projX = a.x + t * dx;
  const projY = a.y + t * dy;
  return Math.hypot(p.x - projX, p.y - projY);
}

function edgeAt(edges: Edge[], pos: LayoutMap, pt: Pos): Edge | null {
  let best: Edge | null = null;
  let bestDist = 30;
  for (const e of edges) {
    const p1 = pos[e.from];
    const p2 = pos[e.to];
    if (!p1 || !p2) continue;
    const a = { x: p1.x + BOX.width, y: p1.y + BOX.height / 2 };
    const b = { x: p2.x, y: p2.y + BOX.height / 2 };
    const d = distToSegment(pt, a, b);
    if (d < bestDist) {
      bestDist = d;
      best = e;
    }
  }
  return best;
}

function bezierPath(a: Pos, b: Pos): string {
  const dx = Math.max(36, Math.abs(b.x - a.x) * 0.48);
  return `M ${a.x} ${a.y} C ${a.x + dx} ${a.y}, ${b.x - dx} ${b.y}, ${b.x} ${b.y}`;
}

function normalizeStep(raw: any, idx: number): StudioStep {
  const typeRaw = String(raw?.type || 'REVIEW').toUpperCase();
  const type: StudioNodeType =
    typeRaw === 'APPROVE' || typeRaw === 'CONSENSUS' || typeRaw === 'CC' ? typeRaw : 'REVIEW';
  const compRaw = String(raw?.completion || 'ALL').toUpperCase();
  const completion: StudioCompletion =
    compRaw === 'ANY' || compRaw === 'QUORUM' ? compRaw : 'ALL';
  return {
    key: String(raw?.key || `step_${idx + 1}`),
    title: String(raw?.title || `단계 ${idx + 1}`),
    role: String(raw?.role || ''),
    dept: String(raw?.dept || '공통'),
    type,
    after: Array.isArray(raw?.after) ? raw.after.map(String) : [],
    sla_hours: Number(raw?.sla_hours || 24),
    system: String(raw?.system || 'JEOLSEMIEIN').toUpperCase() === 'TECHMENTOR' ? 'TECHMENTOR' : 'JEOLSEMIEIN',
    completion,
    quorum: raw?.quorum ? Number(raw.quorum) : undefined,
    assignee_ids: Array.isArray(raw?.assignee_ids)
      ? raw.assignee_ids.map(Number).filter((x: number) => Number.isFinite(x) && x > 0)
      : [],
    when: raw?.when ? String(raw.when) : '',
    rework: Array.isArray(raw?.rework)
      ? raw.rework.map((r: any) => ({
          after_node_key: String(r?.after_node_key || ''),
          label: String(r?.label || '반려 회송'),
        }))
      : [],
  };
}

// ==================== Studio Controller Class ====================

export interface StudioHostBridge {
  apiFetch: <T = any>(path: string, init?: RequestInit) => Promise<T>;
  escHtml: (str: any) => string;
  showToast: (msg: string, isError?: boolean) => void;
  onBlueprintsChanged: () => Promise<void>;
}

interface PointerInteraction {
  mode: 'move' | 'link' | 'rewire';
  nodeKey?: string;
  offsetX?: number;
  offsetY?: number;
  startPt?: Pos;
  moved?: boolean;
  fromKey?: string;
  rewireEnd?: 'from' | 'to';
  oldEdge?: Edge;
  curPt: Pos;
  hoverNodeKey: string | null;
}

export class WorkflowStudioController {
  private host: StudioHostBridge;
  private blueprints: StudioBlueprint[] = [];
  private directory: DirectoryUser[] = [];
  private activeId = '';
  private steps: StudioStep[] = [];
  private reqDocs: string[] = [];
  private bpName = '';
  private bpDesc = '';
  private bpCategory = 'ERP';
  private layout: LayoutMap = {};
  private dirty = false;
  private viewMode: 'diagram' | 'list' = 'diagram';
  private selectedKey: string | null = null;
  private selectedEdge: Edge | null = null;
  private dragHoverEdge: Edge | null = null;
  private paletteDragKind: StudioNodeType | null = null;
  private peopleFilter = '';
  private showNewModal = false;
  private pointerOp: PointerInteraction | null = null;
  private keyListenerBound = false;

  constructor(host: StudioHostBridge) {
    this.host = host;
  }

  public async mount(preferredBpIdOrCode?: string): Promise<void> {
    this.bindKeyboardDelete();
    try {
      const [bpRes, dirRes] = await Promise.all([
        this.host.apiFetch<{ blueprints: StudioBlueprint[] }>('/workflow/blueprints'),
        this.host.apiFetch<{ users: DirectoryUser[] }>('/workflow/directory'),
      ]);
      this.blueprints = bpRes.blueprints || [];
      this.directory = dirRes.users || [];

      if (preferredBpIdOrCode) {
        const hit = this.blueprints.find(
          (b) => b.id === preferredBpIdOrCode || b.code === preferredBpIdOrCode
        );
        if (hit) this.loadBlueprint(hit);
      } else if (!this.activeId && this.blueprints.length > 0) {
        this.loadBlueprint(this.blueprints[0]);
      } else if (this.activeId) {
        const current = this.blueprints.find((b) => b.id === this.activeId);
        if (current && !this.dirty) this.loadBlueprint(current);
      }
      this.render();
    } catch (err: any) {
      this.host.showToast(err?.message || '워크플로우 스튜디오 데이터를 불러오지 못했습니다.', true);
    }
  }

  private layoutStorageKey(wfId: string): string {
    return `jeolsemiein_wf_studio_layout_${wfId}`;
  }

  private loadSavedLayout(wfId: string, defLayout?: LayoutMap): LayoutMap {
    try {
      const raw = localStorage.getItem(this.layoutStorageKey(wfId));
      if (raw) {
        const parsed = JSON.parse(raw);
        if (parsed && typeof parsed === 'object') return parsed;
      }
    } catch {
      // ignore storage failure
    }
    return defLayout ? { ...defLayout } : {};
  }

  private persistLayout(wfId: string, layout: LayoutMap): void {
    try {
      localStorage.setItem(this.layoutStorageKey(wfId), JSON.stringify(layout));
    } catch {
      // ignore storage failure
    }
  }

  private loadBlueprint(bp: StudioBlueprint): void {
    this.activeId = bp.id;
    this.bpName = bp.name;
    this.bpDesc = bp.description || '';
    this.bpCategory = bp.category || 'ERP';
    const rawNodes = bp.definition?.nodes || [];
    this.steps = rawNodes.map((n, i) => normalizeStep(n, i));
    this.reqDocs = [...(bp.definition?.required_documents || [])];
    this.layout = this.loadSavedLayout(bp.id, bp.definition?.layout);
    this.selectedKey = this.steps[0]?.key || null;
    this.selectedEdge = null;
    this.dirty = false;
  }

  private activeBlueprint(): StudioBlueprint | undefined {
    return this.blueprints.find((b) => b.id === this.activeId);
  }

  private isReadOnly(): boolean {
    return this.activeBlueprint()?.state === 'RETIRED';
  }

  private bindKeyboardDelete(): void {
    if (this.keyListenerBound) return;
    this.keyListenerBound = true;
    window.addEventListener('keydown', (e: KeyboardEvent) => {
      const studioEl = document.getElementById('wf-view-STUDIO');
      if (!studioEl || studioEl.classList.contains('hidden')) return;
      if (this.isReadOnly()) return;
      const tag = (e.target as HTMLElement | null)?.tagName || '';
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;
      if (e.key !== 'Delete' && e.key !== 'Backspace') return;

      if (this.selectedEdge) {
        e.preventDefault();
        this.steps = disconnect(this.steps, this.selectedEdge.from, this.selectedEdge.to);
        this.selectedEdge = null;
        this.dirty = true;
        this.render();
      } else if (this.selectedKey) {
        e.preventDefault();
        this.deleteStepByKey(this.selectedKey);
      }
    });
  }

  private deleteStepByKey(key: string): void {
    const res = removeStep(this.steps, this.layout, key);
    if (res.error) {
      this.host.showToast(res.error, true);
      return;
    }
    this.steps = res.steps;
    this.layout = res.layout;
    if (this.activeId) this.persistLayout(this.activeId, this.layout);
    if (this.selectedKey === key) this.selectedKey = this.steps[0]?.key || null;
    this.dirty = true;
    this.render();
  }

  public render(): void {
    const root = document.getElementById('wf-studio-root');
    if (!root) return;
    const e = this.host.escHtml;
    const bp = this.activeBlueprint();
    const ro = this.isReadOnly();

    const catalogHtml = this.blueprints
      .map((item) => {
        const active = item.id === this.activeId;
        const badgeCls =
          item.state === 'PUBLISHED'
            ? 'bg-[var(--success)]/15 text-[var(--success)]'
            : item.state === 'RETIRED'
              ? 'bg-[var(--muted)] text-[var(--muted-foreground)]'
              : 'bg-[var(--warning)]/15 text-[var(--warning)]';
        return `<button type="button" data-studio-select="${e(item.id)}" class="w-full text-left p-2.5 rounded-lg border transition-colors ${
          active
            ? 'bg-[var(--primary)]/12 border-[var(--primary)]'
            : 'bg-[var(--card)] border-[var(--card-border)] hover:border-[var(--primary)]/50'
        }">
          <div class="flex items-center justify-between gap-1.5">
            <span class="font-mono text-[11px] font-bold">${e(item.code)}</span>
            <span class="px-1.5 py-0.5 rounded text-[10px] font-semibold ${badgeCls}">v${item.version} · ${e(item.state)}</span>
          </div>
          <div class="text-xs font-medium mt-1 truncate">${e(item.name)}</div>
          <div class="text-[11px] text-[var(--muted-foreground)] mt-0.5">${(item.definition?.nodes || []).length}개 노드</div>
        </button>`;
      })
      .join('');

    const newBpModalHtml = this.showNewModal
      ? `<div class="p-3.5 rounded-xl bg-[var(--card)] border border-[var(--primary)] space-y-2.5 text-xs mb-3">
          <div class="flex items-center justify-between">
            <span class="font-semibold">새 워크플로우 블루프린트 생성</span>
            <button type="button" id="wf-studio-new-cancel" class="text-[var(--muted-foreground)] hover:text-[var(--foreground)]">닫기</button>
          </div>
          <div class="grid grid-cols-1 md:grid-cols-3 gap-2">
            <input id="wf-studio-new-code" type="text" placeholder="코드 (예: RND-01)" class="px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)] font-mono uppercase" />
            <input id="wf-studio-new-cat" type="text" value="ERP" placeholder="카테고리 (ENG/SAL/PUR)" class="px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)] uppercase" />
            <input id="wf-studio-new-name" type="text" placeholder="프로세스 명칭" class="px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]" />
          </div>
          <div class="flex justify-end gap-2">
            <button type="button" id="wf-studio-new-submit" class="btn-primary h-7 px-3 rounded-lg font-semibold">초안 생성</button>
          </div>
        </div>`
      : '';

    const topBarHtml = bp
      ? `<div class="p-3.5 rounded-xl bg-[var(--card)] border border-[var(--card-border)] space-y-3">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <div class="flex flex-wrap items-center gap-2 min-w-0 flex-1">
              <span class="font-mono text-xs font-bold px-2 py-1 rounded bg-[var(--content)] border border-[var(--border)]">${e(bp.code)}</span>
              <input id="wf-studio-bp-name" type="text" value="${e(this.bpName)}" ${ro ? 'disabled' : ''} class="flex-1 min-w-[200px] px-2.5 py-1 rounded-lg bg-[var(--content)] border border-[var(--border)] text-sm font-semibold" />
              <span class="px-2 py-0.5 rounded text-[11px] font-semibold ${
                bp.state === 'PUBLISHED'
                  ? 'bg-[var(--success)]/15 text-[var(--success)]'
                  : bp.state === 'RETIRED'
                    ? 'bg-[var(--muted)] text-[var(--muted-foreground)]'
                    : 'bg-[var(--warning)]/15 text-[var(--warning)]'
              }">v${bp.version} · ${e(bp.state)}${this.dirty ? ' (미저장)' : ''}</span>
            </div>
            <div class="flex flex-wrap items-center gap-1.5 text-xs">
              <div class="inline-flex rounded-lg border border-[var(--border)] overflow-hidden">
                <button type="button" id="wf-studio-mode-diagram" class="px-2.5 h-7 font-medium ${this.viewMode === 'diagram' ? 'bg-[var(--primary)] text-white' : 'bg-[var(--content)] text-[var(--muted-foreground)]'}">다이어그램</button>
                <button type="button" id="wf-studio-mode-list" class="px-2.5 h-7 font-medium ${this.viewMode === 'list' ? 'bg-[var(--primary)] text-white' : 'bg-[var(--content)] text-[var(--muted-foreground)]'}">목록 순서</button>
              </div>
              <button type="button" id="wf-studio-auto-layout" class="btn-secondary h-7 px-2.5 rounded-lg" ${ro ? 'disabled' : ''}>자동 정렬</button>
              <button type="button" id="wf-studio-save-draft" class="btn-secondary h-7 px-2.5 rounded-lg font-medium" ${ro ? 'disabled' : ''}>초안 저장</button>
              <button type="button" id="wf-studio-publish" class="btn-primary h-7 px-3 rounded-lg font-semibold" ${ro ? 'disabled' : ''}>게시 (Publish)</button>
              ${
                bp.state !== 'RETIRED'
                  ? `<button type="button" id="wf-studio-retire" class="btn-secondary h-7 px-2.5 rounded-lg text-[var(--warning)]">종료</button>`
                  : ''
              }
              <button type="button" id="wf-studio-delete" class="btn-secondary h-7 px-2.5 rounded-lg text-[var(--error)]">삭제</button>
            </div>
          </div>
          <input id="wf-studio-bp-desc" type="text" value="${e(this.bpDesc)}" placeholder="프로세스 설명 입력..." ${ro ? 'disabled' : ''} class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)] text-xs text-[var(--muted-foreground)]" />
        </div>`
      : '';

    const paletteHtml = !ro
      ? `<div class="flex flex-wrap items-center justify-between gap-2 px-3 py-2 rounded-xl bg-[var(--content)]/60 border border-[var(--card-border)] text-xs">
          <div class="flex flex-wrap items-center gap-1.5">
            <span class="font-semibold text-[var(--muted-foreground)] mr-1">노드 팔레트 (드래그 또는 클릭):</span>
            ${(['REVIEW', 'APPROVE', 'CONSENSUS', 'CC'] as StudioNodeType[])
              .map((kind) => {
                const m = NODE_TYPE_META[kind];
                return `<button type="button" draggable="true" data-palette-kind="${kind}" class="wf-studio-palette-chip px-2.5 py-1 rounded-lg border border-[var(--border)] bg-[var(--card)] hover:border-[var(--primary)] font-medium cursor-grab active:cursor-grabbing flex items-center gap-1.5" style="color:${m.badgeText}">
                  <span class="w-2 h-2 rounded-full" style="background:${m.accent}"></span>${m.label}
                </button>`;
              })
              .join('')}
          </div>
          <span class="text-[11px] text-[var(--muted-foreground)]">선(화살표) 위 드롭=중간삽입 · 우측 원(●) 드래그=연결 · 선 클릭 후 끝점 드래그=재배선 · Delete=삭제</span>
        </div>`
      : `<div class="px-3 py-2 rounded-xl bg-[var(--warning)]/10 border border-[var(--warning)]/30 text-xs text-[var(--warning)]">이 블루프린트는 종료(RETIRED) 상태라 읽기 전용으로 표시됩니다.</div>`;

    const canvasAreaHtml =
      this.viewMode === 'diagram' ? this.renderDiagramHtml() : this.renderListViewHtml();

    const inspectorHtml = this.renderInspectorHtml();

    root.innerHTML = `<div class="grid grid-cols-1 xl:grid-cols-12 gap-4 items-start">
      <aside class="xl:col-span-3 space-y-2.5 p-3 rounded-xl bg-[var(--card)] border border-[var(--card-border)]">
        <div class="flex items-center justify-between gap-2">
          <div class="text-xs font-semibold">워크플로우 블루프린트</div>
          <button type="button" id="wf-studio-open-new" class="btn-primary h-7 px-2.5 rounded-lg text-xs font-medium">+ 신규 작성</button>
        </div>
        <div class="space-y-1.5 max-h-[560px] overflow-y-auto pr-1">${catalogHtml || '<div class="text-xs text-[var(--muted-foreground)] py-4 text-center">등록된 블루프린트가 없습니다.</div>'}</div>
      </aside>
      <div class="xl:col-span-9 space-y-3">
        ${newBpModalHtml}
        ${topBarHtml}
        ${bp ? paletteHtml : ''}
        ${
          bp
            ? `<div class="grid grid-cols-1 lg:grid-cols-12 gap-3 items-start">
                <div class="lg:col-span-8 min-w-0">${canvasAreaHtml}</div>
                <div class="lg:col-span-4 min-w-0">${inspectorHtml}</div>
              </div>`
            : ''
        }
      </div>
    </div>`;

    this.wireDomEvents();
  }

  private renderDiagramHtml(): string {
    const e = this.host.escHtml;
    const { pos, w, h, start, end } = placed(this.steps, this.layout);
    const edges = edgesOf(this.steps);
    const ro = this.isReadOnly();
    const roots = this.steps.filter((s) => s.after.length === 0);
    const terminals = this.steps.filter(
      (s) => !this.steps.some((o) => o.after.includes(s.key)) && s.type !== 'CC'
    );
    const dirMap = new Map(this.directory.map((u) => [u.id, u]));

    const rootPaths = roots
      .map((s) => {
        const p = pos[s.key];
        if (!p) return '';
        const d = bezierPath({ x: start.x + START_WIDTH, y: start.y + 18 }, { x: p.x, y: p.y + BOX.height / 2 });
        return `<path d="${d}" fill="none" stroke="var(--muted-foreground)" stroke-width="1.5" stroke-dasharray="4 3" opacity="0.55" marker-end="url(#wf-st-arrow)" />`;
      })
      .join('');

    const endPaths = terminals
      .map((s) => {
        const p = pos[s.key];
        if (!p) return '';
        const d = bezierPath({ x: p.x + BOX.width, y: p.y + BOX.height / 2 }, { x: end.x, y: end.y + 18 });
        return `<path d="${d}" fill="none" stroke="var(--muted-foreground)" stroke-width="1.5" stroke-dasharray="4 3" opacity="0.55" marker-end="url(#wf-st-arrow)" />`;
      })
      .join('');

    const edgePaths = edges
      .map((edge) => {
        const p1 = pos[edge.from];
        const p2 = pos[edge.to];
        if (!p1 || !p2) return '';
        const a = { x: p1.x + BOX.width, y: p1.y + BOX.height / 2 };
        const b = { x: p2.x, y: p2.y + BOX.height / 2 };
        const d = bezierPath(a, b);
        const isSelected =
          this.selectedEdge &&
          this.selectedEdge.from === edge.from &&
          this.selectedEdge.to === edge.to;
        const isDragHover =
          this.dragHoverEdge &&
          this.dragHoverEdge.from === edge.from &&
          this.dragHoverEdge.to === edge.to;

        const stroke = isDragHover
          ? 'var(--primary)'
          : isSelected
            ? 'var(--warning)'
            : 'var(--muted-foreground)';
        const width = isDragHover ? 4 : isSelected ? 3 : 2;
        const handles =
          isSelected && !ro
            ? `<circle data-rewire-end="from" data-edge-from="${e(edge.from)}" data-edge-to="${e(edge.to)}" cx="${a.x}" cy="${a.y}" r="6.5" fill="var(--warning)" stroke="var(--card)" stroke-width="2" class="cursor-grab" />
               <circle data-rewire-end="to" data-edge-from="${e(edge.from)}" data-edge-to="${e(edge.to)}" cx="${b.x}" cy="${b.y}" r="6.5" fill="var(--warning)" stroke="var(--card)" stroke-width="2" class="cursor-grab" />`
            : '';

        return `<g class="wf-st-edge">
          <path d="${d}" fill="none" stroke="transparent" stroke-width="16" data-edge-from="${e(edge.from)}" data-edge-to="${e(edge.to)}" class="cursor-pointer" />
          <path d="${d}" fill="none" stroke="${stroke}" stroke-width="${width}" ${isDragHover ? 'stroke-dasharray="5 3"' : ''} marker-end="url(#${isSelected ? 'wf-st-arrow-warn' : isDragHover ? 'wf-st-arrow-prim' : 'wf-st-arrow'})" pointer-events="none" />
          ${handles}
        </g>`;
      })
      .join('');

    const reworkPaths = this.steps
      .flatMap((s) =>
        (s.rework || []).map((r) => {
          const pFrom = pos[s.key];
          const pTo = pos[r.after_node_key];
          if (!pFrom || !pTo) return '';
          const sx = pFrom.x + BOX.width / 2;
          const sy = pFrom.y + BOX.height;
          const tx = pTo.x + BOX.width / 2;
          const ty = pTo.y + BOX.height;
          const dip = Math.max(sy, ty) + 40;
          const d = `M ${sx} ${sy} Q ${(sx + tx) / 2} ${dip} ${tx} ${ty}`;
          return `<g pointer-events="none">
            <path d="${d}" fill="none" stroke="var(--error)" stroke-width="1.5" stroke-dasharray="4 3" marker-end="url(#wf-st-arrow-err)" />
            <text x="${(sx + tx) / 2}" y="${dip - 8}" text-anchor="middle" fill="var(--error)" font-size="10" font-weight="600">${e(r.label)}</text>
          </g>`;
        })
      )
      .join('');

    const nodeBoxes = this.steps
      .map((s) => {
        const p = pos[s.key];
        if (!p) return '';
        const meta = NODE_TYPE_META[s.type];
        const isSel = this.selectedKey === s.key;
        const isHoverTarget = this.pointerOp?.hoverNodeKey === s.key;
        const cycleWarn =
          isHoverTarget &&
          this.pointerOp?.mode === 'link' &&
          this.pointerOp.fromKey &&
          reaches(this.steps, s.key, this.pointerOp.fromKey);

        const borderColor = cycleWarn
          ? 'var(--error)'
          : isHoverTarget
            ? 'var(--success)'
            : isSel
              ? 'var(--primary)'
              : 'var(--border)';

        const assignees = (s.assignee_ids || [])
          .map((id) => dirMap.get(id)?.name)
          .filter(Boolean) as string[];
        const assigneeText = assignees.length > 0 ? assignees.join(', ') : s.role || `${s.dept} 담당`;

        return `<g data-node-key="${e(s.key)}" transform="translate(${p.x}, ${p.y})" class="${ro ? 'cursor-pointer' : 'cursor-move'}">
          <rect width="${BOX.width}" height="${BOX.height}" rx="12" fill="var(--card)" stroke="${borderColor}" stroke-width="${isSel || isHoverTarget ? 2.4 : 1.3}" />
          <rect width="5" height="${BOX.height}" rx="3" fill="${meta.accent}" />
          <text x="14" y="21" font-size="10" font-weight="700" fill="${meta.accent}">${e(meta.short)} · ${e(s.dept)}</text>
          <text x="${BOX.width - 10}" y="21" font-size="9.5" text-anchor="end" fill="var(--muted-foreground)">${e(s.system === 'TECHMENTOR' ? 'TM' : 'ERP')} · ${s.sla_hours}h</text>
          <text x="14" y="42" font-size="12" font-weight="700" fill="var(--foreground)">${e(s.title.length > 14 ? `${s.title.slice(0, 14)}…` : s.title)}</text>
          <text x="14" y="61" font-size="10.5" fill="var(--muted-foreground)">담당: ${e(assigneeText.length > 16 ? `${assigneeText.slice(0, 16)}…` : assigneeText)}</text>
          ${
            s.when
              ? `<rect x="${BOX.width - 42}" y="48" width="32" height="16" rx="4" fill="rgba(245, 158, 11, 0.16)" />
                 <text x="${BOX.width - 26}" y="59" text-anchor="middle" font-size="9" font-weight="600" fill="var(--warning)">조건</text>`
              : ''
          }
          ${
            !ro
              ? `<circle data-port-from="${e(s.key)}" cx="${BOX.width}" cy="${BOX.height / 2}" r="6" fill="var(--card)" stroke="var(--primary)" stroke-width="2" class="cursor-crosshair" />`
              : ''
          }
        </g>`;
      })
      .join('');

    const draftWire = (() => {
      if (this.pointerOp && (this.pointerOp.mode === 'link' || this.pointerOp.mode === 'rewire')) {
        const pFrom =
          this.pointerOp.mode === 'link'
            ? pos[this.pointerOp.fromKey || '']
            : this.pointerOp.rewireEnd === 'from'
              ? undefined
              : pos[this.pointerOp.oldEdge?.from || ''];
        const pTo =
          this.pointerOp.mode === 'rewire' && this.pointerOp.rewireEnd === 'from'
            ? pos[this.pointerOp.oldEdge?.to || '']
            : undefined;
        const a = pFrom ? { x: pFrom.x + BOX.width, y: pFrom.y + BOX.height / 2 } : this.pointerOp.curPt;
        const b = pTo ? { x: pTo.x, y: pTo.y + BOX.height / 2 } : this.pointerOp.curPt;
        return `<path id="wf-st-temp-wire" d="${bezierPath(a, b)}" fill="none" stroke="var(--primary)" stroke-width="2" stroke-dasharray="5 3" pointer-events="none" />`;
      }
      return `<path id="wf-st-temp-wire" d="" fill="none" stroke="var(--primary)" stroke-width="2" stroke-dasharray="5 3" pointer-events="none" style="display:none" />`;
    })();

    return `<div id="wf-studio-canvas-wrap" class="rounded-xl bg-[var(--content)]/50 border border-[var(--card-border)] overflow-auto relative">
      <svg id="wf-studio-svg" viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" class="block select-none" style="min-width:${w}px">
        <defs>
          <pattern id="wf-st-grid" width="20" height="20" patternUnits="userSpaceOnUse">
            <circle cx="2" cy="2" r="1" fill="var(--border)" opacity="0.55" />
          </pattern>
          <marker id="wf-st-arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 1 L 10 5 L 0 9 z" fill="var(--muted-foreground)" />
          </marker>
          <marker id="wf-st-arrow-prim" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 1 L 10 5 L 0 9 z" fill="var(--primary)" />
          </marker>
          <marker id="wf-st-arrow-warn" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 1 L 10 5 L 0 9 z" fill="var(--warning)" />
          </marker>
          <marker id="wf-st-arrow-err" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 1 L 10 5 L 0 9 z" fill="var(--error)" />
          </marker>
        </defs>
        <rect width="${w}" height="${h}" fill="url(#wf-st-grid)" />
        <g transform="translate(${start.x}, ${start.y})">
          <rect width="${START_WIDTH}" height="36" rx="18" fill="var(--card)" stroke="var(--primary)" stroke-width="1.5" />
          <text x="${START_WIDTH / 2}" y="22" text-anchor="middle" font-size="11" font-weight="700" fill="var(--primary)">시작</text>
        </g>
        <g transform="translate(${end.x}, ${end.y})">
          <rect width="${END_WIDTH}" height="36" rx="18" fill="var(--card)" stroke="var(--success)" stroke-width="1.5" />
          <text x="${END_WIDTH / 2}" y="22" text-anchor="middle" font-size="11" font-weight="700" fill="var(--success)">완료</text>
        </g>
        ${rootPaths}
        ${endPaths}
        ${edgePaths}
        ${reworkPaths}
        ${nodeBoxes}
        ${draftWire}
      </svg>
    </div>`;
  }

  private renderListViewHtml(): string {
    const e = this.host.escHtml;
    const ro = this.isReadOnly();
    const dirMap = new Map(this.directory.map((u) => [u.id, u]));
    return `<div class="rounded-xl bg-[var(--card)] border border-[var(--card-border)] divide-y divide-[var(--card-border)]">
      ${this.steps
        .map((s, idx) => {
          const meta = NODE_TYPE_META[s.type];
          const assignees = (s.assignee_ids || [])
            .map((id) => dirMap.get(id)?.name)
            .filter(Boolean)
            .join(', ');
          const isSel = s.key === this.selectedKey;
          return `<div data-list-select="${e(s.key)}" class="p-3 flex flex-wrap items-center justify-between gap-2 cursor-pointer ${isSel ? 'bg-[var(--primary)]/10' : 'hover:bg-[var(--content)]/50'}">
            <div class="flex items-center gap-2.5 min-w-0">
              <span class="w-6 h-6 rounded-full bg-[var(--content)] border border-[var(--border)] text-[11px] font-bold flex items-center justify-center">${idx + 1}</span>
              <div>
                <div class="flex items-center gap-1.5 text-xs font-semibold">
                  <span class="px-1.5 py-0.5 rounded text-[10px]" style="background:${meta.badgeBg};color:${meta.badgeText}">${meta.label}</span>
                  <span>${e(s.title)}</span>
                  <span class="font-mono text-[10px] text-[var(--muted-foreground)]">${e(s.key)}</span>
                </div>
                <div class="text-[11px] text-[var(--muted-foreground)] mt-0.5">
                  ${e(s.dept)} · ${e(assignees || s.role || '역할 자동배정')} · 선행: ${s.after.length ? e(s.after.join(', ')) : '시작(Root)'} · SLA ${s.sla_hours}h
                </div>
              </div>
            </div>
            ${
              !ro
                ? `<div class="flex items-center gap-1 text-xs">
                    <button type="button" data-list-move-up="${idx}" class="btn-secondary h-7 px-2 rounded" ${idx === 0 ? 'disabled' : ''}>▲</button>
                    <button type="button" data-list-move-down="${idx}" class="btn-secondary h-7 px-2 rounded" ${idx === this.steps.length - 1 ? 'disabled' : ''}>▼</button>
                    <button type="button" data-list-delete="${e(s.key)}" class="btn-secondary h-7 px-2 rounded text-[var(--error)]">삭제</button>
                  </div>`
                : ''
            }
          </div>`;
        })
        .join('')}
    </div>`;
  }

  private renderInspectorHtml(): string {
    const e = this.host.escHtml;
    const ro = this.isReadOnly();
    const step = this.steps.find((s) => s.key === this.selectedKey);
    if (!step) {
      return `<div class="p-4 rounded-xl bg-[var(--card)] border border-[var(--card-border)] text-xs text-[var(--muted-foreground)]">
        노드를 클릭하면 단계 속성, 선행 연결, 담당자 지정(PeoplePicker) 및 회송 규칙을 편집할 수 있습니다.
      </div>`;
    }

    const otherSteps = this.steps.filter((s) => s.key !== step.key);
    const afterChecksHtml = otherSteps
      .map((cand) => {
        const checked = step.after.includes(cand.key);
        const wouldCycle = !checked && reaches(this.steps, step.key, cand.key);
        return `<label class="inline-flex items-center gap-1.5 text-[11px] px-2 py-1 rounded border border-[var(--border)] ${wouldCycle ? 'opacity-40 cursor-not-allowed' : 'cursor-pointer hover:border-[var(--primary)]'}">
          <input type="checkbox" data-insp-after="${e(cand.key)}" ${checked ? 'checked' : ''} ${ro || wouldCycle ? 'disabled' : ''} />
          <span>${e(cand.title)}</span>
        </label>`;
      })
      .join('');

    const q = this.peopleFilter.trim().toLowerCase();
    const filteredUsers = this.directory.filter(
      (u) => !q || u.name.toLowerCase().includes(q) || u.role.toLowerCase().includes(q) || u.email.toLowerCase().includes(q)
    );
    const assignedSet = new Set(step.assignee_ids || []);
    const peopleHtml = filteredUsers
      .map((u) => {
        const checked = assignedSet.has(u.id);
        return `<label class="flex items-center justify-between gap-2 px-2 py-1.5 rounded-lg cursor-pointer text-xs ${checked ? 'bg-[var(--primary)]/12 border border-[var(--primary)]/40' : 'hover:bg-[var(--content)]/60 border border-transparent'}">
          <span class="flex items-center gap-2 min-w-0">
            <input type="checkbox" data-insp-assignee="${u.id}" ${checked ? 'checked' : ''} ${ro ? 'disabled' : ''} />
            <span class="font-medium truncate">${e(u.name)}</span>
          </span>
          <span class="text-[11px] text-[var(--muted-foreground)] shrink-0">${e(u.role)}</span>
        </label>`;
      })
      .join('');

    const reworkHtml = (step.rework || [])
      .map((rw, idx) => {
        const opts = otherSteps
          .map(
            (o) =>
              `<option value="${e(o.key)}" ${o.key === rw.after_node_key ? 'selected' : ''}>${e(o.title)} (${e(o.key)})</option>`
          )
          .join('');
        return `<div class="flex items-center gap-1.5 text-xs">
          <select data-insp-rework-target="${idx}" ${ro ? 'disabled' : ''} class="flex-1 px-2 py-1 rounded bg-[var(--content)] border border-[var(--border)]">${opts}</select>
          <input type="text" data-insp-rework-label="${idx}" value="${e(rw.label)}" ${ro ? 'disabled' : ''} class="w-24 px-2 py-1 rounded bg-[var(--content)] border border-[var(--border)]" />
          ${!ro ? `<button type="button" data-insp-rework-del="${idx}" class="btn-secondary h-7 px-2 rounded text-[var(--error)]">✕</button>` : ''}
        </div>`;
      })
      .join('');

    const docsHtml = this.reqDocs
      .map(
        (doc, idx) => `<span class="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-[var(--content)] border border-[var(--border)] text-[11px]">
          ${e(doc)}
          ${!ro ? `<button type="button" data-doc-del="${idx}" class="text-[var(--error)] hover:opacity-80">×</button>` : ''}
        </span>`
      )
      .join('');

    return `<div class="p-3.5 rounded-xl bg-[var(--card)] border border-[var(--card-border)] space-y-3 text-xs">
      <div class="flex items-center justify-between border-b border-[var(--card-border)] pb-2">
        <div>
          <div class="font-semibold">노드 속성 인스펙터</div>
          <div class="font-mono text-[10px] text-[var(--muted-foreground)]">${e(step.key)}</div>
        </div>
        ${!ro ? `<button type="button" id="wf-insp-delete-step" class="btn-secondary h-7 px-2.5 rounded text-[var(--error)]">노드 삭제</button>` : ''}
      </div>

      <div class="space-y-2">
        <label class="block">
          <span class="text-[11px] text-[var(--muted-foreground)]">단계 제목</span>
          <input id="wf-insp-title" type="text" value="${e(step.title)}" ${ro ? 'disabled' : ''} class="mt-0.5 w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]" />
        </label>

        <div class="grid grid-cols-2 gap-2">
          <label class="block">
            <span class="text-[11px] text-[var(--muted-foreground)]">결재 유형</span>
            <select id="wf-insp-type" ${ro ? 'disabled' : ''} class="mt-0.5 w-full px-2 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]">
              ${(['REVIEW', 'APPROVE', 'CONSENSUS', 'CC'] as StudioNodeType[])
                .map((t) => `<option value="${t}" ${step.type === t ? 'selected' : ''}>${NODE_TYPE_META[t].label}</option>`)
                .join('')}
            </select>
          </label>
          <label class="block">
            <span class="text-[11px] text-[var(--muted-foreground)]">담당 부서</span>
            <select id="wf-insp-dept" ${ro ? 'disabled' : ''} class="mt-0.5 w-full px-2 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]">
              ${DEPT_OPTIONS.map((d) => `<option value="${e(d)}" ${step.dept === d ? 'selected' : ''}>${e(d)}</option>`).join('')}
            </select>
          </label>
        </div>

        <div class="grid grid-cols-2 gap-2">
          <label class="block">
            <span class="text-[11px] text-[var(--muted-foreground)]">역할 라벨</span>
            <input id="wf-insp-role" type="text" value="${e(step.role)}" ${ro ? 'disabled' : ''} class="mt-0.5 w-full px-2 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]" />
          </label>
          <label class="block">
            <span class="text-[11px] text-[var(--muted-foreground)]">SLA (시간)</span>
            <input id="wf-insp-sla" type="number" min="1" max="720" value="${step.sla_hours}" ${ro ? 'disabled' : ''} class="mt-0.5 w-full px-2 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]" />
          </label>
        </div>

        <div class="grid grid-cols-2 gap-2">
          <label class="block">
            <span class="text-[11px] text-[var(--muted-foreground)]">수행 시스템</span>
            <select id="wf-insp-system" ${ro ? 'disabled' : ''} class="mt-0.5 w-full px-2 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]">
              <option value="JEOLSEMIEIN" ${step.system === 'JEOLSEMIEIN' ? 'selected' : ''}>절세미인 ERP</option>
              <option value="TECHMENTOR" ${step.system === 'TECHMENTOR' ? 'selected' : ''}>테크멘토 PLM</option>
            </select>
          </label>
          <label class="block">
            <span class="text-[11px] text-[var(--muted-foreground)]">완료 조건</span>
            <select id="wf-insp-completion" ${ro ? 'disabled' : ''} class="mt-0.5 w-full px-2 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]">
              <option value="ALL" ${step.completion === 'ALL' ? 'selected' : ''}>전원 승인 (ALL)</option>
              <option value="ANY" ${step.completion === 'ANY' ? 'selected' : ''}>선착순 1명 (ANY)</option>
              <option value="QUORUM" ${step.completion === 'QUORUM' ? 'selected' : ''}>정족수 (QUORUM)</option>
            </select>
          </label>
        </div>

        ${
          step.completion === 'QUORUM'
            ? `<label class="block">
                <span class="text-[11px] text-[var(--muted-foreground)]">최소 승인 인원 (Quorum)</span>
                <input id="wf-insp-quorum" type="number" min="1" value="${step.quorum || 1}" ${ro ? 'disabled' : ''} class="mt-0.5 w-full px-2 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]" />
              </label>`
            : ''
        }

        <label class="block">
          <span class="text-[11px] text-[var(--muted-foreground)]">실행 조건 (when 표현식, 선택)</span>
          <input id="wf-insp-when" type="text" value="${e(step.when || '')}" placeholder="예: amountKrw >= 10000000" ${ro ? 'disabled' : ''} class="mt-0.5 w-full px-2 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)] font-mono" />
        </label>
      </div>

      <div class="pt-2 border-t border-[var(--card-border)] space-y-1.5">
        <div class="text-[11px] font-semibold text-[var(--muted-foreground)]">선행 노드 (After)</div>
        <div class="flex flex-wrap gap-1.5">${afterChecksHtml || '<span class="text-[11px] text-[var(--muted-foreground)]">다른 노드가 없습니다.</span>'}</div>
      </div>

      <div class="pt-2 border-t border-[var(--card-border)] space-y-1.5">
        <div class="flex items-center justify-between">
          <span class="text-[11px] font-semibold text-[var(--muted-foreground)]">담당자 지정 (PeoplePicker)</span>
          <span class="text-[10px] text-[var(--primary)]">${assignedSet.size}명 선택</span>
        </div>
        <input id="wf-insp-people-filter" type="text" value="${e(this.peopleFilter)}" placeholder="이름·역할 검색..." class="w-full px-2 py-1 rounded bg-[var(--content)] border border-[var(--border)]" />
        <div class="max-h-32 overflow-y-auto space-y-0.5 border border-[var(--border)] rounded-lg p-1 bg-[var(--content)]/40">${peopleHtml || '<div class="text-[11px] text-[var(--muted-foreground)] p-2">사용자 없음</div>'}</div>
      </div>

      <div class="pt-2 border-t border-[var(--card-border)] space-y-1.5">
        <div class="flex items-center justify-between">
          <span class="text-[11px] font-semibold text-[var(--muted-foreground)]">반려 회송 루프 (Rework)</span>
          ${!ro && otherSteps.length ? `<button type="button" id="wf-insp-rework-add" class="text-[11px] text-[var(--primary)] font-medium hover:underline">+ 회송 경로 추가</button>` : ''}
        </div>
        <div class="space-y-1.5">${reworkHtml || '<div class="text-[11px] text-[var(--muted-foreground)]">회송 루프 없음</div>'}</div>
      </div>

      <div class="pt-2 border-t border-[var(--card-border)] space-y-1.5">
        <div class="text-[11px] font-semibold text-[var(--muted-foreground)]">필수 첨부 서류</div>
        <div class="flex flex-wrap gap-1">${docsHtml}</div>
        ${
          !ro
            ? `<div class="flex gap-1.5 mt-1">
                <input id="wf-insp-doc-input" type="text" placeholder="서류명 입력 후 추가" class="flex-1 px-2 py-1 rounded bg-[var(--content)] border border-[var(--border)]" />
                <button type="button" id="wf-insp-doc-add" class="btn-secondary h-7 px-2.5 rounded">추가</button>
              </div>`
            : ''
        }
      </div>
    </div>`;
  }

  private toSvgPoint(svg: SVGSVGElement, clientX: number, clientY: number): Pos {
    const rect = svg.getBoundingClientRect();
    const vb = svg.viewBox.baseVal;
    const scaleX = (vb?.width || rect.width) / Math.max(1, rect.width);
    const scaleY = (vb?.height || rect.height) / Math.max(1, rect.height);
    return {
      x: (clientX - rect.left) * scaleX,
      y: (clientY - rect.top) * scaleY,
    };
  }

  private nodeAtPoint(pos: LayoutMap, pt: Pos): string | null {
    for (const s of this.steps) {
      const p = pos[s.key];
      if (!p) continue;
      if (pt.x >= p.x && pt.x <= p.x + BOX.width && pt.y >= p.y && pt.y <= p.y + BOX.height) {
        return s.key;
      }
    }
    return null;
  }

  private wireDomEvents(): void {
    const root = document.getElementById('wf-studio-root');
    if (!root) return;

    // Blueprint switcher
    root.querySelectorAll<HTMLElement>('[data-studio-select]').forEach((btn) => {
      btn.onclick = () => {
        const id = btn.dataset.studioSelect || '';
        const target = this.blueprints.find((b) => b.id === id);
        if (target) {
          this.loadBlueprint(target);
          this.render();
        }
      };
    });

    // New blueprint modal
    const openNew = document.getElementById('wf-studio-open-new');
    if (openNew) {
      openNew.onclick = () => {
        this.showNewModal = !this.showNewModal;
        this.render();
      };
    }
    const newCancel = document.getElementById('wf-studio-new-cancel');
    if (newCancel) {
      newCancel.onclick = () => {
        this.showNewModal = false;
        this.render();
      };
    }
    const newSubmit = document.getElementById('wf-studio-new-submit');
    if (newSubmit) {
      newSubmit.onclick = () => void this.createNewBlueprint();
    }

    // View mode switch
    const mDiag = document.getElementById('wf-studio-mode-diagram');
    const mList = document.getElementById('wf-studio-mode-list');
    if (mDiag) mDiag.onclick = () => { this.viewMode = 'diagram'; this.render(); };
    if (mList) mList.onclick = () => { this.viewMode = 'list'; this.render(); };

    // Name / desc inline state
    const nameIn = document.getElementById('wf-studio-bp-name') as HTMLInputElement | null;
    if (nameIn) {
      nameIn.oninput = () => { this.bpName = nameIn.value; this.dirty = true; };
    }
    const descIn = document.getElementById('wf-studio-bp-desc') as HTMLInputElement | null;
    if (descIn) {
      descIn.oninput = () => { this.bpDesc = descIn.value; this.dirty = true; };
    }

    // Top bar actions
    const autoBtn = document.getElementById('wf-studio-auto-layout');
    if (autoBtn) {
      autoBtn.onclick = () => {
        this.layout = autoLayout(this.steps);
        if (this.activeId) this.persistLayout(this.activeId, this.layout);
        this.dirty = true;
        this.render();
      };
    }
    const saveBtn = document.getElementById('wf-studio-save-draft');
    if (saveBtn) saveBtn.onclick = () => void this.saveDraft();
    const pubBtn = document.getElementById('wf-studio-publish');
    if (pubBtn) pubBtn.onclick = () => void this.publishCurrent();
    const retBtn = document.getElementById('wf-studio-retire');
    if (retBtn) retBtn.onclick = () => void this.retireCurrent();
    const delBtn = document.getElementById('wf-studio-delete');
    if (delBtn) delBtn.onclick = () => void this.deleteCurrent();

    // Palette drag + click add
    root.querySelectorAll<HTMLElement>('[data-palette-kind]').forEach((chip) => {
      const kind = chip.dataset.paletteKind as StudioNodeType;
      chip.ondragstart = (ev: DragEvent) => {
        this.paletteDragKind = kind;
        ev.dataTransfer?.setData('application/x-wf-kind', kind);
        if (ev.dataTransfer) ev.dataTransfer.effectAllowed = 'copy';
      };
      chip.ondragend = () => {
        this.paletteDragKind = null;
        if (this.dragHoverEdge) {
          this.dragHoverEdge = null;
          this.render();
        }
      };
      chip.onclick = () => {
        const added = newStep(this.steps, kind);
        const res = insertStep(this.steps, this.layout, added, null);
        this.steps = res.steps;
        this.layout = res.layout;
        this.selectedKey = added.key;
        this.selectedEdge = null;
        if (this.activeId) this.persistLayout(this.activeId, this.layout);
        this.dirty = true;
        this.render();
      };
    });

    // SVG interactive diagram events
    this.wireSvgEvents();

    // List view controls
    root.querySelectorAll<HTMLElement>('[data-list-select]').forEach((row) => {
      row.onclick = (ev) => {
        if ((ev.target as HTMLElement).tagName === 'BUTTON') return;
        this.selectedKey = row.dataset.listSelect || null;
        this.render();
      };
    });
    root.querySelectorAll<HTMLButtonElement>('[data-list-move-up]').forEach((btn) => {
      btn.onclick = () => this.swapListOrder(Number(btn.dataset.listMoveUp), -1);
    });
    root.querySelectorAll<HTMLButtonElement>('[data-list-move-down]').forEach((btn) => {
      btn.onclick = () => this.swapListOrder(Number(btn.dataset.listMoveDown), 1);
    });
    root.querySelectorAll<HTMLButtonElement>('[data-list-delete]').forEach((btn) => {
      btn.onclick = () => this.deleteStepByKey(btn.dataset.listDelete || '');
    });

    this.wireInspectorEvents();
  }

  private wireSvgEvents(): void {
    const svg = document.getElementById('wf-studio-svg') as SVGSVGElement | null;
    if (!svg) return;
    const ro = this.isReadOnly();
    const { pos } = placed(this.steps, this.layout);
    const edges = edgesOf(this.steps);

    // Click edge to select for Delete / endpoint rewiring
    svg.querySelectorAll<SVGElement>('[data-edge-from][data-edge-to]').forEach((el) => {
      if (el.hasAttribute('data-rewire-end')) return;
      el.onclick = (ev) => {
        ev.stopPropagation();
        const from = el.dataset.edgeFrom || '';
        const to = el.dataset.edgeTo || '';
        this.selectedEdge = { from, to };
        this.selectedKey = null;
        this.render();
      };
    });

    // Edge endpoint drag handles -> rewire
    if (!ro) {
      svg.querySelectorAll<SVGElement>('[data-rewire-end]').forEach((handle) => {
        handle.onpointerdown = (ev: PointerEvent) => {
          ev.stopPropagation();
          const pt = this.toSvgPoint(svg, ev.clientX, ev.clientY);
          const endKind = (handle.dataset.rewireEnd as 'from' | 'to') || 'to';
          const oldEdge = {
            from: handle.dataset.edgeFrom || '',
            to: handle.dataset.edgeTo || '',
          };
          svg.setPointerCapture(ev.pointerId);
          this.pointerOp = {
            mode: 'rewire',
            rewireEnd: endKind,
            oldEdge,
            curPt: pt,
            hoverNodeKey: null,
          };
        };
      });

      // Output port drag -> connect link
      svg.querySelectorAll<SVGElement>('[data-port-from]').forEach((port) => {
        port.onpointerdown = (ev: PointerEvent) => {
          ev.stopPropagation();
          const fromKey = port.dataset.portFrom || '';
          const pt = this.toSvgPoint(svg, ev.clientX, ev.clientY);
          svg.setPointerCapture(ev.pointerId);
          this.pointerOp = {
            mode: 'link',
            fromKey,
            curPt: pt,
            hoverNodeKey: null,
          };
        };
      });
    }

    // Node box click + drag
    svg.querySelectorAll<SVGGElement>('[data-node-key]').forEach((g) => {
      g.onpointerdown = (ev: PointerEvent) => {
        if ((ev.target as HTMLElement).hasAttribute('data-port-from')) return;
        ev.stopPropagation();
        const key = g.dataset.nodeKey || '';
        this.selectedKey = key;
        this.selectedEdge = null;
        if (ro) {
          this.render();
          return;
        }
        const pt = this.toSvgPoint(svg, ev.clientX, ev.clientY);
        const curPos = pos[key] || { x: BOX.marginX, y: BOX.marginY };
        svg.setPointerCapture(ev.pointerId);
        this.pointerOp = {
          mode: 'move',
          nodeKey: key,
          offsetX: pt.x - curPos.x,
          offsetY: pt.y - curPos.y,
          startPt: pt,
          moved: false,
          curPt: pt,
          hoverNodeKey: null,
        };
      };
    });

    svg.onpointermove = (ev: PointerEvent) => {
      if (!this.pointerOp) return;
      const pt = this.toSvgPoint(svg, ev.clientX, ev.clientY);
      this.pointerOp.curPt = pt;
      if (this.pointerOp.mode === 'move' && this.pointerOp.nodeKey) {
        const sp = this.pointerOp.startPt || pt;
        if (!this.pointerOp.moved && Math.hypot(pt.x - sp.x, pt.y - sp.y) < 3) {
          return;
        }
        this.pointerOp.moved = true;
        const nx = Math.max(88, Math.round(pt.x - (this.pointerOp.offsetX || 0)));
        const ny = Math.max(28, Math.round(pt.y - (this.pointerOp.offsetY || 0)));
        this.layout[this.pointerOp.nodeKey] = { x: nx, y: ny };
        const box = svg.querySelector<SVGGElement>(`[data-node-key="${this.pointerOp.nodeKey}"]`);
        if (box) box.setAttribute('transform', `translate(${nx}, ${ny})`);
      } else {
        const hit = this.nodeAtPoint(pos, pt);
        if (hit !== this.pointerOp.hoverNodeKey) {
          if (this.pointerOp.hoverNodeKey) {
            const prevRect = svg.querySelector<SVGRectElement>(
              `[data-node-key="${this.pointerOp.hoverNodeKey}"] rect`
            );
            if (prevRect) {
              prevRect.setAttribute(
                'stroke',
                this.pointerOp.hoverNodeKey === this.selectedKey ? 'var(--primary)' : 'var(--border)'
              );
              prevRect.setAttribute(
                'stroke-width',
                this.pointerOp.hoverNodeKey === this.selectedKey ? '2.4' : '1.3'
              );
            }
          }
          this.pointerOp.hoverNodeKey = hit;
          if (hit) {
            const nextRect = svg.querySelector<SVGRectElement>(`[data-node-key="${hit}"] rect`);
            if (nextRect) {
              const wouldCycle =
                this.pointerOp.mode === 'link' &&
                this.pointerOp.fromKey &&
                reaches(this.steps, hit, this.pointerOp.fromKey);
              nextRect.setAttribute('stroke', wouldCycle ? 'var(--error)' : 'var(--success)');
              nextRect.setAttribute('stroke-width', '2.6');
            }
          }
        }
        const tempWire = document.getElementById('wf-st-temp-wire') as SVGPathElement | null;
        if (tempWire) {
          const op = this.pointerOp;
          const pFrom =
            op.mode === 'link'
              ? pos[op.fromKey || '']
              : op.rewireEnd === 'from'
                ? undefined
                : pos[op.oldEdge?.from || ''];
          const pTo =
            op.mode === 'rewire' && op.rewireEnd === 'from'
              ? pos[op.oldEdge?.to || '']
              : undefined;
          const a = pFrom ? { x: pFrom.x + BOX.width, y: pFrom.y + BOX.height / 2 } : pt;
          const b = pTo ? { x: pTo.x, y: pTo.y + BOX.height / 2 } : pt;
          tempWire.style.display = '';
          tempWire.setAttribute('d', bezierPath(a, b));
        }
      }
    };

    svg.onpointerup = (ev: PointerEvent) => {
      if (!this.pointerOp) return;
      const op = this.pointerOp;
      const pt = this.toSvgPoint(svg, ev.clientX, ev.clientY);
      this.pointerOp = null;
      try {
        svg.releasePointerCapture(ev.pointerId);
      } catch {
        // ignore if not captured
      }

      if (op.mode === 'move' && op.nodeKey) {
        if (op.moved) {
          if (this.activeId) this.persistLayout(this.activeId, this.layout);
          this.dirty = true;
        }
        this.render();
        return;
      }

      const targetKey = this.nodeAtPoint(pos, pt);
      if (op.mode === 'link' && op.fromKey) {
        if (targetKey && targetKey !== op.fromKey) {
          const res = connect(this.steps, op.fromKey, targetKey);
          if (res.error) this.host.showToast(res.error, true);
          else {
            this.steps = res.steps;
            this.dirty = true;
          }
        }
        this.render();
        return;
      }

      if (op.mode === 'rewire' && op.oldEdge) {
        if (targetKey) {
          const nextFrom = op.rewireEnd === 'from' ? targetKey : op.oldEdge.from;
          const nextTo = op.rewireEnd === 'to' ? targetKey : op.oldEdge.to;
          const res = reconnect(this.steps, op.oldEdge, nextFrom, nextTo);
          if (res.error) this.host.showToast(res.error, true);
          else {
            this.steps = res.steps;
            this.selectedEdge = { from: nextFrom, to: nextTo };
            this.dirty = true;
          }
        }
        this.render();
      }
    };

    svg.onclick = () => {
      if (this.selectedEdge) {
        this.selectedEdge = null;
        this.render();
      }
    };

    // HTML5 Palette Drag/Drop onto canvas or existing edges
    if (!ro) {
      svg.ondragover = (ev: DragEvent) => {
        ev.preventDefault();
        if (ev.dataTransfer) ev.dataTransfer.dropEffect = 'copy';
        const pt = this.toSvgPoint(svg, ev.clientX, ev.clientY);
        const hit = edgeAt(edges, pos, pt);
        const changed =
          (hit?.from || '') !== (this.dragHoverEdge?.from || '') ||
          (hit?.to || '') !== (this.dragHoverEdge?.to || '');
        if (changed) {
          this.dragHoverEdge = hit;
          this.render();
        }
      };
      svg.ondragleave = () => {
        if (this.dragHoverEdge) {
          this.dragHoverEdge = null;
          this.render();
        }
      };
      svg.ondrop = (ev: DragEvent) => {
        ev.preventDefault();
        const kind = (ev.dataTransfer?.getData('application/x-wf-kind') ||
          this.paletteDragKind ||
          'REVIEW') as StudioNodeType;
        const pt = this.toSvgPoint(svg, ev.clientX, ev.clientY);
        const hit = edgeAt(edges, pos, pt);
        this.dragHoverEdge = null;
        this.paletteDragKind = null;

        const created = newStep(this.steps, kind);
        const res = insertStep(this.steps, this.layout, created, hit, {
          x: Math.max(88, Math.round(pt.x - BOX.width / 2)),
          y: Math.max(28, Math.round(pt.y - BOX.height / 2)),
        });
        this.steps = res.steps;
        this.layout = res.layout;
        this.selectedKey = created.key;
        this.selectedEdge = null;
        if (this.activeId) this.persistLayout(this.activeId, this.layout);
        this.dirty = true;
        this.render();
      };
    }
  }

  private swapListOrder(index: number, delta: number): void {
    const nextIdx = index + delta;
    if (nextIdx < 0 || nextIdx >= this.steps.length) return;
    const copy = [...this.steps];
    const [item] = copy.splice(index, 1);
    copy.splice(nextIdx, 0, item);
    this.steps = copy;
    this.dirty = true;
    this.render();
  }

  private wireInspectorEvents(): void {
    const step = this.steps.find((s) => s.key === this.selectedKey);
    if (!step) return;

    const patchStep = (partial: Partial<StudioStep>, rerender = true) => {
      this.steps = this.steps.map((s) => (s.key === step.key ? { ...s, ...partial } : s));
      this.dirty = true;
      if (rerender) this.render();
    };

    const delBtn = document.getElementById('wf-insp-delete-step');
    if (delBtn) delBtn.onclick = () => this.deleteStepByKey(step.key);

    const titleIn = document.getElementById('wf-insp-title') as HTMLInputElement | null;
    if (titleIn) {
      titleIn.oninput = () => patchStep({ title: titleIn.value }, false);
      titleIn.onblur = () => this.render();
    }
    const typeSel = document.getElementById('wf-insp-type') as HTMLSelectElement | null;
    if (typeSel) typeSel.onchange = () => patchStep({ type: typeSel.value as StudioNodeType });
    const deptSel = document.getElementById('wf-insp-dept') as HTMLSelectElement | null;
    if (deptSel) deptSel.onchange = () => patchStep({ dept: deptSel.value });
    const roleIn = document.getElementById('wf-insp-role') as HTMLInputElement | null;
    if (roleIn) {
      roleIn.oninput = () => patchStep({ role: roleIn.value }, false);
      roleIn.onblur = () => this.render();
    }
    const slaIn = document.getElementById('wf-insp-sla') as HTMLInputElement | null;
    if (slaIn) slaIn.onchange = () => patchStep({ sla_hours: Math.max(1, Number(slaIn.value || 24)) });
    const sysSel = document.getElementById('wf-insp-system') as HTMLSelectElement | null;
    if (sysSel) sysSel.onchange = () => patchStep({ system: sysSel.value as 'JEOLSEMIEIN' | 'TECHMENTOR' });
    const compSel = document.getElementById('wf-insp-completion') as HTMLSelectElement | null;
    if (compSel) compSel.onchange = () => patchStep({ completion: compSel.value as StudioCompletion });
    const qIn = document.getElementById('wf-insp-quorum') as HTMLInputElement | null;
    if (qIn) qIn.onchange = () => patchStep({ quorum: Math.max(1, Number(qIn.value || 1)) });
    const whenIn = document.getElementById('wf-insp-when') as HTMLInputElement | null;
    if (whenIn) {
      whenIn.oninput = () => patchStep({ when: whenIn.value }, false);
      whenIn.onblur = () => this.render();
    }

    // After checkboxes
    document.querySelectorAll<HTMLInputElement>('[data-insp-after]').forEach((cb) => {
      cb.onchange = () => {
        const dep = cb.dataset.inspAfter || '';
        if (cb.checked) {
          const res = connect(this.steps, dep, step.key);
          if (res.error) {
            cb.checked = false;
            this.host.showToast(res.error, true);
            return;
          }
          this.steps = res.steps;
        } else {
          this.steps = disconnect(this.steps, dep, step.key);
        }
        this.dirty = true;
        this.render();
      };
    });

    // PeoplePicker filter & toggle
    const pFilter = document.getElementById('wf-insp-people-filter') as HTMLInputElement | null;
    if (pFilter) {
      pFilter.oninput = () => {
        const caret = pFilter.selectionStart || pFilter.value.length;
        this.peopleFilter = pFilter.value;
        this.render();
        const nextEl = document.getElementById('wf-insp-people-filter') as HTMLInputElement | null;
        if (nextEl) {
          nextEl.focus();
          nextEl.setSelectionRange(caret, caret);
        }
      };
    }
    document.querySelectorAll<HTMLInputElement>('[data-insp-assignee]').forEach((cb) => {
      cb.onchange = () => {
        const uid = Number(cb.dataset.inspAssignee);
        const cur = new Set(step.assignee_ids || []);
        if (cb.checked) cur.add(uid);
        else cur.delete(uid);
        patchStep({ assignee_ids: Array.from(cur) });
      };
    });

    // Rework rules
    const addRw = document.getElementById('wf-insp-rework-add');
    if (addRw) {
      addRw.onclick = () => {
        const firstTarget = this.steps.find((s) => s.key !== step.key)?.key;
        if (!firstTarget) return;
        const cur = [...(step.rework || []), { after_node_key: firstTarget, label: '반려 회송' }];
        patchStep({ rework: cur });
      };
    }
    document.querySelectorAll<HTMLSelectElement>('[data-insp-rework-target]').forEach((sel) => {
      sel.onchange = () => {
        const idx = Number(sel.dataset.inspReworkTarget);
        const cur = [...(step.rework || [])];
        if (cur[idx]) cur[idx] = { ...cur[idx], after_node_key: sel.value };
        patchStep({ rework: cur });
      };
    });
    document.querySelectorAll<HTMLInputElement>('[data-insp-rework-label]').forEach((inp) => {
      inp.oninput = () => {
        const idx = Number(inp.dataset.inspReworkLabel);
        const cur = [...(step.rework || [])];
        if (cur[idx]) cur[idx] = { ...cur[idx], label: inp.value };
        patchStep({ rework: cur }, false);
      };
      inp.onblur = () => this.render();
    });
    document.querySelectorAll<HTMLButtonElement>('[data-insp-rework-del]').forEach((btn) => {
      btn.onclick = () => {
        const idx = Number(btn.dataset.inspReworkDel);
        const cur = [...(step.rework || [])];
        cur.splice(idx, 1);
        patchStep({ rework: cur });
      };
    });

    // Required docs
    const docAdd = document.getElementById('wf-insp-doc-add');
    const docInp = document.getElementById('wf-insp-doc-input') as HTMLInputElement | null;
    if (docAdd && docInp) {
      docAdd.onclick = () => {
        const val = docInp.value.trim();
        if (!val) return;
        if (!this.reqDocs.includes(val)) this.reqDocs.push(val);
        this.dirty = true;
        this.render();
      };
    }
    document.querySelectorAll<HTMLButtonElement>('[data-doc-del]').forEach((btn) => {
      btn.onclick = () => {
        const idx = Number(btn.dataset.docDel);
        this.reqDocs.splice(idx, 1);
        this.dirty = true;
        this.render();
      };
    });
  }

  private async saveDraft(): Promise<StudioBlueprint | null> {
    const bp = this.activeBlueprint();
    if (!bp) return null;
    try {
      const res = await this.host.apiFetch<{ blueprint: StudioBlueprint }>(
        `/workflow/blueprints/${encodeURIComponent(bp.id)}/draft`,
        {
          method: 'PATCH',
          body: JSON.stringify({
            name: this.bpName.trim() || bp.name,
            description: this.bpDesc.trim(),
            category: this.bpCategory,
            nodes: this.steps,
            requiredDocuments: this.reqDocs,
            layout: this.layout,
            expectedVersion: bp.version,
          }),
        }
      );
      this.host.showToast('워크플로우 초안을 저장했습니다.');
      this.dirty = false;
      await this.host.onBlueprintsChanged();
      await this.mount(res.blueprint.id);
      return res.blueprint;
    } catch (err: any) {
      this.host.showToast(err?.message || '초안 저장 중 오류가 발생했습니다.', true);
      return null;
    }
  }

  private async publishCurrent(): Promise<void> {
    const bp = this.activeBlueprint();
    if (!bp) return;
    let targetVer = bp.version;
    if (this.dirty) {
      const saved = await this.saveDraft();
      if (!saved) return;
      targetVer = saved.version;
    }
    try {
      const res = await this.host.apiFetch<{ version: number }>(
        `/workflow/blueprints/${encodeURIComponent(bp.id)}/publish`,
        {
          method: 'POST',
          body: JSON.stringify({ expectedVersion: targetVer }),
        }
      );
      this.host.showToast(`워크플로우 v${res.version} 게시(Publish) 완료`);
      this.dirty = false;
      await this.host.onBlueprintsChanged();
      await this.mount(bp.id);
    } catch (err: any) {
      this.host.showToast(err?.message || '게시 중 오류가 발생했습니다.', true);
    }
  }

  private async retireCurrent(): Promise<void> {
    const bp = this.activeBlueprint();
    if (!bp) return;
    try {
      await this.host.apiFetch(`/workflow/blueprints/${encodeURIComponent(bp.id)}/retire`, {
        method: 'POST',
      });
      this.host.showToast(`${bp.code} 블루프린트를 종료(RETIRED)했습니다.`);
      this.dirty = false;
      await this.host.onBlueprintsChanged();
      await this.mount(bp.id);
    } catch (err: any) {
      this.host.showToast(err?.message || '종료 처리 실패', true);
    }
  }

  private async deleteCurrent(): Promise<void> {
    const bp = this.activeBlueprint();
    if (!bp) return;
    try {
      await this.host.apiFetch(`/workflow/blueprints/${encodeURIComponent(bp.id)}`, {
        method: 'DELETE',
      });
      this.host.showToast(`${bp.code} 블루프린트를 삭제했습니다.`);
      this.activeId = '';
      this.dirty = false;
      await this.host.onBlueprintsChanged();
      await this.mount();
    } catch (err: any) {
      this.host.showToast(err?.message || '삭제할 수 없습니다.', true);
    }
  }

  private async createNewBlueprint(): Promise<void> {
    const code = ((document.getElementById('wf-studio-new-code') as HTMLInputElement)?.value || '')
      .trim()
      .toUpperCase();
    const cat = ((document.getElementById('wf-studio-new-cat') as HTMLInputElement)?.value || 'ERP')
      .trim()
      .toUpperCase();
    const name = ((document.getElementById('wf-studio-new-name') as HTMLInputElement)?.value || '').trim();
    if (!code || !name) {
      this.host.showToast('코드와 프로세스 명칭을 입력하세요.', true);
      return;
    }
    try {
      const res = await this.host.apiFetch<{ blueprint: StudioBlueprint }>('/workflow/blueprints', {
        method: 'POST',
        body: JSON.stringify({
          code,
          category: cat || code.slice(0, 3),
          name,
          description: `${name} 표준 승인 프로세스`,
          publishNow: false,
          nodes: [
            {
              key: 'review_1',
              title: '실무 검토',
              role: '실무 담당',
              dept: '공통',
              type: 'REVIEW',
              after: [],
              sla_hours: 24,
              system: 'JEOLSEMIEIN',
              completion: 'ALL',
            },
            {
              key: 'approval',
              title: '최종 승인',
              role: '대표자 · CFO',
              dept: '경영',
              type: 'APPROVE',
              after: ['review_1'],
              sla_hours: 12,
              system: 'JEOLSEMIEIN',
              completion: 'ALL',
            },
          ],
          requiredDocuments: ['검토 보고서'],
        }),
      });
      this.showNewModal = false;
      this.host.showToast(`${code} 초안을 생성했습니다.`);
      await this.host.onBlueprintsChanged();
      await this.mount(res.blueprint.id);
    } catch (err: any) {
      this.host.showToast(err?.message || '생성 중 오류가 발생했습니다.', true);
    }
  }
}
