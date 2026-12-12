/**
 * @file config.gs
 * @description PropertiesService 기반 API 키 서버측 격리, 마스킹, 허용 사용자/개인 Gmail 검증 및 RBAC 관리
 */

var SECRET_KEYS = {
  SPREADSHEET_ID: 'SPREADSHEET_ID',
  LLM_DEFAULT_PROVIDER: 'LLM_DEFAULT_PROVIDER',
  LLM_FALLBACK_PROVIDER: 'LLM_FALLBACK_PROVIDER',
  LLM_MODEL_GEMINI: 'LLM_MODEL_GEMINI',
  LLM_MODEL_OPENAI: 'LLM_MODEL_OPENAI',
  LLM_MODEL_CLAUDE: 'LLM_MODEL_CLAUDE',
  LLM_MODEL_CUSTOM: 'LLM_MODEL_CUSTOM',
  GEMINI_API_KEY: 'GEMINI_API_KEY',
  OPENAI_API_KEY: 'OPENAI_API_KEY',
  ANTHROPIC_API_KEY: 'ANTHROPIC_API_KEY',
  CUSTOM_API_KEY: 'CUSTOM_API_KEY',
  CUSTOM_BASE_URL: 'CUSTOM_BASE_URL',
  BIZINFO_API_KEY: 'BIZINFO_API_KEY',
  LAW_API_OC: 'LAW_API_OC',
  WORKSPACE_DOMAIN: 'WORKSPACE_DOMAIN'
};

var DEFAULT_MODELS = {
  gemini: 'gemini-2.5-flash',
  openai: 'gpt-4.1-mini',
  claude: 'claude-sonnet-4-5',
  openai_compat: 'gpt-4o-mini'
};

function getScriptProps_() {
  if (typeof PropertiesService !== 'undefined') {
    return PropertiesService.getScriptProperties();
  }
  return null;
}

/**
 * 민감 API 키를 클라이언트 표시용으로 마스킹한다.
 * @param {string} val
 * @returns {string}
 */
function maskSecret(val) {
  var s = String(val || '').trim();
  if (!s) return '';
  if (s.length <= 8) return '****';
  return s.slice(0, 4) + '****' + s.slice(-4);
}

/**
 * 서버 내부 전용 LLM 및 API 설정 조회 (클라이언트 직접 반환 금지).
 * @returns {Object}
 */
function getLlmConfig() {
  var props = getScriptProps_();
  var raw = props ? props.getProperties() : {};
  return {
    defaultProvider: raw.LLM_DEFAULT_PROVIDER || 'gemini',
    fallbackProvider: raw.LLM_FALLBACK_PROVIDER || 'openai',
    customBaseUrl: raw.CUSTOM_BASE_URL || '',
    models: {
      gemini: raw.LLM_MODEL_GEMINI || DEFAULT_MODELS.gemini,
      openai: raw.LLM_MODEL_OPENAI || DEFAULT_MODELS.openai,
      claude: raw.LLM_MODEL_CLAUDE || DEFAULT_MODELS.claude,
      openai_compat: raw.LLM_MODEL_CUSTOM || DEFAULT_MODELS.openai_compat
    },
    keys: {
      gemini: raw.GEMINI_API_KEY || '',
      openai: raw.OPENAI_API_KEY || '',
      claude: raw.ANTHROPIC_API_KEY || '',
      openai_compat: raw.CUSTOM_API_KEY || ''
    },
    bizinfoApiKey: raw.BIZINFO_API_KEY || '',
    lawApiOc: raw.LAW_API_OC || '',
    workspaceDomain: raw.WORKSPACE_DOMAIN || ''
  };
}

/**
 * 마스킹된 설정 객체만 클라이언트에 반환한다.
 * @param {Object} [companyConfigMap]
 * @returns {Object}
 */
