/**
 * Sprint 5-2 Frontend Helper: Excel Ctrl+V TSV/CSV Grid Parser & Confirmation-First Smart Intake Card
 */

export type RapidGridKind = 'LEDGER' | 'SO' | 'PO';

export interface RapidPasteRow {
  [key: string]: string | number;
}

export interface SmartIntakeDraft {
  kind: 'LEDGER' | 'SALES_ORDER' | 'PURCHASE_ORDER';
  summary: string;
  confidence: number;
  fields: Record<string, any>;
  missingFields: string[];
  warnings: string[];
  sourceFilename?: string;
  status?: 'PENDING' | 'COMMITTED' | 'CANCELLED';
  commitMessage?: string;
  commitTab?: string;
  docNo?: string;
}

function splitRowCells(line: string, preferTab: boolean): string[] {
  if (preferTab) {
    return line.split('\t').map((c) => c.trim());
  }
  const out: string[] = [];
  let cur = '';
  let inQuote = false;
  for (let i = 0; i < line.length; i += 1) {
    const ch = line[i];
    if (ch === '"') {
      if (inQuote && line[i + 1] === '"') {
        cur += '"';
        i += 1;
      } else {
        inQuote = !inQuote;
      }
    } else if (ch === ',' && !inQuote) {
      out.push(cur.trim());
      cur = '';
    } else {
      cur += ch;
    }
  }
  out.push(cur.trim());
  return out;
}

function cleanNumericStr(raw: string, fallback = '0'): number {
  const num = Number(String(raw || '').replace(/[^\d.-]/g, ''));
  return Number.isFinite(num) ? num : Number(fallback);
}

export function createEmptyRapidRow(kind: RapidGridKind): RapidPasteRow {
  const today = new Date().toISOString().slice(0, 10);
  if (kind === 'LEDGER') {
    return {
      date: today,
      type: '비용',
      evidence: '법인카드',
      vendor: '',
      desc: '',
      supply: 0,
      vat: 0,
      acct: '미분류',
      deduct: 'Y'
    };
  }
  return {
    partnerCode: '',
    itemCode: '',
    qty: 1,
    unitPrice: 0,
    currency: 'KRW',
    dueDate: today,
    note: ''
  };
}

export function parseClipboardGrid(rawText: string, kind: RapidGridKind): RapidPasteRow[] {
  const lines = String(rawText || '')
    .replace(/\r\n?/g, '\n')
    .split('\n')
    .map((l) => l.trimEnd())
    .filter((l) => l.trim().length > 0);
  if (lines.length === 0) return [];

  const preferTab = lines.some((l) => l.includes('\t'));
  const matrix = lines.map((l) => splitRowCells(l, preferTab));

  const firstJoin = matrix[0].join(' ').toLowerCase();
  const hasHeader =
    firstJoin.includes('거래처') ||
    firstJoin.includes('공급가') ||
    firstJoin.includes('일자') ||
    firstJoin.includes('품목') ||
    firstJoin.includes('수량') ||
    firstJoin.includes('단가') ||
    firstJoin.includes('vendor') ||
    firstJoin.includes('item');

  const dataRows = hasHeader ? matrix.slice(1) : matrix;
  const today = new Date().toISOString().slice(0, 10);

  if (kind === 'LEDGER') {
    return dataRows
      .filter((c) => c.some((v) => v.length > 0))
      .map((c) => {
        const dStr = c[0] || today;
        const normDate = /^\d{4}[-./]\d{1,2}[-./]\d{1,2}/.test(dStr)
          ? dStr.replace(/[./]/g, '-').slice(0, 10)
          : today;
        // Support both 4-col (date, vendor, desc, supply) and full 7+ col Excel rows
        if (c.length <= 4) {
          const supply = cleanNumericStr(c[3] || c[2] || '0');
          return {
            date: normDate,
            type: '비용',
            evidence: '법인카드',
            vendor: c[1] || '',
            desc: c[2] || c[1] || '',
            supply,
            vat: Math.round(supply * 0.1),
            acct: '미분류',
            deduct: 'Y'
          };
        }
        const rawType = c[1] === '매출' || c[1] === '매입' || c[1] === '비용' ? c[1] : '비용';
        const supply = cleanNumericStr(c[4] || '0');
        const vat = c[5] !== undefined && c[5] !== '' ? cleanNumericStr(c[5]) : Math.round(supply * 0.1);
        return {
          date: normDate,
          type: rawType,
          evidence: c[6] || '법인카드',
          vendor: c[2] || '',
          desc: c[3] || c[2] || '',
          supply,
          vat,
          acct: c[7] || '미분류',
          deduct: (c[8] || 'Y').toUpperCase() === 'N' ? 'N' : 'Y'
        };
      });
  }

  return dataRows
    .filter((c) => c.some((v) => v.length > 0))
    .map((c) => ({
      partnerCode: c[0] || '',
      itemCode: c[1] || '',
      qty: Math.max(1, cleanNumericStr(c[2] || '1', '1')),
      unitPrice: cleanNumericStr(c[3] || '0'),
      currency: (c[4] || 'KRW').toUpperCase(),
      dueDate: c[5] ? c[5].replace(/[./]/g, '-').slice(0, 10) : today,
      note: c[6] || ''
    }));
}

