import { describe, it, expect, afterEach } from 'vitest';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const cfg = require('../src/config.gs');
const sheetRepo = require('../src/repositories/sheetRepo.gs');

function createMockGasEnv(ownerEmail: string) {
  const propsStore: Record<string, string> = {};
  const createdSpreadsheets: Array<{ id: string; title: string }> = [];

  class MockSheet {
    name: string;
    data: any[][] = [];
    constructor(name: string) { this.name = name; }
    getLastRow() { return this.data.length; }
    getLastColumn() { return this.data.reduce((m, r) => Math.max(m, r.length), 0); }
    setFrozenRows(_n: number) {}
    getDataRange() {
      return { getValues: () => this.data.map(r => [...r]) };
    }
    getRange(row: number, col: number, numRows: number, numCols: number) {
      const self = this;
      return {
        getValues: () => {
          const out: any[][] = [];
          for (let r = 0; r < numRows; r++) {
            const line: any[] = [];
            for (let c = 0; c < numCols; c++) {
              line.push((self.data[row - 1 + r] && self.data[row - 1 + r][col - 1 + c]) ?? '');
            }
            out.push(line);
          }
          return out;
        },
        setValues: (vals: any[][]) => {
          for (let r = 0; r < vals.length; r++) {
            const rr = row - 1 + r;
            if (!self.data[rr]) self.data[rr] = [];
            for (let c = 0; c < vals[r].length; c++) {
              self.data[rr][col - 1 + c] = vals[r][c];
            }
          }
        },
        clearContent: () => {
          for (let r = 0; r < numRows; r++) {
            const rr = row - 1 + r;
            if (self.data[rr]) {
              for (let c = 0; c < numCols; c++) {
                self.data[rr][col - 1 + c] = '';
              }
            }
          }
        }
      };
    }
  }

  class MockSpreadsheet {
    id: string;
    title: string;
    sheets: Record<string, MockSheet> = {};
    constructor(id: string, title: string) {
      this.id = id;
      this.title = title;
      this.sheets['시트1'] = new MockSheet('시트1');
    }
    getId() { return this.id; }
    getSheetByName(name: string) { return this.sheets[name] || null; }
    insertSheet(name: string) {
      const s = new MockSheet(name);
      this.sheets[name] = s;
      return s;
    }
  }

  const ssMap: Record<string, MockSpreadsheet> = {};

  (globalThis as any).PropertiesService = {
    getScriptProperties: () => ({
      getProperty: (k: string) => propsStore[k] ?? null,
      setProperty: (k: string, v: string) => { propsStore[k] = String(v); },
      getProperties: () => ({ ...propsStore })
    })
  };
  (globalThis as any).LockService = {
    getScriptLock: () => ({
      tryLock: () => true,
      releaseLock: () => {}
    })
  };
  (globalThis as any).Session = {
    getActiveUser: () => ({ getEmail: () => '' }),
    getEffectiveUser: () => ({ getEmail: () => ownerEmail })
  };
  (globalThis as any).SpreadsheetApp = {
    getActiveSpreadsheet: () => null,
    openById: (id: string) => ssMap[id],
    create: (title: string) => {
      const id = 'ss_auto_' + (createdSpreadsheets.length + 1);
      const ss = new MockSpreadsheet(id, title);
      ssMap[id] = ss;
      createdSpreadsheets.push({ id, title });
      return ss;
    }
  };

  return { propsStore, createdSpreadsheets, ssMap };
}

afterEach(() => {
  delete (globalThis as any).PropertiesService;
  delete (globalThis as any).LockService;
  delete (globalThis as any).Session;
  delete (globalThis as any).SpreadsheetApp;
});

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

  it('ensureAutoProvisioned()는 독립 웹 앱 최초 접속 시 Google Sheets를 자동 생성하고 본인 Gmail을 admin_email·allowed_emails에 멱등 등록한다', () => {
    const env = createMockGasEnv('newuser.biz@gmail.com');

    const first = sheetRepo.ensureAutoProvisioned();
    expect(first.ok).toBe(true);
    expect(first.initializedNow).toBe(true);
    expect(first.spreadsheetId).toBe('ss_auto_1');
    expect(env.createdSpreadsheets).toHaveLength(1);
    expect(env.propsStore['SPREADSHEET_ID']).toBe('ss_auto_1');
    expect(env.propsStore['AUTO_PROVISIONED_V1']).toBe('Y');

    const companyMap = sheetRepo.getCompanyConfigMap();
    expect(companyMap.admin_email).toBe('newuser.biz@gmail.com');
    expect(companyMap.allowed_emails).toBe('newuser.biz@gmail.com:CEO:대표자');
    expect(companyMap.strict_workspace_auth).toBe('N');

    const authRes = cfg.assertAuthorizedUser(undefined, companyMap, (globalThis as any).Session);
    expect(authRes.authorized).toBe(true);
    expect(authRes.email).toBe('newuser.biz@gmail.com');
    expect(authRes.role).toBe('CEO');

    const second = sheetRepo.ensureAutoProvisioned();
    expect(second.initializedNow).toBe(false);
    expect(second.spreadsheetId).toBe('ss_auto_1');
    expect(env.createdSpreadsheets).toHaveLength(1);
  });
});
