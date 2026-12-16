/**
 * Official 6-Form Client Print / PDF Generator for Jeolsemiein ERP.
 * Generates clean A4 print-ready documents with company branding, logo, and signatures.
 */

export type OfficialPrintKind = 'QUOTE' | 'SO' | 'PO' | 'WO' | 'INSP' | 'RMA' | 'CI' | 'PL';

export interface PrintCompanyMeta {
  name?: string;
  bizNo?: string;
  ceoName?: string;
  address?: string;
  logoUrl?: string;
}

function esc(v: unknown): string {
  return String(v ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function fmtAmt(v: unknown): string {
  return Math.round(Number(v || 0)).toLocaleString('ko-KR');
}

function safeLogo(src: unknown): string {
  const s = String(src || '').trim();
  if (/^data:image\/(png|jpeg|jpg|gif|webp|svg\+xml);base64,/i.test(s) || /^https?:\/\//i.test(s)) {
    return `<img src="${esc(s)}" alt="Company Logo" style="height:36px;width:auto;object-fit:contain;" />`;
  }
  return `<div style="width:34px;height:34px;border-radius:8px;background:#0F766E;color:#F0FDFA;display:flex;align-items:center;justify-content:center;font-weight:700;font-size:15px;">절</div>`;
}

export function printOfficialErpDocument(
  kind: OfficialPrintKind,
  doc: any,
  company: PrintCompanyMeta
): void {
  const titles: Record<OfficialPrintKind, string> = {
    QUOTE: '견 적 서 (QUOTATION)',
    SO: '거래명세서 · 수주확인서 (SALES STATEMENT)',
    PO: '구 매 발 주 서 (PURCHASE ORDER)',
    WO: '작 업 지 시 서 (WORK ORDER)',
    INSP: '품질검사 성적서 (INSPECTION REPORT)',
    RMA: 'AS 수리 명세서 (SERVICE REPORT)',
    CI: 'COMMERCIAL INVOICE',
    PL: 'PACKING LIST',
  };

  let docNo = '';
  let docDate = '';
  let partnerLabel = '';
  let bodyHtml = '';

  if (kind === 'CI' || kind === 'PL') {
    const isCi = kind === 'CI';
    docNo = isCi ? (doc.invoiceNo || `CI-${doc.soNo || '-'}`) : (doc.packingListNo || `PL-${doc.soNo || '-'}`);
    docDate = doc.orderDate || '-';
    const seller = doc.seller || {};
    const consignee = doc.consignee || {};
    const lines: any[] = Array.isArray(doc.lines) ? doc.lines : [];
    const totals = doc.totals || {};
    const currency = doc.currency || 'USD';

    bodyHtml = `
      <div class="meta-grid">
        <div><span>Shipper / Exporter:</span> <strong>${esc(seller.name || company.name || '-')}</strong><br/><span style="font-size:10px;">${esc(seller.address || company.address || 'Republic of Korea')} · Reg: ${esc(seller.bizNo || company.bizNo || '-')}</span></div>
        <div><span>Consignee / Buyer:</span> <strong>${esc(consignee.name || '-')} (${esc(consignee.partnerCode || '-')})</strong><br/><span style="font-size:10px;">Attn: ${esc(consignee.contactName || '-')} · ${esc(consignee.contactEmail || '-')}</span></div>
        <div><span>Ref. Sales Order / Date:</span> <strong>${esc(doc.soNo || '-')} / ${esc(doc.orderDate || '-')}</strong></div>
        <div><span>Port of Loading / Terms:</span> <strong>${esc(doc.portOfLoading || 'BUSAN, KOREA')} · ${esc(doc.incoterms || 'FOB BUSAN')}</strong></div>
        <div><span>Origin / ETD:</span> <strong>${esc(doc.countryOfOrigin || 'REPUBLIC OF KOREA')} · ${esc(doc.dueDate || '-')}</strong></div>
        <div><span>Payment Terms / Currency:</span> <strong>${esc(doc.paymentTerms || 'T/T 30 DAYS')} (${esc(currency)})</strong></div>
      </div>
      <table>
        <thead>
          ${
            isCi
              ? `<tr><th>#</th><th>Item / HS Code</th><th>Description &amp; Spec</th><th class="num">Qty</th><th class="num">Unit Price (${esc(currency)})</th><th class="num">Amount (${esc(currency)})</th></tr>`
              : `<tr><th>#</th><th>Item Code</th><th>Package Description</th><th class="num">Qty</th><th class="num">Cartons</th><th class="num">Net Wt (kg)</th><th class="num">Gross Wt (kg)</th><th class="num">CBM</th></tr>`
          }
        </thead>
        <tbody>
          ${
            lines.length
              ? lines
                  .map((ln, i) =>
                    isCi
                      ? `<tr><td>${i + 1}</td><td class="mono">${esc(ln.itemCode)}<div style="font-size:10px;color:#64748b;">HS ${esc(ln.hsCode || '8537.10')}</div></td><td><strong>${esc(ln.itemName)}</strong><div style="font-size:10px;color:#64748b;">${esc(ln.spec || '')}</div></td><td class="num">${fmtAmt(ln.qty)} ${esc(ln.uom || 'EA')}</td><td class="num">${Number(ln.unitPrice || 0).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</td><td class="num">${Number(ln.amount || 0).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</td></tr>`
                      : `<tr><td>${i + 1}</td><td class="mono">${esc(ln.itemCode)}</td><td><strong>${esc(ln.itemName)}</strong></td><td class="num">${fmtAmt(ln.qty)} ${esc(ln.uom || 'EA')}</td><td class="num">${ln.cartons || 1} CTN</td><td class="num">${Number(ln.netWeightKg || 0).toFixed(2)}</td><td class="num">${Number(ln.grossWeightKg || 0).toFixed(2)}</td><td class="num">${Number(ln.cbm || 0).toFixed(3)}</td></tr>`
                  )
                  .join('')
              : `<tr><td colspan="${isCi ? 6 : 8}" style="text-align:center;color:#64748b;">No export line items.</td></tr>`
          }
        </tbody>
      </table>
      <div class="totals">
        ${
          isCi
            ? `<div><span>Total Quantity</span><strong>${fmtAmt(totals.totalQty)} PCS</strong></div>
               <div><span>KRW Equivalent</span><strong>${fmtAmt(totals.totalKrw)} KRW</strong></div>
               <div class="grand"><span>TOTAL ${esc(doc.incoterms || 'FOB')}</span><strong>${Number(totals.totalAmount || 0).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} ${esc(currency)}</strong></div>`
            : `<div><span>Total Cartons</span><strong>${totals.totalCartons || 0} CTNS</strong></div>
               <div><span>Total Net / Gross Weight</span><strong>${Number(totals.totalNetKg || 0).toFixed(2)} / ${Number(totals.totalGrossKg || 0).toFixed(2)} kg</strong></div>
               <div class="grand"><span>TOTAL VOLUME</span><strong>${Number(totals.totalCbm || 0).toFixed(3)} CBM</strong></div>`
        }
      </div>
      <div style="margin-top:16px;font-size:10px;color:#475569;border-top:1px dashed #cbd5e1;padding-top:8px;">
        We hereby certify that the goods mentioned above are of Republic of Korea origin and all particulars declared in this ${isCi ? 'Commercial Invoice' : 'Packing List'} are true and correct.
      </div>`;
  } else if (kind === 'QUOTE' || kind === 'SO' || kind === 'PO') {
    docNo = doc.quoteNo || doc.soNo || doc.poNo || '-';
    docDate = doc.quoteDate || doc.orderDate || '-';
    partnerLabel = `${doc.partnerName || '-'} (${doc.partnerCode || '-'})`;
    const lines: any[] = Array.isArray(doc.lines) ? doc.lines : [];
    const currency = doc.currency || 'KRW';
    const supply = Number(doc.totalSupply || 0);
    const vat = Number(doc.totalVat || Math.round(supply * 0.1));
    const total = Number(doc.totalKrw || (supply + vat) * Number(doc.exchangeRate || 1));

    bodyHtml = `
      <div class="meta-grid">
        <div><span>거래처:</span> <strong>${esc(partnerLabel)}</strong></div>
        <div><span>통화 / 상태:</span> <strong>${esc(currency)} · ${esc(doc.state)}</strong></div>
        <div><span>납기 · 유효일:</span> <strong>${esc(doc.dueDate || doc.expectedDate || doc.validUntil || '-')}</strong></div>
        <div><span>비고:</span> ${esc(doc.note || '-')}</div>
      </div>
      <table>
        <thead>
          <tr><th>#</th><th>품목코드</th><th>품목명</th><th class="num">수량</th><th class="num">단가</th><th class="num">공급가액</th></tr>
        </thead>
        <tbody>
          ${
            lines.length
              ? lines
                  .map(
                    (ln, i) => `<tr>
                    <td>${i + 1}</td>
                    <td class="mono">${esc(ln.itemCode)}</td>
                    <td>${esc(ln.itemName || ln.itemCode)}</td>
                    <td class="num">${fmtAmt(ln.qty || ln.qtyOrdered)} ${esc(ln.uom || 'EA')}</td>
                    <td class="num">${fmtAmt(ln.unitPrice)}</td>
                    <td class="num">${fmtAmt(ln.supplyAmt || Number(ln.qty || ln.qtyOrdered || 0) * Number(ln.unitPrice || 0))}</td>
                  </tr>`
                  )
                  .join('')
              : '<tr><td colspan="6" style="text-align:center;color:#64748b;">등록된 상세 품목이 없습니다.</td></tr>'
          }
        </tbody>
      </table>
      <div class="totals">
        <div><span>공급가액 합계</span><strong>${fmtAmt(supply)} ${esc(currency)}</strong></div>
        <div><span>부가가치세 (10%)</span><strong>${fmtAmt(vat)} ${esc(currency)}</strong></div>
        <div class="grand"><span>원화 환산 총계</span><strong>${fmtAmt(total)} KRW</strong></div>
      </div>`;
  } else if (kind === 'WO') {
    docNo = doc.woNo || '-';
    docDate = doc.startDate || '-';
    bodyHtml = `
      <div class="meta-grid">
        <div><span>생산 품목:</span> <strong>${esc(doc.productName)} (${esc(doc.productItemCode)})</strong></div>
        <div><span>연계 수주:</span> <strong>${esc(doc.soNo || '자체 계획')}</strong></div>
        <div><span>계획 / 양품 / 불량:</span> <strong>${fmtAmt(doc.qtyPlanned)} / ${fmtAmt(doc.qtyGood)} / ${fmtAmt(doc.qtyScrap)} EA</strong></div>
        <div><span>완제품 Lot / 납기:</span> <strong>${esc(doc.lotNo || '-')} · ${esc(doc.dueDate || '-')}</strong></div>
      </div>
      <table>
        <thead><tr><th>구분</th><th>표준 원가(KRW)</th><th>실제 투입(KRW)</th><th>차이(Variance)</th></tr></thead>
        <tbody>
          <tr><td>자재비 (Material)</td><td class="num">${fmtAmt(doc.stdMaterialCost)}</td><td class="num">${fmtAmt(doc.actualMaterialCost)}</td><td class="num">${fmtAmt((doc.actualMaterialCost || 0) - (doc.stdMaterialCost || 0))}</td></tr>
          <tr><td>가공비 (Labor · ${doc.actualHours || 0}h)</td><td class="num">${fmtAmt(doc.stdLaborCost)}</td><td class="num">${fmtAmt(doc.actualLaborCost)}</td><td class="num">${fmtAmt((doc.actualLaborCost || 0) - (doc.stdLaborCost || 0))}</td></tr>
        </tbody>
      </table>`;
  } else if (kind === 'INSP') {
    docNo = doc.inspNo || '-';
    docDate = doc.inspDate || '-';
    bodyHtml = `
      <div class="meta-grid">
        <div><span>검사 구분:</span> <strong>${esc(doc.inspType)}</strong></div>
        <div><span>대상 품목:</span> <strong>${esc(doc.itemName)} (${esc(doc.itemCode)})</strong></div>
        <div><span>Lot 번호:</span> <strong>${esc(doc.lotNo || '-')}</strong></div>
        <div><span>최종 판정:</span> <strong>${esc(doc.result)}</strong></div>
      </div>
      <table>
        <thead><tr><th>시료 수량</th><th>부적합 수량</th><th>검사자</th><th>검사 소견</th></tr></thead>
        <tbody>
          <tr><td class="num">${fmtAmt(doc.sampleQty)}</td><td class="num">${fmtAmt(doc.defectQty)}</td><td>${esc(doc.inspectorName || '-')}</td><td>${esc(doc.notes || '-')}</td></tr>
        </tbody>
      </table>`;
  } else {
    docNo = doc.ticketNo || '-';
    docDate = doc.receivedDate || '-';
    const parts: any[] = Array.isArray(doc.partsUsed) ? doc.partsUsed : [];
    bodyHtml = `
      <div class="meta-grid">
        <div><span>시리얼 / 제품:</span> <strong>${esc(doc.serialNo)} · ${esc(doc.productName)}</strong></div>
        <div><span>고객사 / 보증구분:</span> <strong>${esc(doc.partnerName)} · ${esc(doc.warrantyType)}</strong></div>
        <div><span>고장 증상:</span> ${esc(doc.symptom || '-')}</div>
        <div><span>조치 · 진단:</span> ${esc(doc.diagnosis || '-')}</div>
      </div>
      <table>
        <thead><tr><th>교체 부품</th><th class="num">수량</th><th class="num">단가(KRW)</th></tr></thead>
        <tbody>
          ${
            parts.length
              ? parts.map((p) => `<tr><td class="mono">${esc(p.itemCode)}</td><td class="num">${p.qty}</td><td class="num">${fmtAmt(p.unitCost)}</td></tr>`).join('')
              : '<tr><td colspan="3" style="text-align:center;color:#64748b;">교체 부품 없음</td></tr>'
          }
        </tbody>
      </table>
      <div class="totals">
        <div><span>부품비</span><strong>${fmtAmt(doc.partsCostKrw)} KRW</strong></div>
        <div><span>기술 공임</span><strong>${fmtAmt(doc.laborFeeKrw)} KRW</strong></div>
        <div class="grand"><span>청구 합계</span><strong>${fmtAmt(doc.totalChargeKrw)} KRW</strong></div>
      </div>`;
  }

  const html = `<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8" />
<title>${esc(titles[kind])} - ${esc(docNo)}</title>
<style>
  @page { size: A4; margin: 14mm; }
  body { font-family: 'Pretendard', 'Malgun Gothic', sans-serif; color: #0f172a; font-size: 12px; line-height: 1.5; margin: 0; padding: 20px; }
  .sheet { max-width: 780px; margin: 0 auto; }
  .hdr { display: flex; justify-content: space-between; align-items: flex-start; border-bottom: 2px solid #0F766E; padding-bottom: 12px; margin-bottom: 16px; }
  .brand { display: flex; align-items: center; gap: 10px; }
  .doc-title { font-size: 20px; font-weight: 800; color: #0F766E; text-align: right; }
  .doc-sub { font-size: 11px; color: #475569; text-align: right; margin-top: 2px; }
  .meta-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 8px 16px; background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 8px; padding: 12px; margin-bottom: 14px; }
  .meta-grid span { color: #64748b; }
  table { width: 100%; border-collapse: collapse; margin-bottom: 14px; }
  th { background: #f1f5f9; color: #334155; font-weight: 700; text-align: left; padding: 8px; border-top: 1.5px solid #0F766E; border-bottom: 1px solid #cbd5e1; }
  td { padding: 8px; border-bottom: 1px solid #e2e8f0; }
  .num { text-align: right; font-variant-numeric: tabular-nums; }
  .mono { font-family: ui-monospace, monospace; font-weight: 600; }
  .totals { margin-left: auto; width: 280px; border: 1px solid #cbd5e1; border-radius: 8px; padding: 10px 12px; background: #f8fafc; }
  .totals > div { display: flex; justify-content: space-between; padding: 3px 0; }
  .totals .grand { border-top: 1px solid #cbd5e1; margin-top: 4px; padding-top: 6px; font-size: 14px; color: #0F766E; }
  .signs { display: flex; justify-content: flex-end; gap: 8px; margin-top: 28px; }
  .sign-box { width: 84px; height: 56px; border: 1px solid #94a3b8; text-align: center; font-size: 10px; color: #475569; padding-top: 4px; }
  @media print { body { padding: 0; } .no-print { display: none; } }
</style>
</head>
<body>
  <div class="sheet">
    <div class="hdr">
      <div class="brand">
        ${safeLogo(company.logoUrl)}
        <div>
          <div style="font-size:14px;font-weight:700;">${esc(company.name || '절세미인 ERP')}</div>
          <div style="font-size:11px;color:#475569;">사업자번호 ${esc(company.bizNo || '-')} · 대표 ${esc(company.ceoName || '-')}</div>
          ${company.address ? `<div style="font-size:10px;color:#64748b;">${esc(company.address)}</div>` : ''}
        </div>
      </div>
      <div>
        <div class="doc-title">${esc(titles[kind])}</div>
        <div class="doc-sub">문서번호 <strong>${esc(docNo)}</strong> · 발행일 ${esc(docDate)}</div>
      </div>
    </div>
    ${bodyHtml}
    <div class="signs">
      <div class="sign-box">담당</div>
      <div class="sign-box">검토</div>
      <div class="sign-box">승인</div>
    </div>
  </div>
  <script>window.addEventListener('load', () => setTimeout(() => window.print(), 120));</script>
</body>
</html>`;

  const win = window.open('', '_blank', 'width=900,height=920');
  if (!win) {
    return;
  }
  win.document.open();
  win.document.write(html);
  win.document.close();
}