function getMaskedSettings(companyConfigMap) {
  var cfg = getLlmConfig();
  return {
    defaultProvider: cfg.defaultProvider,
    fallbackProvider: cfg.fallbackProvider,
    customBaseUrl: cfg.customBaseUrl,
    models: cfg.models,
    maskedKeys: {
      gemini: maskSecret(cfg.keys.gemini),
      openai: maskSecret(cfg.keys.openai),
      claude: maskSecret(cfg.keys.claude),
      openai_compat: maskSecret(cfg.keys.openai_compat),
      bizinfo: maskSecret(cfg.bizinfoApiKey),
      lawOc: maskSecret(cfg.lawApiOc)
    },
    configured: {
      gemini: Boolean(cfg.keys.gemini),
      openai: Boolean(cfg.keys.openai),
      claude: Boolean(cfg.keys.claude),
      openai_compat: Boolean(cfg.keys.openai_compat),
      bizinfo: Boolean(cfg.bizinfoApiKey),
      lawOc: Boolean(cfg.lawApiOc)
    },
    company: companyConfigMap || {}
  };
}

/**
 * ScriptProperties에 API 키 및 공급자 설정을 저장한다. 빈 문자열은 기존 키를 유지한다.
 * @param {Object} payload
 * @returns {Object}
 */
function saveSecrets(payload) {
  var props = getScriptProps_();
  if (!props || !payload) return { ok: false, message: 'PropertiesService unavailable' };

  var updates = {};
  if (payload.defaultProvider) updates[SECRET_KEYS.LLM_DEFAULT_PROVIDER] = String(payload.defaultProvider);
  if (payload.fallbackProvider) updates[SECRET_KEYS.LLM_FALLBACK_PROVIDER] = String(payload.fallbackProvider);
  if (payload.customBaseUrl !== undefined) updates[SECRET_KEYS.CUSTOM_BASE_URL] = String(payload.customBaseUrl || '').trim();
  if (payload.workspaceDomain !== undefined) updates[SECRET_KEYS.WORKSPACE_DOMAIN] = String(payload.workspaceDomain || '').trim();

  var keyMap = {
    geminiApiKey: SECRET_KEYS.GEMINI_API_KEY,
    openaiApiKey: SECRET_KEYS.OPENAI_API_KEY,
    claudeApiKey: SECRET_KEYS.ANTHROPIC_API_KEY,
    customApiKey: SECRET_KEYS.CUSTOM_API_KEY,
    bizinfoApiKey: SECRET_KEYS.BIZINFO_API_KEY,
    lawApiOc: SECRET_KEYS.LAW_API_OC
  };
  Object.keys(keyMap).forEach(function (field) {
    var val = payload[field];
    if (typeof val === 'string' && val.trim() !== '' && val.indexOf('****') === -1) {
      updates[keyMap[field]] = val.trim();
    }
  });

  if (payload.models) {
    if (payload.models.gemini) updates[SECRET_KEYS.LLM_MODEL_GEMINI] = String(payload.models.gemini).trim();
    if (payload.models.openai) updates[SECRET_KEYS.LLM_MODEL_OPENAI] = String(payload.models.openai).trim();
    if (payload.models.claude) updates[SECRET_KEYS.LLM_MODEL_CLAUDE] = String(payload.models.claude).trim();
    if (payload.models.openai_compat) updates[SECRET_KEYS.LLM_MODEL_CUSTOM] = String(payload.models.openai_compat).trim();
  }

  props.setProperties(updates, false);
  return { ok: true, masked: getMaskedSettings() };
}

/**
 * allowed_emails 문자열("email:ROLE:Name, ...") 또는 배열을 파싱한다.
 * @param {string|Array} raw
 * @returns {Array<{email: string, role: string, name: string}>}
 */
function parseAllowedUsers(raw) {
  if (Array.isArray(raw)) return raw;
  var txt = String(raw || '').trim();
  if (!txt) return [];
  return txt.split(',').map(function (entry) {
    var parts = entry.trim().split(':');
    var email = (parts[0] || '').trim().toLowerCase();
    var role = (parts[1] || 'ACCOUNTANT').trim().toUpperCase();
    var name = (parts[2] || email.split('@')[0] || '사용자').trim();
    return { email: email, role: role, name: name };
  }).filter(function (u) { return Boolean(u.email); });
}

