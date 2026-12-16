/** Sprint 4-3: Adaptive Multi-Format Document Import & Inline Staging Review Grid */

export type ImportDocKind = 'SO' | 'QUOTE' | 'PO';

export interface ImportIssue {
  field: string;
  severity: 'error' | 'warning';
  message: string;
}

export interface ImportStagingRow {
  rowIndex: number;
  partnerCode: string;
  partnerName: string;
  bizNo?: string;
  contactName?: string;
  contactPhone?: string;
  paymentTerms?: string;
  itemCode: string;
  itemName: string;
  spec: string;
  qty: number;
  unitPrice: number;
  suggestedUnitPrice?: number;
  suggestedPriceSource?: string;
  dueDate: string;
  currency: string;
  note: string;
  isNewPartner?: boolean;
  isNewItem?: boolean;
  issues: ImportIssue[];
  status: 'READY' | 'WARNING' | 'ERROR';
}

export interface ImportColumnMappingItem {
  sourceIndex: number;
  sourceHeader: string;
  targetField: string;
  targetLabel: string;
}

export interface ImportTargetFieldOption {
  key: string;
  label: string;
}

export interface ImportPreviewPayload {
  docKind: ImportDocKind;
  filename: string;
  detectedFormat: string;
  headerRowIndex: number;
  sourceHeaders: string[];
  columnMapping: ImportColumnMappingItem[];
  availableTargetFields?: ImportTargetFieldOption[];
  rawDataRows?: string[][];
  metaHints?: { partnerName?: string; dueDate?: string; currency?: string };
  warnings: string[];
  summary: {
    totalRows: number;
    readyCount: number;
    warningCount: number;
    errorCount: number;
    newPartnersCount: number;
    newItemsCount: number;
  };
  rows: ImportStagingRow[];
}

export interface ErpDocImportCallbacks {
  apiPostForm: <T = any>(url: string, formData: FormData) => Promise<T>;
  apiPost: <T = any>(url: string, body?: unknown) => Promise<T>;
  escHtml: (str: unknown) => string;
  showToast: (msg: string) => void;
  onCommitted: (kind: ImportDocKind, result: any) => Promise<void> | void;
}

const KIND_LABELS: Record<ImportDocKind, { title: string; partnerCol: string; dateCol: string }> = {
  SO: { title: '수주 (SO)', partnerCol: '고객사', dateCol: '납기일' },
  QUOTE: { title: '견적 (Quote)', partnerCol: '고객사', dateCol: '유효일' },
  PO: { title: '발주 (PO)', partnerCol: '공급사', dateCol: '입고예정일' }
};

export class ErpDocImportDrawerController {
  private cb: ErpDocImportCallbacks;
  private docKind: ImportDocKind = 'SO';
  private container: HTMLElement | null = null;
  private preview: ImportPreviewPayload | null = null;
  private rows: ImportStagingRow[] = [];
  private columnOverrides: Record<string, string> = {};
  private skippedNotice = '';
  private filterIssuesOnly = false;
  private autoCreateMissing = true;
  private allowIncompleteWarnings = true;
  private isUploading = false;
  private isCommitting = false;

  constructor(callbacks: ErpDocImportCallbacks) {
    this.cb = callbacks;
  }

  public init(kind: ImportDocKind): void {
    if (this.docKind !== kind) {
      this.preview = null;
      this.rows = [];
      this.columnOverrides = {};
      this.skippedNotice = '';
      this.filterIssuesOnly = false;
    }
    this.docKind = kind;
  }

  private revalidateRow(r: ImportStagingRow): ImportStagingRow {
    const issues: ImportIssue[] = [];
    if (!String(r.partnerName || '').trim() && !String(r.partnerCode || '').trim()) {
      issues.push({ field: 'partnerName', severity: 'error', message: '거래처명 누락' });
    }
    if (!String(r.itemName || '').trim() && !String(r.itemCode || '').trim()) {
      issues.push({ field: 'itemName', severity: 'error', message: '품목명/코드 누락' });
    }
    if (!(Number(r.qty) > 0)) {
      issues.push({ field: 'qty', severity: 'error', message: '수량 0 이하' });
    }
    if (!(Number(r.unitPrice) > 0)) {
      issues.push({ field: 'unitPrice', severity: 'warning', message: '단가 미입력(0원)' });
    }
    if (!String(r.dueDate || '').trim()) {
      issues.push({ field: 'dueDate', severity: 'warning', message: '일자 미입력' });
    }
    const hasErr = issues.some((x) => x.severity === 'error');
    const hasWarn = issues.some((x) => x.severity === 'warning');
    return {
      ...r,
      issues,
      status: hasErr ? 'ERROR' : hasWarn ? 'WARNING' : 'READY'
    };
  }

