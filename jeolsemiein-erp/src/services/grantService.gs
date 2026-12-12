/**
 * @file services/grantService.gs
 * @description 주 1회 기업마당/공공 API/RSS 수집, 중복 제거, 6분 타임아웃 방어 이어받기, EVALUATE_GRANT 평가 및 브리핑 발송
 */

var GRANT_SYNC_QUEUE_KEY = 'GRANT_SYNC_PENDING_QUEUE';
var MAX_GRANT_EXEC_MS = 270000; // 4분 30초 (GAS 6분 실행 제한 방어)
var MAX_GRANT_CHUNK = 15;

/**
 * 기업마당 Open API 또는 RSS 피드에서 최근 공고를 조회해 정규화 배열로 반환한다.
 */
function fetchExternalGrantAnnouncements_(cfg) {
  var items = [];
  if (cfg.bizinfoApiKey && typeof UrlFetchApp !== 'undefined') {
    try {
      var url = 'https://www.bizinfo.go.kr/uss/rss/bizinfoApi.do?crtfcKey=' + encodeURIComponent(cfg.bizinfoApiKey) + '&dataType=json&searchCnt=20';
      var res = UrlFetchApp.fetch(url, { muteHttpExceptions: true });
      if (res.getResponseCode() === 200) {
        var data = JSON.parse(res.getContentText());
        var list = data.jsonArray || [];
        list.forEach(function (it) {
          items.push({
            grant_id: String(it.pblancId || it.seq || ('BIZ-' + String(it.pblancNm || '').slice(0, 12))),
            source: 'BIZINFO',
            title: String(it.pblancNm || ''),
            agency: String(it.jrsdInsttNm || it.excInsttNm || '중소벤처기업부'),
            deadline: String(it.reqstBeginEndDe || '').slice(-10) || '9999-12-31',
            url: String(it.pblancUrl || 'https://www.bizinfo.go.kr'),
            body: String(it.bsnsSumryCn || it.pblancNm || '')
          });
        });
      }
    } catch (e) { /* 외부 피드 실패 시 안전 처리 */ }
  }
  return items;
}

/**
 * 6분 실행 제한을 방어하는 청크 처리 + PropertiesService 이어받기 지원 주간 지원사업 동기화
 */
function runWeeklyGrantSync(deps) {
  var d = deps || {};
  var startMs = Date.now();
  var cfg = (typeof getLlmConfig === 'function') ? getLlmConfig() : {};
  var company = d.companyConfig || getCompanyConfigMap();
  var props = (typeof PropertiesService !== 'undefined') ? PropertiesService.getScriptProperties() : null;

  var queue = [];
  if (props) {
    var saved = props.getProperty(GRANT_SYNC_QUEUE_KEY);
    if (saved) {
      try { queue = JSON.parse(saved); } catch (e) { queue = []; }
    }
  }

  var existingRows = d.existingGrants || readSheetAsObjects('Grants_Matched');
  var existingIds = {};
  existingRows.forEach(function (r) { existingIds[String(r.grant_id)] = true; });

  if (queue.length === 0) {
    var fetched = d.fetchedItems || fetchExternalGrantAnnouncements_(cfg);
    queue = fetched.filter(function (it) { return !existingIds[String(it.grant_id)]; });
  }

  var buildSpec = typeof buildPromptSpec === 'function' ? buildPromptSpec : require('../llm/prompts.gs').buildPromptSpec;
  var callLLMFn = typeof callLLM === 'function' ? callLLM : require('../llm/router.gs').callLLM;
  var added = [];
  var processed = 0;

  while (queue.length > 0) {
    if (processed >= MAX_GRANT_CHUNK || (Date.now() - startMs) >= MAX_GRANT_EXEC_MS) {
      if (props) props.setProperty(GRANT_SYNC_QUEUE_KEY, JSON.stringify(queue));
      if (typeof ScriptApp !== 'undefined') {
        ScriptApp.newTrigger('runWeeklyGrantSync').timeBased().after(60 * 1000).create();
      }
      break;
    }

    var item = queue.shift();
    processed++;
    try {
      var spec = buildSpec('EVALUATE_GRANT', { company: company, announcement: item });
      var resp = callLLMFn({
        taskType: 'EVALUATE_GRANT',
        systemPrompt: spec.systemPrompt,
        userPrompt: spec.userPrompt,
        responseSchema: spec.responseSchema,
        temperature: spec.temperature
      }, d.llmDeps);

      var ev = resp.data;
      if (ev.is_eligible && Number(ev.fit_score) >= 70) {
        added.push({
          grant_id: item.grant_id,
          source: item.source || 'BIZINFO',
          title: item.title,
          agency: item.agency,
          deadline: ev.deadline || item.deadline || '9999-12-31',
          url: item.url || '',
          fit_score: Number(ev.fit_score),
          est_cash_benefit: Number(ev.est_cash_benefit_krw || 0),
          tax_treatment: ev.tax_treatment || '익금산입_지원금',
          min_tax_exempt: String(ev.tax_treatment) === '세액공제' ? 'Y' : 'N',
          summary: ev.action_summary || '',
          apply_to_sim: 'N',
          notified: 'N'
        });
      }
    } catch (err) { /* 단건 평가 실패 시 다음 공고 진행 */ }
  }

  if (queue.length === 0 && props) {
    props.deleteProperty(GRANT_SYNC_QUEUE_KEY);
  }

  if (added.length > 0 && typeof appendRows === 'function' && !d.skipSheetWrite) {
    appendRows('Grants_Matched', added);
    var adminEmail = company.admin_email;
    if (adminEmail && typeof MailApp !== 'undefined') {
      var lines = added.map(function (g) {
        return '- [' + g.fit_score + '점] ' + g.title + ' (' + g.agency + ', 예상 ' + g.est_cash_benefit.toLocaleString('ko-KR') + '원, 마감 ' + g.deadline + ')';
      });
      MailApp.sendEmail(
        adminEmail,
        '[절세미인] 이번 주 매칭 정부지원사업 ' + added.length + '건 안내',
        '신규 매칭 지원사업 목록입니다:\n\n' + lines.join('\n')
      );
      var allGrants = readSheetAsObjects('Grants_Matched');
      allGrants.forEach(function (r) { if (r.notified === 'N') r.notified = 'Y'; });
      replaceSheetData('Grants_Matched', allGrants);
    }
  }

  return { processed: processed, added: added.length, remainingQueue: queue.length };
}

/**
 * 지원사업 시뮬레이션 반영 토글(apply_to_sim: 'Y' | 'N')
 */
function toggleGrantSimulation(grantId, applyFlag) {
  var rows = readSheetAsObjects('Grants_Matched');
  var updated = null;
  for (var i = 0; i < rows.length; i++) {
    if (String(rows[i].grant_id) === String(grantId)) {
      rows[i].apply_to_sim = (applyFlag === true || applyFlag === 'Y') ? 'Y' : 'N';
      updated = rows[i];
      break;
    }
  }
  if (!updated) throw new Error('GRANT_NOT_FOUND: ' + grantId);
  replaceSheetData('Grants_Matched', rows);
  return updated;
}

if (typeof module !== 'undefined' && module.exports) {
  module.exports = {
    MAX_GRANT_EXEC_MS: MAX_GRANT_EXEC_MS,
    MAX_GRANT_CHUNK: MAX_GRANT_CHUNK,
    runWeeklyGrantSync: runWeeklyGrantSync,
    toggleGrantSimulation: toggleGrantSimulation
  };
}
