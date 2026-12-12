/**
 * @file llm/adapters/openaiAdapter.gs
 * @description OpenAI 및 OpenAI 호환 게이트웨이(openai_compat) REST API 어댑터
 */

/**
 * OpenAI strict JSON Schema 모드 요구사항(additionalProperties: false, 모든 properties를 required에 포함)을 보정한다.
 * @param {Object} schema
 * @returns {Object}
 */
function ensureStrictOpenAiSchema(schema) {
  if (!schema || typeof schema !== 'object') return schema;
  if (Array.isArray(schema)) return schema.map(ensureStrictOpenAiSchema);
  var out = {};
  Object.keys(schema).forEach(function (k) {
    out[k] = ensureStrictOpenAiSchema(schema[k]);
  });
  if (out.type === 'object' && out.properties) {
    out.additionalProperties = false;
    var propKeys = Object.keys(out.properties);
    if (!Array.isArray(out.required) || out.required.length < propKeys.length) {
      out.required = propKeys;
    }
  }
  return out;
}

/**
 * OpenAI 또는 OpenAI 호환 엔드포인트 요청을 조립한다.
 * @param {Object} req
 * @param {Object} cfg
 * @param {boolean} [isCompat]
 */
function buildOpenAiRequest(req, cfg, isCompat) {
  var providerKey = isCompat ? 'openai_compat' : 'openai';
  var model = req.model || (cfg.models && cfg.models[providerKey]) || (isCompat ? 'gpt-4o-mini' : 'gpt-4.1-mini');
  var apiKey = cfg.keys && cfg.keys[providerKey];
  var baseUrl = isCompat && cfg.customBaseUrl
    ? cfg.customBaseUrl
    : 'https://api.openai.com/v1/chat/completions';

  var body = {
    model: model,
    temperature: req.temperature !== undefined ? req.temperature : 0.1,
    messages: [
      { role: 'system', content: req.systemPrompt || '' },
      { role: 'user', content: req.userPrompt || '' }
    ]
  };

  if (req.responseSchema) {
    if (isCompat && req.useJsonObjectFallback) {
      body.response_format = { type: 'json_object' };
    } else {
      body.response_format = {
        type: 'json_schema',
        json_schema: {
          name: (req.taskType || 'structured_response').toLowerCase(),
          strict: true,
          schema: ensureStrictOpenAiSchema(req.responseSchema)
        }
      };
    }
  }

  return {
    provider: providerKey,
    model: model,
    url: baseUrl,
    options: {
      method: 'post',
      contentType: 'application/json',
      headers: {
        Authorization: 'Bearer ' + apiKey
      },
      payload: JSON.stringify(body),
      muteHttpExceptions: true
    }
  };
}

function parseOpenAiResponse(statusCode, responseText, provider, model) {
  if (statusCode < 200 || statusCode >= 300) {
    var err = new Error(provider.toUpperCase() + '_HTTP_' + statusCode + ': ' + String(responseText || '').slice(0, 300));
    err.statusCode = statusCode;
    throw err;
  }
  var json = JSON.parse(responseText);
  var rawText = json && json.choices && json.choices[0] && json.choices[0].message && json.choices[0].message.content;
  if (!rawText) {
    throw new Error(provider.toUpperCase() + '_EMPTY_RESPONSE');
  }
  var parsed = JSON.parse(rawText);
  var usage = json.usage || {};
  return {
    data: parsed,
    provider: provider,
    model: model,
    inputTokens: Number(usage.prompt_tokens || 0),
    outputTokens: Number(usage.completion_tokens || 0)
  };
}

function invokeOpenAI(req, cfg, httpFetch, isCompat) {
  var built = buildOpenAiRequest(req, cfg, isCompat);
  var res = httpFetch(built.url, built.options);
  return parseOpenAiResponse(res.getResponseCode(), res.getContentText(), built.provider, built.model);
}

if (typeof module !== 'undefined' && module.exports) {
  module.exports = {
    ensureStrictOpenAiSchema: ensureStrictOpenAiSchema,
    buildOpenAiRequest: buildOpenAiRequest,
    parseOpenAiResponse: parseOpenAiResponse,
    invokeOpenAI: invokeOpenAI
  };
}
