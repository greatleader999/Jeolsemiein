/** Interactive Swimlane DAG + Critical-Path Bottleneck Graph Renderer for Jeolsemiein ERP Workflow. */

export interface WorkflowNodeItem {
  taskId: string;
  key: string;
  title: string;
  nodeType: string;
  dept: string;
  role: string;
  systemOwner: string;
  assigneeId: number | null;
  assigneeName: string;
  state: string;
  visualState: 'DONE' | 'ACTIVE' | 'AT_RISK' | 'BOTTLENECK' | 'WAITING' | 'CC';
  version: number;
  slaHours: number;
  elapsedHours: number;
  overdueHours: number;
  bottleneckScore: number;
  bottleneckReasons: string[];
  holdReason: string;
  after: string[];
  col: number;
}

export interface WorkflowCaseDetail {
  id: string;
  caseNo: string;
  title: string;
  blueprintCode: string;
  cycle: number;
  state: string;
  priority: string;
  externalSource: string;
  externalCaseId: string;
  manifestHash: string;
  nodes: WorkflowNodeItem[];
  criticalEdges: Array<{ from: string; to: string }>;
}

const REASON_LABELS: Record<string, string> = {
  OVERDUE: 'SLA 초과',
  STRAGGLER: '단독 지체',
  REWORK_LOOP: '반려 루프',
  SYNC_LAG: '연계 지연',
};

