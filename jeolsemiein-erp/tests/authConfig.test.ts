import { describe, it, expect } from 'vitest';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const cfg = require('../src/config.gs');

describe('config.gs — 개인 Gmail · 개인 Google Sites 인증 호환성 및 비밀키 마스킹', () => {
  it('API 키를 앞/뒤 4자리만 남기고 마스킹한다', () => {
    expect(cfg.maskSecret('AIzaSyD1234567898x2Q')).toBe('AIza****8x2Q');
    expect(cfg.maskSecret('short')).toBe('****');
    expect(cfg.maskSecret('')).toBe('');
  });

  it('개인 @gmail.com + Google Sites iframe 환경에서 activeUser가 비어도 배포자 본인(effectiveUser)으로 정상 로그인한다', () => {
    const personalSession = {
      getActiveUser: () => ({ getEmail: () => '' }),
      getEffectiveUser: () => ({ getEmail: () => 'myshop.owner@gmail.com' })
    };
    const res = cfg.assertAuthorizedUser(undefined, {
      strict_workspace_auth: 'N',
      allowed_emails: 'myshop.owner@gmail.com:CEO:대표자'
    }, personalSession);

    expect(res.authorized).toBe(true);
    expect(res.email).toBe('myshop.owner@gmail.com');
    expect(res.role).toBe('CEO');
    expect(res.kind).toBe('개인 Gmail');
  });

  it('strict_workspace_auth=Y 인 사내 보안 모드에서는 빈 activeUser를 차단하고, 미등록 외부 계정도 차단한다', () => {
    const emptyActiveSession = {
      getActiveUser: () => ({ getEmail: () => '' }),
      getEffectiveUser: () => ({ getEmail: () => 'myshop.owner@gmail.com' })
    };
    expect(() => cfg.assertAuthorizedUser(undefined, { strict_workspace_auth: 'Y' }, emptyActiveSession)).toThrow(/UNAUTHORIZED/);

    expect(() => cfg.assertAuthorizedUser('stranger@gmail.com', {
      allowed_emails: 'owner@gmail.com:CEO:대표'
    }, emptyActiveSession)).toThrow(/UNAUTHORIZED/);
  });
});