  private getFieldSeverity(row: ImportStagingRow, field: string): 'error' | 'warning' | null {
    const match = row.issues.find((i) => i.field === field);
    return match ? match.severity : null;
  }

  private focusCell(rowIdx: number, field: string): void {
    if (!this.container) return;
    const selector = `[data-import-row="${rowIdx}"][data-import-field="${field}"]`;
    const el = this.container.querySelector(selector) as HTMLElement | null;
    if (el) {
      el.scrollIntoView({ behavior: 'smooth', block: 'center' });
      el.focus();
      el.style.boxShadow = '0 0 0 2px var(--warning)';
      setTimeout(() => {
        el.style.boxShadow = '';
      }, 1600);
    }
  }

  private async handleFileSelected(file: File): Promise<void> {
    if (!file || this.isUploading) return;
    this.isUploading = true;
    this.render();
    try {
      const fd = new FormData();
      fd.append('docKind', this.docKind);
      fd.append('file', file);
      const res = await this.cb.apiPostForm<ImportPreviewPayload>('/api/erp/import/preview', fd);
      this.preview = res;
      this.rows = (res.rows || []).map((r) => this.revalidateRow(r));
      this.columnOverrides = {};
      (res.columnMapping || []).forEach((m) => {
        this.columnOverrides[String(m.sourceIndex)] = m.targetField;
      });
      this.skippedNotice = '';
      this.filterIssuesOnly = false;
      this.cb.showToast(`"${file.name}" 양식 분석 완료 (${this.rows.length}행 인식)`);
    } catch (err: any) {
      this.cb.showToast(err?.message || '파일 분석 실패');
    } finally {
      this.isUploading = false;
      this.render();
    }
  }

  private async handleRemapColumn(colIdx: number, targetField: string): Promise<void> {
    if (!this.preview) return;
    if (targetField) {
      // Remove duplicate assignment if another column had this targetField
      Object.keys(this.columnOverrides).forEach((k) => {
        if (k !== String(colIdx) && this.columnOverrides[k] === targetField) {
          delete this.columnOverrides[k];
        }
      });
      this.columnOverrides[String(colIdx)] = targetField;
    } else {
      delete this.columnOverrides[String(colIdx)];
    }
    try {
      const res = await this.cb.apiPost<any>('/api/erp/import/remap', {
        docKind: this.docKind,
        sourceHeaders: this.preview.sourceHeaders || [],
        rawDataRows: this.preview.rawDataRows || [],
        columnOverrides: this.columnOverrides,
        metaHints: this.preview.metaHints || {}
      });
      this.preview.columnMapping = res.columnMapping || [];
      this.preview.summary = res.summary || this.preview.summary;
      this.rows = (res.rows || []).map((r: ImportStagingRow) => this.revalidateRow(r));
      this.render();
    } catch (err: any) {
      this.cb.showToast(err?.message || '컬럼 재매핑 실패');
    }
  }

  private async handleCommit(): Promise<void> {
    if (this.isCommitting || this.rows.length === 0) return;
    this.isCommitting = true;
    this.render();
    try {
      const res = await this.cb.apiPost<any>('/api/erp/import/commit', {
        docKind: this.docKind,
        autoCreateMissing: this.autoCreateMissing,
        allowIncompleteWarnings: this.allowIncompleteWarnings,
        rows: this.rows
      });
      const skipped: Array<{ rowIndex: number; reason: string }> = Array.isArray(res?.skippedRows) ? res.skippedRows : [];
      await this.cb.onCommitted(this.docKind, res);
      if (skipped.length > 0) {
        const skipIdxSet = new Set(skipped.map((s) => Number(s.rowIndex)));
        this.rows = this.rows.filter((_, idx) => skipIdxSet.has(idx)).map((r) => this.revalidateRow(r));
        this.skippedNotice = `문서 ${Number(res?.createdCount || 0)}건 등록 완료 · 미등록(건너뜀) ${skipped.length}건이 아래에 남아 있습니다. 오류를 수정 후 다시 등록하세요.`;
        this.filterIssuesOnly = false;
      } else {
        this.preview = null;
        this.rows = [];
        this.columnOverrides = {};
        this.skippedNotice = '';
      }
    } catch (err: any) {
      this.cb.showToast(err?.message || '일괄 등록 실패');
    } finally {
      this.isCommitting = false;
      this.render();
    }
  }

