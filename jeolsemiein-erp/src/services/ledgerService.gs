/**
 * @file services/ledgerService.gs
 * @description 매입·매출·비용 원장 CSV 파싱, 수동 입력, AI 배치 분류(30~50건), 전표 확정
 */

var ALLOWED_ACCOUNTS = [
  '용역·상품매출', '원재료·상품매입', '외주용역비',
  '인건비', '직원복지(복리후생비)',
  '판매비', '판촉비(광고선전비)', '접대비', '출장비(여비교통비)',
  '차량유지비', '차량 렌트(임차료)', '장비 렌트(리스·임차료)',
  '관리비', '임차료(사무실·매장)', '지급수수료', '보험료·세금과공과',
  '소모품비', '통신·수도광열비', '도서인쇄비', '기부금', '기타 경비', '미분류'
];

/**
 * 간단한 RFC4180 CSV 파서 (따옴표 내 쉼표 지원)
 */
function parseCsvLines_(csvText) {
  var rows = [];
  var lines = String(csvText || '').replace(/\r\n/g, '\n').split('\n').filter(function (l) { return l.trim() !== ''; });
  lines.forEach(function (line) {
    var cols = [];
    var cur = '';
    var inQuote = false;
    for (var i = 0; i < line.length; i++) {
      var ch = line[i];
      if (ch === '"') {
        inQuote = !inQuote;
      } else if (ch === ',' && !inQuote) {
        cols.push(cur.trim());
        cur = '';
      } else {
        cur += ch;
      }
    }
    cols.push(cur.trim());
    rows.push(cols);
  });
  return rows;
}

/**
 * 국세청/법인카드/은행 CSV 문자열을 파싱해 Tx_Ledger에 미분류 건으로 적재한다.
 */
function importTransactionsCsv(csvText, sourceType) {
  var parsed = parseCsvLines_(csvText);
  if (parsed.length < 2) {
    return { imported: 0, rows: [] };
  }
  var headers = parsed[0].map(function (h) { return h.toLowerCase(); });
  var evDefault = sourceType === 'CARD' ? 'CORP_CARD'
    : (sourceType === 'CASH' ? 'SIMPLE_RECEIPT' : (sourceType === 'BANK' ? 'CONTRACT_ETC' : 'TAX_INVOICE'));

  var existing = readSheetAsObjects('Tx_Ledger');
  var baseSeq = existing.length + 1;
  var newRows = [];

  for (var i = 1; i < parsed.length; i++) {
    var r = parsed[i];
    var obj = {};
    headers.forEach(function (h, idx) { obj[h] = r[idx] || ''; });
    var supply = Number(String(obj.supply_amt || obj.supply || obj['공급가액'] || obj['금액'] || '0').replace(/[^0-9.-]/g, '')) || 0;
    var vat = Number(String(obj.vat_amt || obj.vat || obj['부가세'] || '0').replace(/[^0-9.-]/g, '')) || 0;
    var txDate = String(obj.tx_date || obj.date || obj['일자'] || new Date().toISOString().slice(0, 10)).slice(0, 10);
    var type = String(obj.type || obj['구분'] || '비용');
    var vendor = String(obj.vendor || obj['거래처'] || obj['가맹점'] || '미확인 거래처');
    var desc = String(obj.description || obj.desc || obj['적요'] || '');

    newRows.push({
      tx_id: 'TX' + txDate.replace(/-/g, '').slice(2) + '-' + String(baseSeq + newRows.length).padStart(3, '0'),
      tx_date: txDate,
      evidence_type: String(obj.evidence_type || obj['증빙'] || evDefault),
      type: type,
      vendor: vendor,
      description: desc,
      supply_amt: supply,
      vat_amt: vat,
      total_amt: supply + vat,
      account_code: String(obj.account_code || obj['계정과목'] || '미분류'),
      vat_deductible: String(obj.vat_deductible || (vat > 0 ? 'Y' : 'N')).toUpperCase(),
      ai_confidence: 0,
      confirmed: 'N'
    });
  }

  appendRows('Tx_Ledger', newRows);
  return { imported: newRows.length, rows: newRows };
}

/**
 * 수동 입력 단건 전표 등록
 */