function escSvg(val: string): string {
  return String(val || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function trunc(val: string, maxLen: number): string {
  const s = String(val || '');
  return s.length > maxLen ? s.slice(0, maxLen - 1) + '…' : s;
}

export function renderWorkflowDagSvg(detail: WorkflowCaseDetail, zoom = 1.0, selectedTaskId = ''): string {
  const nodes = detail.nodes || [];
  if (!nodes.length) {
    return `<div class="p-6 text-center text-xs text-[var(--muted-foreground)]">표시할 워크플로우 노드가 없습니다.</div>`;
  }

  const colGroups = new Map<number, WorkflowNodeItem[]>();
  let maxCol = 0;
  nodes.forEach((n) => {
    const c = Math.max(0, Number(n.col) || 0);
    maxCol = Math.max(maxCol, c);
    if (!colGroups.has(c)) colGroups.set(c, []);
    colGroups.get(c)!.push(n);
  });

  const maxRows = Math.max(1, ...Array.from(colGroups.values()).map((arr) => arr.length));
  const nodeW = 220;
  const nodeH = 104;
  const gapX = 68;
  const gapY = 26;
  const padX = 28;
  const padY = 36;

  const totalW = padX * 2 + (maxCol + 1) * nodeW + maxCol * gapX;
  const totalH = Math.max(240, padY * 2 + maxRows * nodeH + Math.max(0, maxRows - 1) * gapY);

  const pos = new Map<string, { x: number; y: number }>();
  for (let c = 0; c <= maxCol; c++) {
    const grp = colGroups.get(c) || [];
    const colHeight = grp.length * nodeH + Math.max(0, grp.length - 1) * gapY;
    const startY = (totalH - colHeight) / 2;
    grp.forEach((n, idx) => {
      pos.set(n.key, {
        x: padX + c * (nodeW + gapX),
        y: startY + idx * (nodeH + gapY),
      });
    });
  }

  const critSet = new Set((detail.criticalEdges || []).map((e) => `${e.from}->${e.to}`));
  const nodeMap = new Map(nodes.map((n) => [n.key, n]));

  let edgesSvg = '';
  nodes.forEach((n) => {
    const toPos = pos.get(n.key);
    if (!toPos) return;
    (n.after || []).forEach((parentKey) => {
      const fromPos = pos.get(parentKey);
      if (!fromPos) return;
      const x1 = fromPos.x + nodeW;
      const y1 = fromPos.y + nodeH / 2;
      const x2 = toPos.x;
      const y2 = toPos.y + nodeH / 2;
      const mx = (x1 + x2) / 2;
      const parentNode = nodeMap.get(parentKey);
      const isCritical = critSet.has(`${parentKey}->${n.key}`) || n.visualState === 'BOTTLENECK';
      const isDone = parentNode?.state === 'APPROVED' && (n.state === 'APPROVED' || n.state === 'PENDING' || n.state === 'ON_HOLD');
      const stroke = isCritical ? 'var(--error)' : isDone ? 'var(--success)' : 'var(--border)';
      const width = isCritical ? 2.6 : isDone ? 2 : 1.5;
      const dash = isCritical ? '6 4' : n.visualState === 'WAITING' ? '4 4' : 'none';
      const marker = isCritical ? 'url(#wf-arrow-err)' : isDone ? 'url(#wf-arrow-ok)' : 'url(#wf-arrow-dim)';
      edgesSvg += `<path d="M ${x1} ${y1} C ${mx} ${y1}, ${mx} ${y2}, ${x2 - 4} ${y2}" fill="none" stroke="${stroke}" stroke-width="${width}" stroke-dasharray="${dash}" marker-end="${marker}" opacity="${n.visualState === 'WAITING' ? '0.65' : '0.95'}" />`;
    });
  });

  const palette: Record<
    WorkflowNodeItem['visualState'],
    { border: string; bg: string; badgeBg: string; badgeText: string; label: string; dash: string }
  > = {
    DONE: { border: 'var(--success)', bg: 'var(--card)', badgeBg: 'rgba(16,185,129,0.16)', badgeText: 'var(--success)', label: '완료', dash: 'none' },
    ACTIVE: { border: 'var(--primary)', bg: 'var(--card)', badgeBg: 'rgba(20,184,166,0.16)', badgeText: 'var(--primary)', label: '진행 중', dash: 'none' },
    AT_RISK: { border: 'var(--warning)', bg: 'var(--card)', badgeBg: 'rgba(245,158,11,0.18)', badgeText: 'var(--warning)', label: '주의·보류', dash: 'none' },
    BOTTLENECK: { border: 'var(--error)', bg: 'var(--card)', badgeBg: 'rgba(239,68,68,0.18)', badgeText: 'var(--error)', label: '병목 확정', dash: 'none' },
    CC: { border: 'var(--border)', bg: 'var(--content)', badgeBg: 'rgba(100,116,139,0.16)', badgeText: 'var(--muted-foreground)', label: '통보', dash: 'none' },
    WAITING: { border: 'var(--border)', bg: 'var(--content)', badgeBg: 'rgba(100,116,139,0.12)', badgeText: 'var(--muted-foreground)', label: '대기', dash: '5 3' },
  };

  let nodesSvg = '';
  nodes.forEach((n) => {
    const p = pos.get(n.key);
    if (!p) return;
    const st = palette[n.visualState] || palette.WAITING;
    const isSel = selectedTaskId && selectedTaskId === n.taskId;
    const strokeW = isSel ? 3.2 : n.visualState === 'BOTTLENECK' || n.visualState === 'ACTIVE' ? 2.4 : 1.4;
    const sysTag = n.systemOwner === 'TECHMENTOR' ? 'TechMentor' : '절세ERP';
    const sysColor = n.systemOwner === 'TECHMENTOR' ? 'var(--warning)' : 'var(--primary)';
    const reasonBadges = (n.bottleneckReasons || []).map((r) => REASON_LABELS[r] || r).join(' · ');
    const badgeText =
      n.visualState === 'BOTTLENECK' && reasonBadges
        ? `${reasonBadges}${n.overdueHours > 0 ? ` +${n.overdueHours}h` : ''}`
        : n.state === 'ON_HOLD'
          ? '보류'
          : st.label;

    const pct = n.slaHours > 0 ? Math.min(100, Math.round((n.elapsedHours / n.slaHours) * 100)) : 0;
    const barW = Math.round(((nodeW - 24) * pct) / 100);
    const timeLabel =
      n.state === 'WAITING'
        ? `선행 대기 (SLA ${n.slaHours}h)`
        : n.state === 'APPROVED'
          ? `소요 ${n.elapsedHours}h / SLA ${n.slaHours}h`
          : n.overdueHours > 0
            ? `${n.elapsedHours}h 경과 (+${n.overdueHours}h 초과)`
            : `${n.elapsedHours}h / SLA ${n.slaHours}h`;

    nodesSvg += `
      <g class="cursor-pointer" onclick="openWorkflowNodeDrawer('${escSvg(detail.id)}', '${escSvg(n.taskId)}')" role="button" tabindex="0">
        <rect x="${p.x}" y="${p.y}" width="${nodeW}" height="${nodeH}" rx="12" fill="${st.bg}" stroke="${isSel ? 'var(--foreground)' : st.border}" stroke-width="${strokeW}" stroke-dasharray="${st.dash}" />
        <rect x="${p.x + 10}" y="${p.y + 10}" width="68" height="18" rx="5" fill="var(--content)" stroke="var(--card-border)" stroke-width="1" />
        <text x="${p.x + 44}" y="${p.y + 22}" text-anchor="middle" font-size="10" font-weight="600" fill="${sysColor}">${escSvg(sysTag)}</text>
        <rect x="${p.x + 84}" y="${p.y + 10}" width="${nodeW - 94}" height="18" rx="5" fill="${st.badgeBg}" />
        <text x="${p.x + 84 + (nodeW - 94) / 2}" y="${p.y + 22}" text-anchor="middle" font-size="10" font-weight="700" fill="${st.badgeText}">${escSvg(trunc(badgeText, 18))}</text>
        <text x="${p.x + 12}" y="${p.y + 47}" font-size="12.5" font-weight="700" fill="var(--foreground)">${escSvg(trunc(n.title, 18))}</text>
        <text x="${p.x + 12}" y="${p.y + 65}" font-size="11" fill="var(--muted-foreground)">${escSvg(trunc(`${n.dept} · ${n.assigneeName}`, 24))}</text>
        <text x="${p.x + 12}" y="${p.y + 84}" font-size="10.5" fill="${n.visualState === 'BOTTLENECK' ? 'var(--error)' : 'var(--muted-foreground)'}">${escSvg(timeLabel)}</text>
        <rect x="${p.x + 12}" y="${p.y + 91}" width="${nodeW - 24}" height="5" rx="2.5" fill="var(--content)" />
        <rect x="${p.x + 12}" y="${p.y + 91}" width="${barW}" height="5" rx="2.5" fill="${st.border}" />
      </g>`;
  });

  const scaledW = Math.round(totalW * zoom);
  const scaledH = Math.round(totalH * zoom);

  return `
    <svg viewBox="0 0 ${totalW} ${totalH}" width="${scaledW}" height="${scaledH}" class="block select-none">
      <defs>
        <marker id="wf-arrow-dim" viewBox="0 0 10 10" refX="7" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M 0 1 L 8 5 L 0 9 z" fill="var(--border)" />
        </marker>
        <marker id="wf-arrow-ok" viewBox="0 0 10 10" refX="7" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M 0 1 L 8 5 L 0 9 z" fill="var(--success)" />
        </marker>
        <marker id="wf-arrow-err" viewBox="0 0 10 10" refX="7" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
          <path d="M 0 1 L 8 5 L 0 9 z" fill="var(--error)" />
        </marker>
      </defs>
      ${edgesSvg}
      ${nodesSvg}
    </svg>`;
}