  public renderDrawerContent(container: HTMLElement): void {
    this.container = container;
    this.render();
  }

  private render(): void {
    const host = this.container;
    if (!host) return;
    const esc = this.cb.escHtml;
    const meta = KIND_LABELS[this.docKind];

    const errCount = this.rows.filter((r) => r.status === 'ERROR').length;
    const warnCount = this.rows.filter((r) => r.status === 'WARNING').length;
    const readyCount = this.rows.filter((r) => r.status === 'READY').length;
    const visibleRows = this.filterIssuesOnly
      ? this.rows.map((r, i) => ({ r, i })).filter(({ r }) => r.status !== 'READY')
      : this.rows.map((r, i) => ({ r, i }));

    const firstIssue = (() => {
      for (let i = 0; i < this.rows.length; i++) {
        const r = this.rows[i];
        const e = r.issues.find((x) => x.severity === 'error') || r.issues[0];
        if (e) return { rowIdx: i, field: e.field, label: e.message };
      }
      return null;
    })();

    host.innerHTML = `<div class="space-y-4 text-xs">
      <div id="erp-import-dropzone" class="p-4 rounded-xl border-2 border-dashed border-[var(--border)] hover:border-[var(--primary)] bg-[var(--content)]/60 transition-colors space-y-2.5">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <div>
            <div class="font-semibold text-sm">${esc(meta.title)} 파일 일괄 입력 (양식 자동 분석·재배치)</div>
            <div class="text-[11px] text-[var(--muted-foreground)] mt-0.5">
              사내 고유 양식 그대로 업로드하세요. <strong>Excel(.xlsx/.xls) · CSV · Word(.docx) · 한글(.hwpx/.hwp) · PDF</strong> 열 제목을 자동 인식해 시스템 입력 양식에 맞게 재배치합니다.
            </div>
          </div>
          <div class="flex items-center gap-1.5">
            <a href="/api/erp/import/sample-csv?docKind=${encodeURIComponent(this.docKind)}" class="btn-secondary h-7 px-2.5 rounded-lg inline-flex items-center text-[11px]">예시 CSV</a>
            <label class="btn-primary h-7 px-3 rounded-lg inline-flex items-center cursor-pointer font-medium">
              <span>${this.isUploading ? '분석 중...' : '파일 선택'}</span>
              <input id="erp-import-file-input" type="file" accept=".xlsx,.xlsm,.xls,.csv,.tsv,.txt,.docx,.hwpx,.hwp,.pdf" class="hidden" ${this.isUploading ? 'disabled' : ''} />
            </label>
          </div>
        </div>
        <div class="text-[11px] text-[var(--muted-foreground)]">이 영역으로 파일을 드래그해서 놓을 수도 있습니다. (최대 15MB)</div>
      </div>

      ${
        this.preview
          ? `<div class="p-3.5 rounded-xl bg-[var(--content)] border border-[var(--border)] space-y-2.5">
              <div class="flex flex-wrap items-center justify-between gap-2">
                <div class="flex flex-wrap items-center gap-2">
                  <span class="px-2 py-0.5 rounded bg-[var(--primary)]/15 text-[var(--primary)] font-semibold">${esc(this.preview.detectedFormat)}</span>
                  <span class="font-medium">${esc(this.preview.filename)}</span>
                  <span class="text-[var(--muted-foreground)]">· 총 ${this.rows.length}행 (정상 ${readyCount} / 보완권장 ${warnCount} / 오류 ${errCount})</span>
                </div>
                <div class="flex items-center gap-1.5">
                  <button type="button" id="erp-import-filter-all" class="${!this.filterIssuesOnly ? 'btn-primary' : 'btn-secondary'} h-6 px-2 rounded text-[11px]">전체 (${this.rows.length})</button>
                  <button type="button" id="erp-import-filter-err" class="${this.filterIssuesOnly ? 'btn-primary' : 'btn-secondary'} h-6 px-2 rounded text-[11px]">오류·보완만 (${errCount + warnCount})</button>
                </div>
              </div>
              ${
                (this.preview.sourceHeaders || []).length > 0 && (this.preview.rawDataRows || []).length > 0
                  ? `<div class="space-y-1.5 text-[11px]">
                      <div class="text-[var(--muted-foreground)]">자동 양식 매핑 결과 (다르면 아래 드롭다운에서 직접 재지정 가능):</div>
                      <div class="flex flex-wrap items-center gap-1.5">
                        ${this.preview.sourceHeaders
                          .map((hdr, colIdx) => {
                            const curTarget = this.columnOverrides[String(colIdx)] || '';
                            const opts = (this.preview?.availableTargetFields || [])
                              .map((tf) => `<option value="${esc(tf.key)}" ${curTarget === tf.key ? 'selected' : ''}>${esc(tf.label)}</option>`)
                              .join('');
                            return `<div class="inline-flex items-center gap-1 px-2 py-1 rounded bg-[var(--card)] border border-[var(--border)]">
                              <span class="font-medium">${esc(hdr || `열${colIdx + 1}`)}</span>
                              <span class="text-[var(--muted-foreground)]">→</span>
                              <select data-import-remap-col="${colIdx}" class="px-1 py-0.5 rounded bg-[var(--content)] border border-[var(--border)] text-[var(--primary)] font-semibold">
                                <option value="">(무시)</option>
                                ${opts}
                              </select>
                            </div>`;
                          })
                          .join('')}
                      </div>
                    </div>`
                  : this.preview.columnMapping.length > 0
                    ? `<div class="flex flex-wrap items-center gap-1.5 text-[11px]">
                        <span class="text-[var(--muted-foreground)] mr-1">자동 매핑 결과:</span>
                        ${this.preview.columnMapping
                          .map(
                            (m) =>
                              `<span class="px-2 py-0.5 rounded bg-[var(--card)] border border-[var(--border)]">${esc(m.sourceHeader)} → <strong class="text-[var(--primary)]">${esc(m.targetLabel)}</strong></span>`
                          )
                          .join('')}
                      </div>`
                    : ''
              }
              ${
                this.skippedNotice
                  ? `<div class="p-2 rounded-lg bg-[var(--warning)]/15 border border-[var(--warning)]/50 text-[11px] font-medium text-[var(--warning)]">${esc(this.skippedNotice)}</div>`
                  : ''
              }
              ${
                this.preview.warnings.length > 0
                  ? `<div class="p-2 rounded-lg bg-[var(--warning)]/12 border border-[var(--warning)]/40 text-[11px] text-[var(--warning)]">${this.preview.warnings.map((w) => esc(w)).join('<br/>')}</div>`
                  : ''
              }
              ${
                firstIssue
                  ? `<button type="button" id="erp-import-jump-first" class="w-full text-left px-3 py-2 rounded-lg bg-[var(--warning)]/12 border border-[var(--warning)]/40 hover:border-[var(--warning)] flex items-center justify-between gap-2 transition-colors">
                      <span>필수/권장 확인 <strong>${errCount + warnCount}건</strong> (${firstIssue.rowIdx + 1}행: ${esc(firstIssue.label)})</span>
                      <span class="text-[11px] font-semibold text-[var(--warning)]">클릭해 바로 수정 →</span>
                    </button>`
                  : ''
              }
            </div>`
          : ''
      }

      ${
        this.rows.length > 0
          ? `<div class="space-y-2">
              <div class="flex items-center justify-between">
                <span class="font-semibold">검수 및 인라인 수정 (셀 값을 클릭해 바로 수정 또는 불량 행 삭제)</span>
                <button type="button" id="erp-import-add-row" class="btn-secondary h-7 px-2.5 rounded-lg text-[11px]">+ 빈 행 추가</button>
              </div>
              <div class="rounded-xl border border-[var(--border)] overflow-x-auto max-h-[420px] overflow-y-auto">
                <table class="w-full text-left border-collapse min-w-[780px]">
                  <thead class="bg-[var(--content)] text-[var(--muted-foreground)] sticky top-0 z-10">
                    <tr>
                      <th class="py-2 px-2 w-10">#</th>
                      <th class="py-2 px-2">${esc(meta.partnerCol)}</th>
                      <th class="py-2 px-2">품목명 / 품목코드</th>
                      <th class="py-2 px-2 w-20 text-right">수량</th>
                      <th class="py-2 px-2 w-28 text-right">단가</th>
                      <th class="py-2 px-2 w-20">통화</th>
                      <th class="py-2 px-2 w-32">${esc(meta.dateCol)}</th>
                      <th class="py-2 px-2">비고 · 점검상태</th>
                      <th class="py-2 px-2 w-12 text-center">삭제</th>
                    </tr>
                  </thead>
                  <tbody class="divide-y divide-[var(--card-border)]">
                    ${visibleRows
                      .map(({ r, i }) => {
                        const cellCls = (field: string, extra = '') => {
                          const sev = this.getFieldSeverity(r, field);
                          const border =
                            sev === 'error'
                              ? 'border-[var(--error)] bg-[var(--error)]/10'
                              : sev === 'warning'
                                ? 'border-[var(--warning)] bg-[var(--warning)]/10'
                                : 'border-[var(--border)] bg-[var(--content)]';
                          return `w-full px-1.5 py-1 rounded border ${border} ${extra}`;
                        };
                        return `<tr class="align-top hover:bg-[var(--content)]/40">
                          <td class="py-1.5 px-2 tabular-nums text-[var(--muted-foreground)]">
                            <div>${i + 1}</div>
                            <div class="text-[10px] font-semibold ${
                              r.status === 'ERROR'
                                ? 'text-[var(--error)]'
                                : r.status === 'WARNING'
                                  ? 'text-[var(--warning)]'
                                  : 'text-[var(--success)]'
                            }">${r.status}</div>
                          </td>
                          <td class="py-1.5 px-2 space-y-1">
                            <input data-import-row="${i}" data-import-field="partnerName" type="text" value="${esc(r.partnerName)}" placeholder="거래처명" class="${cellCls('partnerName')}" />
                            <div class="flex items-center gap-1 text-[10px] text-[var(--muted-foreground)]">
                              <span class="font-mono">${esc(r.partnerCode || '자동채번')}</span>
                              ${r.isNewPartner && r.partnerName ? '<span class="px-1 rounded bg-[var(--primary)]/15 text-[var(--primary)]">신규생성</span>' : ''}
                            </div>
                          </td>
                          <td class="py-1.5 px-2 space-y-1">
                            <input data-import-row="${i}" data-import-field="itemName" type="text" value="${esc(r.itemName || r.itemCode)}" placeholder="품목명 또는 코드" class="${cellCls('itemName')}" />
                            <div class="flex items-center gap-1 text-[10px] text-[var(--muted-foreground)]">
                              <span class="font-mono">${esc(r.itemCode || '자동채번')}</span>
                              ${r.isNewItem && (r.itemName || r.itemCode) ? '<span class="px-1 rounded bg-[var(--primary)]/15 text-[var(--primary)]">신규생성</span>' : ''}
                            </div>
                          </td>
                          <td class="py-1.5 px-2">
                            <input data-import-row="${i}" data-import-field="qty" type="number" min="0" step="any" value="${r.qty}" class="${cellCls('qty', 'text-right tabular-nums')}" />
                          </td>
                          <td class="py-1.5 px-2 space-y-1">
                            <input data-import-row="${i}" data-import-field="unitPrice" type="number" min="0" step="any" value="${r.unitPrice}" class="${cellCls('unitPrice', 'text-right tabular-nums')}" />
                            ${
                              r.unitPrice <= 0 && (r.suggestedUnitPrice || 0) > 0
                                ? `<button type="button" data-import-suggest="${i}" class="text-[10px] text-[var(--primary)] hover:underline">${esc(r.suggestedPriceSource || '권장가')} ${Number(r.suggestedUnitPrice).toLocaleString('ko-KR')}</button>`
                                : ''
                            }
                          </td>
                          <td class="py-1.5 px-2">
                            <select data-import-row="${i}" data-import-field="currency" class="w-full px-1 py-1 rounded border border-[var(--border)] bg-[var(--content)]">
                              <option value="KRW" ${r.currency === 'KRW' ? 'selected' : ''}>KRW</option>
                              <option value="USD" ${r.currency === 'USD' ? 'selected' : ''}>USD</option>
                              <option value="EUR" ${r.currency === 'EUR' ? 'selected' : ''}>EUR</option>
                              <option value="JPY" ${r.currency === 'JPY' ? 'selected' : ''}>JPY</option>
                            </select>
                          </td>
                          <td class="py-1.5 px-2">
                            <input data-import-row="${i}" data-import-field="dueDate" type="date" value="${esc(r.dueDate)}" class="${cellCls('dueDate')}" />
                          </td>
                          <td class="py-1.5 px-2 space-y-1">
                            <input data-import-row="${i}" data-import-field="note" type="text" value="${esc(r.note)}" placeholder="비고" class="w-full px-1.5 py-1 rounded border border-[var(--border)] bg-[var(--content)]" />
                            ${
                              r.issues.length > 0
                                ? `<div class="flex flex-wrap gap-1">${r.issues
                                    .map(
                                      (iss) =>
                                        `<button type="button" data-import-focus-row="${i}" data-import-focus-field="${esc(iss.field)}" class="px-1.5 py-0.5 rounded text-[10px] ${
                                          iss.severity === 'error'
                                            ? 'bg-[var(--error)]/15 text-[var(--error)]'
                                            : 'bg-[var(--warning)]/15 text-[var(--warning)]'
                                        }">${esc(iss.message)}</button>`
                                    )
                                    .join('')}</div>`
                                : ''
                            }
                          </td>
                          <td class="py-1.5 px-2 text-center">
                            <button type="button" data-import-del="${i}" class="btn-secondary h-7 px-2 rounded text-[var(--error)]" title="행 삭제">✕</button>
                          </td>
                        </tr>`;
                      })
                      .join('')}
                  </tbody>
                </table>
              </div>

              <div class="p-3 rounded-xl bg-[var(--content)] border border-[var(--border)] flex flex-wrap items-center justify-between gap-3">
                <div class="space-y-1">
                  <label class="inline-flex items-center gap-1.5 cursor-pointer mr-4">
                    <input id="erp-import-opt-autocreate" type="checkbox" ${this.autoCreateMissing ? 'checked' : ''} />
                    <span>미등록 거래처·품목 자동 생성 (코드 자동 채번)</span>
                  </label>
                  <label class="inline-flex items-center gap-1.5 cursor-pointer">
                    <input id="erp-import-opt-incomplete" type="checkbox" ${this.allowIncompleteWarnings ? 'checked' : ''} />
                    <span>단가·일자 미입력 행도 등록 후 상단 '입력점검' 알림으로 보완</span>
                  </label>
                </div>
                <button type="button" id="erp-import-commit-btn" class="btn-primary h-8 px-4 rounded-lg font-semibold" ${this.isCommitting ? 'disabled' : ''}>
                  ${this.isCommitting ? '일괄 등록 중...' : `일괄 등록 확정 (${this.rows.length - errCount}건)`}
                </button>
              </div>
            </div>`
          : ''
      }
    </div>`;

    this.bindEvents();
  }