function addManualTransaction(tx) {
  var supply = Number(tx.supply_amt || tx.supply || 0);
  var vat = Number(tx.vat_amt || tx.vat || 0);
  var txDate = String(tx.tx_date || tx.date || new Date().toISOString().slice(0, 10)).slice(0, 10);
  var existing = readSheetAsObjects('Tx_Ledger');
  var row = {
    tx_id: tx.tx_id || ('TX' + txDate.replace(/-/g, '').slice(2) + '-' + String(existing.length + 101)),
    tx_date: txDate,
    evidence_type: String(tx.evidence_type || tx.evidence || 'CORP_CARD'),
    type: String(tx.type || '비용'),
    vendor: String(tx.vendor || ''),
    description: String(tx.description || tx.desc || ''),
    supply_amt: supply,
    vat_amt: vat,
    total_amt: supply + vat,
    account_code: String(tx.account_code || tx.acct || '관리비'),
    vat_deductible: String(tx.vat_deductible || tx.deduct || 'Y').toUpperCase(),
    ai_confidence: 1.0,
    confirmed: 'Y'
  };
  appendRows('Tx_Ledger', [row]);
  return row;
}

/**
 * 미분류(account_code === '미분류') 전표를 30~50건 배치 단위로 LLM(CLASSIFY_TX) 분류한다.
 */
function classifyPendingTransactions(batchSize, llmDeps) {
  var limit = Math.min(50, Math.max(1, Number(batchSize || 30)));
  var allRows = readSheetAsObjects('Tx_Ledger');
  var pending = allRows.filter(function (r) { return String(r.account_code) === '미분류'; }).slice(0, limit);
  if (pending.length === 0) return { classified: 0 };

  var buildSpec = typeof buildPromptSpec === 'function' ? buildPromptSpec : require('../llm/prompts.gs').buildPromptSpec;
  var callLLMFn = typeof callLLM === 'function' ? callLLM : require('../llm/router.gs').callLLM;
  var spec = buildSpec('CLASSIFY_TX', {
    transactions: pending.map(function (r) {
      return {
        tx_id: r.tx_id,
        tx_date: r.tx_date,
        evidence_type: r.evidence_type,
        type: r.type,
        vendor: r.vendor,
        description: r.description,
        supply_amt: r.supply_amt,
        vat_amt: r.vat_amt
      };
    })
  });

  var resp = callLLMFn({
    taskType: 'CLASSIFY_TX',
    systemPrompt: spec.systemPrompt,
    userPrompt: spec.userPrompt,
    responseSchema: spec.responseSchema,
    temperature: spec.temperature
  }, llmDeps);

  var byId = {};
  (resp.data.items || []).forEach(function (it) { byId[String(it.tx_id)] = it; });

  var updated = 0;
  allRows.forEach(function (row) {
    var res = byId[String(row.tx_id)];
    if (res) {
      row.account_code = ALLOWED_ACCOUNTS.indexOf(res.account_code) !== -1 ? res.account_code : '기타 경비';
      row.vat_deductible = res.vat_deductible ? 'Y' : 'N';
      row.ai_confidence = Number(res.confidence || 0.85);
      updated++;
    }
  });

  replaceSheetData('Tx_Ledger', allRows);
  return { classified: updated, provider: resp.provider };
}

/**
 * 사용자 수동 수정 및 확정 처리
 */
function confirmTransaction(txId, accountCode, vatDeductible) {
  var rows = readSheetAsObjects('Tx_Ledger');
  var target = null;
  for (var i = 0; i < rows.length; i++) {
    if (String(rows[i].tx_id) === String(txId)) {
      if (accountCode) rows[i].account_code = accountCode;
      if (vatDeductible) rows[i].vat_deductible = String(vatDeductible).toUpperCase();
      rows[i].confirmed = 'Y';
      target = rows[i];
      break;
    }
  }
  if (!target) throw new Error('TX_NOT_FOUND: ' + txId);
  replaceSheetData('Tx_Ledger', rows);
  return target;
}

if (typeof module !== 'undefined' && module.exports) {
  module.exports = {
    ALLOWED_ACCOUNTS: ALLOWED_ACCOUNTS,
    importTransactionsCsv: importTransactionsCsv,
    addManualTransaction: addManualTransaction,
    classifyPendingTransactions: classifyPendingTransactions,
    confirmTransaction: confirmTransaction
  };
}
