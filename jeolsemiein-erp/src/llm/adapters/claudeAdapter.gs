/**
 * @file llm/adapters/claudeAdapter.gs
 * @description Anthropic Claude Messages API 어댑터 (max_tokens 필수 지정 + forced tool_choice 구조화 출력)
 */

function buildClaudeRequest(req, cfg) {
  var model = req.model || (cfg.models && cfg.models.claude) || 'claude-sonnet-4-5';
  var apiKey = cfg.keys && cfg.keys.claude;
  var url = 'https://api.anthropic.com/v1/messages';

  var body = {
    model: model,
    max_tokens: req.maxTokens || 2048,
    temperature: req.temperature !== undefined ? req.temperature : 0.1,
    system: req.systemPrompt || '',
    messages: [
      { role: 'user', content: req.userPrompt || '' }
    ]
  };

  if (req.responseSchema) {
    body.tools = [
      {
        name: 'structured_output',
        description: 'Return the exact structured JSON result matching input_schema.',
        input_schema: req.responseSchema
      }
    ];
    body.tool_choice = { type: 'tool', name: 'structured_output' };
  }

  return {
    model: model,
    url: url,
    options: {
      method: 'post',
      contentType: 'application/json',
      headers: {
        'x-api-key': apiKey,
        'anthropic-version': '2023-06-01'
      },
      payload: JSON.stringify(body),
      muteHttpExceptions: true
    }
  };
}

function parseClaudeResponse(statusCode, responseText, model) {
  if (statusCode < 200 || statusCode >= 300) {
    var err = new Error('CLAUDE_HTTP_' + statusCode + ': ' + String(responseText || '').slice(0, 300));
    err.statusCode = statusCode;
    throw err;
  }
  var json = JSON.parse(responseText);
  var contents = json && json.content ? json.content : [];
  var data = null;
  for (var i = 0; i < contents.length; i++) {
    if (contents[i].type === 'tool_use' && contents[i].name === 'structured_output') {
      data = contents[i].input;
      break;
    }
  }
  if (!data) {
    for (var j = 0; j < contents.length; j++) {
      if (contents[j].type === 'text' && contents[j].text) {
        data = JSON.parse(contents[j].text);
        break;
      }
    }
  }
  if (!data) {
    throw new Error('CLAUDE_EMPTY_STRUCTURED_RESPONSE');
  }
  var usage = json.usage || {};
  return {
    data: data,
    provider: 'claude',
    model: model,
    inputTokens: Number(usage.input_tokens || 0),
    outputTokens: Number(usage.output_tokens || 0)
  };
}

function invokeClaude(req, cfg, httpFetch) {
  var built = buildClaudeRequest(req, cfg);
  var res = httpFetch(built.url, built.options);
  return parseClaudeResponse(res.getResponseCode(), res.getContentText(), built.model);
}

if (typeof module !== 'undefined' && module.exports) {
  module.exports = {
    buildClaudeRequest: buildClaudeRequest,
    parseClaudeResponse: parseClaudeResponse,
    invokeClaude: invokeClaude
  };
}
