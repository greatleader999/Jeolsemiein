import { describe, it, expect } from 'vitest';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const router = require('../src/llm/router.gs');
const gemini = require('../src/llm/adapters/geminiAdapter.gs');
const openai = require('../src/llm/adapters/openaiAdapter.gs');
const claude = require('../src/llm/adapters/claudeAdapter.gs');

describe('llm/router.gs & adapters — 멀티 LLM 어댑터 · 백오프 · 폴백 검증', () => {
  it('벤더별(Gemini / OpenAI / Claude) JSON Schema 정규화 및 페이로드 빌더가 규격을 준수한다', () => {
    const schema = {
      type: 'object',
      properties: { items: { type: 'array', items: { type: 'object', properties: { a: { type: ['number', 'null'] } }, additionalProperties: false } } },
      required: ['items'],
      additionalProperties: false
    };
    const gReq = gemini.buildGeminiRequest({ systemPrompt: 'sys', userPrompt: 'usr', responseSchema: schema }, { keys: { gemini: 'g-key' }, models: { gemini: 'gemini-2.5-flash' } });
    expect(JSON.stringify(gReq.options.payload)).not.toContain('additionalProperties');
    expect(gReq.options.headers['x-goog-api-key']).toBe('g-key');

    const oReq = openai.buildOpenAiRequest({ taskType: 'CLASSIFY_TX', systemPrompt: 'sys', userPrompt: 'usr', responseSchema: schema }, { keys: { openai: 'o-key' }, models: {} });
    const oBody = JSON.parse(oReq.options.payload);
    expect(oBody.response_format.type).toBe('json_schema');
    expect(oBody.response_format.json_schema.strict).toBe(true);

    const cReq = claude.buildClaudeRequest({ systemPrompt: 'sys', userPrompt: 'usr', responseSchema: schema }, { keys: { claude: 'c-key' }, models: {} });
    const cBody = JSON.parse(cReq.options.payload);
    expect(cBody.max_tokens).toBeGreaterThan(0);
    expect(cBody.tool_choice.name).toBe('structured_output');
  });

  it('주 공급자 429/5xx 발생 시 지수 백오프(1s/2s/4s) 재시도 후 자동 폴백하고 Log_LLM_Usage에 기록한다', () => {
    const sleeps: number[] = [];
    const logs: any[] = [];
    let callCount = 0;

    const mockFetch = (url: string) => {
      callCount++;
      if (url.includes('generativelanguage.googleapis.com')) {
        return { getResponseCode: () => 429, getContentText: () => 'Rate limited' };
      }
      return {
        getResponseCode: () => 200,
        getContentText: () => JSON.stringify({
          choices: [{ message: { content: JSON.stringify({ recommended_scenario: '4,000만', tax_bracket_note: '유지', cashflow_risk: '낮음', timing_advice: '연말' }) } }],
          usage: { prompt_tokens: 120, completion_tokens: 45 }
        })
      };
    };

    const res = router.callLLM({
      taskType: 'ADVISORY_BONUS',
      systemPrompt: 'sys',
      userPrompt: 'usr',
      responseSchema: { required: ['recommended_scenario', 'cashflow_risk'] }
    }, {
      config: {
        defaultProvider: 'gemini',
        fallbackProvider: 'openai',
        models: { gemini: 'gemini-2.5-flash', openai: 'gpt-4.1-mini' },
        keys: { gemini: 'g-test', openai: 'o-test' }
      },
      httpFetch: mockFetch,
      sleepFn: (ms: number) => sleeps.push(ms),
      logFn: (entry: any) => logs.push(entry)
    });

    expect(sleeps).toEqual([1000, 2000]);
    expect(callCount).toBe(4); // gemini 3회 + openai 폴백 1회
    expect(res.provider).toBe('openai');
    expect(logs[0].status).toBe('FALLBACK_SUCCESS');
    expect(logs[0].input_tokens).toBe(120);
  });
});