  private bindEvents(): void {
    const host = this.container;
    if (!host) return;

    const fileInput = host.querySelector('#erp-import-file-input') as HTMLInputElement | null;
    fileInput?.addEventListener('change', () => {
      const f = fileInput.files?.[0];
      if (f) void this.handleFileSelected(f);
    });

    const dropzone = host.querySelector('#erp-import-dropzone') as HTMLElement | null;
    dropzone?.addEventListener('dragover', (e) => {
      e.preventDefault();
      dropzone.classList.add('border-[var(--primary)]');
    });
    dropzone?.addEventListener('dragleave', () => {
      dropzone.classList.remove('border-[var(--primary)]');
    });
    dropzone?.addEventListener('drop', (e) => {
      e.preventDefault();
      dropzone.classList.remove('border-[var(--primary)]');
      const f = e.dataTransfer?.files?.[0];
      if (f) void this.handleFileSelected(f);
    });

    host.querySelector('#erp-import-filter-all')?.addEventListener('click', () => {
      this.filterIssuesOnly = false;
      this.render();
    });
    host.querySelector('#erp-import-filter-err')?.addEventListener('click', () => {
      this.filterIssuesOnly = true;
      this.render();
    });
    host.querySelector('#erp-import-jump-first')?.addEventListener('click', () => {
      for (let i = 0; i < this.rows.length; i++) {
        const e = this.rows[i].issues.find((x) => x.severity === 'error') || this.rows[i].issues[0];
        if (e) {
          this.focusCell(i, e.field);
          break;
        }
      }
    });

    host.querySelector('#erp-import-add-row')?.addEventListener('click', () => {
      this.rows.push(
        this.revalidateRow({
          rowIndex: this.rows.length,
          partnerCode: '',
          partnerName: '',
          itemCode: '',
          itemName: '',
          spec: '',
          qty: 1,
          unitPrice: 0,
          dueDate: '',
          currency: 'KRW',
          note: '',
          isNewPartner: false,
          isNewItem: false,
          issues: [],
          status: 'ERROR'
        })
      );
      this.render();
      this.focusCell(this.rows.length - 1, 'partnerName');
    });

    host.querySelectorAll('[data-import-row]').forEach((el) => {
      const evt = el.tagName === 'SELECT' || (el as HTMLInputElement).type === 'date' ? 'change' : 'change';
      el.addEventListener(evt, () => {
        const idx = Number((el as HTMLElement).dataset.importRow);
        const field = String((el as HTMLElement).dataset.importField || '');
        const row = this.rows[idx];
        if (!row) return;
        const val = (el as HTMLInputElement | HTMLSelectElement).value;
        if (field === 'qty' || field === 'unitPrice') {
          (row as any)[field] = Number(val || 0);
        } else {
          (row as any)[field] = val;
          if (field === 'partnerName') {
            row.partnerCode = '';
            row.isNewPartner = Boolean(val.trim());
          } else if (field === 'itemName') {
            row.itemCode = '';
            row.isNewItem = Boolean(val.trim());
          }
        }
        this.rows[idx] = this.revalidateRow(row);
        this.render();
      });
    });

    host.querySelectorAll('[data-import-del]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const idx = Number((btn as HTMLElement).dataset.importDel);
        if (!Number.isNaN(idx)) {
          this.rows.splice(idx, 1);
          this.render();
        }
      });
    });

    host.querySelectorAll('[data-import-suggest]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const idx = Number((btn as HTMLElement).dataset.importSuggest);
        const row = this.rows[idx];
        if (row && (row.suggestedUnitPrice || 0) > 0) {
          row.unitPrice = Number(row.suggestedUnitPrice);
          this.rows[idx] = this.revalidateRow(row);
          this.render();
        }
      });
    });

    host.querySelectorAll('[data-import-focus-row]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const idx = Number((btn as HTMLElement).dataset.importFocusRow);
        const field = String((btn as HTMLElement).dataset.importFocusField || 'partnerName');
        this.focusCell(idx, field);
      });
    });

    const optAuto = host.querySelector('#erp-import-opt-autocreate') as HTMLInputElement | null;
    optAuto?.addEventListener('change', () => {
      this.autoCreateMissing = Boolean(optAuto.checked);
    });
    const optInc = host.querySelector('#erp-import-opt-incomplete') as HTMLInputElement | null;
    optInc?.addEventListener('change', () => {
      this.allowIncompleteWarnings = Boolean(optInc.checked);
    });

    host.querySelector('#erp-import-commit-btn')?.addEventListener('click', () => {
      void this.handleCommit();
    });

    host.querySelectorAll('[data-import-remap-col]').forEach((sel) => {
      sel.addEventListener('change', () => {
        const colIdx = Number((sel as HTMLElement).dataset.importRemapCol);
        const val = (sel as HTMLSelectElement).value;
        if (!Number.isNaN(colIdx)) void this.handleRemapColumn(colIdx, val);
      });
    });
  }
}
