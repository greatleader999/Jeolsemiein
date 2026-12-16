/**
 * Smart Item/Partner Autocomplete Picker + Multi-Line Quote/SO/PO Drawer Editor.
 * Zero code memorization: shows item names, codes, available stock, and standard costs.
 */

export interface PickerItem {
  id: number;
  itemCode: string;
  name: string;
  itemType: string;
  spec: string;
  uom: string;
  standardCost: number;
  currency: string;
  safetyStock?: number;
  leadTimeDays?: number;
  revLabel: string;
  onHand: number;
  availableQty: number;
}

export interface PickerPartner {
  id: number;
  partnerCode: string;
  name: string;
  partnerType: string;
  currency: string;
  paymentTerms: string;
  creditLimit: number;
  bizNo: string;
  contactName?: string;
  contactEmail?: string;
  contactPhone?: string;
}

export interface PickerCatalog {
  items: PickerItem[];
  partners: PickerPartner[];
}

export type MultiDocKind = 'QUOTE' | 'SO' | 'PO';

export interface MultiDocLine {
  itemCode: string;
  qty: number;
  unitPrice: number;
}

export interface MultiDocHost {
  apiPost: <T = any>(url: string, body?: unknown) => Promise<T>;
  escHtml: (str: any) => string;
  showToast: (msg: string) => void;
  closeDrawer: () => void;
  onCreated: (kind: MultiDocKind) => Promise<void>;
  onQuickCreatePartner?: (kind: MultiDocKind) => void;
  onQuickCreateItem?: (kind: MultiDocKind) => void;
}

