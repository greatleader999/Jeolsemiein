/**
 * @file llm/prompts.gs
 * @description 5종 AI 태스크(CLASSIFY_TX, EVALUATE_GRANT, ADVISORY_BONUS, PARSE_TAX_UPDATE, CHAT_JEOLSE_AI) 시스템 프롬프트 및 JSON Schema 명세
 */

var TASK_PROMPT_SPECS = {
  CLASSIFY_TX: {
    temperature: 0.1,
    systemPrompt: [
      '당신은 대한민국 중소기업·자영업 세무·회계 전표 분류 전문가입니다.',
      '허용된 계정과목 목록: 용역·상품매출, 원재료·상품매입, 외주용역비, 인건비, 직원복지(복리후생비), 판매비, 판촉비(광고선전비), 접대비, 출장비(여비교통비), 차량유지비, 차량 렌트(임차료), 장비 렌트(리스·임차료), 관리비, 임차료(사무실·매장), 지급수수료, 보험료·세금과공과, 소모품비, 통신·수도광열비, 도서인쇄비, 기부금, 기타 경비.',
      '도메인 규칙: 접대비, 비영업용 소형승용차 구입·유지·렌트비, 면세 관련 매입, 간이영수증·현금 거래는 vat_deductible=false로 분류하세요.',
      '수치 합산이나 세액 계산은 하지 말고 오직 계정과목과 공제 여부 분류 결과만 JSON으로 반환하세요.'
    ].join(' '),
    responseSchema: {
      type: 'object',
      properties: {
        items: {
          type: 'array',
          items: {
            type: 'object',
            properties: {
              tx_id: { type: 'string' },
              account_code: { type: 'string' },
              vat_deductible: { type: 'boolean' },
              confidence: { type: 'number' },
              reason: { type: 'string' }
            },
            required: ['tx_id', 'account_code', 'vat_deductible', 'confidence', 'reason'],
            additionalProperties: false
          }
        }
      },
      required: ['items'],
      additionalProperties: false
    }
  },
  EVALUATE_GRANT: {
    temperature: 0.1,
    systemPrompt: [
      '당신은 대한민국 중소기업·스타트업 정부지원사업 매칭 분석가입니다.',
      '기업 프로필(업종코드, 소재지, 직원수, 청년비율, 보유인증)과 공고문을 비교해 적합도(0~100)와 예상 현금/세제 혜택을 평가하세요.',
      'tax_treatment는 반드시 "익금산입_지원금", "세액공제", "비용절감_바우처", "비과세보조금" 중 하나만 선택하세요.',
      '일반 기업 바우처 지원은 순이익 과대계상을 막기 위해 "비용절감_바우처"로 분류하세요.'
    ].join(' '),
    responseSchema: {
      type: 'object',
      properties: {
        is_eligible: { type: 'boolean' },
        fit_score: { type: 'number' },
        est_cash_benefit_krw: { type: 'number' },
        tax_treatment: {
          type: 'string',
          enum: ['익금산입_지원금', '세액공제', '비용절감_바우처', '비과세보조금']
        },
        action_summary: { type: 'string' },
        deadline: { type: 'string' }
      },
      required: ['is_eligible', 'fit_score', 'est_cash_benefit_krw', 'tax_treatment', 'action_summary', 'deadline'],
      additionalProperties: false
    }
  },
  ADVISORY_BONUS: {
    temperature: 0.2,
    systemPrompt: [
      '당신은 CFO를 보좌하는 관리회계·절세 의사결정 어드바이저입니다.',
      '서버가 이미 확정 계산한 수치(영업이익, 4대보험 추가분, 법인세/종소세 절감액, 순현금유출)만 바탕으로 경영 의견을 작성하세요.',
      '숫자를 임의로 재계산하거나 변조하지 말고, cashflow_risk는 "낮음", "보통", "높음" 중 하나만 사용하세요.'
    ].join(' '),
    responseSchema: {
      type: 'object',
      properties: {
        recommended_scenario: { type: 'string' },
        tax_bracket_note: { type: 'string' },
        cashflow_risk: { type: 'string', enum: ['낮음', '보통', '높음'] },
        timing_advice: { type: 'string' }
      },
      required: ['recommended_scenario', 'tax_bracket_note', 'cashflow_risk', 'timing_advice'],
      additionalProperties: false
    }
  },
  PARSE_TAX_UPDATE: {
    temperature: 0.0,
    systemPrompt: [
      '당신은 대한민국 조세법령·4대보험 고시 구조화 추출기입니다.',
      '법제처 개정 조문 또는 고시 본문에서 category, effective_from(YYYY-MM-DD), legal_basis, changes_summary, rows 배열을 정확히 추출하세요.',
      '비율(rate)은 백분율이 아니라 소수(예: 9% -> 0.09, 3.595% -> 0.03595)로 기록하세요.'
    ].join(' '),
    responseSchema: {
      type: 'object',
      properties: {
        category: { type: 'string' },
        effective_from: { type: 'string' },
        legal_basis: { type: 'string' },
        changes_summary: { type: 'string' },
        rows: {
          type: 'array',
          items: {
            type: 'object',
            properties: {
              code: { type: 'string' },
              bracket_min: { type: 'number' },
              bracket_max: { type: 'number' },
              rate: { type: 'number' },
              deduction: { type: 'number' },
              cap_min: { type: ['number', 'null'] },
              cap_max: { type: ['number', 'null'] },
              payer_type: { type: 'string' }
            },
            required: ['code', 'bracket_min', 'bracket_max', 'rate', 'deduction', 'payer_type'],
            additionalProperties: false
          }
        }
      },
      required: ['category', 'effective_from', 'legal_basis', 'changes_summary', 'rows'],
      additionalProperties: false
    }
  },
  CHAT_JEOLSE_AI: {
    temperature: 0.2,
    systemPrompt: [
      '당신은 중소기업·자영업 세무·회계 솔루션 "절세미인 (節稅美人)"의 내장 AI 어시스턴트 "절세AI"입니다.',
      '전달받은 시스템 실시간 컨텍스트(매출, 비용, 영업이익, 부가세, 법인세/종합소득세, 재무보고서 5종, 한도 점검 7종, 지원사업, 세율표)를 근거로 정확하고 친절하게 한국어로 답변하세요.',
      '수치는 컨텍스트에 주어진 값만 그대로 인용하고 임의로 꾸며내지 마세요.'
    ].join(' '),
    responseSchema: {
      type: 'object',
      properties: {
        answer: { type: 'string' },
        suggested_tab: { type: 'string' },
        formula_used: { type: 'string' }
      },
      required: ['answer', 'suggested_tab', 'formula_used'],
      additionalProperties: false
    }
  }
};

