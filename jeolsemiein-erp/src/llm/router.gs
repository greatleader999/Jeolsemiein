/**
 * @file llm/router.gs
 * @description 멀티 LLM 단일 진입 라우터: 429/5xx 지수 백오프 재시도(1s/2s/4s), 자동 폴백, 스키마 검증, Log_LLM_Usage 감사 기록
 */

var RETRY_DELAYS_MS = [1000, 2000, 4000];

function defaultHttpFetch_(url, options) {
  return UrlFetchApp.fetch(url, options);
}

function defaultSleep_(ms) {
  if (typeof Utilities !== 'undefined') {
    Utilities.sleep(ms);
  }
}

function defaultLogUsage_(entry) {
  if (typeof appendRows === 'function' && typeof SpreadsheetApp !== 'undefined') {
    try {
      appendRows('Log_LLM_Usage', [entry]);
    } catch (e) {
      // 시트 초기화 전 호출 시 무시
    }
  }
}

/**
 * 스키마의 최상위 required 필드를 결정론적으로 검증한다.
 * @param {Object} data
 * @param {Object} schema
 */
function validateResponseAgainstSchema(data, schema) {
  if (!data || typeof data !== 'object') {
    throw new Error('SCHEMA_VALIDATION_FAILED: 응답이 JSON 객체가 아닙니다.');
  }
  if (schema && Array.isArray(schema.required)) {
    schema.required.forEach(function (field) {
      if (data[field] === undefined || data[field] === null) {
        throw new Error('SCHEMA_VALIDATION_FAILED: 필수 필드 누락 -> ' + field);
      }
    });
  }
}

function isRetryableStatus_(statusCode) {
  return statusCode === 429 || (statusCode >= 500 && statusCode <= 599);
}

function dispatchProvider_(provider, req, cfg, httpFetch) {
  if (provider === 'gemini') {
    return (typeof invokeGemini === 'function' ? invokeGemini : require('./adapters/geminiAdapter.gs').invokeGemini)(req, cfg, httpFetch);
  }
  if (provider === 'openai') {
    return (typeof invokeOpenAI === 'function' ? invokeOpenAI : require('./adapters/openaiAdapter.gs').invokeOpenAI)(req, cfg, httpFetch, false);
  }
  if (provider === 'openai_compat') {
    return (typeof invokeOpenAI === 'function' ? invokeOpenAI : require('./adapters/openaiAdapter.gs').invokeOpenAI)(req, cfg, httpFetch, true);
  }
  if (provider === 'claude') {
    return (typeof invokeClaude === 'function' ? invokeClaude : require('./adapters/claudeAdapter.gs').invokeClaude)(req, cfg, httpFetch);
  }
  throw new Error('UNSUPPORTED_LLM_PROVIDER: ' + provider);
}

function invokeWithBackoff_(provider, req, cfg, httpFetch, sleepFn) {
  var key = cfg.keys && cfg.keys[provider];
  if (!key) {
    throw new Error('MISSING_API_KEY: ' + provider);
  }
  var lastErr = null;
  for (var attempt = 0; attempt < RETRY_DELAYS_MS.length; attempt++) {
    try {
      var resp = dispatchProvider_(provider, req, cfg, httpFetch);
      validateResponseAgainstSchema(resp.data, req.responseSchema);
      return resp;
    } catch (err) {
      lastErr = err;
      var code = Number(err.statusCode || 0);
      if (isRetryableStatus_(code) && attempt < RETRY_DELAYS_MS.length - 1) {
        sleepFn(RETRY_DELAYS_MS[attempt]);
        continue;
      }
      if (isRetryableStatus_(code) && attempt === RETRY_DELAYS_MS.length - 1) {
        break;
      }
      throw err;
    }
  }
  throw lastErr;
}

/**
 * 멀티 LLM 라우터 단일 진입점.
 * @param {Object} request
 * @param {Object} [deps] 테스트 주입용 { config, httpFetch, sleepFn, logFn }
 * @returns {Object} LLMResponse
 */
function callLLM(request, deps) {
  var d = deps || {};
  var cfg = d.config || (typeof getLlmConfig === 'function' ? getLlmConfig() : require('../config.gs').getLlmConfig());
  var httpFetch = d.httpFetch || defaultHttpFetch_;
  var sleepFn = d.sleepFn || defaultSleep_;
  var logFn = d.logFn || defaultLogUsage_;

  var primary = request.provider || cfg.defaultProvider || 'gemini';
  var fallback = cfg.fallbackProvider || '';
  var nowIso = new Date().toISOString();

  try {
    var primaryResp = invokeWithBackoff_(primary, request, cfg, httpFetch, sleepFn);
    logFn({
      timestamp: nowIso,
      task_type: request.taskType || 'UNKNOWN',
      provider: primaryResp.provider,
      model: primaryResp.model,
      input_tokens: primaryResp.inputTokens,
      output_tokens: primaryResp.outputTokens,
      status: 'SUCCESS',
      error_msg: ''
    });
    return primaryResp;
  } catch (primaryErr) {
    if (fallback && fallback !== primary && cfg.keys && cfg.keys[fallback]) {
      try {
        var fbResp = invokeWithBackoff_(fallback, request, cfg, httpFetch, sleepFn);
        logFn({
          timestamp: nowIso,
          task_type: request.taskType || 'UNKNOWN',
          provider: fbResp.provider,
          model: fbResp.model,
          input_tokens: fbResp.inputTokens,
          output_tokens: fbResp.outputTokens,
          status: 'FALLBACK_SUCCESS',
          error_msg: String(primaryErr.message || primaryErr).slice(0, 200)
        });
        return fbResp;
      } catch (fbErr) {
        logFn({
          timestamp: nowIso,
          task_type: request.taskType || 'UNKNOWN',
          provider: fallback,
          model: (cfg.models && cfg.models[fallback]) || '',
          input_tokens: 0,
          output_tokens: 0,
          status: 'FAILED',
          error_msg: ('Primary: ' + primaryErr.message + ' | Fallback: ' + fbErr.message).slice(0, 300)
        });
        throw fbErr;
      }
    }

    logFn({
      timestamp: nowIso,
      task_type: request.taskType || 'UNKNOWN',
      provider: primary,
      model: (cfg.models && cfg.models[primary]) || '',
      input_tokens: 0,
      output_tokens: 0,
      status: 'FAILED',
      error_msg: String(primaryErr.message || primaryErr).slice(0, 300)
    });
    throw primaryErr;
  }
}

if (typeof module !== 'undefined' && module.exports) {
  module.exports = {
    RETRY_DELAYS_MS: RETRY_DELAYS_MS,
    validateResponseAgainstSchema: validateResponseAgainstSchema,
    callLLM: callLLM
  };
}