function escAttr(v: string): string {
  return String(v || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

export function syncSmartPickerDatalists(catalog: PickerCatalog): void {
  const itemDl = document.getElementById('erp-dl-items');
  if (itemDl) {
    itemDl.innerHTML = catalog.items
      .map(
        (it) =>
          `<option value="${escAttr(it.itemCode)}">${escAttr(`${it.name} · [${it.itemType}] 가용 ${it.availableQty} ${it.uom} · 표준원가 ${it.standardCost.toLocaleString('ko-KR')}원`)}</option>`
      )
      .join('');
  }

  const custs = catalog.partners.filter((p) => p.partnerType === 'CUSTOMER' || p.partnerType === 'BOTH');
  const supps = catalog.partners.filter((p) => p.partnerType === 'SUPPLIER' || p.partnerType === 'BOTH');

  const custDl = document.getElementById('erp-dl-customers');
  if (custDl) {
    custDl.innerHTML = custs
      .map((p) => `<option value="${escAttr(p.partnerCode)}">${escAttr(`${p.name} (${p.currency})`)}</option>`)
      .join('');
  }

  const suppDl = document.getElementById('erp-dl-suppliers');
  if (suppDl) {
    suppDl.innerHTML = supps
      .map((p) => `<option value="${escAttr(p.partnerCode)}">${escAttr(`${p.name} (${p.currency})`)}</option>`)
      .join('');
  }

  const updateSelect = (selId: string, rows: PickerPartner[]) => {
    const sel = document.getElementById(selId) as HTMLSelectElement | null;
    if (!sel || rows.length === 0) return;
    const prev = sel.value;
    sel.innerHTML = rows
      .map(
        (p) =>
          `<option value="${escAttr(p.partnerCode)}">${escAttr(p.name)} (${escAttr(p.partnerCode)} · ${escAttr(p.currency)})</option>`
      )
      .join('');
    if (prev && rows.some((r) => r.partnerCode === prev)) {
      sel.value = prev;
    }
  };

  updateSelect('sal-so-partner', custs);
  updateSelect('sal-qt-partner', custs);
  updateSelect('as-ast-partner', custs);
  updateSelect('purch-po-partner', supps);
}

export class MultiLineDocEditor {
  private host: MultiDocHost;
  private catalog: PickerCatalog = { items: [], partners: [] };
  private kind: MultiDocKind = 'SO';
  private partnerCode = '';
  private currency = 'KRW';
  private targetDate = '';
  private note = '';
  private lines: MultiDocLine[] = [];

  constructor(host: MultiDocHost) {
    this.host = host;
  }

  public init(kind: MultiDocKind, catalog: PickerCatalog): void {
    this.catalog = catalog;
    this.kind = kind;
    const partners =
      kind === 'PO'
        ? catalog.partners.filter((p) => p.partnerType === 'SUPPLIER' || p.partnerType === 'BOTH')
        : catalog.partners.filter((p) => p.partnerType === 'CUSTOMER' || p.partnerType === 'BOTH');
    const firstP = partners[0];
    this.partnerCode = firstP?.partnerCode || '';
    this.currency = firstP?.currency || 'KRW';
    const d = new Date();
    d.setDate(d.getDate() + 14);
    this.targetDate = d.toISOString().slice(0, 10);
    this.note = '';

    const defaultItem =
      kind === 'PO'
        ? catalog.items.find((i) => i.itemType === 'RAW') || catalog.items[0]
        : catalog.items.find((i) => i.itemType === 'FINISHED') || catalog.items[0];
    this.lines = [
      {
        itemCode: defaultItem?.itemCode || '',
        qty: kind === 'PO' ? 50 : 5,
        unitPrice: defaultItem
          ? kind === 'PO'
            ? defaultItem.standardCost
            : Math.round(defaultItem.standardCost * 1.38)
          : 0,
      },
    ];
  }

  public renderDrawerContent(container: HTMLElement): void {
    const e = this.host.escHtml;
    const itemMap = new Map(this.catalog.items.map((i) => [i.itemCode, i]));
    const partners =
      this.kind === 'PO'
        ? this.catalog.partners.filter((p) => p.partnerType === 'SUPPLIER' || p.partnerType === 'BOTH')
        : this.catalog.partners.filter((p) => p.partnerType === 'CUSTOMER' || p.partnerType === 'BOTH');

    const titleMap: Record<MultiDocKind, string> = {
      QUOTE: '다품목 견적서(Quote) 작성',
      SO: '다품목 수주(SO) 작성',
      PO: '다품목 구매발주(PO) 작성',
    };

    const supplyTotal = this.lines.reduce((s, ln) => s + Number(ln.qty || 0) * Number(ln.unitPrice || 0), 0);
    const estStdCost = this.lines.reduce((s, ln) => {
      const it = itemMap.get(ln.itemCode);
      return s + Number(ln.qty || 0) * (it?.standardCost || 0);
    }, 0);
    const vatTotal = Math.round(supplyTotal * 0.1);
    const marginPct = supplyTotal > 0 ? Math.round(((supplyTotal - estStdCost) / supplyTotal) * 1000) / 10 : 0;

    const partnerOpts = partners
      .map(
        (p) =>
          `<option value="${e(p.partnerCode)}" ${p.partnerCode === this.partnerCode ? 'selected' : ''}>${e(p.name)} (${e(p.partnerCode)} · ${e(p.paymentTerms)})</option>`
      )
      .join('');

    const itemOpts = (selected: string) =>
      this.catalog.items
        .map(
          (it) =>
            `<option value="${e(it.itemCode)}" ${it.itemCode === selected ? 'selected' : ''}>[${e(it.itemCode)}] ${e(it.name)} (가용 ${it.availableQty})</option>`
        )
        .join('');

    const linesHtml = this.lines
      .map((ln, idx) => {
        const it = itemMap.get(ln.itemCode);
        const lineAmt = Math.round(Number(ln.qty || 0) * Number(ln.unitPrice || 0));
        return `<div class="p-3 rounded-xl bg-[var(--content)]/60 border border-[var(--card-border)] space-y-2 text-xs">
          <div class="flex items-center justify-between gap-2">
            <span class="font-semibold text-[var(--primary)]">품목 #${idx + 1}</span>
            ${
              this.lines.length > 1
                ? `<button type="button" data-ml-del="${idx}" class="text-[var(--error)] hover:underline text-[11px]">행 삭제</button>`
                : ''
            }
          </div>
          <select data-ml-item="${idx}" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--card)] border border-[var(--border)]">
            ${itemOpts(ln.itemCode)}
          </select>
          <div class="grid grid-cols-3 gap-2 items-end">
            <label class="block"><span class="text-[11px] text-[var(--muted-foreground)]">수량 (${e(it?.uom || 'EA')})</span>
              <input type="number" min="0.01" step="any" data-ml-qty="${idx}" value="${ln.qty}" class="mt-0.5 w-full px-2 py-1 rounded bg-[var(--card)] border border-[var(--border)] tabular-nums text-right" />
            </label>
            <label class="block"><span class="text-[11px] text-[var(--muted-foreground)]">단가</span>
              <input type="number" min="0" step="any" data-ml-price="${idx}" value="${ln.unitPrice}" class="mt-0.5 w-full px-2 py-1 rounded bg-[var(--card)] border border-[var(--border)] tabular-nums text-right" />
            </label>
            <div class="text-right">
              <div class="text-[10px] text-[var(--muted-foreground)]">소계</div>
              <div id="ml-line-amt-${idx}" class="font-semibold tabular-nums">${lineAmt.toLocaleString('ko-KR')}</div>
            </div>
          </div>
          ${
            it
              ? `<div class="text-[11px] text-[var(--muted-foreground)] flex justify-between">
                  <span>가용재고: <strong>${it.availableQty.toLocaleString('ko-KR')} ${e(it.uom)}</strong></span>
                  <span>표준원가: ${it.standardCost.toLocaleString('ko-KR')}원</span>
                </div>`
              : ''
          }
        </div>`;
      })
      .join('');

    container.innerHTML = `<div class="space-y-4 text-xs">
      <div class="p-3 rounded-xl bg-[var(--content)] border border-[var(--card-border)]">
        <div class="font-semibold text-sm">${titleMap[this.kind]}</div>
        <div class="text-[var(--muted-foreground)] mt-0.5">품목명·코드·현재고를 보며 여러 품목을 한 번에 입력합니다.</div>
      </div>

      <div class="grid grid-cols-2 gap-2.5">
        <div class="col-span-2 block">
          <div class="flex items-center justify-between">
            <span class="text-[var(--muted-foreground)]">${this.kind === 'PO' ? '공급사' : '고객사'}</span>
            ${this.host.onQuickCreatePartner ? `<button type="button" id="ml-quick-partner" class="text-[11px] text-[var(--primary)] font-medium hover:underline">+ 신규 거래처 등록</button>` : ''}
          </div>
          <select id="ml-partner" class="mt-1 w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]">${partnerOpts}</select>
        </div>
        <label class="block"><span class="text-[var(--muted-foreground)]">통화</span>
          <select id="ml-currency" class="mt-1 w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]">
            <option value="KRW" ${this.currency === 'KRW' ? 'selected' : ''}>KRW</option>
            <option value="USD" ${this.currency === 'USD' ? 'selected' : ''}>USD</option>
            <option value="EUR" ${this.currency === 'EUR' ? 'selected' : ''}>EUR</option>
          </select>
        </label>
        <label class="block"><span class="text-[var(--muted-foreground)]">${this.kind === 'QUOTE' ? '유효기한' : '납기일'}</span>
          <input id="ml-date" type="date" value="${e(this.targetDate)}" class="mt-1 w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]" />
        </label>
      </div>

      <div class="space-y-2">
        <div class="flex items-center justify-between gap-2">
          <span class="font-semibold">품목 명세 (${this.lines.length}행)</span>
          <div class="flex items-center gap-1.5">
            ${this.host.onQuickCreateItem ? `<button type="button" id="ml-quick-item" class="btn-secondary h-7 px-2 rounded-lg text-[11px]">+ 신규 품목</button>` : ''}
            <button type="button" id="ml-add-line" class="btn-secondary h-7 px-2.5 rounded-lg font-medium">+ 품목 행 추가</button>
          </div>
        </div>
        <div class="space-y-2">${linesHtml}</div>
      </div>

      <label class="block"><span class="text-[var(--muted-foreground)]">비고 / 특이사항</span>
        <input id="ml-note" type="text" value="${e(this.note)}" placeholder="납품 조건, 특기사항 입력..." class="mt-1 w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]" />
      </label>

      <div id="ml-summary-box" class="p-3.5 rounded-xl bg-[var(--content)] border border-[var(--card-border)] space-y-1.5 tabular-nums">
        <div class="flex justify-between"><span class="text-[var(--muted-foreground)]">공급가액 합계</span><span class="font-semibold">${Math.round(supplyTotal).toLocaleString('ko-KR')} ${e(this.currency)}</span></div>
        <div class="flex justify-between"><span class="text-[var(--muted-foreground)]">부가세 (10%)</span><span>${vatTotal.toLocaleString('ko-KR')} ${e(this.currency)}</span></div>
        <div class="flex justify-between pt-1 border-t border-[var(--card-border)] text-sm font-bold"><span>총 합계</span><span class="text-[var(--primary)]">${Math.round(supplyTotal + vatTotal).toLocaleString('ko-KR')} ${e(this.currency)}</span></div>
        ${
          this.kind !== 'PO'
            ? `<div class="flex justify-between text-[11px]"><span class="text-[var(--muted-foreground)]">표준원가 대비 예상 마진율</span><span class="${marginPct < 15 ? 'text-[var(--warning)] font-semibold' : 'text-[var(--success)] font-semibold'}">${marginPct}%</span></div>`
            : ''
        }
      </div>

      <div class="flex justify-end gap-2 pt-1">
        <button type="button" id="ml-cancel" class="btn-secondary h-9 px-3 rounded-lg">취소</button>
        <button type="button" id="ml-submit" class="btn-primary h-9 px-4 rounded-lg font-semibold">${titleMap[this.kind]} 저장</button>
      </div>
    </div>`;

    this.wireEvents(container);
  }

  private wireEvents(container: HTMLElement): void {
    const partnerSel = document.getElementById('ml-partner') as HTMLSelectElement | null;
    if (partnerSel) {
      partnerSel.onchange = () => {
        this.partnerCode = partnerSel.value;
        const found = this.catalog.partners.find((p) => p.partnerCode === this.partnerCode);
        if (found?.currency) this.currency = found.currency;
        this.renderDrawerContent(container);
      };
    }
    const qpBtn = document.getElementById('ml-quick-partner');
    if (qpBtn && this.host.onQuickCreatePartner) {
      qpBtn.onclick = () => this.host.onQuickCreatePartner!(this.kind);
    }
    const qiBtn = document.getElementById('ml-quick-item');
    if (qiBtn && this.host.onQuickCreateItem) {
      qiBtn.onclick = () => this.host.onQuickCreateItem!(this.kind);
    }
    const currSel = document.getElementById('ml-currency') as HTMLSelectElement | null;
    if (currSel) currSel.onchange = () => { this.currency = currSel.value; };
    const dateInp = document.getElementById('ml-date') as HTMLInputElement | null;
    if (dateInp) dateInp.onchange = () => { this.targetDate = dateInp.value; };
    const noteInp = document.getElementById('ml-note') as HTMLInputElement | null;
    if (noteInp) noteInp.oninput = () => { this.note = noteInp.value; };

    const addBtn = document.getElementById('ml-add-line');
    if (addBtn) {
      addBtn.onclick = () => {
        const it = this.catalog.items[0];
        this.lines.push({
          itemCode: it?.itemCode || '',
          qty: 1,
          unitPrice: it ? (this.kind === 'PO' ? it.standardCost : Math.round(it.standardCost * 1.35)) : 0,
        });
        this.renderDrawerContent(container);
      };
    }

    container.querySelectorAll<HTMLButtonElement>('[data-ml-del]').forEach((btn) => {
      btn.onclick = () => {
        const idx = Number(btn.dataset.mlDel);
        if (this.lines.length > 1) {
          this.lines.splice(idx, 1);
          this.renderDrawerContent(container);
        }
      };
    });

    container.querySelectorAll<HTMLSelectElement>('[data-ml-item]').forEach((sel) => {
      sel.onchange = () => {
        const idx = Number(sel.dataset.mlItem);
        const it = this.catalog.items.find((i) => i.itemCode === sel.value);
        this.lines[idx].itemCode = sel.value;
        if (it) {
          this.lines[idx].unitPrice = this.kind === 'PO' ? it.standardCost : Math.round(it.standardCost * 1.35);
        }
        this.renderDrawerContent(container);
      };
    });

    const updateTotalsBox = () => {
      const box = document.getElementById('ml-summary-box');
      if (!box) return;
      const itemMap = new Map(this.catalog.items.map((i) => [i.itemCode, i]));
      const supplyTotal = this.lines.reduce((s, ln) => s + Number(ln.qty || 0) * Number(ln.unitPrice || 0), 0);
      const vatTotal = Math.round(supplyTotal * 0.1);
      const estStdCost = this.lines.reduce((s, ln) => s + Number(ln.qty || 0) * (itemMap.get(ln.itemCode)?.standardCost || 0), 0);
      const marginPct = supplyTotal > 0 ? Math.round(((supplyTotal - estStdCost) / supplyTotal) * 1000) / 10 : 0;
      box.innerHTML = `
        <div class="flex justify-between"><span class="text-[var(--muted-foreground)]">공급가액 합계</span><span class="font-semibold">${Math.round(supplyTotal).toLocaleString('ko-KR')} ${this.host.escHtml(this.currency)}</span></div>
        <div class="flex justify-between"><span class="text-[var(--muted-foreground)]">부가세 (10%)</span><span>${vatTotal.toLocaleString('ko-KR')} ${this.host.escHtml(this.currency)}</span></div>
        <div class="flex justify-between pt-1 border-t border-[var(--card-border)] text-sm font-bold"><span>총 합계</span><span class="text-[var(--primary)]">${Math.round(supplyTotal + vatTotal).toLocaleString('ko-KR')} ${this.host.escHtml(this.currency)}</span></div>
        ${this.kind !== 'PO' ? `<div class="flex justify-between text-[11px]"><span class="text-[var(--muted-foreground)]">표준원가 대비 예상 마진율</span><span class="${marginPct < 15 ? 'text-[var(--warning)] font-semibold' : 'text-[var(--success)] font-semibold'}">${marginPct}%</span></div>` : ''}`;
    };

    container.querySelectorAll<HTMLInputElement>('[data-ml-qty]').forEach((inp) => {
      inp.oninput = () => {
        const idx = Number(inp.dataset.mlQty);
        this.lines[idx].qty = Number(inp.value || 0);
        const amtEl = document.getElementById(`ml-line-amt-${idx}`);
        if (amtEl) amtEl.textContent = Math.round(this.lines[idx].qty * this.lines[idx].unitPrice).toLocaleString('ko-KR');
        updateTotalsBox();
      };
    });

    container.querySelectorAll<HTMLInputElement>('[data-ml-price]').forEach((inp) => {
      inp.oninput = () => {
        const idx = Number(inp.dataset.mlPrice);
        this.lines[idx].unitPrice = Number(inp.value || 0);
        const amtEl = document.getElementById(`ml-line-amt-${idx}`);
        if (amtEl) amtEl.textContent = Math.round(this.lines[idx].qty * this.lines[idx].unitPrice).toLocaleString('ko-KR');
        updateTotalsBox();
      };
    });

    const cancelBtn = document.getElementById('ml-cancel');
    if (cancelBtn) cancelBtn.onclick = () => this.host.closeDrawer();

    const submitBtn = document.getElementById('ml-submit');
    if (submitBtn) submitBtn.onclick = () => void this.submit();
  }

  private async submit(): Promise<void> {
    if (!this.partnerCode) {
      this.host.showToast('거래처를 선택하세요.');
      return;
    }
    const cleanLines = this.lines.filter((l) => l.itemCode && l.qty > 0);
    if (!cleanLines.length) {
      this.host.showToast('최소 1개 이상의 품목을 입력하세요.');
      return;
    }
    try {
      const today = new Date().toISOString().slice(0, 10);
      if (this.kind === 'QUOTE') {
        await this.host.apiPost('/api/sales/quotes', {
          partnerCode: this.partnerCode,
          quoteDate: today,
          validUntil: this.targetDate || today,
          currency: this.currency,
          note: this.note,
          lines: cleanLines,
        });
      } else if (this.kind === 'SO') {
        await this.host.apiPost('/api/sales/orders', {
          partnerCode: this.partnerCode,
          orderDate: today,
          dueDate: this.targetDate || today,
          currency: this.currency,
          note: this.note,
          lines: cleanLines,
        });
      } else {
        await this.host.apiPost('/api/purchasing/pos', {
          partnerCode: this.partnerCode,
          orderDate: today,
          expectedDate: this.targetDate || today,
          currency: this.currency,
          note: this.note,
          lines: cleanLines,
        });
      }
      this.host.closeDrawer();
      this.host.showToast(`다품목 ${this.kind} 등록이 완료되었습니다`);
      await this.host.onCreated(this.kind);
    } catch (err: any) {
      this.host.showToast(err?.message || '문서 저장 실패');
    }
  }
}