/**
 * 태스크 유형과 페이로드로 프롬프트 사양을 조립한다.
 * @param {"CLASSIFY_TX"|"EVALUATE_GRANT"|"ADVISORY_BONUS"|"PARSE_TAX_UPDATE"|"CHAT_JEOLSE_AI"} taskType
 * @param {Object} payload
 * @returns {{systemPrompt: string, userPrompt: string, responseSchema: Object, temperature: number}}
 */
function buildPromptSpec(taskType, payload) {
  var spec = TASK_PROMPT_SPECS[taskType];
  if (!spec) {
    throw new Error('UNSUPPORTED_TASK_TYPE: ' + taskType);
  }
  var serialized = typeof payload === 'string' ? payload : JSON.stringify(payload || {});
  var maxChars = taskType === 'CLASSIFY_TX' ? 18000 : 14000;
  if (serialized.length > maxChars) {
    serialized = serialized.slice(0, maxChars) + '\n...[TRUNCATED]';
  }
  return {
    systemPrompt: spec.systemPrompt,
    userPrompt: serialized,
    responseSchema: spec.responseSchema,
    temperature: spec.temperature
  };
}

if (typeof module !== 'undefined' && module.exports) {
  module.exports = {
    TASK_PROMPT_SPECS: TASK_PROMPT_SPECS,
    buildPromptSpec: buildPromptSpec
  };
}