/**
 * 현재 Google 로그인 사용자가 사내 도메인 또는 허용된 개인 Gmail 화이트리스트에 포함되는지 검증한다.
 * - 일반 개인 @gmail.com 배포(executeAs: USER_DEPLOYING) + 개인 Google Sites iframe 환경에서는
 *   Google 보안 정책상 getActiveUser().getEmail()이 빈 문자열을 반환할 수 있으므로,
 *   strict_workspace_auth !== 'Y' 인 경우 배포자 본인(getEffectiveUser)으로 안전하게 폴백한다.
 * @param {string} [overrideEmail]
 * @param {Object} [companyConfigMap]
 * @param {Object} [sessionMock] 테스트 주입용 GAS Session 목 객체
 * @returns {{authorized: boolean, email: string, role: string, name: string, kind: string}}
 */
function assertAuthorizedUser(overrideEmail, companyConfigMap, sessionMock) {
  var sess = sessionMock || (typeof Session !== 'undefined' ? Session : null);
  var cfg = getLlmConfig();
  var comp = companyConfigMap || (typeof getCompanyConfigMap === 'function' ? getCompanyConfigMap() : {});
  var strictWorkspace = String(comp.strict_workspace_auth || 'N').toUpperCase() === 'Y';

  var activeEmail = overrideEmail || '';
  if (!activeEmail && sess && typeof sess.getActiveUser === 'function') {
    activeEmail = sess.getActiveUser().getEmail() || '';
  }
  var effectiveEmail = (sess && typeof sess.getEffectiveUser === 'function')
    ? (sess.getEffectiveUser().getEmail() || '')
    : '';

  var email = String(activeEmail || '').trim().toLowerCase();
  if (!email && !strictWorkspace && effectiveEmail) {
    email = String(effectiveEmail).trim().toLowerCase();
  }

  var allowed = parseAllowedUsers(comp.allowed_emails || '');

  if (!email) {
    throw new Error('UNAUTHORIZED: Google 계정 이메일을 확인할 수 없습니다.');
  }

  var matched = null;
  for (var i = 0; i < allowed.length; i++) {
    if (allowed[i].email === email) {
      matched = allowed[i];
      break;
    }
  }
  if (matched) {
    var isGmail = email.slice(-10) === '@gmail.com';
    return {
      authorized: true,
      email: email,
      role: matched.role,
      name: matched.name,
      kind: isGmail ? '개인 Gmail' : '사내 Google'
    };
  }

  var domain = cfg.workspaceDomain || String(comp.workspace_domain || '').trim().toLowerCase();
  if (domain && email.slice(-domain.length - 1) === '@' + domain) {
    return {
      authorized: true,
      email: email,
      role: 'MEMBER',
      name: email.split('@')[0],
      kind: '사내 Google'
    };
  }

  // 최초 부트스트랩: 배포자 본인 이메일 허용
  if (effectiveEmail && String(effectiveEmail).trim().toLowerCase() === email) {
    return {
      authorized: true,
      email: email,
      role: 'CEO',
      name: '관리자',
      kind: email.slice(-10) === '@gmail.com' ? '개인 Gmail' : '사내 Google'
    };
  }

  throw new Error('UNAUTHORIZED: 허용되지 않은 계정(' + email + ')입니다. 설정에서 계정을 등록하세요.');
}

if (typeof module !== 'undefined' && module.exports) {
  module.exports = {
    SECRET_KEYS: SECRET_KEYS,
    DEFAULT_MODELS: DEFAULT_MODELS,
    maskSecret: maskSecret,
    getLlmConfig: getLlmConfig,
    getMaskedSettings: getMaskedSettings,
    saveSecrets: saveSecrets,
    parseAllowedUsers: parseAllowedUsers,
    assertAuthorizedUser: assertAuthorizedUser
  };
}
