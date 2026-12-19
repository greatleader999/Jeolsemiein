/**
 * Unified Table Filter, Sort & UTF-8 BOM CSV Exporter across all ERP modules.
 */

export interface TableFilterState {
  search: string;
  state: string;
  sortDir: 'desc' | 'asc';
}

export function getDefaultTableState(): TableFilterState {
  return { search: '', state: 'ALL', sortDir: 'desc' };
}

export function filterAndSortRows<T>(
  rows: T[],
  filter: TableFilterState,
  getText: (row: T) => string,
  getState: (row: T) => string,
  getSortKey: (row: T) => string | number
): T[] {
  const q = filter.search.trim().toLowerCase();
  const st = filter.state;
  const filtered = rows.filter((r) => {
    if (st !== 'ALL' && getState(r) !== st) return false;
    if (q && !getText(r).toLowerCase().includes(q)) return false;
    return true;
  });
  return [...filtered].sort((a, b) => {
    const ka = getSortKey(a);
    const kb = getSortKey(b);
    const cmp =
      typeof ka === 'number' && typeof kb === 'number'
        ? ka - kb
        : String(ka).localeCompare(String(kb), 'ko');
    return filter.sortDir === 'asc' ? cmp : -cmp;
  });
}

export function renderTableToolbarHtml(
  key: string,
  filter: TableFilterState,
  states: string[],
  placeholder = '문서번호·품목·거래처 검색...',
  labelOf: (state: string) => string = (s) => s
): string {
  const stateOpts = ['ALL', ...states]
    .map(
      (s) =>
        `<option value="${s}" ${filter.state === s ? 'selected' : ''}>${s === 'ALL' ? '전체 상태' : labelOf(s)}</option>`
    )
    .join('');

  return `<div class="p-2.5 px-3 border-b border-[var(--card-border)] bg-[var(--content)]/40 flex flex-wrap items-center justify-between gap-2 text-xs">
    <div class="flex flex-wrap items-center gap-1.5 flex-1 min-w-[200px]">
      <input type="text" value="${filter.search.replace(/"/g, '&quot;')}" oninput="setErpTableSearch('${key}', this.value)" placeholder="${placeholder}"
        class="w-48 sm:w-64 px-2.5 py-1 rounded-lg bg-[var(--card)] border border-[var(--border)] focus:outline-none focus:border-[var(--primary)]" />
      <select onchange="setErpTableStateFilter('${key}', this.value)" class="px-2 py-1 rounded-lg bg-[var(--card)] border border-[var(--border)]">
        ${stateOpts}
      </select>
    </div>
    <div class="flex items-center gap-1.5">
      <button type="button" onclick="toggleErpTableSort('${key}')" class="btn-secondary h-7 px-2.5 rounded-lg">${filter.sortDir === 'desc' ? '최신순 ▼' : '오래된순 ▲'}</button>
      <button type="button" onclick="exportErpTableCsv('${key}')" class="btn-secondary h-7 px-2.5 rounded-lg">CSV 내보내기</button>
    </div>
  </div>`;
}

export function exportRowsToCsv(filename: string, headers: string[], rows: Array<Array<string | number>>): void {
  const escCsv = (val: string | number) => {
    const s = String(val ?? '');
    if (s.includes(',') || s.includes('"') || s.includes('\n')) {
      return '"' + s.replace(/"/g, '""') + '"';
    }
    return s;
  };
  const lines = [
    headers.map(escCsv).join(','),
    ...rows.map((r) => r.map(escCsv).join(',')),
  ];
  const blob = new Blob(['\uFEFF' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}
