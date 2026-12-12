/**
 * @file llm/adapters/geminiAdapter.gs
 * @description Google Gemini REST API 어댑터 (JSON Schema 호환 정규화 포함)
 */

/**
 * Gemini responseSchema는 additionalProperties 및 배열 type(['number','null'])을 허용하지 않으므로 정규화한다.
 * @param {Object} schema
 * @returns {Object}
 */
function normalizeSchemaForGemini(schema) {
  if (!schema || typeof schema !== 'object') return schema;
  if (Array.isArray(schema)) {
    return schema.map(normalizeSchemaForGemini);
  }
  var out = {};
  Object.keys(schema).forEach(function (k) {
    if (k === 'additionalProperties') return;
    if (k === 'type' && Array.isArray(schema[k])) {
      var nonNull = schema[k].filter(function (t) { return t !== 'null'; });
      out.type = nonNull[0] || 'string';
      if (schema[k].indexOf('null') !== -1) out.nullable = true;
      return;
    }
    out[k] = normalizeSchemaForGemini(schema[k]);
  });
  return out;
}

/**
 * Gemini generateContent 요청 URL/헤더/페이로드를 조립한다.
 * @param {Object} req
 * @param {Object} cfg
 * @returns {{url: string, options: Object}}
 */
function buildGeminiRequest(req, cfg) {
  var model = req.model || (cfg.models && cfg.models.gemini) || 'gemini-2.5-flash';
  var apiKey = cfg.keys && cfg.keys.gemini;
  var url = 'https://generativelanguage.googleapis.com/v1beta/models/' + encodeURIComponent(model) + ':generateContent';

  var generationConfig = {
    temperature: req.temperature !== undefined ? req.temperature : 0.1,
    responseMimeType: 'application/json'
  };
  if (req.responseSchema) {
    generationConfig.responseSchema = normalizeSchemaForGemini(req.responseSchema);
  }

  var body = {
    systemInstruction: {
      parts: [{ text: req.systemPrompt || '' }]
    },
    contents: [
      {
        role: 'user',
        parts: [{ text: req.userPrompt || '' }]
      }
    ],
    generationConfig: generationConfig
  };

  return {
    model: model,
    url: url,
    options: {
      method: 'post',
      contentType: 'application/json',
      headers: {
        'x-goog-api-key': apiKey
      },
      payload: JSON.stringify(body),
      muteHttpExceptions: true
    }
  };
}

/**
 * Gemini HTTP 응답을 정규화된 LLMResponse로 파싱한다.
 * @param {number} statusCode
 * @param {string} responseText
 * @param {string} model
 * @returns {Object}
 */
function parseGeminiResponse(statusCode, responseText, model) {
  if (statusCode < 200 || statusCode >= 300) {
    var err = new Error('GEMINI_HTTP_' + statusCode + ': ' + String(responseText || '').slice(0, 300));
    err.statusCode = statusCode;
    throw err;
  }
  var json = JSON.parse(responseText);
  var rawText = json && json.candidates && json.candidates[0] &&
    json.candidates[0].content && json.candidates[0].content.parts &&
    json.candidates[0].content.parts[0] && json.candidates[0].content.parts[0].text;
  if (!rawText) {
    throw new Error('GEMINI_EMPTY_RESPONSE');
  }
  var parsed = JSON.parse(rawText);
  var usage = json.usageMetadata || {};
  return {
    data: parsed,
    provider: 'gemini',
    model: model,
    inputTokens: Number(usage.promptTokenCount || 0),
    outputTokens: Number(usage.candidatesTokenCount || 0)
  };
}

function invokeGemini(req, cfg, httpFetch) {
  var built = buildGeminiRequest(req, cfg);
  var res = httpFetch(built.url, built.options);
  return parseGeminiResponse(res.getResponseCode(), res.getContentText(), built.model);
}

if (typeof module !== 'undefined' && module.exports) {
  module.exports = {
    normalizeSchemaForGemini: normalizeSchemaForGemini,
    buildGeminiRequest: buildGeminiRequest,
    parseGeminiResponse: parseGeminiResponse,
    invokeGemini: invokeGemini
  };
}