export function isSmartIntakeIntent(text: string): boolean {
  const s = String(text || '').trim();
  if (!s) return false;
  const hasDomain = /(수주|발주|전표|비용|경비|매출|매입|영수증|지출|월세|임차료)/.test(s);
  const hasAction = /(등록|입력|생성|추가|작성|발행|올려|넣어|기안)/.test(s);
  const isQuestionOnly = /\?\s*$/.test(s) || /(알려줘|보여줘|요약해줘|설명해줘|분석해줘|얼마|몇건)/.test(s);
  return hasDomain && hasAction && !isQuestionOnly;
}

export function renderIntakeConfirmCardHtml(
  msgIdx: number,
  draft: SmartIntakeDraft,
  escHtml: (v: unknown) => string
): string {
  const f = draft.fields || {};
  const status = draft.status || 'PENDING';
  const kindTitle =
    draft.kind === 'SALES_ORDER' ? '영업 수주서 (SO)' : draft.kind === 'PURCHASE_ORDER' ? '구매 발주서 (PO)' : '회계 원장 전표';

  if (status === 'COMMITTED') {
    return `<div class="mt-2 p-3 rounded-xl bg-[var(--success)]/12 border border-[var(--success)]/40 space-y-2">
      <div class="flex items-center justify-between gap-2">
        <span class="font-semibold text-[var(--success)]">✓ ${escHtml(kindTitle)} 등록 완료</span>
        <span class="font-mono text-[11px] font-semibold">${escHtml(draft.docNo || '')}</span>
      </div>
      <div class="text-[11px]">${escHtml(draft.commitMessage || draft.summary)}</div>
      ${
        draft.commitTab
          ? `<button type="button" onclick="switchTab('${escHtml(draft.commitTab)}')" class="btn-secondary h-7 px-2.5 rounded-lg text-[11px] font-medium">해당 메뉴에서 바로 확인 →</button>`
          : ''
      }
    </div>`;
  }
  if (status === 'CANCELLED') {
    return `<div class="mt-2 p-2.5 rounded-xl bg-[var(--content)] border border-[var(--card-border)] text-[11px] text-[var(--muted-foreground)]">
      입력 미리보기가 취소되었습니다. (${escHtml(draft.summary)})
    </div>`;
  }

  const missingSet = new Set(draft.missingFields || []);
  const fieldErrCls = (k: string) => (missingSet.has(k) ? 'border-[var(--warning)] bg-[var(--warning)]/10' : 'border-[var(--border)] bg-[var(--card)]');

  const formFieldsHtml =
    draft.kind === 'LEDGER'
      ? `<div class="grid grid-cols-2 gap-2 text-[11px]">
          <label class="space-y-0.5 block"><span class="text-[var(--muted-foreground)]">일자</span><input id="intake-f-${msgIdx}-date" type="date" value="${escHtml(f.date || '')}" class="w-full px-2 py-1 rounded border ${fieldErrCls('date')}" /></label>
          <label class="space-y-0.5 block"><span class="text-[var(--muted-foreground)]">구분</span><select id="intake-f-${msgIdx}-type" class="w-full px-2 py-1 rounded border border-[var(--border)] bg-[var(--card)]">
            <option value="비용" ${f.type === '비용' ? 'selected' : ''}>비용</option>
            <option value="매입" ${f.type === '매입' ? 'selected' : ''}>매입</option>
            <option value="매출" ${f.type === '매출' ? 'selected' : ''}>매출</option>
          </select></label>
          <label class="space-y-0.5 block"><span class="text-[var(--muted-foreground)]">거래처 ${missingSet.has('vendor') ? '<em class="text-[var(--warning)]">(필수)</em>' : ''}</span><input id="intake-f-${msgIdx}-vendor" type="text" value="${escHtml(f.vendor || '')}" placeholder="거래처명" class="w-full px-2 py-1 rounded border ${fieldErrCls('vendor')}" /></label>
          <label class="space-y-0.5 block"><span class="text-[var(--muted-foreground)]">공급가액 ${missingSet.has('supply') ? '<em class="text-[var(--warning)]">(필수)</em>' : ''}</span><input id="intake-f-${msgIdx}-supply" type="number" value="${Number(f.supply || 0)}" class="w-full px-2 py-1 rounded border tabular-nums text-right ${fieldErrCls('supply')}" /></label>
          <label class="space-y-0.5 block"><span class="text-[var(--muted-foreground)]">부가세</span><input id="intake-f-${msgIdx}-vat" type="number" value="${Number(f.vat || 0)}" class="w-full px-2 py-1 rounded border border-[var(--border)] bg-[var(--card)] tabular-nums text-right" /></label>
          <label class="space-y-0.5 block"><span class="text-[var(--muted-foreground)]">증빙 유형</span><input id="intake-f-${msgIdx}-evidence" type="text" value="${escHtml(f.evidence || '법인카드')}" class="w-full px-2 py-1 rounded border border-[var(--border)] bg-[var(--card)]" /></label>
          <label class="col-span-2 space-y-0.5 block"><span class="text-[var(--muted-foreground)]">적요</span><input id="intake-f-${msgIdx}-desc" type="text" value="${escHtml(f.desc || '')}" class="w-full px-2 py-1 rounded border border-[var(--border)] bg-[var(--card)]" /></label>
        </div>`
      : `<div class="grid grid-cols-2 gap-2 text-[11px]">
          <label class="space-y-0.5 block"><span class="text-[var(--muted-foreground)]">거래처 코드·명 ${missingSet.has('partnerCode') ? '<em class="text-[var(--warning)]">(필수)</em>' : ''}</span><input id="intake-f-${msgIdx}-partner" list="${draft.kind === 'SALES_ORDER' ? 'erp-dl-customers' : 'erp-dl-suppliers'}" type="text" value="${escHtml(f.partnerCode || f.partnerName || '')}" placeholder="코드 또는 거래처명" class="w-full px-2 py-1 rounded border ${fieldErrCls('partnerCode')}" /></label>
          <label class="space-y-0.5 block"><span class="text-[var(--muted-foreground)]">품목 코드·명 ${missingSet.has('itemCode') ? '<em class="text-[var(--warning)]">(필수)</em>' : ''}</span><input id="intake-f-${msgIdx}-item" list="erp-dl-items" type="text" value="${escHtml(f.itemCode || f.itemName || '')}" placeholder="품목코드" class="w-full px-2 py-1 rounded border ${fieldErrCls('itemCode')}" /></label>
          <label class="space-y-0.5 block"><span class="text-[var(--muted-foreground)]">수량</span><input id="intake-f-${msgIdx}-qty" type="number" min="1" value="${Number(f.qty || 1)}" class="w-full px-2 py-1 rounded border border-[var(--border)] bg-[var(--card)] tabular-nums text-right" /></label>
          <label class="space-y-0.5 block"><span class="text-[var(--muted-foreground)]">단가 ${missingSet.has('unitPrice') ? '<em class="text-[var(--warning)]">(확인)</em>' : ''}</span><input id="intake-f-${msgIdx}-unitPrice" type="number" min="0" value="${Number(f.unitPrice || 0)}" class="w-full px-2 py-1 rounded border tabular-nums text-right ${fieldErrCls('unitPrice')}" /></label>
          <label class="space-y-0.5 block"><span class="text-[var(--muted-foreground)]">통화</span><input id="intake-f-${msgIdx}-currency" type="text" value="${escHtml(f.currency || 'KRW')}" class="w-full px-2 py-1 rounded border border-[var(--border)] bg-[var(--card)] uppercase" /></label>
          <label class="space-y-0.5 block"><span class="text-[var(--muted-foreground)]">납기일</span><input id="intake-f-${msgIdx}-dueDate" type="date" value="${escHtml(f.dueDate || '')}" class="w-full px-2 py-1 rounded border border-[var(--border)] bg-[var(--card)]" /></label>
        </div>`;

  const warningsHtml =
    (draft.warnings || []).length > 0
      ? `<div class="p-2 rounded-lg bg-[var(--warning)]/12 border border-[var(--warning)]/35 text-[11px] text-[var(--warning)] space-y-0.5">${draft.warnings
          .map((w) => `<div>⚠ ${escHtml(w)}</div>`)
          .join('')}</div>`
      : '';

  return `<div class="mt-2 p-3 rounded-xl bg-[var(--content)]/80 border border-[var(--primary)]/40 space-y-2.5">
    <div class="flex items-center justify-between gap-2">
      <span class="font-semibold text-[var(--primary)]">원샷 입력 미리보기 · ${escHtml(kindTitle)}</span>
      <span class="px-1.5 py-0.5 rounded bg-[var(--card)] border border-[var(--card-border)] text-[10px] tabular-nums">신뢰도 ${Math.round((draft.confidence || 0.8) * 100)}%</span>
    </div>
    ${warningsHtml}
    ${formFieldsHtml}
    <div class="flex items-center justify-end gap-2 pt-1 border-t border-[var(--card-border)]">
      <button type="button" onclick="cancelAiIntakeCard(${msgIdx})" class="btn-secondary h-7 px-2.5 rounded-lg text-[11px]">취소</button>
      <button type="button" onclick="commitAiIntakeCard(${msgIdx})" class="btn-ai-submit h-7 px-3 rounded-lg text-[11px] font-semibold">확인 · 즉시 등록</button>
    </div>
  </div>`;
}
