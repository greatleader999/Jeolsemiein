/**
 * Warehouse Barcode / QR Label Generator for Stock Lots (100mm x 60mm thermal print layout).
 * Renders deterministic Code-style SVG bars and a QR-like matrix SVG without external dependencies.
 */

function esc(v: unknown): string {
  return String(v ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function buildLinearBarcodeSvg(code: string): string {
  const s = code || 'LOT-0000';
  const bars: string[] = [];
  let x = 4;
  for (let i = 0; i < s.length; i++) {
    const c = s.charCodeAt(i);
    const w1 = (c % 3) + 1.5;
    const g1 = ((c >> 2) % 2) + 1.5;
    const w2 = ((c >> 3) % 2) + 1;
    bars.push(`<rect x="${x}" y="2" width="${w1}" height="28" fill="#0f172a" />`);
    x += w1 + g1;
    bars.push(`<rect x="${x}" y="2" width="${w2}" height="28" fill="#0f172a" />`);
    x += w2 + 2;
  }
  const totalW = Math.max(180, Math.ceil(x + 4));
  return `<svg viewBox="0 0 ${totalW} 34" width="100%" height="34" preserveAspectRatio="none">${bars.join('')}</svg>`;
}

function buildQrMatrixSvg(payload: string): string {
  const size = 15;
  const cell = 4;
  let hash = 2166136261;
  for (let i = 0; i < payload.length; i++) {
    hash ^= payload.charCodeAt(i);
    hash = Math.imul(hash, 16777619);
  }
  const rects: string[] = [];
  const isFinder = (r: number, c: number) =>
    (r < 4 && c < 4) || (r < 4 && c >= size - 4) || (r >= size - 4 && c < 4);

  for (let r = 0; r < size; r++) {
    for (let c = 0; c < size; c++) {
      let on = false;
      if (isFinder(r, c)) {
        const lr = r >= size - 4 ? r - (size - 4) : r;
        const lc = c >= size - 4 ? c - (size - 4) : c;
        on = lr === 0 || lr === 3 || lc === 0 || lc === 3 || (lr >= 1 && lr <= 2 && lc >= 1 && lc <= 2);
      } else {
        const bit = ((hash >>> ((r * size + c) % 29)) ^ (r * 7 + c * 13)) & 1;
        on = bit === 1;
      }
      if (on) {
        rects.push(`<rect x="${c * cell}" y="${r * cell}" width="${cell}" height="${cell}" fill="#0f172a" />`);
      }
    }
  }
  const dim = size * cell;
  return `<svg viewBox="0 0 ${dim} ${dim}" width="64" height="64" shape-rendering="crispEdges">${rects.join('')}</svg>`;
}

export function printLotBarcodeLabel(lot: any, companyName = '절세미인 ERP'): void {
  const lotNo = String(lot?.lotNo || '-');
  const itemCode = String(lot?.itemCode || '-');
  const itemName = String(lot?.itemName || itemCode);
  const wh = String(lot?.warehouseCode || '-');
  const bin = String(lot?.locationBin || '-');
  const qty = Number(lot?.qtyOnHand || 0);
  const recDate = String(lot?.receivedDate || '-');
  const qrPayload = `ERP|LOT:${lotNo}|ITEM:${itemCode}|WH:${wh}|QTY:${qty}`;

  const html = `<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8" />
<title>Lot Label - ${esc(lotNo)}</title>
<style>
  @page { size: 100mm 60mm; margin: 3mm; }
  body { font-family: 'Pretendard', 'Malgun Gothic', sans-serif; margin: 0; padding: 12px; color: #0f172a; }
  .label { width: 340px; border: 2px solid #0F766E; border-radius: 8px; padding: 10px 12px; box-sizing: border-box; }
  .top { display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #cbd5e1; padding-bottom: 4px; margin-bottom: 6px; font-size: 10px; }
  .mid { display: flex; justify-content: space-between; gap: 10px; align-items: center; }
  .code { font-family: ui-monospace, monospace; font-size: 13px; font-weight: 800; color: #0F766E; }
  .meta { font-size: 10px; color: #475569; margin-top: 2px; }
  .bar { margin-top: 8px; border-top: 1px dashed #cbd5e1; padding-top: 6px; text-align: center; }
  .lot-txt { font-family: ui-monospace, monospace; font-size: 10px; font-weight: 700; letter-spacing: 1px; margin-top: 2px; }
</style>
</head>
<body>
  <div class="label">
    <div class="top">
      <strong>${esc(companyName)} · WM LOT</strong>
      <span>입고 ${esc(recDate)}</span>
    </div>
    <div class="mid">
      <div>
        <div class="code">${esc(itemCode)}</div>
        <div style="font-size:12px;font-weight:700;margin-top:1px;">${esc(itemName)}</div>
        <div class="meta">창고: <strong>${esc(wh)}</strong> (${esc(bin)}) · 수량: <strong>${qty}</strong></div>
      </div>
      <div>${buildQrMatrixSvg(qrPayload)}</div>
    </div>
    <div class="bar">
      ${buildLinearBarcodeSvg(lotNo)}
      <div class="lot-txt">${esc(lotNo)}</div>
    </div>
  </div>
  <script>window.addEventListener('load', () => setTimeout(() => window.print(), 100));</script>
</body>
</html>`;

  const win = window.open('', '_blank', 'width=460,height=340');
  if (!win) return;
  win.document.open();
  win.document.write(html);
  win.document.close();
}
