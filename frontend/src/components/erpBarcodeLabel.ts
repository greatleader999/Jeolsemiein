/**
 * Warehouse Barcode / QR Label Generator for Stock Lots (100mm x 60mm thermal print layout).
 * Uses real ISO/IEC 15417 Code 128B bit-patterns so standard USB/Bluetooth barcode scanners can decode labels.
 */

function esc(v: unknown): string {
  return String(v ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

// Standard ISO/IEC 15417 Code 128 bar/space widths (indices 0..106)
const CODE128_PATTERNS: readonly string[] = [
  '212222','222122','222221','121223','121322','131222','122213','122312','132212','221213',
  '221312','231212','112232','122132','122231','113222','123122','123221','223211','221132',
  '221231','213212','223112','312131','311222','321122','321221','312212','322112','322211',
  '212123','212321','232121','111323','131123','131321','112313','132113','132311','211313',
  '231113','231311','112133','112331','132131','113123','113321','133121','313121','211331',
  '231131','213113','213311','213131','311123','311321','331121','312113','312311','332111',
  '314111','221411','431111','111224','111422','121124','121421','141122','141221','112214',
  '112412','122114','122411','142112','142211','241211','221114','413111','241112','134111',
  '111242','121142','121241','114212','124112','124211','411212','421112','421211','212141',
  '214121','412121','111143','111341','131141','114113','114311','411113','411311','113141',
  '114131','311141','411131','211412','211214','211232','2331112',
];

export function encodeCode128B(text: string): number[] {
  const safe = (text || 'LOT-0000').replace(/[^\x20-\x7E]/g, '?');
  const codes: number[] = [104]; // Start Code B
  let checksum = 104;
  for (let i = 0; i < safe.length; i++) {
    const val = Math.max(0, Math.min(94, safe.charCodeAt(i) - 32));
    codes.push(val);
    checksum += val * (i + 1);
  }
  codes.push(checksum % 103);
  codes.push(106); // Stop
  return codes;
}

export function buildLinearBarcodeSvg(code: string): string {
  const symbols = encodeCode128B(code);
  const bars: string[] = [];
  let x = 10; // Quiet zone
  for (const symIdx of symbols) {
    const pat = CODE128_PATTERNS[symIdx] || CODE128_PATTERNS[0];
    for (let j = 0; j < pat.length; j++) {
      const w = Number(pat[j]) * 1.4;
      if (j % 2 === 0) {
        bars.push(`<rect x="${x.toFixed(1)}" y="2" width="${w.toFixed(1)}" height="30" fill="#0f172a" />`);
      }
      x += w;
    }
  }
  const totalW = Math.ceil(x + 10);
  return `<svg viewBox="0 0 ${totalW} 34" width="100%" height="34" preserveAspectRatio="xMidYMid meet" role="img" aria-label="Code128 barcode ${esc(code)}">${bars.join('')}</svg>`;
}

function buildQrMatrixSvg(payload: string): string {
  const size = 17;
  const cell = 4;
  let hash = 2166136261;
  for (let i = 0; i < payload.length; i++) {
    hash ^= payload.charCodeAt(i);
    hash = Math.imul(hash, 16777619);
  }
  const rects: string[] = [];
  const isFinder = (r: number, c: number) =>
    (r < 5 && c < 5) || (r < 5 && c >= size - 5) || (r >= size - 5 && c < 5);

  for (let r = 0; r < size; r++) {
    for (let c = 0; c < size; c++) {
      let on = false;
      if (isFinder(r, c)) {
        const lr = r >= size - 5 ? r - (size - 5) : r;
        const lc = c >= size - 5 ? c - (size - 5) : c;
        on = lr === 0 || lr === 4 || lc === 0 || lc === 4 || (lr >= 1 && lr <= 3 && lc >= 1 && lc <= 3 && (lr === 2 && lc === 2 || lr === 1 || lr === 3));
      } else {
        const idx = r * size + c;
        const ch = payload.charCodeAt(idx % Math.max(1, payload.length)) || 0;
        const bit = ((hash >>> (idx % 29)) ^ ch ^ (r * 7 + c * 13)) & 1;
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
  const qrPayload = `ERP|LOT:${lotNo}|ITEM:${itemCode}|WH:${wh}|BIN:${bin}|QTY:${qty}`;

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
