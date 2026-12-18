import './styles/main.css';
import { apiDelete, apiGet, apiPatch, apiPost, apiPostForm, apiPut, apiRequest } from './api/client';
import { initLampLogin } from './components/lampLogin';
import { renderNavIconSlot } from './components/navIcons3d';
import { renderWorkflowDagSvg, WorkflowCaseDetail, WorkflowNodeItem } from './components/workflowGraph';
import { DirectoryUser, WorkflowStudioController } from './components/workflowStudio';
import { CommandPaletteController, ErpDeepLinkAction } from './components/commandPalette';
import { MultiDocKind, MultiLineDocEditor, PickerCatalog, syncSmartPickerDatalists } from './components/erpSmartPicker';
import { ErpDocImportDrawerController, ImportDocKind } from './components/erpDocImport';
import { OfficialPrintKind, printOfficialErpDocument } from './components/erpPrintPdf';
import { printLotBarcodeLabel } from './components/erpBarcodeLabel';
import {
  exportRowsToCsv,
  filterAndSortRows,
  getDefaultTableState,
  renderTableToolbarHtml,
  TableFilterState
} from './components/erpTableEnhancer';
import {
  buildHelpDetailModalHtml,
  buildHelpPopoverHtml,
  buildNotificationPopoverHtml,
  buildThemePopoverHtml,
  ColorScheme,
  getResolvedTheme,
  getThemePreference,
  initThemeSystem,
  setColorScheme,
  setThemePreference,
  ThemePreference
} from './components/shellEnhancements';
import {
  createEmptyRapidRow,
  isSmartIntakeIntent,
  parseClipboardGrid,
  RapidGridKind,
  RapidPasteRow,
  renderIntakeConfirmCardHtml,
  SmartIntakeDraft
} from './components/rapidIntake';

// ==================== 1. 통일된 18px Lucide 라인 아이콘 (stroke 1.5) ====================
const ICONS: Record<string, string> = {
  dashboard: '<rect x="3" y="3" width="7" height="9" rx="1"/><rect x="14" y="3" width="7" height="5" rx="1"/><rect x="14" y="12" width="7" height="9" rx="1"/><rect x="3" y="16" width="7" height="5" rx="1"/>',
  ledger: '<path d="M4 2v20l2-1 2 1 2-1 2 1 2-1 2 1 2-1 2 1V2l-2 1-2-1-2 1-2-1-2 1-2-1-2 1Z"/><path d="M8 7h8"/><path d="M8 11h8"/><path d="M8 15h5"/>',
  payroll: '<path d="M19 7V4a1 1 0 0 0-1-1H5a2 2 0 0 0 0 4h15a1 1 0 0 1 1 1v4h-3a2 2 0 0 0 0 4h3a1 1 0 0 0 1-1v-2a1 1 0 0 0-1-1"/><path d="M3 5v14a2 2 0 0 0 2 2h15a1 1 0 0 0 1-1v-4"/>',
  hr: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/>',
  expenses: '<rect width="20" height="14" x="2" y="5" rx="2"/><line x1="2" y1="10" x2="22" y2="10"/><line x1="6" y1="15" x2="10" y2="15"/>',
  grants: '<path d="m19 21-7-4-7 4V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v16z"/>',
  rates: '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><path d="m9 12 2 2 4-4"/>',
  workflow: '<circle cx="18" cy="18" r="3"/><circle cx="6" cy="6" r="3"/><path d="M6 21V9a9 9 0 0 0 9 9"/><path d="M18 15V3"/>',
  sales: '<polyline points="22 7 13.5 15.5 8.5 10.5 2 17"/><polyline points="16 7 22 7 22 13"/>',
  production: '<path d="M2 20a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V8l-7 5V8l-7 5V4a2 2 0 0 0-2-2H4a2 2 0 0 0-2 2Z"/><path d="M17 18h1"/><path d="M12 18h1"/><path d="M7 18h1"/>',
  engineering: '<polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/>',
  purchasing: '<circle cx="8" cy="21" r="1"/><circle cx="19" cy="21" r="1"/><path d="M2.05 2.05h2l2.66 12.42a2 2 0 0 0 2 1.58h9.78a2 2 0 0 0 1.95-1.57l1.65-7.43H5.12"/>',
  inventory: '<path d="M21 8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16Z"/><path d="m3.3 7 8.7 5 8.7-5"/><path d="M12 22V12"/>',
  quality: '<path d="M9 11l3 3L22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/>',
  asService: '<path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/>',
  mdm: '<ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M3 5v14a9 3 0 0 0 18 0V5"/><path d="M3 12a9 3 0 0 0 18 0"/>',
  settings: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/>',
  upload: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/>',
  download: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/>',
  wand: '<path d="M15 4V2"/><path d="M15 16v-2"/><path d="M8 9h2"/><path d="M20 9h2"/><path d="M17.8 11.8 19 13"/><path d="M15 9h.01"/><path d="M17.8 6.2 19 5"/><path d="m3 21 9-9"/><path d="M12.2 6.2 11 5"/>',
  refresh: '<path d="M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8"/><path d="M21 3v5h-5"/><path d="M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16"/><path d="M8 16H3v5"/>',
  check: '<polyline points="20 6 9 17 4 12"/>',
  filter: '<polygon points="22 3 2 3 10 12.46 10 19 14 21 14 12.46 22 3"/>',
  sliders: '<line x1="4" y1="21" x2="4" y2="14"/><line x1="4" y1="10" x2="4" y2="3"/><line x1="12" y1="21" x2="12" y2="12"/><line x1="12" y1="8" x2="12" y2="3"/><line x1="20" y1="21" x2="20" y2="16"/><line x1="20" y1="12" x2="20" y2="3"/><line x1="1" y1="14" x2="7" y2="14"/><line x1="9" y1="8" x2="15" y2="8"/><line x1="17" y1="16" x2="23" y2="16"/>',
  alert: '<circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/>',
  info: '<circle cx="12" cy="12" r="10"/><path d="M12 16v-4"/><path d="M12 8h.01"/>',
  lock: '<rect x="3" y="11" width="18" height="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/>',
  chevronRight: '<polyline points="9 18 15 12 9 6"/>',
  plus: '<line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/>',
  login: '<path d="M15 3h4a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-4"/><polyline points="10 17 15 12 10 7"/><line x1="15" y1="12" x2="3" y2="12"/>',
  logout: '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><polyline points="16 17 21 12 16 7"/><line x1="21" y1="12" x2="9" y2="12"/>',
  user: '<path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/>',
  pencil: '<path d="M17 3a2.85 2.83 0 1 1 4 4L7.5 20.5 2 22l1.5-5.5Z"/>',
  briefcase: '<rect width="20" height="14" x="2" y="7" rx="2"/><path d="M16 21V5a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v16"/>',
  shield: '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>',
  star: '<polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/>',
  smile: '<circle cx="12" cy="12" r="10"/><path d="M8 14s1.5 2 4 2 4-2 4-2"/><line x1="9" y1="9" x2="9.01" y2="9"/><line x1="15" y1="9" x2="15.01" y2="9"/>',
  printer: '<polyline points="6 9 6 2 18 2 18 9"/><path d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"/><rect x="6" y="14" width="12" height="8"/>',
  mail: '<rect x="2" y="4" width="20" height="16" rx="2"/><path d="m22 7-10 6L2 7"/>',
  'file-text': '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/>'
};

function svgIcon(name: string, size = 18): string {
  const body = ICONS[name] || ICONS.info;
  return `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" class="shrink-0" aria-hidden="true">${body}</svg>`;
}

function hydrateIcons(root: ParentNode = document): void {
  root.querySelectorAll('[data-icon]').forEach((el) => {
    const name = el.getAttribute('data-icon') || 'info';
    el.innerHTML = svgIcon(name, name === 'pencil' ? 11 : 18);
  });
}

// ==================== 2. 스마트 전역 툴팁 & 토스트 ====================
const tipEl = document.getElementById('smart-tooltip')!;
const tipTitle = document.getElementById('tip-title')!;
const tipBody = document.getElementById('tip-body')!;
const tipFormula = document.getElementById('tip-formula');

function positionTooltip(target: HTMLElement): void {
  const rect = target.getBoundingClientRect();
  tipEl.classList.remove('hidden');
  const tw = tipEl.offsetWidth;
  const th = tipEl.offsetHeight;
  let left = rect.left + rect.width / 2 - tw / 2;
  left = Math.max(12, Math.min(window.innerWidth - tw - 12, left));
  let top = rect.bottom + 8;
  if (top + th > window.innerHeight - 12) top = rect.top - th - 8;
  tipEl.style.left = left + 'px';
  tipEl.style.top = top + 'px';
}

function showSmartTooltip(target: HTMLElement): void {
  const title = target.getAttribute('data-tip-title') || '';
  const body = target.getAttribute('data-tip') || '';
  const formula = target.getAttribute('data-tip-formula') || '';
  tipTitle.textContent = title;
  tipTitle.style.display = title ? 'block' : 'none';
  tipBody.textContent = body;
  if (tipFormula) {
    if (formula) {
      tipFormula.textContent = '계산식: ' + formula;
      tipFormula.classList.remove('hidden');
    } else {
      tipFormula.textContent = '';
      tipFormula.classList.add('hidden');
    }
  }
  positionTooltip(target);
}

document.addEventListener('mouseover', (e) => {
  const target = (e.target as HTMLElement | null)?.closest('[data-tip]') as HTMLElement | null;
  if (!target) {
    tipEl.classList.add('hidden');
    return;
  }
  showSmartTooltip(target);
});
document.addEventListener('mouseout', (e) => {
  const rel = e.relatedTarget as HTMLElement | null;
  if (!rel || !rel.closest('[data-tip]')) tipEl.classList.add('hidden');
});
document.addEventListener('focusin', (e) => {
  const target = (e.target as HTMLElement | null)?.closest('[data-tip]') as HTMLElement | null;
  if (target) showSmartTooltip(target);
});
document.addEventListener('focusout', () => tipEl.classList.add('hidden'));

const fmt = (n: number) => Math.round(n).toLocaleString('ko-KR') + '원';
const floor10 = (v: number) => Math.floor(v / 10) * 10;

function escHtml(v: unknown): string {
  return String(v ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function safeImgSrc(src: unknown): string {
  const s = String(src ?? '').trim();
  if (/^data:image\/(png|jpeg|jpg|gif|webp|svg\+xml);base64,/i.test(s)) return s;
  if (/^https?:\/\//i.test(s)) return escHtml(s);
  return '';
}

let toastTimer: ReturnType<typeof setTimeout> | undefined;
function showToast(msg: string): void {
  const t = document.getElementById('toast');
  if (!t) return;
  t.textContent = msg;
  t.classList.remove('hidden');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.add('hidden'), 3200);
}

// ==================== 3. 전역 상태 (PostgreSQL 백엔드 동기화) ====================
const TABS = [
  { id: 'dashboard', group: 'CORE', label: '경영 대시보드', meta: '2026년 12월 누적 가결산', icon: 'dashboard', tip: '누적 손익, 부가세·법인세 예상액과 월별 추이를 한눈에 확인합니다.' },
  { id: 'ledger', group: 'CORE', label: '매입·매출·비용', meta: '세금계산서·법인카드·현금 영수증 원장', icon: 'ledger', tip: '매출·매입뿐 아니라 관리비·인건비·접대비 등 모든 비용을 입력·분류합니다.' },
  { id: 'payroll', group: 'CORE', label: '급여·보너스', meta: '임직원 4대보험·절세 시뮬레이션', icon: 'payroll', tip: '보너스 지급액에 따른 4대보험·법인세 절감액과 현금유출을 계산합니다.' },
  { id: 'hr', group: 'CORE', label: '인사 · HR', meta: '조직도 · 회사별 직무 역할 · 인사기록 · ESS/MSS', icon: 'hr', tip: '회사별 직무 역할(팀장·팀원 등) 편집, 부서 조직도 및 임직원 HR을 관리합니다.' },
  { id: 'expenses', group: 'CORE', label: '경비 지출결의', meta: '법인·개인카드 · 영수증 OCR · 스캔PDF · 차량 · 출장', icon: 'expenses', tip: '개인별 법인카드·개인카드·영수증 OCR·스캔 PDF·차량운행·출장비 지출결의를 작성·결재하고 회사 비용에 합산합니다.' },
  { id: 'taxrates', group: 'CORE', label: '세율·4대보험', meta: '유효기간별 법령 기준표', icon: 'rates', tip: '개정 세율 초안을 검토·승인하고 기준표를 관리합니다.' },
  { id: 'grants', group: 'CORE', label: '지원사업', meta: '정부·지자체 매칭 공고', icon: 'grants', tip: '기업 조건에 맞는 지원사업을 탐색하고 예상 손익에 반영합니다.' },
  { id: 'workflow', group: 'ERP', label: '워크플로우', meta: '진행현황 · 병목 레이더 · TechMentor 연계', icon: 'workflow', tip: '전체 업무 결재·ECR·ECO 진행 위치와 SLA 초과·단독지체 병목을 그래픽으로 점검합니다.' },
  { id: 'sales', group: 'ERP', label: '영업 · 수주', meta: '견적 · 수주 · 여신검증 · 출하 · 매출확정(AR)', icon: 'sales', tip: '고객 견적 마진 검증, 여신한도 통제, 완제품 출하 및 세금계산서 원장 반영과 수금을 관리합니다.' },
  { id: 'engineering', group: 'ERP', label: '설계 · BOM', meta: 'Flexible BOM (EBOM·MBOM·SBOM) · ECR/ECO/ECN · TechMentor 연계', icon: 'engineering', tip: 'TechMentor Flexible BOM 양방향 연계, 다단계 표준원가 롤업 및 설계변경 영향도를 관리합니다.' },
  { id: 'production', group: 'ERP', label: '생산 · MES', meta: 'MRP 소요전개 · 작업지시(WO) · 공정실적 · 원가차이', icon: 'production', tip: '확정 수주 기반 MRP 전개, 자재 불출, 공정별 MES 실적 보고 및 표준/실제 원가 차이를 관리합니다.' },
  { id: 'purchasing', group: 'ERP', label: '구매', meta: '구매요청(PR) · 발주(PO) · 입고(GR) · 3-Way 매칭 원장 자동반영', icon: 'purchasing', tip: '자재 발주와 입고를 처리하고 3-Way Matching 검증 후 매입 전표를 원장에 자동 반영합니다.' },
  { id: 'inventory', group: 'ERP', label: '자재 · 재고', meta: '다중 창고 · Lot 추적 · 이동평균 원가 · DDMRP 안전재고 경보', icon: 'inventory', tip: '창고별 Lot 재고, 이동평균 원가, DDMRP 안전재고 경보 및 부족자재 PR 생성을 처리합니다.' },
  { id: 'quality', group: 'ERP', label: '품질 · QM', meta: '수입·공정·출하 검사 · NCR · CAPA 8D · 계측기 교정', icon: 'quality', tip: 'IQC/IPQC/OQC 검사, 부적합 MRB 처분, CAPA 8D, 계측기 교정 및 설계 ECR 승격을 관리합니다.' },
  { id: 'as', group: 'ERP', label: 'AS · 서비스', meta: '시리얼 · 보증 · RMA · S-BOM 부품 출고 · 유상 정산', icon: 'asService', tip: '출하 시리얼 보증 관리, S-BOM 부품 출고 수리, 유상 AS 매출 확정 및 품질 NCR 연계를 처리합니다.' },
  { id: 'mdm', group: 'ERP', label: '기준정보 · MDM', meta: '품목·거래처·다중통화·회계월마감', icon: 'mdm', tip: 'ERP 공용 품목·거래처 마스터, 환율 및 회계 기간 잠금을 관리합니다.' },
  { id: 'settings', group: 'SYS', label: '설정', meta: '기업 프로필·DB서버·AI·PLM 연계', icon: 'settings', tip: '사업자 정보, AI 공급자, 계정 권한 및 TechMentor PLM 연계를 관리합니다.' }
];

let currentUser: any = null;
let includeGrantsInDash = true;
let currentTab = 'dashboard';
let sidebarCollapsed = false;
let coreNavExpanded = true;
let erpNavExpanded = true;
let dashYear = '2026';
let dashPeriodType: 'MONTH' | 'QUARTER' | 'HALF' | 'YEAR' = 'YEAR';
let dartScope: 'CONSOLIDATED' | 'SEPARATE' = 'SEPARATE';
// 재무보고서 조회 기간 (대시보드 상단 기간과 별도로 고른다)
let dartPeriodType: 'MONTH' | 'QUARTER' | 'HALF' | 'YEAR' = 'YEAR';
let dartPeriodKey = 'Y_ALL';
let pendingDrawerFromReport = false;
let kpiDrawerFromReport = false;
let dartTab = 'SUMMARY';
let ledgerFilter = 'ALL';
let payrollMonth = 12;
let payrollBonusSchedule: Record<string, { mode: string; total: number }> = {
  '12': { mode: 'PROPORTIONAL', total: 40000000 }
};
let bonusMode: 'PROPORTIONAL' | 'EQUAL' | 'STAFF_ONLY' | 'INDIVIDUAL' = 'PROPORTIONAL';
let taxChecksExpanded = false;
let activeKpiDrawer: string | null = null;
let activeDrawerSubFilter = 'ALL';
let lastStatementMetrics: Record<string, any> = {};
let rateCatFilter = 'ALL';
let grantFilter: string = 'ALL';
let grantSyncMeta: any = null;
let modalMode: string | null = null;
let editingEmployeeId: string | null = null;
let editingUserId: number | null = null;
let isCurrentUserAdmin = false;
let currentUserPermissions = new Set<string>();
const ADMIN_ROLE_SET = new Set(['대표자', '관리임원', 'CFO']);
let USER_ROLES = ['대표자', '관리임원', 'CFO', '본부장', '팀장', '생산반장', '팀원', '경리담당', '인사담당', '외부 세무사'];
let jobRolesCatalog: any[] = [];
let cachedHrDepartments: any[] = [];
let cachedHrTree: any[] = [];
let cachedHrEmployees: any[] = [];
let cachedHrAppointments: any[] = [];
let cachedHrDocuments: any[] = [];
let activePreviewHrDocId = '';
let pendingDeleteJobRoleId = '';

interface PermissionDef {
  key: string;
  label: string;
  group: string;
  desc: string;
}

let PERMISSION_CATALOG: PermissionDef[] = [
  { key: 'dashboard', label: '경영 대시보드 조회', group: '조회', desc: '손익 KPI, 월별 차트, 세무조정 점검 및 재무제표 열람' },
  { key: 'ledger_view', label: '매입·매출·비용 조회', group: '전표', desc: '세금계산서·법인카드·현금영수증 원장 목록 열람' },
  { key: 'ledger_edit', label: '매입·매출·비용 입력·수정', group: '전표', desc: '신규 전표 등록, CSV·엑셀 업로드, 계정과목·공제여부 변경' },
  { key: 'payroll', label: '급여·보너스 관리', group: '경영·세무·회계', desc: '직원 급여명세·4대보험·인원 변동·보너스 배분 및 결산 반영' },
  { key: 'hr_self', label: '인사 셀프서비스 (ESS·본인)', group: '경영·세무·회계', desc: '인사·HR 메뉴 열람, 조직도 확인 및 본인 출퇴근·휴가·증명서 신청' },
  { key: 'hr_team', label: '팀·부서 인사 결재 (MSS·팀장)', group: '경영·세무·회계', desc: '소속 부서·팀원 근태·휴가 조회 및 1차 승인·반려' },
  { key: 'hr_admin', label: '전사 인사·조직·직무 관리 (HR)', group: '경영·세무·회계', desc: '회사별 직무 역할 편집, 부서 조직도, 전사 인사기록·발령 관리' },
  { key: 'expense', label: '경비 지출결의 (개인별)', group: '경영·세무·회계', desc: '경영·세무·회계 메뉴의 본인 법인·개인카드·영수증·차량·출장 경비 지출결의 작성·상신·조회' },
  { key: 'taxrates_view', label: '세율·4대보험 조회', group: '세율', desc: '현재 적용 세율·4대보험 기준표 열람' },
  { key: 'taxrates_edit', label: '세율·4대보험 등록·승인', group: '세율', desc: '개정 세율 초안 승인 및 신규 세율 등록' },
  { key: 'grants', label: '지원사업 조회·반영', group: '지원사업', desc: '정부·지자체 매칭 공고 열람, 동기화 및 결산 반영' },
  { key: 'company_edit', label: '기업 기본 정보 수정', group: '설정', desc: '설정 탭의 기업 기본 정보, 로고, 업종·소재지 변경' },
  { key: 'ai_chat', label: '절세AI 챗봇 사용', group: 'AI', desc: '절세AI 어시스턴트 질의 및 실적·세무 분석 요청' },
  { key: 'workflow_use', label: '워크플로우 조회·결재', group: 'ERP', desc: '워크플로우 진행현황·병목 레이더 열람 및 배정 태스크 승인·반려' },
  { key: 'mdm_view', label: '기준정보(품목·거래처) 조회', group: 'ERP', desc: '품목·거래처 마스터, 환율 및 기간마감 현황 열람' },
  { key: 'mdm_edit', label: '기준정보(품목·거래처) 수정', group: 'ERP', desc: '품목·거래처 등록·수정 및 환율 변경' },
  { key: 'eng_view', label: '설계·BOM·ECO 조회', group: 'ERP', desc: 'Flexible BOM(EBOM·MBOM·SBOM), 영향도 분석 및 설계변경 이력 열람' },
  { key: 'eng_edit', label: '설계·BOM·ECO 편집·동기화', group: 'ERP', desc: 'BOM 베이스라인 파생, ECR/ECO 기안·릴리즈 및 TechMentor 동기화' },
  { key: 'inv_view', label: '자재·재고 조회', group: 'ERP', desc: '창고별 재고·Lot 추적 및 DDMRP 안전재고 경보 열람' },
  { key: 'inv_edit', label: '자재 입출고·조정·폐기', group: 'ERP', desc: '재고 입출고·이동·조정·폐기 전표 처리 및 부족자재 PR 생성' },
  { key: 'purch_view', label: '구매·발주 조회', group: 'ERP', desc: '구매요청(PR), 발주서(PO) 및 3-Way 매칭 현황 열람' },
  { key: 'purch_edit', label: '구매요청·발주·3-Way 매칭', group: 'ERP', desc: 'PR/PO 발행, 입고 확인 및 세금계산서 3-Way 매칭 원장 반영' },
  { key: 'sales_view', label: '영업·견적·수주·채권 조회', group: 'ERP', desc: '견적·수주 잔고, 가용재고(ATP) 및 매출채권 현황 열람' },
  { key: 'sales_edit', label: '견적·수주·출하·매출확정·수금', group: 'ERP', desc: '견적·수주 등록, 출하, 매출확정 원장 반영 및 수금 처리' },
  { key: 'prod_view', label: '생산·MRP·작업지시 조회', group: 'ERP', desc: 'MRP 자재소요 전개, 작업지시 및 공정실적(MES) 현황 열람' },
  { key: 'prod_edit', label: 'MRP 전개·작업지시·공정실적·완료입고', group: 'ERP', desc: '작업지시 생성, 자재불출, MES 보고 및 완제품 입고' },
  { key: 'qc_view', label: '품질·검사·NCR·CAPA 조회', group: 'ERP', desc: '수입/공정/출하 검사, NCR, CAPA 8D 및 계측기 교정 현황 열람' },
  { key: 'qc_edit', label: '품질검사·NCR·CAPA·교정 처리', group: 'ERP', desc: '품질검사 등록, NCR 처분, CAPA 조치 및 설계 ECR 승격' },
  { key: 'as_view', label: 'AS·시리얼·보증·RMA 조회', group: 'ERP', desc: '고객 시리얼 자산, 보증 기간, RMA 접수 및 S-BOM 부품 현황 열람' },
  { key: 'as_edit', label: 'AS 접수·S-BOM 부품출고·유상정산', group: 'ERP', desc: '시리얼 등록, RMA 수리 부품 출고, 유상 매출확정 및 NCR 연계' }
];
let DEFAULT_USER_PERMISSIONS: string[] = [
  'dashboard',
  'ledger_view',
  'ledger_edit',
  'hr_self',
  'expense',
  'taxrates_view',
  'grants',
  'ai_chat',
  'workflow_use',
  'mdm_view',
  'eng_view',
  'inv_view',
  'purch_view',
  'sales_view',
  'prod_view',
  'qc_view',
  'as_view'
];

function syncCurrentUserAccess(user: any): void {
  if (!user) {
    isCurrentUserAdmin = false;
    currentUserPermissions = new Set<string>();
    return;
  }
  const explicitLevel = String(user.accessLevel || '').toUpperCase();
  isCurrentUserAdmin = typeof user.isAdmin === 'boolean' ? user.isAdmin : explicitLevel ? explicitLevel === 'ADMIN' : ADMIN_ROLE_SET.has(String(user.role || ''));
  const perms = Array.isArray(user.permissions)
    ? user.permissions.map((p: any) => String(p))
    : isCurrentUserAdmin
      ? PERMISSION_CATALOG.map((p) => p.key)
      : DEFAULT_USER_PERMISSIONS;
  currentUserPermissions = new Set<string>(perms);
}

function hasPerm(perm: string): boolean {
  if (isCurrentUserAdmin) return true;
  if (perm === 'ledger_view' && currentUserPermissions.has('ledger_edit')) return true;
  if (perm === 'taxrates_view' && currentUserPermissions.has('taxrates_edit')) return true;
  if (perm === 'mdm_view' && currentUserPermissions.has('mdm_edit')) return true;
  if (perm === 'eng_view' && currentUserPermissions.has('eng_edit')) return true;
  if (perm === 'inv_view' && currentUserPermissions.has('inv_edit')) return true;
  if (perm === 'purch_view' && currentUserPermissions.has('purch_edit')) return true;
  if (perm === 'sales_view' && currentUserPermissions.has('sales_edit')) return true;
  if (perm === 'prod_view' && currentUserPermissions.has('prod_edit')) return true;
  if (perm === 'qc_view' && currentUserPermissions.has('qc_edit')) return true;
  if (perm === 'as_view' && currentUserPermissions.has('as_edit')) return true;
  if ((perm === 'payroll_view' || perm === 'payroll_edit') && currentUserPermissions.has('payroll')) return true;
  if (perm === 'hr_self' && (currentUserPermissions.has('hr_team') || currentUserPermissions.has('hr_admin'))) return true;
  if (perm === 'hr_team' && currentUserPermissions.has('hr_admin')) return true;
  return currentUserPermissions.has(perm);
}

function canAccessTab(tabId: string): boolean {
  if (isCurrentUserAdmin) return true;
  if (tabId === 'settings') return true;
  if (tabId === 'dashboard') return hasPerm('dashboard');
  if (tabId === 'ledger') return hasPerm('ledger_view') || hasPerm('ledger_edit');
  if (tabId === 'payroll') return hasPerm('payroll');
  if (tabId === 'hr') return hasPerm('hr_self') || hasPerm('hr_team') || hasPerm('hr_admin');
  if (tabId === 'expenses') return hasPerm('expense');
  if (tabId === 'taxrates') return hasPerm('taxrates_view') || hasPerm('taxrates_edit');
  if (tabId === 'grants') return hasPerm('grants');
  if (tabId === 'workflow') return hasPerm('workflow_use');
  if (tabId === 'sales') return hasPerm('sales_view') || hasPerm('sales_edit');
  if (tabId === 'engineering') return hasPerm('eng_view') || hasPerm('eng_edit');
  if (tabId === 'production') return hasPerm('prod_view') || hasPerm('prod_edit');
  if (tabId === 'purchasing') return hasPerm('purch_view') || hasPerm('purch_edit');
  if (tabId === 'inventory') return hasPerm('inv_view') || hasPerm('inv_edit');
  if (tabId === 'quality') return hasPerm('qc_view') || hasPerm('qc_edit');
  if (tabId === 'as') return hasPerm('as_view') || hasPerm('as_edit');
  if (tabId === 'mdm') return hasPerm('mdm_view') || hasPerm('mdm_edit');
  return false;
}

function applyAccessControlUi(): void {
  renderNavigation();

  const showAi = hasPerm('ai_chat');
  document.getElementById('desktop-ai-btn')?.classList.toggle('hidden', !showAi);
  document.getElementById('mobile-ai-btn')?.classList.toggle('hidden', !showAi);
  if (!showAi && !document.getElementById('ai-drawer')?.classList.contains('hidden')) {
    document.getElementById('ai-drawer')?.classList.add('hidden');
  }

  const showRates = hasPerm('taxrates_view') || hasPerm('taxrates_edit');
  document.getElementById('sidebar-draft-btn')?.classList.toggle('hidden', !showRates);
  document.getElementById('mobile-draft-btn')?.classList.toggle('hidden', !showRates);

  document.getElementById('settings-ai-header-actions')?.classList.toggle('hidden', !isCurrentUserAdmin);
  document.getElementById('settings-ai-admin-wrap')?.classList.toggle('hidden', !isCurrentUserAdmin);
  document.getElementById('settings-ai-locked-note')?.classList.toggle('hidden', isCurrentUserAdmin);
  document.getElementById('btn-db-backup')?.classList.toggle('hidden', !isCurrentUserAdmin);
  document.getElementById('settings-plm-bridge-card')?.classList.toggle('hidden', !isCurrentUserAdmin);
  document.getElementById('settings-fin-hub-card')?.classList.toggle('hidden', !isCurrentUserAdmin);

  const canEditMdm = hasPerm('mdm_edit');
  document.getElementById('mdm-item-form-card')?.classList.toggle('hidden', !canEditMdm);
  document.getElementById('mdm-partner-form-card')?.classList.toggle('hidden', !canEditMdm);
  document.getElementById('mdm-currency-form')?.classList.toggle('hidden', !canEditMdm);
  document.getElementById('mdm-period-form')?.classList.toggle('hidden', !isCurrentUserAdmin);

  const canEditEng = hasPerm('eng_edit');
  document.getElementById('eng-derive-card')?.classList.toggle('hidden', !canEditEng);
  document.getElementById('eng-eco-form-card')?.classList.toggle('hidden', !canEditEng);
  document.getElementById('btn-eng-tm-sync')?.classList.toggle('hidden', !canEditEng);

  const canEditPurch = hasPerm('purch_edit');
  document.getElementById('purch-po-form-card')?.classList.toggle('hidden', !canEditPurch);
  document.getElementById('purch-pr-form-card')?.classList.toggle('hidden', !canEditPurch);

  const canEditInv = hasPerm('inv_edit');
  document.getElementById('inv-txn-form-card')?.classList.toggle('hidden', !canEditInv);
  document.getElementById('btn-inv-auto-pr')?.classList.toggle('hidden', !(canEditInv || canEditPurch));

  const canEditSales = hasPerm('sales_edit');
  document.getElementById('sal-so-form-card')?.classList.toggle('hidden', !canEditSales);
  document.getElementById('sal-quote-form-card')?.classList.toggle('hidden', !canEditSales);

  const canEditProd = hasPerm('prod_edit');
  document.getElementById('prd-wo-form-card')?.classList.toggle('hidden', !canEditProd);
  document.getElementById('btn-prd-mrp-pr')?.classList.toggle('hidden', !(canEditProd || canEditPurch));

  const canEditQc = hasPerm('qc_edit');
  document.getElementById('qc-insp-form-card')?.classList.toggle('hidden', !canEditQc);

  const canEditAs = hasPerm('as_edit');
  document.getElementById('as-ticket-form-card')?.classList.toggle('hidden', !canEditAs);
  document.getElementById('as-asset-form-card')?.classList.toggle('hidden', !canEditAs);

  const canEditCompany = hasPerm('company_edit');
  document.getElementById('btn-save-company')?.classList.toggle('hidden', !canEditCompany);
  document.getElementById('settings-company-readonly-badge')?.classList.toggle('hidden', canEditCompany);
  document.querySelectorAll<HTMLInputElement | HTMLSelectElement>('#settings-company-fields input, #settings-company-fields select').forEach((el) => {
    if (el.id === 'cfg-emp-summary') return;
    el.disabled = !canEditCompany;
  });

  if (!canAccessTab(currentTab)) {
    const fallback = TABS.find((t) => canAccessTab(t.id))?.id || 'settings';
    switchTab(fallback);
  } else {
    renderHeaderActions(currentTab);
  }
  renderManagedUsers();
}

let companyProfile = {
  name: '(주)퍼펙트텍',
  logoImg: '',
  bizType: 'CORP',
  vatType: 'GENERAL',
  isSme: true,
  targetOpMarginPct: 15.0,
  vehicleCount: 2,
  vehicleLogWritten: false,
  insSizeTier: 'AUTO',
  iaciRatePct: 1.47,
  businessCode: '722000 (소프트웨어 개발)',
  mainProducts: '',
  businessField: '',
  companyStage: 'GENERAL_SME',
  certifications: '중소기업, 벤처기업, 기업부설연구소',
  region: '서울',
  hqRegion: '서울',
  labRegion: '',
  factoryRegion: '',
  adminEmail: 'admin@jeolsemiein.local'
};

let ledgerRows: any[] = [];
let employeesSample: any[] = [];
let grants: any[] = [];
let activeRates: any[] = [];
let draftRates: any[] = [];
let lastFinancialReport: any = {};

// ==================== 4. 메뉴 · 상단 액션 · 모바일 서랍 · 테마/도움말/알림 팝오버 ====================
let headerPopoverKind: 'theme' | 'help' | 'notifications' | null = null;
let headerPopoverAnchor: HTMLElement | null = null;
let headerNotifCatFilter = 'ALL';
let headerNotifReadIds = new Set<string>();

function loadReadNotifIds(): void {
  try {
    const email = String(currentUser?.email || 'default').trim().toLowerCase();
    const raw = localStorage.getItem(`jeolse.notif.read.${email}`);
    headerNotifReadIds = new Set(raw ? JSON.parse(raw) : []);
  } catch {
    headerNotifReadIds = new Set();
  }
}

function saveReadNotifIds(): void {
  try {
    const email = String(currentUser?.email || 'default').trim().toLowerCase();
    localStorage.setItem(`jeolse.notif.read.${email}`, JSON.stringify(Array.from(headerNotifReadIds).slice(-200)));
  } catch {
    // ignore
  }
}

function syncThemeToggleButtons(): void {
  const pref = getThemePreference();
  const isDark = getResolvedTheme() === 'dark';
  const iconSvg =
    pref === 'system'
      ? '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="3" width="20" height="14" rx="2"/><line x1="8" y1="21" x2="16" y2="21"/><line x1="12" y1="17" x2="12" y2="21"/></svg>'
      : isDark
        ? '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>'
        : '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2"/><path d="M12 20v2"/><path d="m4.93 4.93 1.41 1.41"/><path d="m17.66 17.66 1.41 1.41"/><path d="M2 12h2"/><path d="M20 12h2"/><path d="m6.34 17.66-1.41 1.41"/><path d="m19.07 4.93-1.41 1.41"/></svg>';
  const dBtn = document.getElementById('hdr-theme-btn');
  const mBtn = document.getElementById('mobile-theme-btn');
  if (dBtn) dBtn.innerHTML = iconSvg;
  if (mBtn) mBtn.innerHTML = iconSvg;
}

function renderHeaderPopoverBody(): void {
  const pop = document.getElementById('hdr-popover');
  if (!pop || !headerPopoverKind) return;
  if (headerPopoverKind === 'theme') {
    pop.innerHTML = buildThemePopoverHtml();
  } else if (headerPopoverKind === 'help') {
    pop.innerHTML = buildHelpPopoverHtml(currentTab, escHtml);
  } else {
    pop.innerHTML = buildNotificationPopoverHtml(unifiedNotifsCache, headerNotifReadIds, headerNotifCatFilter, escHtml);
  }
}

function positionHeaderPopover(anchorEl: HTMLElement): void {
  const pop = document.getElementById('hdr-popover');
  if (!pop) return;
  const r = anchorEl.getBoundingClientRect();
  const popW = Math.min(360, window.innerWidth - 24);
  const left = Math.max(12, Math.min(window.innerWidth - popW - 12, r.right - popW));
  const top = Math.min(window.innerHeight - 120, r.bottom + 8);
  pop.style.left = `${Math.round(left)}px`;
  pop.style.top = `${Math.round(top)}px`;
  pop.style.width = `${Math.round(popW)}px`;
}

function toggleHeaderPopover(kind: 'theme' | 'help' | 'notifications', anchorEl?: HTMLElement): void {
  const pop = document.getElementById('hdr-popover');
  if (!pop) return;
  const same = headerPopoverKind === kind && !pop.classList.contains('hidden');
  if (same) {
    closeHeaderPopover();
    return;
  }
  headerPopoverKind = kind;
  headerPopoverAnchor = anchorEl || document.getElementById('hdr-theme-btn') || document.body;
  if (kind === 'notifications') {
    void loadUnifiedNotifications().then(() => {
      if (headerPopoverKind === 'notifications') renderHeaderPopoverBody();
    });
  }
  renderHeaderPopoverBody();
  pop.classList.remove('hidden');
  positionHeaderPopover(headerPopoverAnchor);
}

function closeHeaderPopover(): void {
  headerPopoverKind = null;
  const pop = document.getElementById('hdr-popover');
  pop?.classList.add('hidden');
}

function selectThemeMode(pref: ThemePreference): void {
  setThemePreference(pref);
  syncThemeToggleButtons();
  renderHeaderPopoverBody();
}

function selectThemeColor(scheme: ColorScheme): void {
  setColorScheme(scheme);
  syncThemeToggleButtons();
  renderHeaderPopoverBody();
  drawMonthlyChart(false);
}

function openHelpGuideModal(tabId: string): void {
  closeHeaderPopover();
  const modal = document.getElementById('help-guide-modal');
  const body = document.getElementById('help-guide-modal-body');
  if (!modal || !body) return;
  body.innerHTML = buildHelpDetailModalHtml(tabId, escHtml);
  modal.classList.remove('hidden');
  modal.classList.add('flex');
}

function closeHelpGuideModal(): void {
  const modal = document.getElementById('help-guide-modal');
  modal?.classList.add('hidden');
  modal?.classList.remove('flex');
}

function setHeaderNotifFilter(cat: string): void {
  headerNotifCatFilter = cat || 'ALL';
  renderHeaderPopoverBody();
}

function clickHeaderNotif(idx: number, nid: string): void {
  if (nid) {
    headerNotifReadIds.add(nid);
    saveReadNotifIds();
    syncBellBadges();
  }
  closeHeaderPopover();
  jumpToUnifiedNotif(idx);
}

function markAllHeaderNotifsRead(): void {
  const list: any[] = unifiedNotifsCache?.notifications || [];
  list.forEach((n, idx) => headerNotifReadIds.add(String(n.id || n.docCode || idx)));
  saveReadNotifIds();
  syncBellBadges();
  renderHeaderPopoverBody();
}

function toggleMobileDrawer(force?: boolean): void {
  const backdrop = document.getElementById('mobile-drawer-backdrop');
  const drawer = document.getElementById('mobile-drawer-panel');
  if (!backdrop || !drawer) return;
  const open = typeof force === 'boolean' ? force : drawer.classList.contains('hidden');
  const wasOpen = !drawer.classList.contains('hidden');
  backdrop.classList.toggle('hidden', !open);
  drawer.classList.toggle('hidden', !open);
  if (open && !wasOpen) pushOverlayHistory('menu');
  else if (!open && wasOpen) popOverlayHistory('menu');
}

function toggleSidebarCollapse(mode: 'desktop' | 'mobile'): void {
  if (mode === 'desktop') {
    sidebarCollapsed = !sidebarCollapsed;
    const aside = document.getElementById('desktop-sidebar')!;
    aside.classList.toggle('lg:w-64', !sidebarCollapsed);
    aside.classList.toggle('lg:w-[76px]', sidebarCollapsed);
    if (sidebarCollapsed) {
      aside.style.width = '';
    } else {
      try {
        const saved = Number(localStorage.getItem('jeolse.main.sidebarW') || 0);
        if (Number.isFinite(saved) && saved >= 190 && saved <= 360) aside.style.width = `${Math.round(saved)}px`;
      } catch {
        // ignore
      }
    }
    aside.querySelectorAll('.sidebar-label').forEach((el) => el.classList.toggle('hidden', sidebarCollapsed));
    const brandRow = document.getElementById('desktop-brand-row');
    if (brandRow) {
      brandRow.classList.toggle('flex-col', sidebarCollapsed);
      brandRow.classList.toggle('items-center', true);
      brandRow.classList.toggle('justify-between', !sidebarCollapsed);
    }
    aside.querySelectorAll('[data-nav]').forEach((btn) => {
      btn.classList.toggle('justify-center', sidebarCollapsed);
      btn.classList.toggle('px-0', sidebarCollapsed);
    });
    document.getElementById('sidebar-profile-row')?.classList.toggle('justify-center', sidebarCollapsed);
  } else {
    toggleMobileDrawer();
  }
}

function refreshNavActiveHighlight(): void {
  document.querySelectorAll<HTMLElement>('[data-nav]').forEach((btn) => {
    const active = btn.getAttribute('data-nav') === currentTab;
    btn.setAttribute('data-active', active ? 'true' : 'false');
    btn.style.background = active ? 'var(--content)' : 'transparent';
    btn.style.color = active ? 'var(--foreground)' : 'var(--muted-foreground)';
    btn.style.boxShadow = active ? 'inset 0 0 0 1px var(--border)' : 'none';
  });
}

function toggleCoreNavGroup(): void {
  coreNavExpanded = !coreNavExpanded;
  renderNavigation();
  refreshNavActiveHighlight();
}

function toggleErpNavGroup(): void {
  erpNavExpanded = !erpNavExpanded;
  renderNavigation();
  refreshNavActiveHighlight();
}

function renderNavigation(): void {
  const visibleTabs = TABS.filter((t) => canAccessTab(t.id));
  const coreTabs = visibleTabs.filter((t) => t.group === 'CORE');
  const erpTabs = visibleTabs.filter((t) => t.group === 'ERP');
  const sysTabs = visibleTabs.filter((t) => t.group === 'SYS');
  const dNav = document.getElementById('desktop-nav')!;
  const mDrawerNav = document.getElementById('mobile-drawer-nav');

  const renderDesktopBtn = (t: (typeof TABS)[number]) => {
    const bnBadge =
      t.id === 'workflow' && workflowRadarData?.kpis?.bottleneckCases > 0
        ? `<span class="sidebar-label ml-auto px-1.5 py-0.5 rounded bg-[var(--error)]/15 text-[var(--error)] text-[10px] font-semibold tabular-nums">${workflowRadarData.kpis.bottleneckCases}</span>`
        : '';
    return `
      <button onclick="switchTab('${t.id}')" data-nav="${t.id}" data-tip-title="${t.label}" data-tip="${t.tip}"
        class="nav-item w-full h-9 px-2.5 rounded-lg flex items-center gap-2.5 text-xs font-medium focus-ring ${sidebarCollapsed ? 'justify-center px-0' : ''}">
        ${renderNavIconSlot(t.icon, svgIcon(t.icon, 18), 18, 'd')}
        <span class="sidebar-label truncate ${sidebarCollapsed ? 'hidden' : ''}">${t.label}</span>
        ${bnBadge}
      </button>`;
  };

  let dHtml = '';
  if (coreTabs.length > 0) {
    dHtml += `
      <div>
        <button type="button" onclick="toggleCoreNavGroup()" class="sidebar-label w-full px-2 pt-0.5 pb-1 flex items-center justify-between text-[11px] font-medium text-[var(--muted-foreground)] hover:text-[var(--foreground)] ${sidebarCollapsed ? 'hidden' : ''}">
          <span>경영·세무·회계</span>
          <span>${coreNavExpanded ? '▾' : '▸'}</span>
        </button>
        <div class="space-y-0.5 ${coreNavExpanded || sidebarCollapsed ? '' : 'hidden'}">
          ${coreTabs.map(renderDesktopBtn).join('')}
        </div>
      </div>`;
  }
  if (erpTabs.length > 0) {
    dHtml += `
      <div class="pt-2.5 mt-2 border-t border-[var(--card-border)]">
        <button type="button" onclick="toggleErpNavGroup()" class="sidebar-label w-full px-2 pb-1 flex items-center justify-between text-[11px] font-medium text-[var(--muted-foreground)] hover:text-[var(--foreground)] ${sidebarCollapsed ? 'hidden' : ''}">
          <span>제조 · 운영 ERP</span>
          <span>${erpNavExpanded ? '▾' : '▸'}</span>
        </button>
        <div class="space-y-0.5 ${erpNavExpanded || sidebarCollapsed ? '' : 'hidden'}">
          ${erpTabs.map(renderDesktopBtn).join('')}
        </div>
      </div>`;
  }
  dHtml += `<div class="pt-2 mt-2 border-t border-[var(--card-border)]">${sysTabs.map(renderDesktopBtn).join('')}</div>`;
  dNav.innerHTML = dHtml;

  if (mDrawerNav) {
    const renderMobileBtn = (t: (typeof TABS)[number]) => {
      const bnBadge =
        t.id === 'workflow' && workflowRadarData?.kpis?.bottleneckCases > 0
          ? `<span class="ml-auto px-1.5 py-0.5 rounded bg-[var(--error)]/15 text-[var(--error)] text-[10px] font-semibold tabular-nums">${workflowRadarData.kpis.bottleneckCases}</span>`
          : '';
      return `
        <button onclick="switchTab('${t.id}'); toggleMobileDrawer(false)" data-nav="${t.id}"
          class="nav-item w-full h-9 px-2.5 rounded-lg flex items-center gap-2.5 text-xs font-medium focus-ring">
          ${renderNavIconSlot(t.icon, svgIcon(t.icon, 18), 18, 'm')}
          <span class="truncate">${t.label}</span>
          ${bnBadge}
        </button>`;
    };
    let mHtml = '';
    if (coreTabs.length > 0) {
      mHtml += `<div><button type="button" onclick="toggleCoreNavGroup()" class="w-full px-2 pt-0.5 pb-1 flex items-center justify-between text-[11px] font-medium text-[var(--muted-foreground)]"><span>경영·세무·회계</span><span>${coreNavExpanded ? '▾' : '▸'}</span></button><div class="space-y-0.5 ${coreNavExpanded ? '' : 'hidden'}">${coreTabs.map(renderMobileBtn).join('')}</div></div>`;
    }
    if (erpTabs.length > 0) {
      mHtml += `<div class="pt-2.5 mt-2 border-t border-[var(--card-border)]"><button type="button" onclick="toggleErpNavGroup()" class="w-full px-2 pb-1 flex items-center justify-between text-[11px] font-medium text-[var(--muted-foreground)]"><span>제조 · 운영 ERP</span><span>${erpNavExpanded ? '▾' : '▸'}</span></button><div class="space-y-0.5 ${erpNavExpanded ? '' : 'hidden'}">${erpTabs.map(renderMobileBtn).join('')}</div></div>`;
    }
    mHtml += `<div class="pt-2 mt-2 border-t border-[var(--card-border)]">${sysTabs.map(renderMobileBtn).join('')}</div>`;
    mDrawerNav.innerHTML = mHtml;
  }
}

function renderHeaderActions(tabId: string): void {
  const box = document.getElementById('header-actions')!;
  if (tabId === 'dashboard') {
    box.innerHTML = `
      <button onclick="toggleDashGrants()" data-tip-title="지원사업 수혜 반영" data-tip="선택한 정부 지원사업 효과를 예상 순이익에 포함하거나 제외합니다."
        class="btn-secondary h-9 px-3 rounded-lg inline-flex items-center gap-2 text-xs font-medium focus-ring">
        <span class="w-2 h-2 rounded-full ${includeGrantsInDash ? 'bg-[var(--success)]' : 'bg-[var(--muted-foreground)]'}"></span>
        <span>지원사업 ${includeGrantsInDash ? '반영 중' : '미반영'}</span>
      </button>
      <button onclick="exportFinancialReportCsv()" data-tip-title="경영 대시보드 다운로드" data-tip="현재 조회 기간의 손익·재무·세무조정·원장 요약 리포트를 CSV로 다운로드합니다."
        aria-label="경영 대시보드 다운로드"
        class="btn-primary w-9 h-9 rounded-lg inline-flex items-center justify-center shrink-0 focus-ring">
        ${svgIcon('download')}
      </button>`;
  } else if (tabId === 'ledger') {
    box.innerHTML = hasPerm('ledger_edit')
      ? `
      <button onclick="openEntryModal('ledger')" class="btn-secondary h-9 px-3 rounded-lg inline-flex items-center gap-1.5 text-xs font-medium focus-ring">
        ${svgIcon('plus')}<span>비용·전표 입력</span>
      </button>
      <button onclick="openEntryModal('import')" class="btn-secondary h-9 px-3 rounded-lg inline-flex items-center gap-1.5 text-xs font-medium focus-ring">
        ${svgIcon('upload')}<span>CSV·엑셀 자료 입력</span>
      </button>
      <button onclick="runAiClassify()" class="btn-primary h-9 px-3.5 rounded-lg inline-flex items-center gap-1.5 text-xs font-medium focus-ring">
        ${svgIcon('wand')}<span>자동 분류</span>
      </button>`
      : `<span class="px-2.5 py-1 rounded-lg bg-[var(--content)] border border-[var(--border)] text-xs text-[var(--muted-foreground)]">조회 전용</span>`;
  } else if (tabId === 'payroll') {
    box.innerHTML = `
      <button onclick="openEntryModal('employee')" class="btn-secondary h-9 px-3 rounded-lg inline-flex items-center gap-1.5 text-xs font-medium focus-ring">
        ${svgIcon('plus')}<span>직원 등록</span>
      </button>
      <button onclick="generateBonusAdvisory()" class="btn-primary h-9 px-3.5 rounded-lg inline-flex items-center gap-1.5 text-xs font-medium focus-ring">
        ${svgIcon('wand')}<span>절세 의견 생성</span>
      </button>`;
  } else if (tabId === 'hr') {
    box.innerHTML = `
      ${hasPerm('hr_admin') ? `<button type="button" onclick="openJobRolesModal()" class="btn-secondary h-9 px-3 rounded-lg inline-flex items-center gap-1.5 text-xs font-medium focus-ring">${svgIcon('sliders')}<span>직무 역할 관리</span></button>` : ''}
      <button type="button" onclick="loadHrOverview()" class="btn-secondary h-9 px-3 rounded-lg inline-flex items-center gap-1.5 text-xs font-medium focus-ring">
        ${svgIcon('refresh')}<span>새로고침</span>
      </button>`;
  } else if (tabId === 'expenses') {
    box.innerHTML = `
      <button type="button" onclick="loadExpenseClaims()" class="btn-secondary h-9 px-3 rounded-lg inline-flex items-center gap-1.5 text-xs font-medium focus-ring">
        ${svgIcon('refresh')}<span>새로고침</span>
      </button>`;
  } else if (tabId === 'grants') {
    box.innerHTML = `
      <button id="btn-sync-grants" onclick="syncGrantsNow()" data-tip-title="정부·지자체 공고 즉시 동기화" data-tip="기업마당 공고와 현재 회사 업종·소재지·보유 인증·청년 인원 조건을 대조해 맞춤 지원사업을 갱신합니다." class="btn-primary h-9 px-3.5 rounded-lg inline-flex items-center gap-2 text-xs font-medium focus-ring">
        ${svgIcon('refresh')}<span>공고 동기화</span>
      </button>`;
  } else if (tabId === 'taxrates') {
    box.innerHTML = hasPerm('taxrates_edit')
      ? `
      <button onclick="openEntryModal('rate')" class="btn-secondary h-9 px-3 rounded-lg inline-flex items-center gap-1.5 text-xs font-medium focus-ring">
        ${svgIcon('plus')}<span>요율 추가</span>
      </button>
      <button onclick="showToast('법제처 개정 감시 점검 완료: 대기 중인 초안 ${draftRates.length}건')" class="btn-primary h-9 px-3.5 rounded-lg inline-flex items-center gap-2 text-xs font-medium focus-ring">
        ${svgIcon('refresh')}<span>개정 확인</span>
      </button>`
      : `<span class="px-2.5 py-1 rounded-lg bg-[var(--content)] border border-[var(--border)] text-xs text-[var(--muted-foreground)]">조회 전용 (승인·등록은 허용 계정/관리자 전용)</span>`;
  } else {
    box.innerHTML = '';
  }
}

function switchTab(tabId: string): void {
  if (!canAccessTab(tabId)) {
    const fallback = TABS.find((t) => canAccessTab(t.id))?.id || 'settings';
    if (tabId !== fallback) showToast('해당 메뉴에 대한 접근 권한이 없습니다');
    tabId = fallback;
  }
  currentTab = tabId;
  if (tabId === 'payroll') {
    // 근태·연장근로 승인으로 바뀐 연장수당을 급여명세서에 다시 반영한다
    invalidatePayrollOvertime();
    renderPayrollSim();
  }
  const meta = TABS.find((t) => t.id === tabId)!;
  document.getElementById('page-title')!.textContent = meta.label;
  document.getElementById('page-meta')!.textContent = meta.meta;
  document.querySelectorAll('.tab-panel').forEach((el) => el.classList.add('hidden'));
  document.getElementById('tab-' + tabId)?.classList.remove('hidden');

  document.querySelectorAll<HTMLElement>('[data-nav]').forEach((btn) => {
    const active = btn.getAttribute('data-nav') === tabId;
    btn.setAttribute('data-active', active ? 'true' : 'false');
    btn.style.background = active ? 'var(--content)' : 'transparent';
    btn.style.color = active ? 'var(--foreground)' : 'var(--muted-foreground)';
    btn.style.boxShadow = active ? 'inset 0 0 0 1px var(--border)' : 'none';
  });
  renderHeaderActions(tabId);
  if (tabId === 'dashboard') {
    renderDashboard(true);
    loadDashboardErpOpsSummary();
    renderDashboardWorkflowProgress();
  }
  if (tabId === 'workflow') loadWorkflowRadar();
  if (tabId === 'hr') void loadHrOverview();
  if (tabId === 'expenses') void loadExpenseClaims();
  if (tabId === 'sales') loadSalesOverview();
  if (tabId === 'engineering') loadEngineeringOverview();
  if (tabId === 'production') loadProductionOverview();
  if (tabId === 'purchasing') loadPurchasingOverview();
  if (tabId === 'inventory') loadInventoryOverview();
  if (tabId === 'quality') loadQualityOverview();
  if (tabId === 'as') loadAsOverview();
  if (tabId === 'mdm') loadMdmSummary();
  if (tabId === 'settings' && isCurrentUserAdmin) {
    loadPlmBridgeStatus();
    loadFinanceConnectorHub();
  }
  if (tabId === 'settings') void loadSettingsPayrollCards();
  recordTabHistory(tabId);
}

// ==================== 브라우저·모바일 뒤로가기 (탭·상세 창 이력) ====================
let navFromHistory = false;
let historyBackPending = false;
let tabAfterPendingBack = '';

function recordTabHistory(tabId: string): void {
  if (navFromHistory) return;
  if (historyBackPending) {
    // 상세 창을 닫으며 되돌린 이력이 끝난 뒤에 새 화면을 쌓는다
    tabAfterPendingBack = tabId;
    return;
  }
  const st: any = window.history.state || {};
  const url = `${window.location.pathname}${window.location.search}#${tabId}`;
  if (!st.jsm) {
    window.history.replaceState({ jsm: 1, tab: tabId }, '', url);
  } else if (st.layer) {
    // 메뉴·상세 창이 열린 채로 다른 화면으로 가면 그 이력 칸을 새 화면으로 바꾼다
    window.history.replaceState({ jsm: 1, tab: tabId }, '', url);
  } else if (st.tab !== tabId) {
    window.history.pushState({ jsm: 1, tab: tabId }, '', url);
  }
}

function pushOverlayHistory(layer: string): void {
  if (navFromHistory) return;
  const st: any = window.history.state || {};
  if (st.layer === layer) return;
  window.history.pushState({ jsm: 1, tab: currentTab, layer }, '', window.location.href);
}

function popOverlayHistory(layer: string): void {
  // 화면의 닫기 버튼으로 닫을 때도 이력 한 칸을 되돌려, 다음 뒤로가기가 이전 화면으로 가게 한다
  if (navFromHistory) return;
  const st: any = window.history.state || {};
  if (st.layer === layer && !historyBackPending) {
    historyBackPending = true;
    window.history.back();
  }
}

function pushTabAfterBack(): boolean {
  if (!tabAfterPendingBack) return false;
  const t = tabAfterPendingBack;
  tabAfterPendingBack = '';
  const st: any = window.history.state || {};
  if (st.tab !== t) window.history.pushState({ jsm: 1, tab: t }, '', `${window.location.pathname}${window.location.search}#${t}`);
  return true;
}

window.addEventListener('popstate', (ev) => {
  const st: any = ev.state || {};
  historyBackPending = false;
  if (pushTabAfterBack()) return;
  navFromHistory = true;
  try {
    const drawer = document.getElementById('kpi-drawer');
    if (drawer && !drawer.classList.contains('translate-x-full') && st.layer !== 'drawer') closeKpiDrawer();
    const mDrawer = document.getElementById('mobile-drawer-panel');
    if (mDrawer && !mDrawer.classList.contains('hidden') && st.layer !== 'menu') toggleMobileDrawer(false);
    const tab = st.tab || (window.location.hash || '').replace('#', '');
    if (tab && tab !== currentTab && TABS.some((t) => t.id === tab)) switchTab(tab);
  } finally {
    navFromHistory = false;
  }
});

function toggleDashGrants(): void {
  includeGrantsInDash = !includeGrantsInDash;
  renderHeaderActions('dashboard');
  renderDashboard();
}

// ==================== 5. 세무·재무 계산 엔진 ====================
function corpTaxRates(year = Number(dashYear) || new Date().getFullYear()): [number, number, number, number] {
  // 법인세법 제55조: 2026.1.1 이후 개시 사업연도부터 구간별 1%p 인상
  return year >= 2026 ? [0.1, 0.2, 0.22, 0.25] : [0.09, 0.19, 0.21, 0.24];
}

function calcCorpTaxBreakdown(taxable: number, year?: number) {
  if (taxable <= 0) return { national: 0, local: 0, total: 0, taxLabel: '법인세' };
  const [r1, r2, r3, r4] = year ? corpTaxRates(year) : corpTaxRates();
  const t1 = 200000000 * r1;
  const t2 = t1 + (20000000000 - 200000000) * r2;
  const t3 = t2 + (300000000000 - 20000000000) * r3;
  let national = 0;
  if (taxable <= 200000000) national = taxable * r1;
  else if (taxable <= 20000000000) national = t1 + (taxable - 200000000) * r2;
  else if (taxable <= 300000000000) national = t2 + (taxable - 20000000000) * r3;
  else national = t3 + (taxable - 300000000000) * r4;
  national = floor10(national);
  const local = floor10(national * 0.1);
  return { national, local, total: national + local, taxLabel: '법인세' };
}

function calcIncomeTaxBreakdown(taxable: number) {
  if (taxable <= 0) return { national: 0, local: 0, total: 0, taxLabel: '종합소득세' };
  let national = 0;
  if (taxable <= 14000000) national = taxable * 0.06;
  else if (taxable <= 50000000) national = 840000 + (taxable - 14000000) * 0.15;
  else if (taxable <= 88000000) national = 6240000 + (taxable - 50000000) * 0.24;
  else if (taxable <= 150000000) national = 15360000 + (taxable - 88000000) * 0.35;
  else if (taxable <= 300000000) national = 37060000 + (taxable - 150000000) * 0.38;
  else if (taxable <= 500000000) national = 94060000 + (taxable - 300000000) * 0.4;
  else if (taxable <= 1000000000) national = 174060000 + (taxable - 500000000) * 0.42;
  else national = 384060000 + (taxable - 1000000000) * 0.45;
  national = floor10(national);
  const local = floor10(national * 0.1);
  return { national, local, total: national + local, taxLabel: '종합소득세' };
}

// year를 주면 그 사업연도 세율로 계산한다 (전기 비교 열은 전기 세율)
function calcEntityTaxBreakdown(taxable: number, year?: number) {
  return companyProfile.bizType === 'INDIVIDUAL' ? calcIncomeTaxBreakdown(taxable) : calcCorpTaxBreakdown(taxable, year);
}

function calcEntertainmentLimit(annualRev: number, isSme: boolean, monthsCount = 12) {
  const base = isSme ? 36000000 : 12000000;
  let revAdd = 0;
  if (annualRev <= 10000000000) revAdd = annualRev * 0.003;
  else if (annualRev <= 50000000000) revAdd = 30000000 + (annualRev - 10000000000) * 0.002;
  else revAdd = 110000000 + (annualRev - 50000000000) * 0.0003;
  const annualLimit = Math.round(base + revAdd);
  const periodLimit = Math.round(annualLimit * (monthsCount / 12));
  return { annualLimit, periodLimit, base, revAdd: Math.round(revAdd) };
}

function calcVehicleLimit(vehicleCount: number, logWritten: boolean, monthsCount = 12) {
  const count = Math.max(0, Number(vehicleCount) || 0);
  const perCar = logWritten ? 8000000 : 15000000;
  const annualLimit = count * perCar;
  const periodLimit = Math.round(annualLimit * (monthsCount / 12));
  return { annualLimit, periodLimit, perCar, count };
}

function getPeriodOptions(yearStr = dashYear): Record<string, Array<{ val: string; label: string; months: number[] }>> {
  return {
    MONTH: Array.from({ length: 12 }, (_, i) => ({ val: `M${i + 1}`, label: `${yearStr}년 ${i + 1}월`, months: [i] })),
    QUARTER: [
      { val: 'Q1', label: `${yearStr}년 1분기 (1~3월)`, months: [0, 1, 2] },
      { val: 'Q2', label: `${yearStr}년 2분기 (4~6월)`, months: [3, 4, 5] },
      { val: 'Q3', label: `${yearStr}년 3분기 (7~9월)`, months: [6, 7, 8] },
      { val: 'Q4', label: `${yearStr}년 4분기 (10~12월)`, months: [9, 10, 11] }
    ],
    HALF: [
      { val: 'H1', label: `${yearStr}년 상반기 (1~6월)`, months: [0, 1, 2, 3, 4, 5] },
      { val: 'H2', label: `${yearStr}년 하반기 (7~12월)`, months: [6, 7, 8, 9, 10, 11] }
    ],
    YEAR: [{ val: 'Y_ALL', label: `${yearStr}년 기말 누적 (1~12월)`, months: [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11] }]
  };
}

// 손익·세금·재무제표·차트는 확정된 전표만 집계한다. 미확정('검토 필요') 전표는 원장 목록에만 보인다.
function isPostedRow(r: any): boolean {
  return String(r?.confirmed || 'Y') !== 'N';
}

function isActiveYearRow(r: any): boolean {
  const y = String(r?.date || '').slice(0, 4);
  return !y || y === dashYear;
}

function syncYearOptions(preferYear?: string): void {
  const years = new Set<string>(['2026']);
  ledgerRows.forEach((r) => {
    const y = String(r?.date || '').slice(0, 4);
    if (/^\d{4}$/.test(y)) years.add(y);
  });
  const sorted = Array.from(years).sort((a, b) => b.localeCompare(a));
  if (preferYear && years.has(preferYear)) {
    dashYear = preferYear;
  } else if (!years.has(dashYear)) {
    dashYear = sorted[0] || '2026';
  }
  const ySel = document.getElementById('dash-year-select') as HTMLSelectElement | null;
  if (ySel) {
    ySel.innerHTML = sorted.map((y) => `<option value="${y}" ${y === dashYear ? 'selected' : ''}>${y}년</option>`).join('');
  }
}

function setDashYear(yearStr: string): void {
  dashYear = yearStr || '2026';
  setDashPeriodType(dashPeriodType);
}

function setDashPeriodType(type: 'MONTH' | 'QUARTER' | 'HALF' | 'YEAR'): void {
  dashPeriodType = type;
  document.querySelectorAll<HTMLElement>('.dash-ptype').forEach((btn) => {
    const on = btn.id === 'ptype-' + type;
    btn.style.background = on ? 'var(--primary)' : 'transparent';
    btn.style.color = on ? 'var(--primary-foreground)' : 'var(--muted-foreground)';
  });
  const sel = document.getElementById('dash-period-key') as HTMLSelectElement;
  const prevVal = sel?.value;
  const opts = getPeriodOptions(dashYear)[type];
  const keepIdx = opts.findIndex((o) => o.val === prevVal);
  const selIdx = keepIdx >= 0 ? keepIdx : opts.length - 1;
  sel.innerHTML = opts.map((o, idx) => `<option value="${o.val}" ${idx === selIdx ? 'selected' : ''}>${o.label}</option>`).join('');
  renderDashboard();
}

// 외화환산이익·손실은 영업외손익이라 매출·영업비용에 넣지 않는다
const NON_OP_ACCTS = ['외화환산이익', '외화환산손실', '외환차익', '외환차손', '이자수익', '이자비용'];
const isNonOpRow = (r: any): boolean => NON_OP_ACCTS.includes(String(r.acct || ''));

function getMonthlyTotals() {
  const buckets = Array.from({ length: 12 }, (_, i) => ({ m: `${i + 1}월`, revWon: 0, costWon: 0, rev: 0, cost: 0 }));
  ledgerRows.filter((r) => isActiveYearRow(r) && isPostedRow(r)).forEach((r) => {
    const mIdx = Number(String(r.date).slice(5, 7)) - 1;
    if (mIdx < 0 || mIdx > 11 || isNonOpRow(r)) return;
    const sup = Number(r.supply) || 0;
    const v = Number(r.vat) || 0;
    if (r.type === '매출') buckets[mIdx].revWon += sup;
    else buckets[mIdx].costWon += r.deduct === 'N' ? sup + v : sup;
  });
  buckets.forEach((b) => {
    b.rev = Math.round(b.revWon / 1000000);
    b.cost = Math.round(b.costWon / 1000000);
  });
  return buckets;
}

function classifyCostBucket(r: any): 'REVENUE' | 'PURCHASE' | 'LABOR' | 'SALES' | 'RENT' | 'ADMIN' {
  const acct = String(r.acct || '');
  if (r.type === '매출') return 'REVENUE';
  // 매입 유형이라도 지급수수료 등 판관비 계정이면 계정대로 분류한다 (원가는 상품·원재료 매입과 외주용역비)
  if (acct === '외주용역비' || (r.type === '매입' && (acct === '' || acct === '미분류' || acct.includes('매입')))) return 'PURCHASE';
  if (acct.includes('인건비') || acct.includes('복지')) return 'LABOR';
  if (['판매비', '판촉비', '판촉비(광고선전비)', '접대비', '출장비', '출장비(여비교통비)'].includes(acct)) return 'SALES';
  if (acct.includes('차량') || acct.includes('장비')) return 'RENT';
  return 'ADMIN';
}

const monthRange = (from: number, to: number): number[] => Array.from({ length: Math.max(0, to - from) }, (_, i) => from + i);

function rowInYear(r: any, year: string): boolean {
  const y = String(r?.date || '').slice(0, 4);
  if (!y) return year === dashYear;
  return y === year;
}

// override 가 없으면 대시보드 상단에서 고른 기간, 있으면 지정한 연도·월 범위로 집계한다
function getSelectedPeriodStats(override?: {
  chosen: { val: string; label: string; months: number[] };
  type?: 'MONTH' | 'QUARTER' | 'HALF' | 'YEAR';
  year?: string;
  ytdInner?: boolean;
}) {
  const selEl = document.getElementById('dash-period-key') as HTMLSelectElement | null;
  const opts = getPeriodOptions(dashYear)[dashPeriodType];
  const chosen = override?.chosen || opts.find((o) => o.val === (selEl ? selEl.value : '')) || opts[opts.length - 1];
  const statYear = override?.year || dashYear;
  const statType = override?.type || dashPeriodType;
  const cat = (document.getElementById('dash-category-filter') as HTMLSelectElement | null)?.value || 'ALL';
  const keyword = ((document.getElementById('dash-search-input') as HTMLInputElement | null)?.value || '').trim().toLowerCase();

  const periodRows = ledgerRows.filter((r) => isPostedRow(r) && rowInYear(r, statYear) && chosen.months.includes(Number(String(r.date).slice(5, 7)) - 1));
  let revenue = 0, totalCost = 0, cogs = 0, labor = 0, sales = 0, rent = 0, admin = 0;
  let vatOut = 0, vatIn = 0, deductiblePurchaseGross = 0, cardSalesGross = 0;
  let nonOpLedger = 0;

  periodRows.forEach((r) => {
    const sup = Number(r.supply) || 0;
    const v = Number(r.vat) || 0;
    if (isNonOpRow(r)) {
      nonOpLedger += r.type === '매출' ? sup : -(r.deduct === 'N' ? sup + v : sup);
      return;
    }
    if (r.type === '매출') {
      revenue += sup;
      vatOut += v;
      if (['법인카드', '법인카드(취소)', '현금영수증', 'CORP_CARD', 'CASH_RECEIPT'].includes(r.evidence)) {
        cardSalesGross += sup + v;
      }
    } else {
      const costAmt = r.deduct === 'N' ? sup + v : sup;
      totalCost += costAmt;
      if (r.deduct === 'Y') {
        vatIn += v;
        if (['전자세금계산서', '수정세금계산서(취소)', '법인카드', '법인카드(취소)', '현금영수증'].includes(r.evidence)) {
          deductiblePurchaseGross += sup + v;
        }
      }
      const bucket = classifyCostBucket(r);
      if (bucket === 'PURCHASE') cogs += costAmt;
      else if (bucket === 'LABOR') labor += costAmt;
      else if (bucket === 'SALES') sales += costAmt;
      else if (bucket === 'RENT') rent += costAmt;
      else admin += costAmt;
    }
  });

  const sga = totalCost - cogs;
  const opProfit = revenue - totalCost;
  let estVat = 0;
  let simplifiedExempt = false;
  let cardIssuanceCredit = 0;
  let simplifiedOut = 0;
  let simplifiedCredit = 0;
  if (companyProfile.vatType === 'EXEMPT') {
    estVat = 0;
  } else if (companyProfile.vatType === 'SIMPLIFIED') {
    const annualizedGross = (revenue + vatOut) * (12 / chosen.months.length);
    if (annualizedGross < 48000000) {
      estVat = 0;
      simplifiedExempt = true;
    } else {
      simplifiedOut = Math.max(0, Math.round((revenue + vatOut) * 0.3 * 0.1));
      simplifiedCredit = Math.round(Math.max(0, deductiblePurchaseGross) * 0.005);
      // 신용카드 등 발행세액공제는 간이과세자도 받는다 (부가가치세법 제46조, 연 1천만원 한도)
      if (cardSalesGross > 0) {
        cardIssuanceCredit = Math.min(Math.round(10000000 * (chosen.months.length / 12)), Math.round(cardSalesGross * 0.013));
      }
      estVat = floor10(Math.max(0, simplifiedOut - simplifiedCredit - cardIssuanceCredit));
    }
  } else {
    // 직전연도 공급가액 10억원 기준이라 부가세를 뺀 공급가액으로 본다
    const annualGrossEst = revenue * (12 / chosen.months.length);
    const positiveCardSales = Math.max(0, cardSalesGross);
    if (companyProfile.bizType === 'INDIVIDUAL' && annualGrossEst <= 1000000000 && positiveCardSales > 0) {
      cardIssuanceCredit = Math.min(Math.round(10000000 * (chosen.months.length / 12)), Math.round(positiveCardSales * 0.013));
    }
    estVat = Math.max(0, vatOut - vatIn - cardIssuanceCredit);
  }

  const catMap: Record<string, string> = {
    ALL: `선택 기간 ${chosen.months.length}개월 · 전표 ${periodRows.length}건 집계`,
    REVENUE: `매출 선택액: ${fmt(revenue)}`,
    PURCHASE: `매입·원가: ${fmt(cogs)}`,
    LABOR: `인건비·복지: ${fmt(labor)}`,
    ADMIN: `관리비·경비: ${fmt(admin)}`,
    SALES: `판매·판촉·접대: ${fmt(sales)}`,
    RENT: `차량·장비 렌트: ${fmt(rent)}`
  };

  const matchedLedger = periodRows.filter((r) => {
    if (cat !== 'ALL' && classifyCostBucket(r) !== cat) return false;
    if (keyword && !`${r.vendor} ${r.desc} ${r.acct} ${r.evidence}`.toLowerCase().includes(keyword)) return false;
    return true;
  });

  const shortMap: Record<string, string> = { MONTH: '월간', QUARTER: '분기', HALF: '반기', YEAR: '연간 누적' };
  return {
    nonOpLedger,
    label: chosen.label,
    shortLabel: shortMap[statType],
    year: statYear,
    ytdInner: !!override?.ytdInner,
    months: chosen.months,
    monthsCount: chosen.months.length,
    revenue, totalCost, cogs, sga, labor, admin, sales, rent, opProfit,
    vatOut, vatIn, estVat, simplifiedExempt, cardIssuanceCredit, simplifiedOut, simplifiedCredit, periodRows,
    catSummary: keyword ? `검색 "${keyword}" 매칭 ${matchedLedger.length}건` : catMap[cat],
    matchedLedger
  };
}

function computeTaxCheckData(stats: any, grantIncomeAdd = 0) {
  const periodRows = stats.periodRows || [];
  const rowCost = (r: any) =>
    r.type !== '매출' && r.deduct === 'N' ? (Number(r.supply) || 0) + (Number(r.vat) || 0) : Number(r.supply) || 0;
  const isIndivMode = companyProfile.bizType === 'INDIVIDUAL';
  const annualRev = Math.max(
    0,
    ledgerRows.filter((r) => isActiveYearRow(r) && isPostedRow(r) && r.type === '매출').reduce((s, r) => s + (Number(r.supply) || 0), 0)
  );

  // 1. 접대비: 3만원 초과 비적격(간이영수증·현금) 전액 손금불산입 선차감 후 적격분에 매출연동 한도 적용
  const entRows = periodRows.filter((r: any) => r.acct === '접대비');
  const entUsed = entRows.reduce((s: number, r: any) => s + rowCost(r), 0);
  // 3만원 초과 접대비는 카드·현금영수증·(세금)계산서만 적격증빙이다. 계좌이체·간이영수증 등은 손금불산입
  const QUAL_ENT_EVIDENCE = ['법인카드', '신용카드', '현금영수증', '전자세금계산서', '수정세금계산서(취소)', '세금계산서', '계산서'];
  const nonQualEntRows = entRows.filter((r: any) => !QUAL_ENT_EVIDENCE.includes(String(r.evidence || '')) && rowCost(r) > 30000);
  const nonQualEntDisallowed = nonQualEntRows.reduce((s: number, r: any) => s + rowCost(r), 0);
  const qualifiedEntUsed = Math.max(0, entUsed - nonQualEntDisallowed);
  const ent = calcEntertainmentLimit(annualRev, companyProfile.isSme, stats.monthsCount);
  const entLimitDisallowed = Math.max(0, qualifiedEntUsed - ent.periodLimit);
  const entDisallowed = nonQualEntDisallowed + entLimitDisallowed;

  // 2. 업무용 승용차: 운행기록부 작성 시 감가상각 상당액(렌트 70%) 기준 800만 한도, 미작성 시 총액 1,500만 한도
  const carRows = periodRows.filter((r: any) => r.acct === '차량유지비' || r.acct === '차량 렌트(임차료)');
  const carRentRows = carRows.filter((r: any) => r.acct === '차량 렌트(임차료)');
  const carMaintRows = carRows.filter((r: any) => r.acct === '차량유지비');
  const carRentCost = carRentRows.reduce((s: number, r: any) => s + rowCost(r), 0);
  const carMaintCost = carMaintRows.reduce((s: number, r: any) => s + rowCost(r), 0);
  const carUsed = carRentCost + carMaintCost;
  const car = calcVehicleLimit(companyProfile.vehicleCount, companyProfile.vehicleLogWritten, stats.monthsCount);
  const carDepUsed = companyProfile.vehicleLogWritten ? Math.round(carRentCost * 0.7) : carUsed;
  const carEvalUsed = carDepUsed;
  const carDisallowed = car.count === 0 ? carUsed : Math.max(0, carEvalUsed - car.periodLimit);

  // 3. 적격증빙 미수취 (3만원 초과): 법적 제외 계정(인건비·4대보험·기부금·세금과공과) 제외, 인식금액 기준
  const EXEMPT_EVIDENCE_ACCTS = ['인건비', '직원복지(4대보험)', '기부금', '보험료·세금과공과'];
  const nonQualRows = periodRows.filter(
    (r: any) =>
      r.type !== '매출' &&
      r.evidence === '간이영수증·현금' &&
      !EXEMPT_EVIDENCE_ACCTS.includes(String(r.acct || '')) &&
      rowCost(r) > 30000
  );
  const nonQualSum = nonQualRows.reduce((s: number, r: any) => s + rowCost(r), 0);
  const nonQualEntSum = nonQualRows.filter((r: any) => r.acct === '접대비').reduce((s: number, r: any) => s + rowCost(r), 0);
  const nonQualPenalty = Math.round(Math.max(0, nonQualSum - nonQualEntSum) * 0.02);

  // 4. 부가세 매입세액 불공제 (실제 VAT > 0 항목만 집계, VAT 0원 면세/급여 건수 별도)
  const nonDeductRows = periodRows.filter((r: any) => r.type !== '매출' && r.deduct === 'N' && (Number(r.vat) || 0) > 0);
  const nonDeductVat = nonDeductRows.reduce((s: number, r: any) => s + (Number(r.vat) || 0), 0);
  const zeroVatNonDeductCnt = periodRows.filter((r: any) => r.type !== '매출' && r.deduct === 'N' && (Number(r.vat) || 0) === 0).length;

  // 5. 가지급금 인정이자 (특수관계인·가지급금 전표 실제 스캔)
  const provisionalRows = periodRows.filter(
    (r: any) =>
      r.type !== '매출' &&
      (String(r.acct || '').includes('가지급금') ||
        String(r.acct || '').includes('대여금') ||
        String(r.desc || '').includes('가지급금') ||
        String(r.desc || '').includes('대표자 인출'))
  );
  const provisionalSum = provisionalRows.reduce((s: number, r: any) => s + rowCost(r), 0);
  // 인정이자 = 가지급금 적수(지급일부터 조회기간 말일까지 일수) × 4.6% / 365 (법인세법 시행령 제89조 당좌대출이자율)
  const provYear = Number(dashYear) || new Date().getFullYear();
  const provLastMonth = Math.max(...(stats.months && stats.months.length ? stats.months : [11]));
  const provPeriodEnd = new Date(provYear, provLastMonth + 1, 0);
  const provToday = new Date();
  const provEnd = provPeriodEnd > provToday ? provToday : provPeriodEnd;
  const provisionalInterest = Math.round(
    provisionalRows.reduce((s: number, r: any) => {
      const d = new Date(String(r.date).slice(0, 10) + 'T00:00:00');
      const days = Math.max(0, Math.round((provEnd.getTime() - d.getTime()) / 86400000) + 1);
      return s + rowCost(r) * days;
    }, 0) * 0.046 / 365
  );
  // 퇴직급여충당금 설정액: 2016년부터 손금산입 한도 0% (법인세법 시행령 제60조·소득세법 시행령 제57조) · 실제 지급 시 손금 추인(유보)
  const sevProvisionRows = periodRows.filter(
    (r: any) => r.type !== '매출' && (r.sourceDocType === 'SEVERANCE_ACCRUAL' || String(r.acct || '').includes('퇴직급여충당'))
  );
  const sevProvisionDisallowed = sevProvisionRows.reduce((s: number, r: any) => s + rowCost(r), 0);

  // 6. 일반기부금 한도 (기준소득금액 = 차감 전 소득 = 영업이익 + 기부금 지출 + 익금산입 지원금)
  const donationRows = periodRows.filter((r: any) => r.acct === '기부금');
  const donationUsed = donationRows.reduce((s: number, r: any) => s + rowCost(r), 0);
  const donationRate = isIndivMode ? 0.3 : 0.1;
  const donationBaseIncome = Math.max(0, stats.opProfit + donationUsed + grantIncomeAdd);
  const donationLimit = Math.round(donationBaseIncome * donationRate);
  const donationDisallowed = Math.max(0, donationUsed - donationLimit);

  return {
    rowCost,
    isIndivMode,
    annualRev,
    ent,
    entRows,
    entUsed,
    nonQualEntRows,
    nonQualEntDisallowed,
    qualifiedEntUsed,
    entLimitDisallowed,
    entDisallowed,
    car,
    carRows,
    carRentCost,
    carMaintCost,
    carUsed,
    carEvalUsed,
    carDisallowed,
    nonQualRows,
    nonQualSum,
    nonQualEntSum,
    nonQualPenalty,
    nonDeductRows,
    nonDeductVat,
    zeroVatNonDeductCnt,
    provisionalRows,
    provisionalSum,
    provisionalInterest,
    sevProvisionRows,
    sevProvisionDisallowed,
    donationRows,
    donationUsed,
    donationRate,
    donationBaseIncome,
    donationLimit,
    donationDisallowed
  };
}

function computeDashboardTaxSummary(stats: any) {
  let grantIncomeAdd = 0, generalCredits = 0, exemptCredits = 0, voucherSaving = 0, nonTax = 0, appliedCount = 0;
  if (includeGrantsInDash) {
    grants
      .filter((g) => g.apply)
      .forEach((g) => {
        appliedCount++;
        const ratio = stats.monthsCount / 12;
        const val = Math.round(g.benefit * ratio);
        const treat = String(g.treatment || '');
        if (treat.includes('익금산입')) grantIncomeAdd += val;
        else if (treat.includes('세액공제')) {
          if (g.minTaxExempt || String(g.id).startsWith('KST')) exemptCredits += val;
          else generalCredits += val;
        } else if (treat.includes('비용절감') || treat.includes('바우처') || treat.includes('이자보전')) {
          voucherSaving += val;
        } else {
          nonTax += val;
        }
      });
  }

  const chk = computeTaxCheckData(stats, grantIncomeAdd);
  const totalDisallowed =
    chk.entDisallowed +
    chk.carDisallowed +
    chk.donationDisallowed +
    // 가지급금 인정이자는 법인에만 적용된다
    (companyProfile.bizType === 'INDIVIDUAL' ? 0 : chk.provisionalInterest) +
    chk.sevProvisionDisallowed;
  const nonOpLedger = Number(stats.nonOpLedger) || 0;
  const taxable = Math.max(0, stats.opProfit + nonOpLedger + totalDisallowed + grantIncomeAdd);
  const taxInfo = calcEntityTaxBreakdown(taxable, Number(stats.year) || undefined);
  const isCorpSme = companyProfile.bizType !== 'INDIVIDUAL' && companyProfile.isSme;
  const minTaxFloor = isCorpSme ? floor10(taxable * 0.07) : 0;

  let afterGeneral = taxInfo.national;
  let generalCreditsApplied = 0;
  if (generalCredits > 0) {
    if (isCorpSme) {
      const allowed = Math.max(0, taxInfo.national - minTaxFloor);
      generalCreditsApplied = Math.min(generalCredits, allowed);
      afterGeneral = taxInfo.national - generalCreditsApplied;
    } else {
      generalCreditsApplied = Math.min(generalCredits, taxInfo.national);
      afterGeneral = taxInfo.national - generalCreditsApplied;
    }
  }
  const exemptCreditsApplied = Math.min(exemptCredits, afterGeneral);
  let finalNational = Math.max(0, afterGeneral - exemptCreditsApplied);
  // 법인지방소득세는 과세표준에 지방세율을 따로 적용하므로 국세 세액공제로 줄지 않는다 (개인은 결정세액의 10%)
  let finalLocal = companyProfile.bizType === 'INDIVIDUAL' ? floor10(finalNational * 0.1) : floor10(taxInfo.national * 0.1);
  // 1월에 시작하지 않는 기간(2분기, 하반기, 5월 등)은 누적법으로 기간 세액을 잡는다:
  // (1월~기간 말 누적 세액) − (1월~기간 시작 전 누적 세액). 누진세율이 기간마다 따로 적용돼 세액이 작게 잡히는 것을 막는다.
  const statMonths: number[] = Array.isArray(stats?.months) ? stats.months : [];
  if (statMonths.length && statMonths[0] > 0 && !stats.ytdInner) {
    const ytd = (m: number) =>
      computeDashboardTaxSummary(
        getSelectedPeriodStats({ chosen: { val: 'YTD', label: '', months: monthRange(0, m) }, type: 'MONTH', year: stats.year || dashYear, ytdInner: true }),
      );
    const after = ytd(statMonths[statMonths.length - 1] + 1);
    const before = ytd(statMonths[0]);
    finalNational = Math.max(0, after.finalNational - before.finalNational);
    finalLocal = Math.max(0, after.finalLocal - before.finalLocal);
  }
  const finalTaxTotal = finalNational + finalLocal;
  const net = stats.opProfit + nonOpLedger + grantIncomeAdd + voucherSaving + nonTax - finalTaxTotal;

  return {
    entUsed: chk.entUsed,
    entLimit: chk.ent.periodLimit,
    entDisallowed: chk.entDisallowed,
    nonQualEntDisallowed: chk.nonQualEntDisallowed,
    carUsed: chk.carUsed,
    carEvalUsed: chk.carEvalUsed,
    carRentCost: chk.carRentCost,
    carMaintCost: chk.carMaintCost,
    carLimit: chk.car.periodLimit,
    carDisallowed: chk.carDisallowed,
    donationUsed: chk.donationUsed,
    donationLimit: chk.donationLimit,
    donationDisallowed: chk.donationDisallowed,
    provisionalSum: chk.provisionalSum,
    provisionalInterest: chk.provisionalInterest,
    sevProvisionDisallowed: chk.sevProvisionDisallowed,
    grantIncomeAdd,
    generalCreditsApplied,
    exemptCreditsApplied,
    totalCreditsApplied: generalCreditsApplied + exemptCreditsApplied,
    voucherSaving,
    nonTax,
    appliedCount,
    taxable,
    taxInfo,
    minTaxFloor,
    finalNational,
    finalLocal,
    finalTaxTotal,
    net
  };
}

function computeTaxAdjustments(stats: any, taxableBase: number, grantIncomeAdd = 0) {
  const chk = computeTaxCheckData(stats, grantIncomeAdd);
  const {
    isIndivMode,
    annualRev,
    ent,
    entUsed,
    nonQualEntDisallowed,
    qualifiedEntUsed,
    entDisallowed,
    car,
    carUsed,
    carEvalUsed,
    carDisallowed,
    nonQualRows,
    nonQualSum,
    nonQualEntSum,
    nonQualPenalty,
    nonDeductRows,
    nonDeductVat,
    zeroVatNonDeductCnt,
    provisionalRows,
    provisionalSum,
    provisionalInterest,
    donationUsed,
    donationRate,
    donationLimit,
    donationDisallowed
  } = chk;

  const threshold = isIndivMode ? 88000000 : 200000000;
  const sincereThreshold = 500000000;
  const sincerePct = Math.max(0, Math.min(100, Math.round((annualRev / sincereThreshold) * 100)));
  const clampPct = (v: number) => Math.max(0, Math.min(100, v));

  return [
    {
      id: 'ENT',
      title: `접대비 한도 (${companyProfile.isSme ? '중소' : '일반'} · 매출 연동)`,
      valueText: `${fmt(entUsed)} / 한도 ${fmt(ent.periodLimit)}`,
      pct: ent.periodLimit > 0 ? clampPct((qualifiedEntUsed / ent.periodLimit) * 100) : entUsed > 0 ? 100 : 0,
      colorVar: entDisallowed > 0 ? 'var(--error)' : qualifiedEntUsed > ent.periodLimit * 0.8 ? 'var(--warning)' : 'var(--success)',
      status:
        nonQualEntDisallowed > 0 && entUsed <= ent.periodLimit
          ? `증빙미비 불산입 ${fmt(nonQualEntDisallowed)}`
          : entDisallowed > 0
            ? `손금불산입 ${fmt(entDisallowed)}`
            : '여유 있음',
      law: isIndivMode ? '소득세법 제35조' : '법인세법 제25조',
      desc: `${companyProfile.isSme ? '중소기업 기본 3,600만' : '일반기업 기본 1,200만'} + 매출 구간별 추가한도(${fmt(ent.revAdd)}) 적용 · 적격사용 ${fmt(qualifiedEntUsed)}`,
      formula: `연간 한도 = ${companyProfile.isSme ? '3,600만' : '1,200만'} + (100억↓ 0.3% · ~500억 0.2% · 500억↑ 0.03%)`,
      actionHint: '건당 3만원(경조사 20만원) 초과 시 법인카드·세금계산서 등 적격증빙이 필수이며 미수취분은 전액 손금불산입됩니다.'
    },
    {
      id: 'VEHICLE',
      title: `업무용 승용차 한도 (${car.count}대 기준)`,
      valueText: companyProfile.vehicleLogWritten
        ? `감가상당 ${fmt(carEvalUsed)} / 한도 ${fmt(car.periodLimit)}`
        : `${fmt(carUsed)} / 한도 ${fmt(car.periodLimit)}`,
      pct: car.periodLimit > 0 ? clampPct((carEvalUsed / car.periodLimit) * 100) : carUsed > 0 ? 100 : 0,
      colorVar: carDisallowed > 0 ? 'var(--error)' : car.periodLimit > 0 && carEvalUsed > car.periodLimit * 0.85 ? 'var(--warning)' : 'var(--primary)',
      status:
        car.count === 0
          ? carUsed > 0
            ? '보유 차량 0대 (전액 점검)'
            : '보유 차량 0대'
          : carDisallowed > 0
            ? `한도 초과 (+${fmt(carDisallowed)})`
            : companyProfile.vehicleLogWritten
              ? '운행기록부 한도 내'
              : '대당 1,500만 한도 내',
      law: isIndivMode ? '소득세법 제33조의2' : '법인세법 제27조의2',
      desc: companyProfile.vehicleLogWritten
        ? `운행기록부 작성 적용: 차량 렌트 감가상각 상당액(70%, ${fmt(carEvalUsed)}) 기준 연 800만 × ${car.count}대 한도 적용`
        : `운행기록부 미작성 적용: 차량유지·렌트 합계(${fmt(carUsed)}) 기준 대당 연 1,500만 × ${car.count}대 한도 적용`,
      formula: `총 한도 = 보유 대수(${car.count}대) × 대당 ${companyProfile.vehicleLogWritten ? '800만(감가상각)' : '1,500만'} × (조회월/12)`,
      actionHint: '차량별 연간 비용이 1,500만원을 넘으면 운행기록부 작성 및 임직원 전용보험 가입으로 전액 손금 인정을 받으세요.'
    },
    {
      id: 'BRACKET',
      title: isIndivMode ? '종소세 8,800만 구간' : '법인세 2억원 구간',
      valueText: `${fmt(taxableBase)} / ${isIndivMode ? '8,800만' : '2억'}`,
      pct: Math.min(100, (Math.max(0, taxableBase) / threshold) * 100),
      colorVar: taxableBase > threshold ? 'var(--warning)' : 'var(--success)',
      status: taxableBase > threshold ? '상위 세율 구간' : '저율 구간 유지',
      law: isIndivMode ? '소득세법 제55조' : '법인세법 제55조',
      desc: isIndivMode ? '과세표준 8,800만원 초과 시 세율이 24% → 35%로 상승합니다.' : `과세표준 2억원 이하 ${Math.round(corpTaxRates()[0] * 100)}%(지방세 포함 ${(corpTaxRates()[0] * 110).toFixed(1)}%), 초과분 ${Math.round(corpTaxRates()[1] * 100)}%가 적용됩니다.`,
      formula: '과세표준 = 영업이익 + 손금불산입(접대비·차량·기부금·인정이자·퇴직급여충당금) + 익금산입 지원금',
      actionHint: '성과급 지급·R&D 공제로 저율 구간 유지 여부를 시뮬레이션하세요.'
    },
    {
      id: 'EVIDENCE',
      title: '적격증빙 미수취 (3만원 초과)',
      valueText: `${nonQualRows.length}건 · ${fmt(nonQualSum)}`,
      pct: nonQualRows.length > 0 ? Math.min(100, nonQualRows.length * 25) : 0,
      colorVar: nonQualEntSum > 0 ? 'var(--error)' : nonQualRows.length > 0 ? 'var(--warning)' : 'var(--success)',
      status: nonQualEntSum > 0 ? '접대비 불산입 + 가산세 주의' : nonQualRows.length > 0 ? `가산세 위험 ${fmt(nonQualPenalty)}` : '이상 없음',
      law: isIndivMode ? '소득세법 제160조의2 / 제81조의6' : '법인세법 제116조 / 제75조의5',
      desc: '인건비·4대보험 등 법정 제외 항목 외 3만원 초과 비적격 일반경비는 2% 가산세, 접대비는 전액 손금불산입됩니다.',
      formula: '일반경비 가산세 = (미수취 총액 − 접대비 미수취액) × 2%',
      actionHint: '계좌이체 내역·청첩장 보관 및 법인카드·현금영수증 전환으로 가산세를 예방하세요.'
    },
    {
      id: 'VAT_ND',
      title: '부가세 매입세액 불공제 항목',
      valueText: `${nonDeductRows.length}건 · 세액 ${fmt(nonDeductVat)}`,
      pct: stats.vatOut > 0 ? Math.min(100, (nonDeductVat / Math.max(1, stats.vatOut)) * 100) : 0,
      colorVar: nonDeductRows.length > 0 ? 'var(--primary)' : 'var(--success)',
      status: zeroVatNonDeductCnt > 0 ? `비용 산입 (면세·급여 ${zeroVatNonDeductCnt}건 별도)` : '비용 산입 · 부가세 제외 완료',
      law: '부가가치세법 제39조',
      desc: '불공제 매입세액(세액 0원 초과분)은 부가세 공제에서 제외하고 해당 원가·경비에 자동 산입했습니다.',
      formula: `인식 비용 = 공급가액 + 불공제 매입세액 (${fmt(nonDeductVat)})`,
      actionHint: '경차·9인승 이상·화물차 및 접대성 경비 분류의 매입세액 공제 가능 여부를 확인하세요.'
    },
    isIndivMode
      ? {
          id: 'SINCERE',
          title: '성실신고확인대상 점검 (개인사업자)',
          valueText: `연 매출 ${(annualRev / 100000000).toFixed(1)}억 / 5억`,
          pct: sincerePct,
          colorVar: annualRev >= sincereThreshold ? 'var(--warning)' : 'var(--success)',
          status: annualRev >= sincereThreshold ? '성실신고확인 대상' : '대상 미만',
          law: '소득세법 제70조의2',
          desc: '서비스·IT업 연 수입 5억원 이상이면 세무사 성실신고확인서 제출 대상입니다.',
          formula: '성실신고확인비용 세액공제 = 확인수수료 × 60% (연 120만원 한도)',
          actionHint: '법인 전환 절세 시뮬레이션을 함께 검토하세요.'
        }
      : {
          id: 'PROVISIONAL',
          title: '가지급금 인정이자 · 지급이자 점검',
          valueText: provisionalSum > 0 ? `${fmt(provisionalSum)} (이자 ${fmt(provisionalInterest)})` : '0원 (무위험)',
          pct: provisionalSum > 0 ? 100 : 0,
          colorVar: provisionalSum > 0 ? 'var(--warning)' : 'var(--success)',
          status: provisionalSum > 0 ? `특수관계 대여 ${provisionalRows.length}건` : '적정 (특수관계 대여 없음)',
          law: '법인세법 제28조 / 제52조',
          desc: '대표이사·특수관계인 가지급금 발생 시 연 4.6% 인정이자 익금산입 및 차입금 지급이자 손금불산입 불이익이 적용됩니다.',
          formula: '가지급금 인정이자 = 가지급금 적수 × 4.6% ÷ 365 (기간 환산)',
          actionHint: '대표자 자금 인출 시 급여·상여·배당 또는 정식 금전소비대차·임차료 계약으로 정산하세요.'
        },
    {
      id: 'DONATION',
      title: '일반기부금 · 임원상여 한도',
      valueText: `${fmt(donationUsed)} / 한도 ${fmt(donationLimit)}`,
      pct: donationLimit > 0 ? clampPct((donationUsed / donationLimit) * 100) : donationUsed > 0 ? 100 : 0,
      colorVar: donationDisallowed > 0 ? 'var(--error)' : 'var(--success)',
      status: donationDisallowed > 0 ? `한도 초과 (${fmt(donationDisallowed)})` : '한도 내 (정관 규정 점검)',
      law: isIndivMode ? '소득세법 제34조' : '법인세법 제24조 / 제26조',
      desc: `일반기부금은 차감 전 기준소득금액의 ${Math.round(donationRate * 100)}% 한도(10년 이월공제), 임원 상여금은 지급규정 초과분 손금불산입됩니다.`,
      formula: `일반기부금 한도 = (기준소득금액 − 이월결손금) × ${Math.round(donationRate * 100)}%`,
      actionHint: '임원 성과급 지급 전 주주총회·이사회 보수한도 지급규정 구비 여부를 확인하세요.'
    }
  ];
}

function toggleTaxChecksExpand(): void {
  taxChecksExpanded = !taxChecksExpanded;
  renderDashboard();
}

// ==================== 6. 대시보드 · 계기판 · 차트 · 재무보고서 ====================
let consolidationStmtCache: any = null;
const dashCountRafMap = new Map<Element, number>();
let dashAnimToken = 0;

function prefersReducedMotion(): boolean {
  try {
    return typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  } catch {
    return false;
  }
}

function animateCountValue(
  el: Element | null,
  target: number,
  formatter: (val: number) => string,
  durationMs = 880,
  delayMs = 0
): void {
  if (!el) return;
  const prevRaf = dashCountRafMap.get(el);
  if (prevRaf !== undefined) {
    cancelAnimationFrame(prevRaf);
    dashCountRafMap.delete(el);
  }
  const safeTarget = Number.isFinite(target) ? target : 0;
  if (durationMs <= 0 || prefersReducedMotion()) {
    el.textContent = formatter(safeTarget);
    return;
  }
  el.textContent = formatter(0);
  const startAt = performance.now() + Math.max(0, delayMs);
  const step = (now: number) => {
    if (now < startAt) {
      const id = requestAnimationFrame(step);
      dashCountRafMap.set(el, id);
      return;
    }
    const rawT = Math.min(1, (now - startAt) / durationMs);
    const eased = 1 - Math.pow(1 - rawT, 3);
    if (rawT >= 1) {
      el.textContent = formatter(safeTarget);
      dashCountRafMap.delete(el);
      return;
    }
    el.textContent = formatter(safeTarget * eased);
    const id = requestAnimationFrame(step);
    dashCountRafMap.set(el, id);
  };
  const id = requestAnimationFrame(step);
  dashCountRafMap.set(el, id);
}

async function refreshConsolidationBanner(): Promise<void> {
  const banner = document.getElementById('dash-consolidation-banner');
  if (!banner) return;
  try {
    const yr = Number(dashYear || 2026) || 2026;
    // 배너도 대시보드에서 고른 기간(월·분기·반기)만 집계한다
    const selMonths: number[] = (getSelectedPeriodStats() as any)?.months || [];
    const monthsQs = selMonths.length && selMonths.length < 12 ? `&months=${selMonths.map((m) => m + 1).join(',')}` : '';
    const res = await apiGet<any>(`/api/finance/consolidation/statements?year=${yr}&scope=${dartScope}${monthsQs}`);
    consolidationStmtCache = res;
    if (!res || Number(res.subsidiaryCount || 0) === 0) {
      banner.classList.add('hidden');
      banner.innerHTML = '';
      return;
    }
    const c = res.consolidated || {};
    const el = res.eliminationsSummary || {};
    banner.classList.remove('hidden');
    if (dartScope === 'CONSOLIDATED') {
      banner.innerHTML = `<div class="flex flex-wrap items-center justify-between gap-2">
        <div>
          <strong class="text-[var(--primary)]">연결결산 활성화</strong>
          <span class="ml-2 text-[var(--muted-foreground)]">모기업 + 종속기업 ${res.subsidiaryCount}개사 · 내부거래 제거 ${fmt(el.icRevenueCogsElimKrw || 0)}원 · 비지배지분 순이익 ${fmt(c.nciNetIncomeKrw || 0)}원</span>
        </div>
        <div class="tabular-nums font-semibold">연결 매출 ${fmt(c.revenueKrw || 0)}원 · 지배기업 순이익 ${fmt(c.controllingNetIncomeKrw || 0)}원 · 연결 자산 ${fmt(c.totalAssetsKrw || 0)}원</div>
      </div>`;
    } else {
      const s = res.separate || {};
      banner.innerHTML = `<div class="flex flex-wrap items-center justify-between gap-2">
        <div><strong>별도(개별) 기준</strong> <span class="ml-2 text-[var(--muted-foreground)]">${escHtml(s.name || 'HQ')} 단독 실적 (등록 종속기업 ${res.subsidiaryCount}개사 제외)</span></div>
        <div class="tabular-nums font-medium">별도 매출 ${fmt(s.revenueKrw || 0)}원 · 별도 순이익 ${fmt(s.netIncomeKrw || 0)}원</div>
      </div>`;
    }
  } catch {
    banner.classList.add('hidden');
  }
}

function setDartScope(scope: 'CONSOLIDATED' | 'SEPARATE'): void {
  dartScope = scope;
  document.querySelectorAll<HTMLElement>('.dart-scope').forEach((b) => {
    const on = b.id === 'dscope-' + scope;
    b.style.background = on ? 'var(--primary)' : 'transparent';
    b.style.color = on ? 'var(--primary-foreground)' : 'var(--muted-foreground)';
  });
  renderDashboard(false);
  void refreshConsolidationBanner();
}

function dartLastDataMonth(): number {
  let last = -1;
  ledgerRows.forEach((r) => {
    if (!isPostedRow(r) || !rowInYear(r, dashYear)) return;
    const m = Number(String(r.date).slice(5, 7)) - 1;
    if (m >= 0 && m <= 11 && m > last) last = m;
  });
  return last < 0 ? 11 : last;
}

function syncDartPeriodControls(): void {
  const opts = getPeriodOptions(dashYear)[dartPeriodType];
  if (!opts.some((o) => o.val === dartPeriodKey)) {
    // 단위를 바꾸면 원장 마지막 달이 들어 있는 기간을 기본으로 고른다
    const lastM = dartLastDataMonth();
    dartPeriodKey = (opts.find((o) => o.months.includes(lastM)) || opts[opts.length - 1]).val;
  }
  document.querySelectorAll<HTMLElement>('.dart-ptype').forEach((b) => {
    const on = b.id === 'dptype-' + dartPeriodType;
    b.style.background = on ? 'var(--primary)' : 'transparent';
    b.style.color = on ? 'var(--primary-foreground)' : 'var(--muted-foreground)';
  });
  const sel = document.getElementById('dart-period-key') as HTMLSelectElement | null;
  if (sel) {
    sel.innerHTML = opts.map((o) => `<option value="${o.val}" ${o.val === dartPeriodKey ? 'selected' : ''}>${o.label}</option>`).join('');
    sel.classList.toggle('hidden', opts.length <= 1);
  }
}

function getReportPeriodStats() {
  const opts = getPeriodOptions(dashYear)[dartPeriodType];
  const chosen = opts.find((o) => o.val === dartPeriodKey) || opts[opts.length - 1];
  return getSelectedPeriodStats({ chosen, type: dartPeriodType });
}

function setDartPeriodType(type: 'MONTH' | 'QUARTER' | 'HALF' | 'YEAR'): void {
  if (dartPeriodType !== type) dartPeriodKey = '';
  dartPeriodType = type;
  syncDartPeriodControls();
  renderDartStatements();
  if (kpiDrawerFromReport && activeKpiDrawer) renderKpiDrawerContent(activeKpiDrawer);
}

function setDartPeriodKey(val: string): void {
  dartPeriodKey = val;
  renderDartStatements();
  if (kpiDrawerFromReport && activeKpiDrawer) renderKpiDrawerContent(activeKpiDrawer);
}

function setDartTab(tab: string): void {
  dartTab = tab;
  document.querySelectorAll<HTMLElement>('.dart-tab').forEach((b) => {
    const on = b.id === 'dtab-' + tab;
    b.style.background = on ? 'var(--primary)' : 'var(--card)';
    b.style.color = on ? 'var(--primary-foreground)' : 'var(--muted-foreground)';
    b.style.border = on ? '1px solid transparent' : '1px solid var(--border)';
  });
  renderDashboard(false);
}

function polarToCartesian(cx: number, cy: number, r: number, angleDeg: number) {
  const rad = (angleDeg * Math.PI) / 180;
  return { x: cx + r * Math.cos(rad), y: cy + r * Math.sin(rad) };
}

function describeArc(cx: number, cy: number, r: number, startDeg: number, endDeg: number): string {
  const s = polarToCartesian(cx, cy, r, startDeg);
  const e = polarToCartesian(cx, cy, r, endDeg);
  const large = Math.abs(endDeg - startDeg) > 180 ? 1 : 0;
  return `M ${s.x.toFixed(2)} ${s.y.toFixed(2)} A ${r} ${r} 0 ${large} 1 ${e.x.toFixed(2)} ${e.y.toFixed(2)}`;
}

function buildDialCard(cfg: {
  title: string;
  meta?: string;
  metaHtml?: string;
  extraHtml?: string;
  valueText: string;
  subText: string;
  ratio: number;
  zones: Array<{ from: number; to: number; color: string }>;
  accentColor: string;
  tipTitle: string;
  tipBody: string;
  onClickExpr?: string;
  animate?: boolean;
  delayMs?: number;
  countTarget?: number;
  countDecimals?: number;
  countSuffix?: string;
}): string {
  const clamped = Math.max(0, Math.min(1, cfg.ratio));
  const startDeg = 160;
  const sweep = 220;
  const needleDeg = startDeg + sweep * clamped;
  const targetRot = sweep * clamped;
  const doAnim = cfg.animate !== false && !prefersReducedMotion();
  const delayMs = Math.max(0, cfg.delayMs || 0);
  const cx = 110, cy = 96, r = 68;
  const ticks = [0, 0.25, 0.5, 0.75, 1]
    .map((t) => {
      const deg = startDeg + sweep * t;
      const p1 = polarToCartesian(cx, cy, r + 6, deg);
      const p2 = polarToCartesian(cx, cy, r + 11, deg);
      return `<line x1="${p1.x.toFixed(1)}" y1="${p1.y.toFixed(1)}" x2="${p2.x.toFixed(1)}" y2="${p2.y.toFixed(1)}" stroke="var(--muted-foreground)" stroke-opacity="0.55" stroke-width="1.5" stroke-linecap="round" />`;
    })
    .join('');
  const zoneArcs = cfg.zones
    .map((z) => `<path d="${describeArc(cx, cy, r, startDeg + sweep * z.from, startDeg + sweep * z.to)}" fill="none" stroke="${z.color}" stroke-opacity="0.24" stroke-width="11" stroke-linecap="butt" />`)
    .join('');
  const arcLen = Math.max(1, (Math.PI * r * targetRot) / 180);
  const activeArc =
    clamped > 0.01
      ? `<path class="dash-dial-arc" d="${describeArc(cx, cy, r, startDeg, needleDeg)}" fill="none" stroke="${cfg.accentColor}" stroke-width="11" stroke-linecap="round"${
          doAnim
            ? ` stroke-dasharray="${arcLen.toFixed(2)}" stroke-dashoffset="${arcLen.toFixed(2)}" style="transition-delay:${delayMs}ms"`
            : ''
        } />`
      : '';
  const zeroTipPt = polarToCartesian(cx, cy, r - 12, startDeg);
  const zeroTailPt = polarToCartesian(cx, cy, 12, startDeg + 180);
  const clickAttr = cfg.onClickExpr
    ? ` onclick="if(!event.target.closest('button,input,form')){${cfg.onClickExpr}}"`
    : '';
  const hasCount = typeof cfg.countTarget === 'number' && Number.isFinite(cfg.countTarget);
  const valAttrs = hasCount
    ? ` data-count-target="${cfg.countTarget}" data-count-decimals="${cfg.countDecimals ?? 1}" data-count-suffix="${cfg.countSuffix ?? '%'}" data-count-delay="${delayMs}"`
    : '';

  return `
    <div${clickAttr} class="p-4 rounded-xl bg-[var(--card)] border border-[var(--border)] ${cfg.onClickExpr ? 'hover:border-[var(--primary)] cursor-pointer transition-colors' : ''} flex flex-col items-center justify-between gap-2" data-tip-title="${cfg.tipTitle}" data-tip="${cfg.tipBody}">
      <div class="w-full flex items-center justify-between gap-2 text-xs">
        <span class="font-semibold">${cfg.title}</span>
        ${cfg.metaHtml || `<span class="text-[var(--muted-foreground)] tabular-nums">${cfg.meta || ''}</span>`}
      </div>
      ${cfg.extraHtml || ''}
      <svg viewBox="0 0 220 138" class="w-full max-w-[220px] h-auto overflow-visible" aria-label="${cfg.title} 계기판">
        <path d="${describeArc(cx, cy, r, startDeg, startDeg + sweep)}" fill="none" stroke="var(--content)" stroke-width="11" stroke-linecap="round" />
        ${zoneArcs}${activeArc}${ticks}
        <g class="dash-dial-needle" data-target-rot="${targetRot.toFixed(2)}" style="transform-origin: ${cx}px ${cy}px; transform: rotate(${doAnim ? 0 : targetRot.toFixed(2)}deg); transition-delay: ${delayMs}ms;">
          <line x1="${zeroTailPt.x.toFixed(1)}" y1="${zeroTailPt.y.toFixed(1)}" x2="${zeroTipPt.x.toFixed(1)}" y2="${zeroTipPt.y.toFixed(1)}" stroke="var(--foreground)" stroke-width="2.5" stroke-linecap="round" />
        </g>
        <circle cx="${cx}" cy="${cy}" r="5" fill="var(--foreground)" />
        <circle cx="${cx}" cy="${cy}" r="2" fill="var(--card)" />
        <text x="${cx}" y="${cy + 26}" text-anchor="middle" font-size="16" font-weight="600" fill="var(--foreground)" class="tabular-nums dash-dial-val"${valAttrs}>${cfg.valueText}</text>
        <text x="${cx}" y="${cy + 42}" text-anchor="middle" font-size="12" fill="var(--muted-foreground)">${cfg.subText}</text>
      </svg>
    </div>`;
}

const DEFAULT_DASHBOARD_GAUGES = ['op_margin', 'corp_tax_200m', 'ent_limit'];

const DASHBOARD_GAUGES: Array<{ id: string; label: string; desc: string }> = [
  { id: 'op_margin', label: '영업이익률 계기판', desc: '목표 영업이익률 대비 실적' },
  { id: 'corp_tax_200m', label: '과세표준 세율 구간', desc: '법인 2억(2026년 10%·20%) / 개인 8,800만' },
  { id: 'ent_limit', label: '접대비 한도 소진율', desc: '중소·일반 매출 한도 대비 사용률' },
  { id: 'car_limit', label: '업무용 승용차 한도', desc: '보유 대수·운행일지 기준 한도율' },
  { id: 'gross_margin', label: '매출총이익률', desc: '(매출 − 매출원가) ÷ 매출액' },
  { id: 'labor_ratio', label: '매출 대비 인건비율', desc: '급여·4대보험·복리후생 비중' },
  { id: 'vat_deduct_rate', label: '매입 부가세 공제율', desc: '적격증빙 매입세액 공제 비중' },
  { id: 'debt_ratio', label: '부채비율 (재무안정성)', desc: '부채총계 ÷ 자본총계 (200% 이하)' },
  { id: 'effective_tax_rate', label: '실효세율 (절세율)', desc: '세액공제 반영 후 실질 세금 비율' }
];

let selectedDashboardGauges: string[] = [...DEFAULT_DASHBOARD_GAUGES];

function getGaugeStorageKey(): string {
  const email = String(currentUser?.email || 'default').trim().toLowerCase();
  return `jeolsemiein_gauges_${email}`;
}

function loadUserSelectedGauges(): void {
  const validIds = new Set(DASHBOARD_GAUGES.map((g) => g.id));
  try {
    const raw = localStorage.getItem(getGaugeStorageKey());
    if (raw) {
      const parsed = JSON.parse(raw);
      if (Array.isArray(parsed)) {
        selectedDashboardGauges = parsed.filter((id) => validIds.has(id));
        renderGaugeSettingsPanel();
        return;
      }
    }
  } catch {
    // Fallback to defaults
  }
  selectedDashboardGauges = [...DEFAULT_DASHBOARD_GAUGES];
  renderGaugeSettingsPanel();
}

function saveUserSelectedGauges(ids: string[]): void {
  const validIds = new Set(DASHBOARD_GAUGES.map((g) => g.id));
  selectedDashboardGauges = DASHBOARD_GAUGES.map((g) => g.id).filter((id) => validIds.has(id) && ids.includes(id));
  try {
    localStorage.setItem(getGaugeStorageKey(), JSON.stringify(selectedDashboardGauges));
  } catch {
    // Ignore storage error
  }
  renderGaugeSettingsPanel();
  renderDashboard();
}

function toggleDashboardGauge(id: string): void {
  const exists = selectedDashboardGauges.includes(id);
  const next = exists ? selectedDashboardGauges.filter((g) => g !== id) : [...selectedDashboardGauges, id];
  saveUserSelectedGauges(next);
}

function setDashboardGaugePreset(preset: 'ALL' | 'DEFAULT'): void {
  const next = preset === 'ALL' ? DASHBOARD_GAUGES.map((g) => g.id) : [...DEFAULT_DASHBOARD_GAUGES];
  saveUserSelectedGauges(next);
  showToast(preset === 'ALL' ? '전체 9개 게이지가 대시보드에 표시됩니다' : '기본 3개 게이지로 초기화되었습니다');
}

function renderGaugeSettingsPanel(): void {
  const wrap = document.getElementById('cfg-gauge-list');
  const cntEl = document.getElementById('cfg-gauge-count');
  if (cntEl) cntEl.textContent = `${selectedDashboardGauges.length} / ${DASHBOARD_GAUGES.length}`;
  if (!wrap) return;
  wrap.innerHTML = DASHBOARD_GAUGES.map((g) => {
    const checked = selectedDashboardGauges.includes(g.id);
    return `
      <label class="p-2.5 rounded-lg border cursor-pointer flex items-start gap-2 transition-colors ${
        checked ? 'bg-[var(--primary)]/10 border-[var(--primary)]/40' : 'bg-[var(--content)] border-[var(--card-border)] hover:border-[var(--primary)]/30'
      }">
        <input type="checkbox" ${checked ? 'checked' : ''} onchange="toggleDashboardGauge('${g.id}')" class="mt-0.5 accent-[var(--primary)] cursor-pointer" />
        <div class="min-w-0 leading-tight">
          <div class="font-medium text-[var(--foreground)] truncate">${escHtml(g.label)}</div>
          <div class="text-[11px] text-[var(--muted-foreground)] mt-0.5 truncate">${escHtml(g.desc)}</div>
        </div>
      </label>`;
  }).join('');
}

function toggleMarginTargetEditor(force?: boolean): void {
  const box = document.getElementById('margin-target-editor');
  if (!box) return;
  const show = typeof force === 'boolean' ? force : box.classList.contains('hidden');
  box.classList.toggle('hidden', !show);
  if (show) {
    const inp = document.getElementById('dial-target-margin-input') as HTMLInputElement | null;
    if (inp) {
      inp.value = String(companyProfile.targetOpMarginPct);
      inp.focus();
      inp.select();
    }
  }
}

async function applyDialTargetMargin(e: Event): Promise<void> {
  e.preventDefault();
  const inp = document.getElementById('dial-target-margin-input') as HTMLInputElement | null;
  const v = Number(inp ? inp.value : 15);
  if (!isNaN(v) && v >= 1 && v <= 80) {
    companyProfile.targetOpMarginPct = Math.round(v * 10) / 10;
    const cfg = document.getElementById('cfg-target-margin') as HTMLInputElement | null;
    if (cfg) cfg.value = String(companyProfile.targetOpMarginPct);
    await apiPut('/api/company', { targetOpMarginPct: companyProfile.targetOpMarginPct }).catch(() => {});
    renderDashboard();
    showToast(`목표 영업이익률이 ${companyProfile.targetOpMarginPct.toFixed(1)}%로 변경되었습니다`);
  }
}

function renderDashboardDials(
  stats: any,
  taxSum: any,
  opMarginPct = 15.9,
  animate = true,
  animToken = dashAnimToken
): void {
  const wrap = document.getElementById('dashboard-dials');
  if (!wrap) return;
  if (selectedDashboardGauges.length === 0) {
    wrap.classList.add('hidden');
    wrap.innerHTML = '';
    return;
  }
  wrap.classList.remove('hidden');

  const doAnim = animate && !prefersReducedMotion();
  const { taxable, entUsed, entLimit, carUsed, carEvalUsed, carLimit, carDisallowed, finalTaxTotal } = taxSum;
  const isIndiv = companyProfile.bizType === 'INDIVIDUAL';
  const bracketLimit = isIndiv ? 88000000 : 200000000;
  const isLowTax = taxable <= bracketLimit;
  const taxBaseManNum = Math.round(taxable / 10000);
  const taxBaseMan = taxBaseManNum.toLocaleString('ko-KR');
  const rev = stats ? Number(stats.revenue) || 0 : 0;
  const revEok = (rev / 100000000).toFixed(2);
  const targetMargin = Math.max(1, Number(companyProfile.targetOpMarginPct) || 15);
  const marginRatio = opMarginPct / (targetMargin * 1.6);
  const entRatio = entLimit > 0 ? entUsed / entLimit : 0;
  const carRatio = carLimit > 0 ? carEvalUsed / carLimit : carUsed > 0 ? 1 : 0;

  const grossProfit = rev - (Number(stats?.cogs) || 0);
  const grossMarginPct = rev > 0 ? (grossProfit / rev) * 100 : 0;
  const laborAmt = Number(stats?.labor) || 0;
  const laborPct = rev > 0 ? (laborAmt / rev) * 100 : 0;

  const expVatTotal = (stats?.periodRows || [])
    .filter((r: any) => r.type !== '매출')
    .reduce((s: number, r: any) => s + (Number(r.vat) || 0), 0);
  const vatDeductPct = expVatTotal > 0 ? ((Number(stats?.vatIn) || 0) / expVatTotal) * 100 : 100;

  const totalLiab = Number(lastStatementMetrics.totalLiab) || 0;
  const totalEquity = Number(lastStatementMetrics.totalEquity) || 0;
  const debtPct = totalEquity > 0 ? (totalLiab / totalEquity) * 100 : 0;
  const effTaxPct = stats?.opProfit > 0 ? (finalTaxTotal / stats.opProfit) * 100 : 0;

  const builders: Record<string, (idx: number) => string> = {
    op_margin: (idx) =>
      buildDialCard({
        title: '영업이익률 계기판',
        metaHtml: `<button type="button" onclick="event.stopPropagation(); toggleMarginTargetEditor()" class="px-2 py-0.5 rounded bg-[var(--content)] border border-[var(--border)] hover:border-[var(--primary)] text-[var(--primary)] font-medium tabular-nums inline-flex items-center gap-1 focus-ring">목표 ${targetMargin.toFixed(1)}% ✎</button>`,
        extraHtml: `
          <form id="margin-target-editor" onsubmit="applyDialTargetMargin(event)" class="hidden w-full p-2 rounded-lg bg-[var(--content)] border border-[var(--border)] flex items-center justify-between gap-2 text-xs">
            <span class="text-[var(--muted-foreground)] shrink-0">목표율(%)</span>
            <input id="dial-target-margin-input" type="number" min="1" max="80" step="0.5" value="${targetMargin}" class="w-20 px-2 py-1 rounded bg-[var(--card)] border border-[var(--border)] tabular-nums text-right" />
            <button type="submit" class="btn-primary px-2.5 py-1 rounded font-medium shrink-0">적용</button>
          </form>`,
        valueText: `${opMarginPct.toFixed(1)}%`,
        subText: `매출 ${revEok}억원 · ${opMarginPct >= targetMargin ? '목표 초과' : '목표 미달'}`,
        ratio: marginRatio,
        zones: [{ from: 0, to: 0.4, color: 'var(--error)' }, { from: 0.4, to: 0.65, color: 'var(--warning)' }, { from: 0.65, to: 1, color: 'var(--success)' }],
        accentColor: opMarginPct >= targetMargin ? 'var(--success)' : 'var(--warning)',
        tipTitle: '영업이익률 계기판',
        tipBody: `영업이익 ÷ 매출액 × 100 비율을 목표 영업이익률(${targetMargin.toFixed(1)}%)과 비교합니다.`,
        onClickExpr: "openKpiDrawer('OP_PROFIT')",
        animate: doAnim,
        delayMs: idx * 65,
        countTarget: opMarginPct,
        countDecimals: 1,
        countSuffix: '%'
      }),
    corp_tax_200m: (idx) =>
      buildDialCard({
        title: isIndiv ? '종소세 8,800만 구간' : '법인세 2억원 구간',
        meta: `${isIndiv ? '개인 24%' : `${Math.round(corpTaxRates()[0] * 100)}%`} vs ${isIndiv ? '35%' : `${Math.round(corpTaxRates()[1] * 100)}%`}`,
        valueText: `${taxBaseMan}만`,
        subText: isLowTax ? '저율 구간 안정' : '상위 세율 구간',
        ratio: taxable / (bracketLimit * 1.4),
        zones: [{ from: 0, to: 0.71, color: 'var(--success)' }, { from: 0.71, to: 1, color: 'var(--warning)' }],
        accentColor: isLowTax ? 'var(--primary)' : 'var(--warning)',
        tipTitle: '과세표준 구간 게이지',
        tipBody: isIndiv ? '종합소득 과세표준 8,800만원 기준 게이지입니다.' : '법인세 과세표준 2억원 기준 게이지입니다.',
        onClickExpr: "openKpiDrawer('NET_PROFIT')",
        animate: doAnim,
        delayMs: idx * 65,
        countTarget: taxBaseManNum,
        countDecimals: 0,
        countSuffix: '만'
      }),
    ent_limit: (idx) =>
      buildDialCard({
        title: '접대비 한도 소진율',
        meta: `${companyProfile.isSme ? '중소' : '일반'} · 한도 ${Math.round(entLimit / 10000).toLocaleString('ko-KR')}만`,
        valueText: `${(entRatio * 100).toFixed(1)}%`,
        subText: `사용 ${Math.round(entUsed / 10000).toLocaleString('ko-KR')}만 / ${Math.round(entLimit / 10000).toLocaleString('ko-KR')}만`,
        ratio: entRatio,
        zones: [{ from: 0, to: 0.65, color: 'var(--success)' }, { from: 0.65, to: 0.85, color: 'var(--warning)' }, { from: 0.85, to: 1, color: 'var(--error)' }],
        accentColor: entRatio > 0.85 ? 'var(--error)' : 'var(--primary)',
        tipTitle: '접대비 손금한도 소진율',
        tipBody: `${companyProfile.isSme ? '중소기업 기본 3,600만원' : '일반기업 기본 1,200만원'} + 매출 구간 추가한도 대비 실제 사용률입니다.`,
        onClickExpr: "openKpiDrawer('TAX_LIMITS')",
        animate: doAnim,
        delayMs: idx * 65,
        countTarget: entRatio * 100,
        countDecimals: 1,
        countSuffix: '%'
      }),
    car_limit: (idx) =>
      buildDialCard({
        title: '업무용 승용차 한도',
        meta: `${companyProfile.vehicleCount}대 · 한도 ${Math.round(carLimit / 10000).toLocaleString('ko-KR')}만`,
        valueText: `${(carRatio * 100).toFixed(1)}%`,
        subText: `${companyProfile.vehicleLogWritten ? '감가상당 ' : '사용 '}${Math.round(carEvalUsed / 10000).toLocaleString('ko-KR')}만 · ${carDisallowed > 0 ? '한도 초과' : '한도 이내'}`,
        ratio: Math.min(1.2, carRatio) / 1.2,
        zones: [{ from: 0, to: 0.7, color: 'var(--success)' }, { from: 0.7, to: 0.83, color: 'var(--warning)' }, { from: 0.83, to: 1, color: 'var(--error)' }],
        accentColor: carDisallowed > 0 ? 'var(--error)' : 'var(--primary)',
        tipTitle: '업무용 승용차 손금한도 소진율',
        tipBody: companyProfile.vehicleLogWritten
          ? '운행기록부 작성 기준 렌트 감가상각 상당액(70%)과 대당 연 800만 원 한도 대비 집행 비율입니다.'
          : '운행기록부 미작성 시 대당 연 1,500만 원 한도 대비 차량유지·렌트비 집행 비율입니다.',
        onClickExpr: "openTaxCheckDrawer('VEHICLE')",
        animate: doAnim,
        delayMs: idx * 65,
        countTarget: carRatio * 100,
        countDecimals: 1,
        countSuffix: '%'
      }),
    gross_margin: (idx) =>
      buildDialCard({
        title: '매출총이익률',
        meta: `원가 ${Math.round((Number(stats?.cogs) || 0) / 10000).toLocaleString('ko-KR')}만`,
        valueText: `${grossMarginPct.toFixed(1)}%`,
        subText: `총이익 ${Math.round(grossProfit / 10000).toLocaleString('ko-KR')}만원`,
        ratio: grossMarginPct / 100,
        zones: [{ from: 0, to: 0.3, color: 'var(--error)' }, { from: 0.3, to: 0.55, color: 'var(--warning)' }, { from: 0.55, to: 1, color: 'var(--success)' }],
        accentColor: grossMarginPct >= 40 ? 'var(--success)' : 'var(--primary)',
        tipTitle: '매출총이익률',
        tipBody: '(매출액 − 매출원가) ÷ 매출액 × 100으로 직접 원가 효율을 점검합니다.',
        onClickExpr: "openStatementItemDrawer('GROSS')",
        animate: doAnim,
        delayMs: idx * 65,
        countTarget: grossMarginPct,
        countDecimals: 1,
        countSuffix: '%'
      }),
    labor_ratio: (idx) =>
      buildDialCard({
        title: '매출 대비 인건비율',
        meta: `인건비 ${Math.round(laborAmt / 10000).toLocaleString('ko-KR')}만`,
        valueText: `${laborPct.toFixed(1)}%`,
        subText: laborPct <= 35 ? '적정 인건비 비중' : laborPct <= 50 ? '보통 수준' : '고정비 주의',
        ratio: Math.min(80, laborPct) / 80,
        zones: [{ from: 0, to: 0.45, color: 'var(--success)' }, { from: 0.45, to: 0.7, color: 'var(--warning)' }, { from: 0.7, to: 1, color: 'var(--error)' }],
        accentColor: laborPct > 50 ? 'var(--warning)' : 'var(--primary)',
        tipTitle: '매출 대비 인건비율',
        tipBody: '인건비·4대보험·복리후생비 ÷ 매출액 × 100 비율입니다.',
        onClickExpr: "openStatementItemDrawer('LABOR')",
        animate: doAnim,
        delayMs: idx * 65,
        countTarget: laborPct,
        countDecimals: 1,
        countSuffix: '%'
      }),
    vat_deduct_rate: (idx) =>
      buildDialCard({
        title: '매입 부가세 공제율',
        meta: `공제 ${Math.round((Number(stats?.vatIn) || 0) / 10000).toLocaleString('ko-KR')}만`,
        valueText: `${vatDeductPct.toFixed(1)}%`,
        subText: `매입세액 총 ${Math.round(expVatTotal / 10000).toLocaleString('ko-KR')}만`,
        ratio: vatDeductPct / 100,
        zones: [{ from: 0, to: 0.5, color: 'var(--error)' }, { from: 0.5, to: 0.8, color: 'var(--warning)' }, { from: 0.8, to: 1, color: 'var(--success)' }],
        accentColor: vatDeductPct >= 80 ? 'var(--success)' : 'var(--warning)',
        tipTitle: '매입 부가세 공제율',
        tipBody: '총 매입 부가세 중 적격증빙(세금계산서·법인카드 등)으로 공제받는 비율입니다.',
        onClickExpr: "openKpiDrawer('VAT')",
        animate: doAnim,
        delayMs: idx * 65,
        countTarget: vatDeductPct,
        countDecimals: 1,
        countSuffix: '%'
      }),
    debt_ratio: (idx) =>
      buildDialCard({
        title: '부채비율 (재무안정)',
        meta: '안정 기준 200%↓',
        valueText: `${debtPct.toFixed(1)}%`,
        subText: debtPct <= 100 ? '매우 안정' : debtPct <= 200 ? '양호 구간' : '재무 레버리지 주의',
        ratio: Math.min(250, debtPct) / 250,
        zones: [{ from: 0, to: 0.4, color: 'var(--success)' }, { from: 0.4, to: 0.8, color: 'var(--warning)' }, { from: 0.8, to: 1, color: 'var(--error)' }],
        accentColor: debtPct <= 200 ? 'var(--primary)' : 'var(--error)',
        tipTitle: '부채비율 (부채 ÷ 자본)',
        tipBody: '부채총계 ÷ 자본총계 × 100 비율로 재무 건전성을 점검합니다.',
        onClickExpr: "openStatementItemDrawer('DEBT_RATIO')",
        animate: doAnim,
        delayMs: idx * 65,
        countTarget: debtPct,
        countDecimals: 1,
        countSuffix: '%'
      }),
    effective_tax_rate: (idx) =>
      buildDialCard({
        title: '실효세율 (세금부담)',
        meta: `예상세액 ${Math.round(finalTaxTotal / 10000).toLocaleString('ko-KR')}만`,
        valueText: `${effTaxPct.toFixed(1)}%`,
        subText: effTaxPct <= 10 ? '절세·공제 우수' : '세율 최적화 점검',
        ratio: Math.min(35, effTaxPct) / 35,
        zones: [{ from: 0, to: 0.35, color: 'var(--success)' }, { from: 0.35, to: 0.65, color: 'var(--warning)' }, { from: 0.65, to: 1, color: 'var(--error)' }],
        accentColor: effTaxPct <= 12 ? 'var(--success)' : 'var(--primary)',
        tipTitle: '실효세율',
        tipBody: '최종 납부세액(지방소득세 포함) ÷ 영업이익 × 100으로 실질 세부담률을 표시합니다.',
        onClickExpr: "openKpiDrawer('NET_PROFIT')",
        animate: doAnim,
        delayMs: idx * 65,
        countTarget: effTaxPct,
        countDecimals: 1,
        countSuffix: '%'
      })
  };

  let idxCounter = 0;
  wrap.innerHTML = selectedDashboardGauges
    .map((id) => (builders[id] ? builders[id](idxCounter++) : ''))
    .filter(Boolean)
    .join('');

  if (doAnim) {
    wrap.querySelectorAll<SVGTextElement>('.dash-dial-val[data-count-target]').forEach((valEl) => {
      const tgt = Number(valEl.getAttribute('data-count-target') || '0');
      const dec = Number(valEl.getAttribute('data-count-decimals') || '1');
      const sfx = valEl.getAttribute('data-count-suffix') || '%';
      const dly = Number(valEl.getAttribute('data-count-delay') || '0');
      animateCountValue(
        valEl,
        tgt,
        (v) => (dec === 0 ? `${Math.round(v).toLocaleString('ko-KR')}${sfx}` : `${v.toFixed(dec)}${sfx}`),
        880,
        dly
      );
    });
    requestAnimationFrame(() => {
      requestAnimationFrame(() => {
        if (animToken !== dashAnimToken) return;
        wrap.querySelectorAll<HTMLElement>('.dash-dial-needle[data-target-rot]').forEach((needle) => {
          const rot = needle.getAttribute('data-target-rot') || '0';
          needle.style.transform = `rotate(${rot}deg)`;
        });
        wrap.querySelectorAll<SVGPathElement>('.dash-dial-arc[stroke-dashoffset]').forEach((arc) => {
          arc.style.strokeDashoffset = '0';
        });
      });
    });
  }
}

function drawMonthlyChart(animate = true, animToken = dashAnimToken): void {
  const mTotals = getMonthlyTotals();
  const W = 720, H = 280, padL = 36, padB = 30, padT = 18, padR = 12;
  const plotW = W - padL - padR, plotH = H - padT - padB;
  const baseY = padT + plotH;
  const maxVal = Math.max(160, ...mTotals.map((d) => Math.ceil(Math.max(d.rev, d.cost) / 40) * 40));
  const step = plotW / mTotals.length;
  const doAnim = animate && !prefersReducedMotion();

  let svg = `<svg viewBox="0 0 ${W} ${H}" class="w-full min-w-[440px] h-auto">`;
  [0, 0.25, 0.5, 0.75, 1]
    .map((r) => Math.round(maxVal * r))
    .forEach((v) => {
      const y = padT + plotH - (v / maxVal) * plotH;
      svg += `<line x1="${padL}" y1="${y}" x2="${W - padR}" y2="${y}" stroke="var(--card-border)" stroke-dasharray="3,3" />`;
      svg += `<text x="${padL - 8}" y="${y + 4}" text-anchor="end" font-size="12" fill="var(--muted-foreground)">${v}</text>`;
    });

  const pts: string[] = [];
  const activeMonths = getSelectedPeriodStats().months;
  mTotals.forEach((d, i) => {
    const x0 = padL + i * step + step * 0.16;
    const bw = step * 0.28;
    const hRev = Math.max(0, (d.rev / maxVal) * plotH);
    const hCost = Math.max(0, (d.cost / maxVal) * plotH);
    const prof = d.rev - d.cost;
    const rawYProf = padT + plotH - (prof / maxVal) * plotH;
    const yProf = Math.max(padT + 4, Math.min(padT + plotH - 2, rawYProf));
    const isSel = activeMonths.includes(i);
    pts.push(`${x0 + bw},${yProf}`);

    const cxRev = (x0 + bw / 2).toFixed(1);
    const cxCost = (x0 + bw + 3 + bw / 2).toFixed(1);
    svg += `<rect class="dash-chart-bar" x="${x0}" y="${padT + plotH - hRev}" width="${bw}" height="${hRev}" rx="3" fill="var(--chart-1)" opacity="${isSel ? '0.92' : '0.28'}" style="transform-origin:${cxRev}px ${baseY}px; transform:scaleY(${doAnim ? 0 : 1}); transition-delay:${i * 38}ms;" />`;
    svg += `<rect class="dash-chart-bar" x="${x0 + bw + 3}" y="${padT + plotH - hCost}" width="${bw}" height="${hCost}" rx="3" fill="var(--chart-2)" opacity="${isSel ? '0.82' : '0.25'}" style="transform-origin:${cxCost}px ${baseY}px; transform:scaleY(${doAnim ? 0 : 1}); transition-delay:${i * 38 + 25}ms;" />`;
    svg += `<rect x="${padL + i * step}" y="${padT}" width="${step}" height="${plotH}" fill="transparent" class="cursor-pointer" onmousemove="showChartTip(event, ${i})" onmouseleave="hideChartTip()" />`;
    svg += `<text x="${x0 + bw}" y="${H - 8}" text-anchor="middle" font-size="12" fill="var(--muted-foreground)">${d.m}</text>`;
  });

  svg += `<polyline class="dash-chart-line" fill="none" stroke="var(--chart-3)" stroke-width="2.5" points="${pts.join(' ')}" pointer-events="none" />`;
  pts.forEach((p, idx) => {
    const [cx, cy] = p.split(',');
    svg += `<circle class="dash-chart-dot" cx="${cx}" cy="${cy}" r="3.5" fill="var(--chart-3)" pointer-events="none" style="transform-origin:${cx}px ${cy}px; opacity:${doAnim ? 0 : 1}; transform:scale(${doAnim ? 0 : 1}); transition-delay:${180 + idx * 32}ms;" />`;
  });
  svg += `</svg>`;

  const wrap = document.getElementById('dashboard-svg-wrap');
  if (!wrap) return;
  wrap.innerHTML = svg;

  if (doAnim) {
    const line = wrap.querySelector<SVGGeometryElement>('.dash-chart-line');
    if (line && typeof line.getTotalLength === 'function') {
      const len = line.getTotalLength();
      line.style.strokeDasharray = `${len}`;
      line.style.strokeDashoffset = `${len}`;
    }
    requestAnimationFrame(() => {
      requestAnimationFrame(() => {
        if (animToken !== dashAnimToken) return;
        wrap.querySelectorAll<HTMLElement>('.dash-chart-bar').forEach((bar) => {
          bar.style.transform = 'scaleY(1)';
        });
        if (line) line.style.strokeDashoffset = '0';
        wrap.querySelectorAll<HTMLElement>('.dash-chart-dot').forEach((dot) => {
          dot.style.opacity = '1';
          dot.style.transform = 'scale(1)';
        });
      });
    });
  }
}

const chartTip = document.getElementById('chart-tooltip')!;
function showChartTip(e: MouseEvent, idx: number): void {
  const d = getMonthlyTotals()[idx];
  chartTip.innerHTML = `<div class="font-semibold mb-1">${d.m} 실적 (백만원)</div>
    <div>매출: <strong>${d.rev}</strong> · 비용: <strong>${d.cost}</strong></div>
    <div style="color: var(--primary)">영업이익: <strong>${d.rev - d.cost >= 0 ? '+' : ''}${d.rev - d.cost}</strong></div>`;
  chartTip.classList.remove('hidden');
  chartTip.style.left = Math.min(window.innerWidth - 180, e.clientX + 12) + 'px';
  chartTip.style.top = e.clientY - 56 + 'px';
}
function hideChartTip(): void {
  chartTip.classList.add('hidden');
}

function renderDartStatements(_dashStats?: any, _dashTaxSum?: any): void {
  const wrap = document.getElementById('dart-table-wrap');
  if (!wrap) return;
  // 재무보고서는 대시보드와 별도로 고른 기간(월·분기·반기·기말)으로 집계한다.
  // 손익·현금흐름은 그 기간의 흐름, 재무상태표는 기간 말일 기준 잔액이다.
  syncDartPeriodControls();
  const stats = getReportPeriodStats();
  const taxSum = computeDashboardTaxSummary(stats);
  const startM = stats.months[0] || 0;
  const endM = startM + stats.monthsCount;
  const ytdBefore =
    startM > 0
      ? getSelectedPeriodStats({ chosen: { val: 'YTD_BEFORE', label: '', months: monthRange(0, startM) }, type: dartPeriodType, year: stats.year })
      : null;
  // 기간 시작 전까지(1월~직전 달) 누적 당기순이익: 기초 이익잉여금·기초 현금에 반영
  const niBefore = ytdBefore ? computeDashboardTaxSummary(ytdBefore).net : 0;
  const prevYear = String(Number(stats.year) - 1);
  const hasPrevActual = ledgerRows.some((r) => isPostedRow(r) && String(r?.date || '').startsWith(prevYear + '-'));
  const prevCompLabel = hasPrevActual ? `전기 동기 (${prevYear}년 실적)` : '전기 동기 (추정)';
  const begLabel = startM === 0 ? `전기말 (${prevYear}년)` : `${startM + 1}월 1일 기초`;
  const scopeName = dartScope === 'CONSOLIDATED' ? '연결' : '별도';
  const subCount = Number(consolidationStmtCache?.subsidiaryCount || 0);
  document.getElementById('dart-period-label')!.textContent =
    dartScope === 'CONSOLIDATED'
      ? (subCount > 0 ? `${stats.label} · 연결 기준 (종속기업 ${subCount}개사 합산·제거 반영)` : `${stats.label} · 연결 기준 (종속기업 미등록 시 별도 원장 동일)`)
      : `${stats.label} · 별도 기준`;
  {
    const unconf = ledgerRows.filter(
      (r) => !isPostedRow(r) && rowInYear(r, stats.year) && stats.months.includes(Number(String(r.date).slice(5, 7)) - 1)
    ).length;
    if (unconf > 0) document.getElementById('dart-period-label')!.textContent += ` · 미확정 전표 ${unconf}건 제외`;
  }

  const rev = stats.revenue;
  const cogs = stats.cogs;
  const gross = rev - cogs;
  const labor = stats.labor;
  const admin = stats.admin;
  const sales = stats.sales;
  const sga = stats.sga;
  const rent = stats.rent;
  const op = stats.opProfit;
  const nonOpNet =
    (Number(stats.nonOpLedger) || 0) +
    (Number(taxSum?.grantIncomeAdd) || 0) +
    (Number(taxSum?.voucherSaving) || 0) +
    (Number(taxSum?.nonTax) || 0);
  const ebt = op + nonOpNet;
  const taxInfo = taxSum?.taxInfo || calcEntityTaxBreakdown(Math.max(0, ebt));
  const tax = Number(taxSum?.finalTaxTotal) || 0;
  const ni = ebt - tax;
  const oci = 0;
  const totalComp = ni + oci;

  // 전기 동기: 전년도 원장이 있으면 같은 달 범위의 실적, 없으면 추정치
  let prevRev: number, prevCogs: number, prevLabor: number, prevAdmin: number, prevSales: number, prevRent: number, prevNonOpNet: number;
  let prevTaxOverride: number | null = null;
  if (hasPrevActual) {
    const ps = getSelectedPeriodStats({ chosen: { val: 'PREV', label: '', months: stats.months }, type: dartPeriodType, year: prevYear });
    prevRev = ps.revenue;
    prevCogs = ps.cogs;
    prevLabor = ps.labor;
    prevAdmin = ps.admin;
    prevSales = ps.sales;
    prevRent = ps.rent;
    prevNonOpNet = Number(ps.nonOpLedger) || 0;
    const cumOp = (m: number) =>
      m <= 0 ? 0 : getSelectedPeriodStats({ chosen: { val: 'PREV_YTD', label: '', months: monthRange(0, m) }, type: dartPeriodType, year: prevYear });
    const cumBase = (m: number) => {
      if (m <= 0) return 0;
      const st: any = cumOp(m);
      return st.opProfit + (Number(st.nonOpLedger) || 0);
    };
    const taxOn = (v: number) => calcEntityTaxBreakdown(Math.max(0, v), Number(prevYear)).total;
    prevTaxOverride = taxOn(cumBase(endM)) - taxOn(cumBase(startM));
  } else {
    prevRev = Math.round(rev * 0.87);
    prevCogs = Math.round(cogs * 0.89);
    prevLabor = Math.round(labor * 0.9);
    prevAdmin = Math.round(admin * 0.88);
    prevSales = Math.round(sales * 0.86);
    prevRent = Math.round(rent * 0.85);
    prevNonOpNet = Math.round(nonOpNet * 0.8);
  }
  const prevGross = prevRev - prevCogs;
  const prevSga = prevLabor + prevAdmin + prevSales + prevRent;
  const prevOp = prevGross - prevSga;
  const prevEbt = prevOp + prevNonOpNet;
  const prevTax = prevTaxOverride ?? calcEntityTaxBreakdown(Math.max(0, prevEbt), Number(prevYear)).total;
  const prevNi = prevEbt - prevTax;
  const prevOci = 0;
  const prevTotalComp = prevNi + prevOci;

  // 연초 현금에 기간 시작 전까지의 순이익·현금흐름을 더해 기간 기초 현금을 잡는다 (기말 = 기초 + 기간 순증감)
  const yearBeginCash = 185000000;
  const ANNUAL_NONCASH = 24000000;
  const ANNUAL_WC = -12000000;
  const ANNUAL_INV = -38000000;
  const ANNUAL_FIN = -15000000;
  const upTo = (annual: number, m: number) => Math.round(annual * (m / 12));
  const inPeriod = (annual: number) => upTo(annual, endM) - upTo(annual, startM);
  const beginCash =
    yearBeginCash + niBefore + upTo(ANNUAL_NONCASH, startM) + upTo(ANNUAL_WC, startM) + upTo(ANNUAL_INV, startM) + upTo(ANNUAL_FIN, startM);
  const nonCashAdd = inPeriod(ANNUAL_NONCASH);
  const wcDelta = inPeriod(ANNUAL_WC);
  const cfOp = ni + nonCashAdd + wcDelta;
  const cfInv = inPeriod(ANNUAL_INV);
  const cfFin = inPeriod(ANNUAL_FIN);
  const netCashFlow = cfOp + cfInv + cfFin;
  const endCash = beginCash + netCashFlow;

  const receivables = 162000000;
  const rawCurrAsset = endCash + receivables;
  const nonCurrAsset = 290000000;
  const capStock = 100000000;
  const capSurplus = 45000000;
  const prevRetained = 248000000; // 전기말 이익잉여금
  const beginRetained = prevRetained + niBefore; // 기간 기초 이익잉여금
  const endRetained = beginRetained + ni;
  const beginEq = capStock + capSurplus + beginRetained;
  const totalEquity = capStock + capSurplus + endRetained + oci;
  const assetGuard = Math.max(0, totalEquity - (rawCurrAsset + nonCurrAsset));
  const dispReceivables = receivables + assetGuard;
  const currAsset = rawCurrAsset + assetGuard;
  const totalAsset = currAsset + nonCurrAsset;
  const totalLiab = totalAsset - totalEquity;
  const currLiab = Math.round(totalLiab * 0.68);
  const nonCurrLiab = totalLiab - currLiab;

  const prevReceivables = Math.round(receivables * 0.86);
  const rawPrevCurrAsset = yearBeginCash + prevReceivables;
  const prevNonCurrAsset = Math.round(nonCurrAsset * 0.94);
  const prevEq = capStock + capSurplus + prevRetained;
  const prevAssetGuard = Math.max(0, prevEq - (rawPrevCurrAsset + prevNonCurrAsset));
  const dispPrevReceivables = prevReceivables + prevAssetGuard;
  const prevCurrAsset = rawPrevCurrAsset + prevAssetGuard;
  const prevAsset = prevCurrAsset + prevNonCurrAsset;
  const prevLiab = prevAsset - prevEq;
  const prevCurrLiab = Math.round(prevLiab * 0.68);
  const prevNonCurrLiab = prevLiab - prevCurrLiab;

  const prevCfNonCash = Math.round(nonCashAdd * 0.88);
  const prevCfWc = Math.round(wcDelta * 0.75);
  const prevCfOp = prevNi + prevCfNonCash + prevCfWc;
  const prevCfInv = Math.round(cfInv * 0.9);
  const prevCfFin = Math.round(cfFin * 0.8);
  const prevNetCash = prevCfOp + prevCfInv + prevCfFin;
  const prevBeginCash = beginCash - prevNetCash;
  const prevEndCash = prevBeginCash + prevNetCash;

  const isBalanced =
    totalAsset === totalLiab + totalEquity &&
    prevAsset === prevLiab + prevEq &&
    endCash === beginCash + netCashFlow &&
    totalEquity === beginEq + ni + oci;
  document.getElementById('dart-balance-badge')!.textContent = isBalanced ? '대차·현금·자본 일치 OK' : '차액 점검';

  const debtRatio = totalEquity > 0 ? ((totalLiab / totalEquity) * 100).toFixed(1) + '%' : '-';
  const prevDebtRatio = prevEq > 0 ? ((prevLiab / prevEq) * 100).toFixed(1) + '%' : '-';
  const opPct = rev > 0 ? ((op / rev) * 100).toFixed(1) + '%' : '0.0%';
  const prevOpPct = prevRev > 0 ? ((prevOp / prevRev) * 100).toFixed(1) + '%' : '0.0%';

  lastFinancialReport = { scopeName, periodLabel: stats.label, isBalanced, totalAsset, totalLiab, totalEquity, rev, op, ni, debtRatio, opPct };
  lastStatementMetrics = {
    scopeName,
    periodLabel: stats.label,
    shortLabel: stats.shortLabel,
    monthsCount: stats.monthsCount,
    rev, prevRev, cogs, prevCogs, gross, prevGross, sga, prevSga,
    labor, prevLabor, admin, prevAdmin, sales, prevSales, rent, prevRent,
    op, prevOp, nonOpNet, prevNonOpNet, ebt, prevEbt, tax, prevTax,
    taxLabel: taxInfo.taxLabel, ni, prevNi, oci, prevOci, totalComp, prevTotalComp,
    totalAsset, prevAsset, currAsset, prevCurrAsset, endCash, beginCash,
    dispReceivables, dispPrevReceivables, nonCurrAsset, prevNonCurrAsset,
    totalLiab, prevLiab, currLiab, prevCurrLiab, nonCurrLiab, prevNonCurrLiab,
    totalEquity, prevEq, capStock, capSurplus, prevRetained, endRetained, beginRetained, beginEq, niBefore, yearBeginCash,
    periodType: dartPeriodType, periodKey: dartPeriodKey, prevCompLabel,
    cfOp, prevCfOp, cfNonCash: nonCashAdd, prevCfNonCash, cfWc: wcDelta, prevCfWc,
    cfInv, prevCfInv, cfFin, prevCfFin, netCashFlow, prevNetCash, prevBeginCash,
    debtRatio, prevDebtRatio, opPct, prevOpPct
  };

  const escAttr = (s: string) => String(s || '').replace(/"/g, '&quot;');
  const row = (name: string, cur: number | string, prev: number | string, bold = false, indent = false, tipDesc = '', tipFormula = '', drillKey = '') => {
    const cleanTitle = name.replace(/^[I|V|X]+\.\s*/, '');
    const labelMarkup = tipDesc
      ? `<span tabindex="0" class="border-b border-dotted border-[var(--muted-foreground)]/60 cursor-help focus-ring" data-tip-title="${escAttr(cleanTitle)}" data-tip="${escAttr(tipDesc)}" data-tip-formula="${escAttr(tipFormula)}">${indent ? '↳ ' : ''}${name}</span>`
      : `${indent ? '↳ ' : ''}${name}`;
    const clickAttr = drillKey
      ? ` onclick="openStatementItemDrawer('${drillKey}')" title="클릭하여 우측 상세 창에서 내역을 확인합니다"`
      : '';
    return `<tr${clickAttr} class="${bold ? 'bg-[var(--content)]/70 font-semibold' : 'hover:bg-[var(--content)]/40'} ${drillKey ? 'cursor-pointer hover:bg-[var(--primary)]/10 transition-colors' : ''}">
      <td class="py-2.5 px-4 whitespace-nowrap ${indent ? 'pl-8 text-[var(--muted-foreground)]' : ''}">${labelMarkup}</td>
      <td class="py-2.5 px-4 text-right tabular-nums whitespace-nowrap">${typeof cur === 'number' ? fmt(cur) : cur}</td>
      <td class="py-2.5 px-4 text-right tabular-nums whitespace-nowrap text-[var(--muted-foreground)]">${typeof prev === 'number' ? fmt(prev) : prev}</td>
    </tr>`;
  };

  if (dartTab === 'SUMMARY') {
    wrap.innerHTML = `<table class="w-full text-left border-collapse text-xs">
      <thead><tr class="border-b border-[var(--border)] bg-[var(--content)] text-[var(--muted-foreground)]">
        <th class="py-2.5 px-4 font-medium">요약 ${scopeName}재무정보 항목</th><th class="py-2.5 px-4 text-right font-medium">${stats.label}${stats.monthsCount < 12 ? ' (손익은 기간, 잔액은 기간 말일)' : ''}</th><th class="py-2.5 px-4 text-right font-medium">전기말(${prevYear}년) · 손익은 ${prevCompLabel}</th>
      </tr></thead>
      <tbody class="divide-y divide-[var(--card-border)]">
        ${row('자산총계', totalAsset, prevAsset, true, false, '기업이 보유한 경제적 자원의 총합계입니다.', '유동자산 + 비유동자산 = 부채총계 + 자본총계', 'ASSETS')}
        ${row('부채총계', totalLiab, prevLiab, false, false, '미래에 상환할 의무 총액입니다.', '유동부채 + 비유동부채', 'LIAB')}
        ${row('자본총계', totalEquity, prevEq, true, false, '자산에서 부채를 뺀 순자산입니다.', '자본금 + 자본잉여금 + 이익잉여금 + 기타포괄손익', 'EQUITY')}
        ${row('매출액', rev, prevRev, false, false, '주된 영업활동으로 발생한 공급가액 합계입니다.', '매출 전표 공급가액 합계', 'REV')}
        ${row('영업이익', op, prevOp, true, false, '본업의 수익성 핵심 지표입니다.', '매출액 − 매출원가 − 판매비와관리비', 'OP')}
        ${row('당기순이익', ni, prevNi, true, false, '영업외손익과 세금을 차감한 최종 순이익입니다.', '영업이익 + 영업외순손익 − 법인세(종소세)비용', 'NI')}
        ${row('부채비율 (부채/자본)', debtRatio, prevDebtRatio, false, false, '자기자본 대비 타인자본 비율(200% 이하 양호)입니다.', '(부채총계 ÷ 자본총계) × 100', 'DEBT_RATIO')}
        ${row('영업이익률', opPct, prevOpPct, false, false, '매출 대비 영업이익 비율입니다.', '(영업이익 ÷ 매출액) × 100', 'OP_PCT')}
      </tbody></table>`;
  } else if (dartTab === 'BS') {
    wrap.innerHTML = `<table class="w-full text-left border-collapse text-xs">
      <thead><tr class="border-b border-[var(--border)] bg-[var(--content)] text-[var(--muted-foreground)]">
        <th class="py-2.5 px-4 font-medium">${scopeName} 재무상태표 계정</th><th class="py-2.5 px-4 text-right font-medium">당기 (${stats.label} 말일 기준)</th><th class="py-2.5 px-4 text-right font-medium">전기말 (${prevYear}년)</th>
      </tr></thead>
      <tbody class="divide-y divide-[var(--card-border)]">
        ${row('I. 유동자산', currAsset, prevCurrAsset, true, false, '1년 이내 현금화 가능한 자산입니다.', '현금및현금성자산 + 매출채권', 'CURR_ASSET')}
        ${row('현금및현금성자산 (현금흐름표 일치)', endCash, yearBeginCash, false, true, '현금흐름표 기말현금과 일치합니다.', '기초현금 + 영업CF + 투자CF + 재무CF', 'CASH')}
        ${row('매출채권 및 기타유동자산', dispReceivables, dispPrevReceivables, false, true, '단기 회수 예정 채권입니다.', '미회수 외상매출금 + 선급금', 'RECEIVABLES')}
        ${row('II. 비유동자산 (유형·무형·보증금)', nonCurrAsset, prevNonCurrAsset, true, false, '장기 영업용 설비·보증금입니다.', '유형자산 + 무형자산 + 임차보증금', 'NON_CURR_ASSET')}
        ${row('자산총계 (유동 + 비유동)', totalAsset, prevAsset, true, false, '보유 자산 합계입니다.', '유동자산 + 비유동자산', 'ASSETS')}
        ${row('I. 유동부채 (매입채무·미지급법인세 등)', currLiab, prevCurrLiab, true, false, '1년 내 상환할 부채입니다.', '외상매입금 + 미지급세금', 'CURR_LIAB')}
        ${row('II. 비유동부채 (장기차입·퇴직충당부채)', nonCurrLiab, prevNonCurrLiab, true, false, '1년 이후 상환 부채입니다.', '장기차입금 + 퇴직충당부채', 'NON_CURR_LIAB')}
        ${row('부채총계', totalLiab, prevLiab, true, false, '타인자본 총액입니다.', '유동부채 + 비유동부채', 'LIAB')}
        ${row('자본금', capStock, capStock, false, true, '납입 자본금입니다.', '발행주식수 × 액면가', 'CAP_STOCK')}
        ${row('자본잉여금 및 기타포괄손익누계', capSurplus + oci, capSurplus, false, true, '자본거래 잉여금과 평가손익입니다.', '자본잉여금 + 기타포괄손익', 'CAP_SURPLUS')}
        ${row('이익잉여금', endRetained, prevRetained, false, true, '사내 유보 누적 이익입니다.', '전기말 이익잉여금 + 1월부터 기간 말까지 누적 순이익', 'RETAINED')}
        ${row('자본총계', totalEquity, prevEq, true, false, '순자산 총액입니다.', '자본금 + 잉여금 + 이익잉여금', 'EQUITY')}
        ${row('부채와 자본 총계', totalLiab + totalEquity, prevAsset, true, false, '대차평균에 의해 자산총계와 일치합니다.', '부채총계 + 자본총계', 'LIAB_EQUITY')}
      </tbody></table>`;
  } else if (dartTab === 'IS') {
    wrap.innerHTML = `<table class="w-full text-left border-collapse text-xs">
      <thead><tr class="border-b border-[var(--border)] bg-[var(--content)] text-[var(--muted-foreground)]">
        <th class="py-2.5 px-4 font-medium">${scopeName} 포괄손익계산서 계정</th><th class="py-2.5 px-4 text-right font-medium">당기 (${stats.label})</th><th class="py-2.5 px-4 text-right font-medium">${prevCompLabel}</th>
      </tr></thead>
      <tbody class="divide-y divide-[var(--card-border)]">
        ${row('I. 매출액', rev, prevRev, true, false, '영업수익 합계입니다.', '매출 공급가액 합계', 'REV')}
        ${row('II. 매출원가 (매입·외주용역)', cogs, prevCogs, false, false, '직접 원가입니다.', '매입 전표 합계', 'COGS')}
        ${row('III. 매출총이익', gross, prevGross, true, false, '1차 마진입니다.', '매출액 − 매출원가', 'GROSS')}
        ${row('IV. 판매비와관리비 합계', sga, prevSga, true, false, '운영 경비 합계입니다.', '인건비 + 관리비 + 판매비 + 렌트', 'SGA')}
        ${row('인건비 · 직원복지비', labor, prevLabor, false, true, '급여·복리후생비입니다.', '인건비·복지 계정 합계', 'LABOR')}
        ${row('일반 관리비 · 지급수수료', admin, prevAdmin, false, true, '사무실 관리비·수수료 등입니다.', '관리비·수수료 합계', 'ADMIN')}
        ${row('판매비 · 판촉비 · 접대비 · 출장비', sales, prevSales, false, true, '마케팅·접대·출장비입니다.', '판매·판촉·접대·출장비 합계', 'SALES')}
        ${row('차량·장비 렌트 및 유지비', rent, prevRent, false, true, '차량·장비 임차/유지비입니다.', '차량·장비 계정 합계', 'RENT')}
        ${row('V. 영업이익', op, prevOp, true, false, '핵심 영업 성과입니다.', '매출총이익 − 판관비', 'OP')}
        ${row('VI. 영업외수익·비용 순액', nonOpNet, prevNonOpNet, false, false, '이자·지원금 등 영업외 순손익입니다.', '영업외수익 − 영업외비용', 'NON_OP')}
        ${row('VII. 법인세비용차감전순이익', ebt, prevEbt, true, false, '세전이익입니다.', '영업이익 + 영업외순손익', 'EBT')}
        ${row(`VIII. ${taxInfo.taxLabel}비용 (지방소득세 포함)`, tax, prevTax, false, false, '지방소득세 포함 예상 세금입니다.', '산출세액 − 세액공제 + 지방소득세(10%)', 'TAX')}
        ${row('IX. 당기순이익', ni, prevNi, true, false, '최종 순이익입니다.', '세전순이익 − 세금', 'NI')}
        ${row('X. 기타포괄손익', oci, prevOci, false, false, '자본 직접 반영 평가손익입니다.', '평가손익 합계', 'OCI')}
        ${row('XI. 총포괄이익', totalComp, prevTotalComp, true, false, '전체 포괄성과입니다.', '당기순이익 + 기타포괄손익', 'TOTAL_COMP')}
      </tbody></table>`;
  } else if (dartTab === 'CE') {
    wrap.innerHTML = `<table class="w-full text-left border-collapse text-xs">
      <thead><tr class="border-b border-[var(--border)] bg-[var(--content)] text-[var(--muted-foreground)]">
        <th class="py-2.5 px-4 font-medium">${scopeName} 자본변동표 구분</th>
        <th class="py-2.5 px-3 text-right font-medium">자본금</th><th class="py-2.5 px-3 text-right font-medium">자본잉여금</th>
        <th class="py-2.5 px-3 text-right font-medium">기타포괄</th><th class="py-2.5 px-3 text-right font-medium">이익잉여금</th><th class="py-2.5 px-4 text-right font-medium">자본총계</th>
      </tr></thead>
      <tbody class="divide-y divide-[var(--card-border)]">
        <tr onclick="openStatementItemDrawer('CE_BEGIN')" class="hover:bg-[var(--primary)]/10 cursor-pointer transition-colors"><td class="py-2.5 px-4 font-medium">기초자본 (${begLabel})</td><td class="py-2.5 px-3 text-right tabular-nums">${fmt(capStock)}</td><td class="py-2.5 px-3 text-right tabular-nums">${fmt(capSurplus)}</td><td class="py-2.5 px-3 text-right tabular-nums">0원</td><td class="py-2.5 px-3 text-right tabular-nums">${fmt(beginRetained)}</td><td class="py-2.5 px-4 text-right tabular-nums font-semibold">${fmt(beginEq)}</td></tr>
        <tr onclick="openStatementItemDrawer('NI')" class="hover:bg-[var(--primary)]/10 cursor-pointer transition-colors"><td class="py-2.5 px-4 pl-8 text-[var(--muted-foreground)]">↳ ${stats.monthsCount < 12 ? '기간 ' : ''}당기순이익 반영</td><td class="py-2.5 px-3 text-right tabular-nums">0원</td><td class="py-2.5 px-3 text-right tabular-nums">0원</td><td class="py-2.5 px-3 text-right tabular-nums">0원</td><td class="py-2.5 px-3 text-right tabular-nums text-[var(--success)]">+${fmt(ni)}</td><td class="py-2.5 px-4 text-right tabular-nums text-[var(--success)]">+${fmt(ni)}</td></tr>
        <tr onclick="openStatementItemDrawer('OCI')" class="hover:bg-[var(--primary)]/10 cursor-pointer transition-colors"><td class="py-2.5 px-4 pl-8 text-[var(--muted-foreground)]">↳ 기타포괄손익</td><td class="py-2.5 px-3 text-right tabular-nums">0원</td><td class="py-2.5 px-3 text-right tabular-nums">0원</td><td class="py-2.5 px-3 text-right tabular-nums">+${fmt(oci)}</td><td class="py-2.5 px-3 text-right tabular-nums">0원</td><td class="py-2.5 px-4 text-right tabular-nums">+${fmt(oci)}</td></tr>
        <tr onclick="openStatementItemDrawer('EQUITY')" class="bg-[var(--content)]/70 font-semibold hover:bg-[var(--primary)]/10 cursor-pointer transition-colors"><td class="py-2.5 px-4">기말자본 (${stats.label} 말일)</td><td class="py-2.5 px-3 text-right tabular-nums">${fmt(capStock)}</td><td class="py-2.5 px-3 text-right tabular-nums">${fmt(capSurplus)}</td><td class="py-2.5 px-3 text-right tabular-nums">${fmt(oci)}</td><td class="py-2.5 px-3 text-right tabular-nums">${fmt(endRetained)}</td><td class="py-2.5 px-4 text-right tabular-nums">${fmt(totalEquity)}</td></tr>
      </tbody></table>`;
  } else if (dartTab === 'CF') {
    wrap.innerHTML = `<table class="w-full text-left border-collapse text-xs">
      <thead><tr class="border-b border-[var(--border)] bg-[var(--content)] text-[var(--muted-foreground)]">
        <th class="py-2.5 px-4 font-medium">${scopeName} 현금흐름표 항목</th><th class="py-2.5 px-4 text-right font-medium">당기 (${stats.label})</th><th class="py-2.5 px-4 text-right font-medium">${prevCompLabel}</th>
      </tr></thead>
      <tbody class="divide-y divide-[var(--card-border)]">
        ${row('I. 영업활동 현금흐름', cfOp, prevCfOp, true, false, '영업활동으로 유입·유출된 순현금입니다.', '당기순이익 + 비현금비용 + 운전자본 변동', 'CF_OP')}
        ${row('당기순이익', ni, prevNi, false, true, '간접법 출발점입니다.', '손익계산서 당기순이익', 'NI')}
        ${row('감가상각비 등 비현금비용 가산', nonCashAdd, prevCfNonCash, false, true, '비현금비용을 가산합니다.', '감가상각 + 무형상각', 'CF_NONCASH')}
        ${row('운전자본 변동 (매출채권·미지급금)', wcDelta, prevCfWc, false, true, '운전자본 증감입니다.', '−Δ채권 + Δ채무', 'CF_WC')}
        ${row('II. 투자활동 현금흐름 (장비·개발비 취득)', cfInv, prevCfInv, true, false, '자산 취득·처분 현금입니다.', '처분유입 − 취득지출', 'CF_INV')}
        ${row('III. 재무활동 현금흐름 (차입금 상환 등)', cfFin, prevCfFin, true, false, '자금 조달·상환입니다.', '차입 − 상환 − 배당', 'CF_FIN')}
        ${row('IV. 현금및현금성자산의 순증감 (I+II+III)', netCashFlow, prevNetCash, true, false, '당기 현금 순변동입니다.', '영업CF + 투자CF + 재무CF', 'CF_NET')}
        ${row('V. 기초 현금및현금성자산', beginCash, prevBeginCash, false, false, '기간 시작일의 현금입니다.', startM === 0 ? '전기말 현금' : '연초 현금 + 1월~직전 달 순이익·현금흐름', 'CF_BEGIN')}
        ${row('VI. 기말 현금및현금성자산 (재무상태표 일치)', endCash, prevEndCash, true, false, '재무상태표 현금과 일치합니다.', 'IV. 순증감 + V. 기초 현금', 'CASH')}
      </tbody></table>`;
  } else {
    const rows = stats.matchedLedger;
    wrap.innerHTML =
      rows.length === 0
        ? `<div class="p-6 text-center text-xs text-[var(--muted-foreground)]">선택한 기간(${stats.label})·항목 조건에 해당하는 상세 원장 내역이 없습니다.</div>`
        : `<table class="w-full text-left border-collapse text-xs">
          <thead><tr class="border-b border-[var(--border)] bg-[var(--content)] text-[var(--muted-foreground)]">
            <th class="py-2.5 px-4 font-medium">일자 / 증빙</th><th class="py-2.5 px-3 font-medium">구분</th>
            <th class="py-2.5 px-3 font-medium">거래처 · 적요</th><th class="py-2.5 px-3 font-medium">세무·회계 계정</th><th class="py-2.5 px-4 text-right font-medium">인식금액</th>
          </tr></thead>
          <tbody class="divide-y divide-[var(--card-border)]">${rows
            .map((r: any) => {
              const recAmt = r.type !== '매출' && r.deduct === 'N' ? (Number(r.supply) || 0) + (Number(r.vat) || 0) : Number(r.supply) || 0;
              return `<tr class="hover:bg-[var(--content)]/50">
              <td class="py-2.5 px-4 whitespace-nowrap"><div class="tabular-nums font-medium leading-tight">${escHtml(r.date)}</div><div class="text-[var(--muted-foreground)] leading-tight">↳ ${escHtml(r.evidence)}</div></td>
              <td class="py-2.5 px-3 whitespace-nowrap">${escHtml(r.type)}</td>
              <td class="py-2.5 px-3 max-w-[220px]"><div class="font-medium truncate leading-tight flex items-center gap-1.5"><span class="truncate">${escHtml(r.vendor)}</span>${r.projectCode ? `<button type="button" onclick="switchTab('mdm'); setMdmSubTab('PROJECT');" class="px-1.5 py-0.5 rounded bg-[var(--primary)]/12 text-[var(--primary)] text-[10px] font-mono shrink-0" title="프로젝트 손익 보기">${escHtml(r.projectCode)}</button>` : ''}</div><div class="text-[var(--muted-foreground)] truncate leading-tight">↳ ${escHtml(r.desc)}</div></td>
              <td class="py-2.5 px-3 whitespace-nowrap">${escHtml(r.acct)}</td>
              <td class="py-2.5 px-4 text-right tabular-nums font-medium whitespace-nowrap">${fmt(recAmt)}</td>
            </tr>`;
            })
            .join('')}</tbody></table>`;
  }
}

function renderDashboard(animate = true): void {
  const animToken = ++dashAnimToken;
  const doAnim = animate && !prefersReducedMotion();
  const stats = getSelectedPeriodStats();
  const taxSum = computeDashboardTaxSummary(stats);
  const { taxable, taxInfo, finalTaxTotal, net, appliedCount } = taxSum;
  const marginPct = stats.revenue > 0 ? (stats.opProfit / stats.revenue) * 100 : 0;

  document.getElementById('dash-query-badge')!.textContent = stats.label;
  document.getElementById('kpi-rev-title')!.textContent = `${stats.shortLabel} 매출액`;
  document.getElementById('kpi-cost-sub')!.textContent = `매입·비용 ${fmt(stats.totalCost)} (인건비 ${fmt(stats.labor)} · 관리비 ${fmt(stats.admin)})`;
  document.getElementById('kpi-op-title')!.textContent = `${stats.shortLabel} 영업이익`;
  document.getElementById('kpi-item-match')!.textContent = stats.catSummary;
  const nonDeductCnt = stats.periodRows.filter((r: any) => r.type !== '매출' && r.deduct === 'N' && (Number(r.vat) || 0) > 0).length;
  const vatBadgeEl = document.getElementById('kpi-vat-badge')!;
  vatBadgeEl.textContent =
    companyProfile.vatType === 'EXEMPT' ? '면세사업자' : companyProfile.vatType === 'SIMPLIFIED' ? (stats.simplifiedExempt ? '납부면제(4,800만↓)' : '간이과세 적용') : stats.cardIssuanceCredit > 0 ? '카드발행공제 반영' : `불공제 ${nonDeductCnt}건 제외`;
  vatBadgeEl.classList.toggle(
    'dash-pulse-text',
    companyProfile.vatType === 'GENERAL' && stats.cardIssuanceCredit <= 0 && nonDeductCnt > 0
  );
  document.getElementById('kpi-vat-sub')!.textContent =
    companyProfile.vatType === 'EXEMPT'
      ? '부가세 신고 의무 없음 (면세)'
      : companyProfile.vatType === 'SIMPLIFIED'
        ? `공급대가×30%×10% ${fmt(stats.simplifiedOut)} − 매입공제 ${fmt(stats.simplifiedCredit)}`
        : stats.cardIssuanceCredit > 0
          ? `매출 ${fmt(stats.vatOut)} − 매입 ${fmt(stats.vatIn)} − 카드공제 ${fmt(stats.cardIssuanceCredit)}`
          : `매출세액 ${fmt(stats.vatOut)} − 공제 ${fmt(stats.vatIn)}`;
  document.getElementById('kpi-grant-badge')!.textContent = `지원사업 ${appliedCount}건 포함`;
  document.getElementById('kpi-corp-tax')!.textContent = `예상 ${taxInfo.taxLabel}+지방세 ${fmt(finalTaxTotal)} 차감 후`;

  if (doAnim) {
    animateCountValue(document.getElementById('kpi-revenue'), stats.revenue, (v) => fmt(v), 880, 0);
    animateCountValue(document.getElementById('kpi-op-profit'), stats.opProfit, (v) => fmt(v), 880, 60);
    animateCountValue(document.getElementById('kpi-margin-badge'), marginPct, (v) => `이익률 ${v.toFixed(1)}%`, 880, 60);
    animateCountValue(document.getElementById('kpi-vat'), stats.estVat, (v) => fmt(v), 880, 120);
    animateCountValue(document.getElementById('kpi-net-profit'), net, (v) => fmt(v), 880, 180);
  } else {
    document.getElementById('kpi-revenue')!.textContent = fmt(stats.revenue);
    document.getElementById('kpi-op-profit')!.textContent = fmt(stats.opProfit);
    document.getElementById('kpi-margin-badge')!.textContent = `이익률 ${marginPct.toFixed(1)}%`;
    document.getElementById('kpi-vat')!.textContent = fmt(stats.estVat);
    document.getElementById('kpi-net-profit')!.textContent = fmt(net);
  }

  const allChecks = computeTaxAdjustments(stats, taxable, taxSum.grantIncomeAdd);
  const visibleChecks = taxChecksExpanded ? allChecks : allChecks.slice(0, 3);
  const checksWrap = document.getElementById('tax-checks-list');
  if (checksWrap) {
    checksWrap.innerHTML = visibleChecks
      .map((c, idx) => {
        const isDanger = c.colorVar === 'var(--error)';
        const isWarn = c.colorVar === 'var(--warning)';
        const pulseDot = isDanger
          ? `<span class="dash-status-dot dash-pulse-danger" style="background:var(--error)"></span>`
          : isWarn
            ? `<span class="dash-status-dot dash-pulse-warn" style="background:var(--warning)"></span>`
            : '';
        const statusCls = isDanger || isWarn ? 'dash-pulse-text' : '';
        return `
      <div onclick="openTaxCheckDrawer('${c.id}')" onkeydown="if(event.key==='Enter'||event.key===' '){event.preventDefault();openTaxCheckDrawer('${c.id}');}" role="button" tabindex="0" class="space-y-1.5 rounded-lg p-2 -mx-2 hover:bg-[var(--content)]/60 cursor-pointer transition-colors focus-ring" data-tip-title="${c.title}" data-tip="${c.desc}" data-tip-formula="${c.formula}">
        <div class="flex justify-between gap-2">
          <span class="truncate font-medium inline-flex items-center gap-1"><span>${c.title}</span><span class="text-[var(--muted-foreground)]">›</span></span>
          <span class="tabular-nums font-medium shrink-0">${c.valueText}</span>
        </div>
        <div class="h-1.5 rounded-full bg-[var(--content)] overflow-hidden">
          <div class="h-full rounded-full dash-progress-bar" data-target-width="${c.pct.toFixed(1)}%" style="width:${doAnim ? '0%' : `${c.pct.toFixed(1)}%`}; background:${c.colorVar}; transition-delay:${idx * 70}ms;"></div>
        </div>
        <div class="text-[var(--muted-foreground)] flex justify-between gap-2">
          <span class="truncate">${c.law}</span>
          <span class="font-medium shrink-0 inline-flex items-center gap-1.5 ${statusCls}" style="color:${c.colorVar}">${pulseDot}<span>${c.status}</span></span>
        </div>
      </div>`;
      })
      .join('');
    if (doAnim) {
      requestAnimationFrame(() => {
        requestAnimationFrame(() => {
          if (animToken !== dashAnimToken) return;
          checksWrap.querySelectorAll<HTMLElement>('.dash-progress-bar[data-target-width]').forEach((bar) => {
            bar.style.width = bar.dataset.targetWidth || '0%';
          });
        });
      });
    }
  }
  const toggleBtn = document.getElementById('btn-toggle-checks');
  if (toggleBtn) toggleBtn.innerHTML = `<span>${taxChecksExpanded ? '접기 (3건)' : `전체 ${allChecks.length}건`}</span>`;
  const cntBadge = document.getElementById('tax-checks-count-badge');
  if (cntBadge) cntBadge.textContent = `${allChecks.length}항목`;

  drawMonthlyChart(doAnim, animToken);
  renderDartStatements(stats, taxSum);
  renderDashboardDials(stats, taxSum, marginPct, doAnim, animToken);
  if (activeKpiDrawer) {
    if (activeKpiDrawer.startsWith('GRANT:')) {
      renderGrantDrawerContent(activeKpiDrawer.slice(6));
    } else {
      renderKpiDrawerContent(activeKpiDrawer);
    }
  }
}

// ==================== 7. 매입·매출·비용 원장 ====================
const ACCOUNT_GROUPS = [
  { group: '매출 · 매입 · 외주', items: ['용역·상품매출', '원재료·상품매입', '외주용역비'] },
  { group: '인건비 · 직원복지', items: ['인건비', '직원복지(복리후생비)'] },
  { group: '영업 · 판매 · 접대', items: ['판매비', '판촉비(광고선전비)', '접대비', '출장비(여비교통비)'] },
  { group: '차량 · 장비 임차/유지', items: ['차량유지비', '차량 렌트(임차료)', '장비 렌트(리스·임차료)'] },
  { group: '일반 관리비 · 임차 · 경비', items: ['관리비', '임차료(사무실·매장)', '지급수수료', '보험료·세금과공과', '소모품비', '통신·수도광열비', '도서인쇄비', '기부금', '기타 경비', '미분류'] }
];

function setLedgerFilter(f: string): void {
  ledgerFilter = f;
  document.querySelectorAll<HTMLElement>('.ledger-filter').forEach((btn) => {
    const on = btn.id === 'filter-' + f;
    btn.style.background = on ? 'var(--primary)' : 'var(--content)';
    btn.style.color = on ? 'var(--primary-foreground)' : 'var(--foreground)';
  });
  renderLedger();
}

const selectedLedgerIds = new Set<string>();

function updateLedgerBulkBar(): void {
  const bar = document.getElementById('ledger-bulk-bar');
  const cnt = document.getElementById('ledger-bulk-count');
  const allCb = document.getElementById('ledger-check-all') as HTMLInputElement | null;
  const n = selectedLedgerIds.size;
  if (bar) bar.classList.toggle('hidden', n === 0 || !hasPerm('ledger_edit'));
  if (cnt) cnt.textContent = `${n}건 선택됨`;
  if (allCb) {
    const visibleCbs = document.querySelectorAll<HTMLInputElement>('.ledger-row-cb');
    allCb.checked = visibleCbs.length > 0 && Array.from(visibleCbs).every((cb) => cb.checked);
  }
}

function toggleLedgerRowCheck(txId: string, checked: boolean): void {
  if (checked) selectedLedgerIds.add(txId);
  else selectedLedgerIds.delete(txId);
  updateLedgerBulkBar();
}

function toggleAllLedgerChecks(checked: boolean): void {
  const cbs = document.querySelectorAll<HTMLInputElement>('.ledger-row-cb');
  cbs.forEach((cb) => {
    const id = cb.getAttribute('data-txid') || '';
    if (!id) return;
    cb.checked = checked;
    if (checked) selectedLedgerIds.add(id);
    else selectedLedgerIds.delete(id);
  });
  updateLedgerBulkBar();
}

async function runLedgerBulkAction(action: 'CONFIRM' | 'UNCONFIRM' | 'DEDUCT_Y' | 'DEDUCT_N' | 'DELETE'): Promise<void> {
  if (selectedLedgerIds.size === 0) return;
  if (action === 'DELETE' && !window.confirm(`선택한 ${selectedLedgerIds.size}건의 전표를 삭제하시겠습니까?`)) return;
  try {
    const txIds = Array.from(selectedLedgerIds);
    const res = await apiPost<any>('/api/ledger/bulk-action', { txIds, action });
    if (action === 'DELETE') {
      const delSet = new Set<string>(res.deletedIds || txIds);
      ledgerRows = ledgerRows.filter((r) => !delSet.has(r.id));
    } else if (Array.isArray(res.rows)) {
      const map = new Map<string, any>(res.rows.map((r: any) => [r.id, r]));
      ledgerRows = ledgerRows.map((r) => map.get(r.id) || r);
    }
    selectedLedgerIds.clear();
    renderLedger();
    renderDashboard(false);
    showToast(`선택한 전표 ${res.affectedCount || 0}건이 일괄 처리되었습니다.`);
  } catch (err: any) {
    showToast(err?.message || '일괄 처리 실패');
  }
}

function renderLedger(): void {
  const unconf = ledgerRows.filter((x) => x.confirmed === 'N').length;
  document.getElementById('dash-unconfirmed-cnt')!.textContent = `${unconf}건 검토`;
  const unconfDot = document.getElementById('dash-unconfirmed-dot');
  if (unconfDot) unconfDot.classList.toggle('hidden', unconf === 0);

  const evFilter = (document.getElementById('evidence-filter') as HTMLSelectElement | null)?.value || 'ALL';
  const filtered = ledgerRows.filter((r) => {
    if (evFilter !== 'ALL' && r.evidence !== evFilter) return false;
    if (ledgerFilter === 'EXPENSE') return r.type === '비용' || r.type === '경비';
    if (ledgerFilter === 'UNCONFIRMED') return r.confirmed === 'N' || r.conf < 0.85;
    if (ledgerFilter === 'NON_DEDUCT') return r.deduct === 'N' && r.type !== '매출';
    return true;
  });
  document.getElementById('ledger-summary-stat')!.textContent = `표시 ${filtered.length}건 · 전체 ${ledgerRows.length}건`;

  // 자동 전표(급여 결산·감가상각 등)의 계정이 목록에 없으면 첫 항목(매출)이 선택된 것처럼 보이므로 현재 계정을 맨 위에 넣는다
  const acctOptionsHtml = (selected: string) =>
    (selected && !ACCOUNT_GROUPS.some((g) => g.items.includes(selected))
      ? `<optgroup label="현재 계정"><option selected>${escHtml(selected)}</option></optgroup>`
      : '') +
    ACCOUNT_GROUPS.map((g) => `<optgroup label="${g.group}">${g.items.map((a) => `<option ${a === selected ? 'selected' : ''}>${a}</option>`).join('')}</optgroup>`).join('');

  const canEditLedger = hasPerm('ledger_edit');
  document.getElementById('ledger-tbody')!.innerHTML = filtered
    .map((r) => {
      const idx = ledgerRows.indexOf(r);
      const isChecked = selectedLedgerIds.has(r.id);
      const confColor = r.conf >= 0.85 ? 'var(--success)' : r.conf > 0 ? 'var(--warning)' : 'var(--error)';
      return `<tr class="hover:bg-[var(--content)]/60">
        <td class="py-2.5 pl-3 pr-1 text-center"><input type="checkbox" class="ledger-row-cb accent-[var(--primary)] cursor-pointer" data-txid="${escHtml(r.id)}" ${isChecked ? 'checked' : ''} ${canEditLedger ? `onchange="toggleLedgerRowCheck('${escHtml(r.id)}', this.checked)"` : 'disabled'} aria-label="전표 선택" /></td>
        <td class="py-2.5 px-4 whitespace-nowrap"><div class="font-medium tabular-nums leading-tight">${escHtml(r.date)}</div><div class="text-[var(--muted-foreground)] leading-tight truncate max-w-[115px]">↳ ${escHtml(r.evidence)}</div></td>
        <td class="py-2.5 px-3 whitespace-nowrap">${escHtml(r.type)}</td>
        <td class="py-2.5 px-3 max-w-[220px]"><div class="font-medium truncate leading-tight flex items-center gap-1.5"><span class="truncate">${escHtml(r.vendor)}</span>${r.projectCode ? `<button type="button" onclick="switchTab('mdm'); setMdmSubTab('PROJECT');" class="px-1.5 py-0.5 rounded bg-[var(--primary)]/12 text-[var(--primary)] text-[10px] font-mono shrink-0" title="프로젝트 손익 보기">${escHtml(r.projectCode)}</button>` : ''}</div><div class="text-[var(--muted-foreground)] truncate leading-tight">↳ ${escHtml(r.desc)}</div></td>
        <td class="py-2.5 px-3 text-right tabular-nums whitespace-nowrap">${fmt(r.supply)}</td>
        <td class="py-2.5 px-3 text-right tabular-nums whitespace-nowrap">${fmt(r.vat)}</td>
        <td class="py-2.5 px-3 whitespace-nowrap">
          <select ${canEditLedger ? `onchange="patchLedgerItem(${idx}, { acct: this.value })"` : 'disabled'} aria-label="계정과목" class="px-2 py-1 rounded-md bg-[var(--content)] border border-[var(--border)] text-xs max-w-[165px]">
            ${acctOptionsHtml(r.acct)}
          </select>
        </td>
        <td class="py-2.5 px-3 text-center whitespace-nowrap">
          <button ${canEditLedger ? `onclick="patchLedgerItem(${idx}, { deduct: '${r.deduct === 'Y' ? 'N' : 'Y'}' })"` : 'disabled'} class="px-2.5 py-1 rounded-md font-medium transition-colors focus-ring ${r.deduct === 'Y' ? 'bg-[var(--success)]/15 text-[var(--success)]' : 'bg-[var(--error)]/15 text-[var(--error)]'}">
            ${r.deduct === 'Y' ? '공제' : '불공제'}
          </button>
        </td>
        <td class="py-2.5 px-3 text-right tabular-nums font-medium whitespace-nowrap" style="color:${confColor}">${r.conf > 0 ? Math.round(r.conf * 100) + '%' : '대기'}</td>
        <td class="py-2.5 px-4 text-center whitespace-nowrap">
          ${r.confirmed === 'Y' ? `<span class="inline-flex items-center justify-center w-8 h-8 rounded-lg text-[var(--success)]">${svgIcon('check')}</span>` : canEditLedger ? `<button onclick="patchLedgerItem(${idx}, { confirmed: 'Y' })" class="btn-primary w-8 h-8 rounded-lg inline-flex items-center justify-center focus-ring">${svgIcon('check')}</button>` : `<span class="text-[var(--muted-foreground)] text-xs">미확정</span>`}
        </td>
      </tr>`;
    })
    .join('');
  updateLedgerBulkBar();
}

async function patchLedgerItem(idx: number, patch: any): Promise<void> {
  const target = ledgerRows[idx];
  if (!target) return;
  try {
    const res = await apiPatch<{ row: any }>(`/api/ledger/${encodeURIComponent(target.id)}`, patch);
    if (res?.row) ledgerRows[idx] = res.row;
    renderLedger();
    renderDashboard();
    if (patch.confirmed === 'Y') showToast(`${target.id} 전표가 데이터베이스에 확정 저장되었습니다`);
  } catch (err: any) {
    showToast(err?.message || '전표 수정 실패');
  }
}

async function runAiClassify(): Promise<void> {
  try {
    const res = await apiPost<{ classified: number; rows: any[] }>('/api/ledger/classify');
    if (res.classified > 0) {
      const updatedMap = new Map(res.rows.map((r) => [r.id, r]));
      ledgerRows = ledgerRows.map((r) => updatedMap.get(r.id) || r);
      renderLedger();
      renderDashboard();
      showToast(`${res.classified}건이 자동 분류되어 데이터베이스에 저장되었습니다`);
    } else {
      showToast('분류 대기 중인 내역이 없습니다');
    }
  } catch (err: any) {
    showToast(err?.message || '자동 분류 실패');
  }
}

// ==================== 8. 급여·보너스 · 지원사업 · 세율 ====================
function isEmpActiveInMonth(e: any, year: number, month: number): boolean {
  // 백엔드 is_employee_active_in_month와 같은 기준: 휴직자는 무급, 퇴사일 없는 퇴사자는 제외
  const status = String(e.status || 'ACTIVE').toUpperCase();
  if (status === 'RESIGNED' && !String(e.resignDate || '').trim()) return false;
  if (status !== 'ACTIVE' && status !== 'RESIGNED') return false;
  const targetYm = `${String(year).padStart(4, '0')}-${String(month).padStart(2, '0')}`;
  const hireYm = String(e.hireDate || '2000-01-01').trim().slice(0, 7) || '2000-01';
  if (hireYm > targetYm) return false;
  const resignRaw = String(e.resignDate || '').trim();
  if (resignRaw && resignRaw.slice(0, 7) < targetYm) return false;
  return true;
}

function calcMonthProration(e: any, year: number, month: number): { workedDays: number; daysInMonth: number; ratio: number } {
  const daysInMonth = new Date(year, month, 0).getDate();
  const targetYm = `${String(year).padStart(4, '0')}-${String(month).padStart(2, '0')}`;
  let startDay = 1;
  const hireRaw = String(e.hireDate || '').trim();
  if (hireRaw.length >= 10 && hireRaw.slice(0, 7) === targetYm) {
    const d = parseInt(hireRaw.slice(8, 10), 10);
    if (!isNaN(d)) startDay = Math.max(1, Math.min(daysInMonth, d));
  }
  let endDay = daysInMonth;
  const resignRaw = String(e.resignDate || '').trim();
  if (resignRaw.length >= 10 && resignRaw.slice(0, 7) === targetYm) {
    const d = parseInt(resignRaw.slice(8, 10), 10);
    if (!isNaN(d)) endDay = Math.max(1, Math.min(daysInMonth, d));
  }
  const workedDays = Math.max(0, endDay - startDay + 1);
  const ratio = workedDays >= daysInMonth ? 1 : workedDays / daysInMonth;
  return { workedDays, daysInMonth, ratio };
}

function getMonthActiveEmployees(year: number, month: number): any[] {
  return employeesSample.filter((e) => isEmpActiveInMonth(e, year, month));
}

function syncBonusScheduleCurrentMonth(): void {
  const slider = document.getElementById('bonus-slider') as HTMLInputElement | null;
  const yearNum = Number(dashYear) || 2026;
  const monthEmps = getMonthActiveEmployees(yearNum, payrollMonth);
  const total =
    bonusMode === 'INDIVIDUAL'
      ? monthEmps.reduce((s, e) => s + (Number(e.customBonus) || 0), 0)
      : Number(slider?.value || 0);
  payrollBonusSchedule[String(payrollMonth)] = { mode: bonusMode, total };
}

function setPayrollMonth(m: number): void {
  const month = Math.min(12, Math.max(1, Number(m) || 12));
  payrollMonth = month;
  const pSel = document.getElementById('payroll-month-select') as HTMLSelectElement | null;
  const bSel = document.getElementById('bonus-month-select') as HTMLSelectElement | null;
  if (pSel) pSel.value = String(month);
  if (bSel) bSel.value = String(month);

  const saved = payrollBonusSchedule[String(month)];
  const slider = document.getElementById('bonus-slider') as HTMLInputElement | null;
  const targetMode = (saved?.mode as typeof bonusMode) || (bonusMode === 'INDIVIDUAL' ? 'INDIVIDUAL' : 'PROPORTIONAL');
  const targetTotal = saved ? Number(saved.total || 0) : 0;
  if (slider) setBonusSliderValue(targetTotal);
  setBonusMode(targetMode, false);
}

function onBonusMonthChange(val: string): void {
  setPayrollMonth(Number(val));
}

function onBonusSliderInput(val: string, exact = false): void {
  if (bonusMode === 'INDIVIDUAL') {
    setBonusMode('PROPORTIONAL', false);
  }
  const slider = document.getElementById('bonus-slider') as HTMLInputElement | null;
  // 끌 때는 10만원 단위로 맞추고, 직접 입력한 금액은 원 단위 그대로 쓴다
  const n = Math.max(0, Math.round(Number(val) || 0));
  const amount = exact ? n : Math.round(n / 100000) * 100000;
  // 직접 입력한 금액은 슬라이더 범위·눈금을 금액에 맞추고, 끌 때는 현재 범위를 유지한다
  if (slider) {
    if (exact) setBonusSliderValue(amount);
    else slider.value = String(amount);
  }
  syncBonusScheduleCurrentMonth();
  renderPayrollSim();
}

// 보너스 금액(예: 5,000,000원)을 눌러 정확한 금액을 입력한다
function editBonusAmount(): void {
  const btn = document.getElementById('bonus-display');
  const wrap = document.getElementById('bonus-edit-wrap');
  const input = document.getElementById('bonus-edit-input') as HTMLInputElement | null;
  const slider = document.getElementById('bonus-slider') as HTMLInputElement | null;
  if (!btn || !wrap || !input || !slider) return;
  btn.classList.add('hidden');
  wrap.classList.remove('hidden');
  wrap.classList.add('inline-flex');
  input.value = Number(slider.value || 0).toLocaleString('ko-KR');
  input.focus();
  input.select();
  let done = false;
  const finish = (apply: boolean) => {
    if (done) return;
    done = true;
    input.onkeydown = null;
    input.onblur = null;
    input.oninput = null;
    wrap.classList.add('hidden');
    wrap.classList.remove('inline-flex');
    btn.classList.remove('hidden');
    if (!apply) return;
    const raw = input.value.replace(/[^0-9]/g, '');
    if (!raw) return;
    const amount = Number(raw);
    if (amount > 10000000000) {
      showToast('보너스 총액은 100억원 이하로 입력하세요.');
      return;
    }
    onBonusSliderInput(String(amount), true);
    showToast(`보너스 총액을 ${amount.toLocaleString('ko-KR')}원으로 적용했습니다.`);
  };
  // 쉼표를 다시 넣어도 커서가 끝으로 가지 않도록, 커서 왼쪽 숫자 개수를 기준으로 위치를 되돌린다
  input.oninput = () => {
    const caret = input.selectionStart ?? input.value.length;
    const digitsLeft = input.value.slice(0, caret).replace(/[^0-9]/g, '').length;
    const digits = input.value.replace(/[^0-9]/g, '').replace(/^0+(?=\d)/, '');
    const formatted = digits ? Number(digits).toLocaleString('ko-KR') : '';
    if (formatted === input.value) return;
    input.value = formatted;
    let pos = 0;
    for (let seen = 0; pos < formatted.length && seen < digitsLeft; pos++) if (/\d/.test(formatted[pos])) seen++;
    input.setSelectionRange(pos, pos);
  };
  input.onkeydown = (e) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      finish(true);
    } else if (e.key === 'Escape') {
      e.preventDefault();
      finish(false);
    }
  };
  input.onblur = () => finish(true);
}

function setBonusMode(m: 'PROPORTIONAL' | 'EQUAL' | 'STAFF_ONLY' | 'INDIVIDUAL', persist = true): void {
  bonusMode = m;
  document.querySelectorAll<HTMLElement>('.bmode-btn').forEach((btn) => {
    const on = btn.id === 'bmode-' + m;
    btn.style.background = on ? 'var(--primary)' : 'var(--content)';
    btn.style.color = on ? 'var(--primary-foreground)' : 'var(--foreground)';
    btn.style.border = on ? '1px solid transparent' : '1px solid var(--border)';
  });
  const slider = document.getElementById('bonus-slider') as HTMLInputElement | null;
  if (slider) {
    if (m === 'INDIVIDUAL') {
      const yearNum = Number(dashYear) || 2026;
      const sum = getMonthActiveEmployees(yearNum, payrollMonth).reduce((s, e) => s + (Number(e.customBonus) || 0), 0);
      setBonusSliderValue(sum);
    }
  }
  if (persist) {
    syncBonusScheduleCurrentMonth();
    apiPut('/api/payroll/bonus-schedule', {
      month: payrollMonth,
      mode: bonusMode,
      total: Number(payrollBonusSchedule[String(payrollMonth)]?.total || 0)
    }).catch(() => {});
  }
  renderPayrollSim();
}

function pickRateInForce(key: string, ym: string): any {
  // 같은 항목이 여러 건이면 귀속월 1일에 시행 중인 행, 없으면 가장 최근에 시행된 행을 쓴다
  const day = `${ym}-01`;
  const rows = activeRates.filter((r) => r.key === key);
  const from = (r: any) => String(r.effFrom || String(r.period || '').split('~')[0] || '0000-00-00').trim();
  const to = (r: any) => String(r.effTo || String(r.period || '').split('~')[1] || '9999-12-31').trim();
  const cover = rows.filter((r) => from(r) <= day && day <= to(r)).sort((a, b) => from(b).localeCompare(from(a)));
  if (cover.length) return cover[0];
  const started = rows.filter((r) => from(r) <= day).sort((a, b) => from(b).localeCompare(from(a)));
  return started[0] || null;
}

function getActiveInsuranceRates(ym?: string) {
  const refYm = ym || `${Number(dashYear) || new Date().getFullYear()}-${String(payrollMonth || 1).padStart(2, '0')}`;
  const npsRow = pickRateInForce('NPS', refYm);
  const nhisRow = pickRateInForce('NHIS', refYm);
  const eiRow = pickRateInForce('EI', refYm);
  const ltcRow = pickRateInForce('LTC', refYm);
  const parsePct = (row: any, fallback: number, regex = /([\d.]+)%/) => {
    if (!row) return fallback;
    const m = String(row.val).match(regex);
    return m ? Number(m[1]) / 100 : fallback;
  };
  const parseMan = (row: any, label: string): number | null => {
    if (!row) return null;
    const m = String(row.val).match(new RegExp(label + '\\s*([\\d,.]+)\\s*만'));
    return m ? Number(m[1].replace(/,/g, '')) * 10000 : null;
  };
  // 법정 기본값 (요율 행이 없을 때): 2026년 국민연금 9.5%, 건강보험 7.19%, 장기요양 0.9448%(건보료의 13.14%)
  const y2026 = refYm >= '2026-01';
  let npsCap = refYm >= '2026-07' ? 6590000 : refYm >= '2025-07' ? 6370000 : 6170000;
  let npsMin = refYm >= '2026-07' ? 410000 : refYm >= '2025-07' ? 400000 : 390000;
  npsCap = parseMan(npsRow, '상한') ?? npsCap;
  npsMin = parseMan(npsRow, '하한') ?? npsMin;
  const eiWorker = parsePct(eiRow, 0.009, /근로자\s*([\d.]+)%/);
  const tierInfo = resolveEiTier();
  const iaciPct = Number(companyProfile.iaciRatePct);
  return {
    eiStabRate: tierInfo.rate,
    eiTierLabel: tierInfo.label,
    refYm,
    npsRate: npsRow ? Number(npsRow.rateValue) || parsePct(npsRow, 0.0475) : y2026 ? 0.0475 : 0.045,
    npsMin,
    npsCap,
    nhisRate: nhisRow ? Number(nhisRow.rateValue) || parsePct(nhisRow, 0.03595) : y2026 ? 0.03595 : 0.03545,
    nhisAnnualMax: 119150700 * 12,
    ltcRateOfNhis: ltcRow ? Number(ltcRow.rateValue) || 0.1314 : y2026 ? 0.1314 : 0.1295,
    // 사업주 고용보험 = 실업급여(근로자와 같은 0.9%) + 사업장 규모별 고용안정·직업능력개발 요율
    eiEmpRate: eiWorker + tierInfo.rate,
    eiWorkerRate: eiWorker,
    iaciRate: iaciPct > 0 && iaciPct < 20 ? iaciPct / 100 : 0.0147
  };
}

const EI_TIERS: Record<string, { rate: number; label: string }> = {
  UNDER150: { rate: 0.0025, label: '상시근로자 150인 미만' },
  PRIORITY150: { rate: 0.0045, label: '150인 이상 우선지원대상기업' },
  TO999: { rate: 0.0065, label: '150인 이상 1,000인 미만' },
  OVER1000: { rate: 0.0085, label: '1,000인 이상·국가·지자체' }
};

function resolveEiTier(): { key: string; rate: number; label: string } {
  const t = String(companyProfile.insSizeTier || 'AUTO').toUpperCase();
  if (EI_TIERS[t]) return { key: t, ...EI_TIERS[t] };
  const head = employeesSample.filter((e: any) => String(e.status || 'ACTIVE') === 'ACTIVE').length;
  const key = head < 150 ? 'UNDER150' : 'PRIORITY150';
  return { key, rate: EI_TIERS[key].rate, label: `${EI_TIERS[key].label} (자동, 재직 ${head}명)` };
}

const pctLabel = (r: number) => `${Number((r * 100).toFixed(4)).toString()}%`;

function insuranceBasisText(ins: any): string {
  return `${String(ins.refYm || '').replace('-', '년 ')}월 요율 · 국민연금 ${pctLabel(ins.npsRate)} · 건강보험 ${pctLabel(ins.nhisRate)} · 장기요양 건보료의 ${pctLabel(ins.ltcRateOfNhis)} · 고용보험 근로자 ${pctLabel(ins.eiWorkerRate)} / 사업주 ${pctLabel(ins.eiEmpRate)} (${ins.eiTierLabel}) · 산재보험 ${pctLabel(ins.iaciRate)}`;
}

function estimateMonthlyWithholdingTax(monthlyTaxable: number, monthBonus: number, depCount: number, empInsMonthly: number): number {
  const parts = withholdingParts(monthlyTaxable, monthBonus, depCount, empInsMonthly);
  return parts.incomeTax + parts.localTax;
}

// empInsMonthly는 정기 급여분 근로자 4대보험, insExtra는 상여·연장수당 때문에 이번 달에 더 낸 보험료(연 1회로 본다)
function withholdingParts(monthlyTaxable: number, monthBonus: number, depCount: number, empInsMonthly: number, insExtra = 0): { incomeTax: number; localTax: number } {
  // 상여를 매달 받는 것으로 연환산하지 않는다. 정기 급여분 세액 + 상여로 늘어나는 연간 세액을 지급월에 원천징수한다.
  const regularAnnual = annualEarnedIncomeTax(Math.max(0, monthlyTaxable) * 12, depCount, empInsMonthly * 12);
  const regularMonthly = floor10(regularAnnual / 12);
  const bonusExtra =
    monthBonus > 0
      ? floor10(Math.max(0, annualEarnedIncomeTax(Math.max(0, monthlyTaxable) * 12 + monthBonus, depCount, empInsMonthly * 12 + Math.max(0, insExtra)) - regularAnnual))
      : 0;
  const monthlyIncomeTax = Math.max(0, monthlyTaxable) <= 1060000 && monthBonus <= 0 ? 0 : regularMonthly + bonusExtra;
  const localTax = floor10(monthlyIncomeTax * 0.1);
  return { incomeTax: monthlyIncomeTax, localTax };
}

// annualIns: 연간 근로자 4대보험 공제액 (정기 급여분 12개월 + 상여·연장수당 달에 더 낸 금액 1회)
function annualEarnedIncomeTax(ann: number, depCount: number, annualIns: number): number {
  if (ann <= 0) return 0;
  let earnedDed = 0;
  if (ann <= 5000000) earnedDed = ann * 0.7;
  else if (ann <= 15000000) earnedDed = 3500000 + (ann - 5000000) * 0.4;
  else if (ann <= 45000000) earnedDed = 7500000 + (ann - 15000000) * 0.15;
  else if (ann <= 100000000) earnedDed = 12000000 + (ann - 45000000) * 0.05;
  else earnedDed = 14750000 + (ann - 100000000) * 0.02;
  // 근로소득공제는 2천만원 한도 (소득세법 제47조)
  earnedDed = Math.min(earnedDed, 20000000);

  const taxBase = Math.max(0, ann - earnedDed - Math.max(1, depCount) * 1500000 - annualIns);
  let annTax = 0;
  if (taxBase <= 14000000) annTax = taxBase * 0.06;
  else if (taxBase <= 50000000) annTax = taxBase * 0.15 - 1260000;
  else if (taxBase <= 88000000) annTax = taxBase * 0.24 - 5760000;
  else if (taxBase <= 150000000) annTax = taxBase * 0.35 - 15440000;
  else if (taxBase <= 300000000) annTax = taxBase * 0.38 - 19940000;
  else if (taxBase <= 500000000) annTax = taxBase * 0.4 - 25940000;
  else if (taxBase <= 1000000000) annTax = taxBase * 0.42 - 35940000;
  else annTax = taxBase * 0.45 - 65940000;

  // 근로소득세액공제 (소득세법 제59조): 공제액 한도는 총급여 구간별로 74만·66만·50만·20만원까지 줄어든다
  let creditCap = 740000;
  if (ann > 120000000) creditCap = Math.max(200000, 500000 - (ann - 120000000) * 0.5);
  else if (ann > 70000000) creditCap = Math.max(500000, 660000 - (ann - 70000000) * 0.5);
  else if (ann > 33000000) creditCap = Math.max(660000, 740000 - (ann - 33000000) * 0.008);
  const rawCredit = annTax <= 1300000 ? annTax * 0.55 : 715000 + (annTax - 1300000) * 0.3;
  const credit = Math.min(rawCredit, creditCap);
  return Math.max(0, annTax - credit);
}

// 총액을 가중치대로 원 단위로 나눈다. 내림한 뒤 남은 원은 소수점 이하가 큰 순서로 1원씩 더해 합계를 정확히 맞춘다
function allocateByWeights(total: number, weights: number[]): number[] {
  const T = Math.max(0, Math.round(total));
  const wSum = weights.reduce((s, w) => s + Math.max(0, w), 0);
  if (!weights.length || wSum <= 0) return weights.map(() => 0);
  const raw = weights.map((w) => (T * Math.max(0, w)) / wSum);
  const out = raw.map((v) => Math.floor(v));
  let rest = T - out.reduce((s, v) => s + v, 0);
  const order = raw.map((v, i) => [v - Math.floor(v), i] as [number, number]).sort((x, y) => y[0] - x[0] || x[1] - y[1]);
  for (let k = 0; rest > 0 && k < order.length; k++, rest--) out[order[k][1]] += 1;
  return out;
}

// 슬라이더 범위를 금액에 맞추고 눈금 글자도 같이 바꾼다 (1억원까지는 0~1억, 넘으면 1천만원 단위로 늘린다)
function setBonusSliderValue(amount: number): void {
  const slider = document.getElementById('bonus-slider') as HTMLInputElement | null;
  if (!slider) return;
  const v = Math.max(0, Math.round(amount));
  const max = Math.max(100000000, Math.ceil(v / 10000000) * 10000000);
  slider.max = String(max);
  slider.value = String(v);
  const won = (n: number) => {
    const eok = Math.floor(n / 100000000);
    const man = Math.round((n % 100000000) / 10000);
    return (eok ? `${eok}억` : '') + (man ? `${man.toLocaleString('ko-KR')}만` : '') + '원';
  };
  const mid = document.getElementById('bonus-scale-mid');
  const top = document.getElementById('bonus-scale-max');
  if (mid) mid.textContent = won(max / 2);
  if (top) top.textContent = won(max);
}

function getEffectiveMonthBonusTotal(): number {
  const yearNum = Number(dashYear) || 2026;
  if (bonusMode === 'INDIVIDUAL') {
    return getMonthActiveEmployees(yearNum, payrollMonth).reduce((s, e) => s + (Number(e.customBonus) || 0), 0);
  }
  const slider = document.getElementById('bonus-slider') as HTMLInputElement | null;
  return Number(slider?.value || 0);
}

function typeDisplay(e: any, skipSoleOwner: boolean): string {
  return skipSoleOwner ? '개인대표 (경비불산입)' : String(e.type || '');
}

// ==================== 상세 급여명세서 (보기 · 출력 · 이메일) ====================
type PayslipRecord = {
  empId: string;
  name: string;
  deptName: string;
  jobGrade: string;
  hireDate: string;
  email: string;
  typeLabel: string;
  year: number;
  month: number;
  earnings: Array<{ label: string; amount: number }>;
  deductions: Array<{ label: string; amount: number }>;
  grossPay: number;
  deductTotal: number;
  netPay: number;
  taxableMonthly: number;
  nonTaxTotal: number;
  dependents: number;
  employer: { nps: number; nhis: number; ltc: number; ei: number; iaci: number; total: number };
  employerItems: Array<{ label: string; amount: number }>;
  basis: string;
};
let payslipRecords: Record<string, PayslipRecord> = {};
let payrollDeductDetail = false;

function togglePayrollDeductDetail(): void {
  payrollDeductDetail = !payrollDeductDetail;
  renderPayrollSim();
}
const payslipSelected = new Set<string>();
let payslipMailConfig: any = null;

const slipNum = (n: number) => Math.round(Number(n) || 0).toLocaleString('ko-KR');

function buildPayslipHtml(r: PayslipRecord): string {
  const company = escHtml(companyProfile.name || '');
  const line = 'rgb(85,85,85)';
  const head = 'rgb(217,217,217)';
  const cell = `border-left:1px solid ${line};border-right:1px solid ${line};padding:2px 10px;height:17px;`;
  const rowsN = Math.max(12, r.earnings.length, r.deductions.length);
  let body = '';
  for (let i = 0; i < rowsN; i += 1) {
    const ea = r.earnings[i];
    const de = r.deductions[i];
    body += `<tr>
      <td style="${cell}text-align:center;">${ea ? escHtml(ea.label) : ''}</td>
      <td style="${cell}text-align:right;">${ea ? slipNum(ea.amount) : ''}</td>
      <td style="${cell}text-align:center;">${de ? escHtml(de.label) : ''}</td>
      <td style="${cell}text-align:right;">${de ? slipNum(de.amount) : ''}</td>
    </tr>`;
  }
  const hcell = `border:1px solid ${line};background:${head};padding:7px 10px;font-size:14px;`;
  const infoLabel = 'padding:5px 8px;white-space:nowrap;letter-spacing:1px;';
  const infoVal = 'padding:5px 8px;';
  return `<div style="width:760px;max-width:100%;margin:0 auto;background:rgb(255,255,255);color:rgb(17,17,17);font-family:'Malgun Gothic','Apple SD Gothic Neo','Noto Sans KR',sans-serif;font-size:12px;line-height:1.35;">
    <div style="text-align:center;font-size:21px;font-weight:700;margin:2px 0 12px;letter-spacing:1px;">${r.year}년 ${String(r.month).padStart(2, '0')}월분&nbsp;&nbsp;&nbsp;&nbsp;급여명세서</div>
    <table style="width:100%;border-collapse:collapse;background:${head};border:1px solid ${line};margin-bottom:6px;">
      <tr>
        <td style="${infoLabel}width:11%;">사원코드:</td><td style="${infoVal}width:22%;">${escHtml(r.empId)}</td>
        <td style="${infoLabel}width:11%;">사 원 명:</td><td style="${infoVal}width:22%;">${escHtml(r.name)}</td>
        <td style="${infoLabel}width:11%;">입 사 일:</td><td style="${infoVal}">${escHtml(r.hireDate)}</td>
      </tr>
      <tr>
        <td style="${infoLabel}">부&nbsp;&nbsp;&nbsp;&nbsp;서:</td><td style="${infoVal}">${escHtml(r.deptName)}</td>
        <td style="${infoLabel}">직&nbsp;&nbsp;&nbsp;&nbsp;급:</td><td style="${infoVal}">${escHtml(r.jobGrade || r.typeLabel)}</td>
        <td style="${infoLabel}">호&nbsp;&nbsp;&nbsp;&nbsp;봉:</td><td style="${infoVal}"></td>
      </tr>
    </table>
    <table style="width:100%;border-collapse:collapse;table-layout:fixed;border:1px solid ${line};">
      <thead><tr>
        <th style="${hcell}font-weight:500;letter-spacing:4px;">지급내역</th>
        <th style="${hcell}font-weight:500;letter-spacing:4px;">지급액</th>
        <th style="${hcell}font-weight:500;letter-spacing:4px;">공제내역</th>
        <th style="${hcell}font-weight:500;letter-spacing:4px;">공제액</th>
      </tr></thead>
      <tbody>${body}
        <tr>
          <td style="${cell}border-bottom:1px solid ${line};"></td>
          <td style="${cell}border-bottom:1px solid ${line};"></td>
          <td style="${hcell}text-align:center;letter-spacing:4px;">공제액계</td>
          <td style="${hcell}text-align:right;">${slipNum(r.deductTotal)}</td>
        </tr>
        <tr>
          <td style="${hcell}text-align:center;letter-spacing:4px;">지급액계</td>
          <td style="${hcell}text-align:right;">${slipNum(r.grossPay)}</td>
          <td style="${hcell}text-align:center;letter-spacing:2px;">차인지급액</td>
          <td style="${hcell}text-align:right;font-weight:700;">${slipNum(r.netPay)}</td>
        </tr>
      </tbody>
    </table>
    <div style="margin-top:6px;font-size:10px;color:rgb(85,85,85);">적용 기준: ${escHtml(r.basis)}. 국민연금은 기준소득월액 상·하한, 소득세는 간이세액 방식 추정치이며 연말정산에서 확정됩니다.</div>
    <table style="width:100%;border-collapse:collapse;margin-top:8px;font-size:12px;"><tr>
      <td style="text-align:left;">귀하의 노고에 감사드립니다.</td>
      <td style="text-align:right;">${company}</td>
    </tr></table>
  </div>`;
}

function updatePayslipBatchBar(): void {
  const n = payslipSelected.size;
  const total = Object.keys(payslipRecords).length;
  const label = document.getElementById('payslip-selected-label');
  if (label) {
    label.innerHTML =
      n > 0
        ? `<span class="font-semibold text-[var(--primary)]">${n}명 선택</span> <span class="text-[var(--muted-foreground)]">/ ${payrollMonth}월 재직 ${total}명</span>`
        : '명세서를 출력하거나 보낼 직원을 왼쪽에서 선택하세요.';
  }
  for (const id of ['payslip-batch-print', 'payslip-batch-email']) {
    const btn = document.getElementById(id) as HTMLButtonElement | null;
    if (btn) btn.disabled = n === 0;
  }
  const all = document.getElementById('payslip-select-all') as HTMLInputElement | null;
  if (all) {
    all.checked = total > 0 && n === total;
    all.indeterminate = n > 0 && n < total;
  }
}

function togglePayslipSelect(empId: string, on: boolean): void {
  if (on) payslipSelected.add(empId);
  else payslipSelected.delete(empId);
  updatePayslipBatchBar();
}

function togglePayslipSelectAll(on: boolean): void {
  payslipSelected.clear();
  if (on) Object.keys(payslipRecords).forEach((id) => payslipSelected.add(id));
  document.querySelectorAll<HTMLInputElement>('#payroll-tbody input[type="checkbox"]').forEach((cb) => (cb.checked = on));
  updatePayslipBatchBar();
}

function printPayslipRecords(recs: PayslipRecord[]): void {
  if (!recs.length) {
    showToast('출력할 급여명세서가 없습니다.');
    return;
  }
  const doc = `<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><title>${escHtml(`${recs[0].year}년 ${recs[0].month}월분 급여명세서`)}</title>
    <style>@page{size:A4;margin:14mm}html,body{margin:0;background:rgb(255,255,255)}.slip{padding:6mm 0;page-break-after:always;break-after:page}.slip:last-child{page-break-after:auto;break-after:auto}*{-webkit-print-color-adjust:exact;print-color-adjust:exact}</style>
    </head><body>${recs.map((r) => `<div class="slip">${buildPayslipHtml(r)}</div>`).join('')}</body></html>`;
  const frame = document.createElement('iframe');
  frame.setAttribute('aria-hidden', 'true');
  frame.style.cssText = 'position:fixed;right:0;bottom:0;width:0;height:0;border:0;visibility:hidden;';
  document.body.appendChild(frame);
  frame.onload = () => {
    const w = frame.contentWindow;
    if (!w) return;
    w.focus();
    w.print();
    setTimeout(() => frame.remove(), 60_000);
  };
  frame.srcdoc = doc;
}

function printSelectedPayslips(): void {
  printPayslipRecords(Array.from(payslipSelected).map((id) => payslipRecords[id]).filter(Boolean));
}

function printPayslip(empId: string): void {
  const r = payslipRecords[empId];
  if (r) printPayslipRecords([r]);
}

async function sendPayslipEmails(items: Array<{ rec: PayslipRecord; toEmail: string }>): Promise<void> {
  const rec0 = items[0]?.rec;
  if (!rec0) return;
  const periodYm = `${rec0.year}-${String(rec0.month).padStart(2, '0')}`;
  try {
    const res = await apiPost<any>('/api/payroll/payslips/email', {
      periodYm,
      items: items.map((it) => ({ empId: it.rec.empId, toEmail: it.toEmail, html: buildPayslipHtml(it.rec) })),
    });
    const failed = (res.results || []).filter((x: any) => x.state === 'FAILED');
    const head =
      res.mode === 'SMTP'
        ? `급여명세서 ${res.sentCount}건 발송 완료`
        : `모의 발송 ${res.simulatedCount}건 기록 (메일 발송 설정에서 SMTP를 등록하면 실제로 발송됩니다)`;
    showToast(failed.length ? `${head}, 실패 ${failed.length}건: ${failed.map((x: any) => `${x.empName} ${x.error}`).join(' / ')}` : head);
    if (activeKpiDrawer?.startsWith('PAYSLIP:')) void loadPayslipMailLogs(activeKpiDrawer.slice(8));
  } catch (err: any) {
    showToast(`급여명세서 이메일 전송 실패: ${err?.message || err}`);
  }
}

async function emailSelectedPayslips(): Promise<void> {
  const recs = Array.from(payslipSelected).map((id) => payslipRecords[id]).filter(Boolean);
  if (!recs.length) return;
  const ok = recs.filter((r) => /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(r.email));
  const missing = recs.filter((r) => !ok.includes(r));
  if (!ok.length) {
    showToast(`선택한 직원 모두 이메일이 등록되지 않았습니다 (${missing.map((r) => r.name).join(', ')}). 직원 정보에 이메일을 등록하거나 보기 창에서 받는 주소를 입력해 보내세요.`);
    return;
  }
  const msg =
    `${recs[0].year}년 ${recs[0].month}월분 급여명세서를 ${ok.length}명에게 이메일로 보냅니다.` +
    (missing.length ? `\n이메일이 없는 ${missing.length}명(${missing.map((r) => r.name).join(', ')})은 제외됩니다.` : '') +
    '\n계속할까요?';
  if (!window.confirm(msg)) return;
  await sendPayslipEmails(ok.map((rec) => ({ rec, toEmail: rec.email })));
}

async function emailPayslip(empId: string): Promise<void> {
  const rec = payslipRecords[empId];
  if (!rec) return;
  const input = document.getElementById('payslip-mail-to') as HTMLInputElement | null;
  const to = (input?.value || rec.email || '').trim();
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(to)) {
    showToast('받는 사람 이메일을 올바르게 입력하세요.');
    input?.focus();
    return;
  }
  if (!window.confirm(`${rec.name}님(${to})에게 ${rec.year}년 ${rec.month}월분 급여명세서를 보냅니다. 계속할까요?`)) return;
  await sendPayslipEmails([{ rec, toEmail: to }]);
}

async function loadPayslipMailConfig(force = false): Promise<any> {
  if (payslipMailConfig && !force) return payslipMailConfig;
  try {
    const res = await apiGet<any>('/api/payroll/payslip-mail/config');
    payslipMailConfig = res.config || null;
  } catch {
    payslipMailConfig = null;
  }
  return payslipMailConfig;
}

function payslipMailModeBadge(cfg: any): string {
  if (!cfg) return '<span class="text-[var(--muted-foreground)]">메일 설정을 불러오지 못했습니다.</span>';
  return cfg.mode === 'SMTP' && cfg.smtpReady
    ? `<span class="px-2 py-0.5 rounded bg-[var(--success)]/15 text-[var(--success)] font-medium">SMTP 발송 · ${escHtml(cfg.senderEmail)}</span>`
    : '<span class="px-2 py-0.5 rounded bg-[var(--warning)]/15 text-[var(--warning)] font-medium">모의 발송 (실제 메일은 나가지 않고 이력만 남습니다)</span>';
}

async function loadPayslipMailLogs(empId: string): Promise<void> {
  const box = document.getElementById('payslip-mail-logs');
  const rec = payslipRecords[empId];
  if (!box || !rec) return;
  try {
    const res = await apiGet<any>(
      `/api/payroll/payslips/email-logs?periodYm=${rec.year}-${String(rec.month).padStart(2, '0')}&empId=${encodeURIComponent(empId)}`,
    );
    const logs = res.logs || [];
    const stateLabel: Record<string, string> = { SENT: '발송', SIMULATED: '모의 발송', FAILED: '실패' };
    box.innerHTML = logs.length
      ? logs
          .slice(0, 8)
          .map(
            (l: any) => `<div class="flex items-center justify-between gap-2 py-1.5 border-b border-[var(--card-border)] last:border-0">
              <span class="truncate">${escHtml(String(l.createdAt || '').replace('T', ' ').slice(0, 16))} · ${escHtml(l.toEmail)}</span>
              <span class="shrink-0 font-medium ${l.state === 'FAILED' ? 'text-[var(--danger)]' : l.state === 'SENT' ? 'text-[var(--success)]' : 'text-[var(--warning)]'}" title="${escHtml(l.error || '')}">${stateLabel[l.state] || escHtml(l.state)}</span>
            </div>`,
          )
          .join('')
      : '<div class="text-[var(--muted-foreground)]">이번 달 발송 이력이 없습니다.</div>';
  } catch {
    box.innerHTML = '<div class="text-[var(--muted-foreground)]">발송 이력을 불러오지 못했습니다.</div>';
  }
}

function widenDrawerForPayslip(): void {
  const drawer = document.getElementById('kpi-drawer');
  if (!drawer) return;
  if (!drawer.dataset.prevWidth) drawer.dataset.prevWidth = drawer.style.width || '520px';
  const want = Math.min(860, window.innerWidth - 24);
  if ((parseInt(drawer.style.width, 10) || 520) < want) drawer.style.width = `${want}px`;
}

function renderPayslipDrawer(empId: string, keepInput = false): void {
  const rec = payslipRecords[empId];
  const body = document.getElementById('drawer-body');
  if (!body) return;
  if (!rec) {
    body.innerHTML = '<div class="text-[var(--muted-foreground)]">이번 달 재직 인원이 아니어서 급여명세서가 없습니다.</div>';
    return;
  }
  const prevTo = keepInput ? (document.getElementById('payslip-mail-to') as HTMLInputElement | null)?.value : undefined;
  const hdr = document.getElementById('drawer-header-actions');
  if (hdr) {
    hdr.innerHTML = `
      <button type="button" onclick="printPayslip('${escHtml(rec.empId)}')" class="btn-secondary h-8 px-3 rounded-lg text-xs font-medium inline-flex items-center gap-1 focus-ring">${svgIcon('printer', 14)}<span>출력</span></button>
      <button type="button" onclick="emailPayslip('${escHtml(rec.empId)}')" class="btn-primary h-8 px-3 rounded-lg text-xs font-medium inline-flex items-center gap-1 focus-ring">${svgIcon('mail', 14)}<span>이메일 전송</span></button>`;
  }
  document.getElementById('drawer-period-badge')!.textContent = `${rec.year}년 ${rec.month}월분`;
  document.getElementById('drawer-title')!.textContent = `${rec.name} 급여명세서`;
  document.getElementById('drawer-subtitle')!.textContent = `${rec.empId} · ${rec.typeLabel}${rec.deptName ? ' · ' + rec.deptName : ''}`;
  const toVal = prevTo !== undefined ? prevTo : rec.email;
  const er = rec.employer;
  body.innerHTML = `
    <div class="p-3 rounded-xl bg-[var(--content)] border border-[var(--card-border)] space-y-2">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <label for="payslip-mail-to" class="font-medium">받는 사람 이메일</label>
        <div class="flex items-center gap-2"><span id="payslip-mail-mode">${payslipMailModeBadge(payslipMailConfig)}</span>
          <button type="button" onclick="openPayslipMailSettings()" class="text-[var(--primary)] underline-offset-2 hover:underline">메일 발송 설정 (설정 메뉴)</button></div>
      </div>
      <input id="payslip-mail-to" type="email" value="${escHtml(toVal)}" placeholder="example@company.com"
        class="w-full h-9 px-3 rounded-lg bg-[var(--card)] border border-[var(--border)] focus-ring" />
      ${rec.email ? '' : '<p class="text-[var(--warning)]">직원 정보에 이메일이 없습니다. 여기에 입력한 주소로 이번 명세서만 보냅니다.</p>'}
    </div>
    <div class="rounded-xl p-4 overflow-x-auto" style="background:rgb(255,255,255);">${buildPayslipHtml(rec)}</div>
    <div class="grid grid-cols-2 gap-3">
      <div class="p-3 rounded-xl bg-[var(--content)] border border-[var(--card-border)] space-y-1.5 tabular-nums">
        <div class="font-semibold mb-1">과세 기준</div>
        <div class="flex justify-between"><span class="text-[var(--muted-foreground)]">과세 대상 급여</span><span>${fmt(rec.taxableMonthly)}</span></div>
        <div class="flex justify-between"><span class="text-[var(--muted-foreground)]">비과세 합계</span><span class="text-[var(--primary)]">${fmt(rec.nonTaxTotal)}</span></div>
        <div class="flex justify-between"><span class="text-[var(--muted-foreground)]">공제 대상 가족 수</span><span>${rec.dependents}명</span></div>
        <p class="text-[var(--muted-foreground)] pt-1">소득세는 간이세액 방식의 연 환산 추정치이며, 연말정산에서 확정됩니다.</p>
      </div>
      <div class="p-3 rounded-xl bg-[var(--content)] border border-[var(--card-border)] space-y-1.5 tabular-nums">
        <div class="font-semibold mb-1">회사 부담 4대보험</div>
        <div class="flex justify-between"><span class="text-[var(--muted-foreground)]">국민연금</span><span>${fmt(er.nps)}</span></div>
        <div class="flex justify-between"><span class="text-[var(--muted-foreground)]">건강보험·장기요양</span><span>${fmt(er.nhis + er.ltc)}</span></div>
        <div class="flex justify-between"><span class="text-[var(--muted-foreground)]">고용보험·산재보험</span><span>${fmt(er.ei + er.iaci)}</span></div>
        <div class="flex justify-between font-semibold border-t border-[var(--card-border)] pt-1.5"><span>합계</span><span>${fmt(er.total)}</span></div>
      </div>
    </div>
    <div class="p-3 rounded-xl bg-[var(--content)] border border-[var(--card-border)]">
      <div class="font-semibold mb-1.5">이번 달 이메일 발송 이력</div>
      <div id="payslip-mail-logs" class="text-[11px]">불러오는 중...</div>
    </div>`;
  void loadPayslipMailLogs(empId);
  if (!payslipMailConfig) {
    void loadPayslipMailConfig().then((cfg) => {
      const el = document.getElementById('payslip-mail-mode');
      if (el) el.innerHTML = payslipMailModeBadge(cfg);
    });
  }
}

function openPayslipDrawer(empId: string): void {
  if (!payslipRecords[empId]) {
    showToast('이번 달 급여명세서를 찾을 수 없습니다.');
    return;
  }
  activeKpiDrawer = `PAYSLIP:${empId}`;
  widenDrawerForPayslip();
  renderPayslipDrawer(empId);
  const overlay = document.getElementById('kpi-drawer-overlay')!;
  const drawer = document.getElementById('kpi-drawer')!;
  overlay.classList.remove('hidden');
  drawer.setAttribute('aria-hidden', 'false');
  requestAnimationFrame(() => {
    if (activeKpiDrawer) drawer.classList.remove('translate-x-full');
  });
  pushOverlayHistory('drawer');
}

function renderPayslipMailSettings(): void {
  const body = document.getElementById('settings-payslip-mail');
  if (!body) return;
  const cfg = payslipMailConfig || {};
  const canEdit = isCurrentUserAdmin;
  const dis = canEdit ? '' : 'disabled';
  const inp = 'w-full h-9 px-3 rounded-lg bg-[var(--card)] border border-[var(--border)] focus-ring disabled:opacity-60';
  const field = (label: string, html: string, hint = '') =>
    `<label class="block space-y-1"><span class="font-medium">${label}</span>${html}${hint ? `<span class="block text-[var(--muted-foreground)]">${hint}</span>` : ''}</label>`;
  body.innerHTML = `
    <div class="p-3 rounded-xl bg-[var(--content)] border border-[var(--card-border)] space-y-1">
      <div>${payslipMailModeBadge(cfg)}</div>
      <p class="text-[var(--muted-foreground)]">${
        cfg.isDefault
          ? '아직 등록된 설정이 없어 임시 기본값(모의 발송)으로 동작합니다. 회사 메일 계정을 등록하고 발송 방식을 SMTP로 바꾸면 실제로 발송됩니다.'
          : '저장된 설정으로 발송합니다. 비밀번호는 저장 후 다시 표시되지 않습니다.'
      }</p>
      ${canEdit ? '' : '<p class="text-[var(--warning)]">설정은 관리자만 바꿀 수 있습니다.</p>'}
    </div>
    <div class="grid grid-cols-2 gap-3">
      ${field('발송 방식', `<select id="pm-mode" ${dis} class="${inp}"><option value="SIMULATE" ${cfg.mode !== 'SMTP' ? 'selected' : ''}>모의 발송 (이력만 기록)</option><option value="SMTP" ${cfg.mode === 'SMTP' ? 'selected' : ''}>SMTP 실제 발송</option></select>`)}
      ${field('보안 연결', `<select id="pm-security" ${dis} class="${inp}">${['STARTTLS', 'SSL', 'NONE'].map((v) => `<option value="${v}" ${cfg.security === v ? 'selected' : ''}>${v === 'NONE' ? '사용 안 함' : v}</option>`).join('')}</select>`)}
      ${field('SMTP 서버', `<input id="pm-host" ${dis} class="${inp}" value="${escHtml(cfg.smtpHost || '')}" placeholder="smtp.gmail.com" />`)}
      ${field('포트', `<input id="pm-port" ${dis} type="number" class="${inp}" value="${escHtml(cfg.smtpPort || 587)}" />`, 'STARTTLS 587, SSL 465')}
      ${field('로그인 계정', `<input id="pm-user" ${dis} class="${inp}" value="${escHtml(cfg.username || '')}" autocomplete="off" />`)}
      ${field('비밀번호(앱 비밀번호)', `<input id="pm-pass" ${dis} type="password" class="${inp}" autocomplete="new-password" placeholder="${cfg.hasPassword ? '저장됨 (바꿀 때만 입력)' : ''}" />`)}
      ${field('보내는 사람 이름', `<input id="pm-sender-name" ${dis} class="${inp}" value="${escHtml(cfg.senderName || '')}" />`)}
      ${field('보내는 사람 이메일', `<input id="pm-sender-email" ${dis} type="email" class="${inp}" value="${escHtml(cfg.senderEmail || '')}" />`)}
      ${field('회신 주소', `<input id="pm-reply" ${dis} type="email" class="${inp}" value="${escHtml(cfg.replyTo || '')}" placeholder="비우면 보내는 사람 주소" />`)}
      ${field('메일 제목', `<input id="pm-subject" ${dis} class="${inp}" value="${escHtml(cfg.subjectTemplate || '')}" />`, '{company} {year} {month} {name} 를 넣을 수 있습니다')}
    </div>
    ${field('본문 안내 문구', `<textarea id="pm-intro" ${dis} rows="3" class="w-full px-3 py-2 rounded-lg bg-[var(--card)] border border-[var(--border)] focus-ring disabled:opacity-60">${escHtml(cfg.bodyIntro || '')}</textarea>`)}
    ${
      canEdit
        ? `<div class="flex justify-end gap-2">
            ${cfg.hasPassword ? '<button type="button" onclick="savePayslipMailSettings(true)" class="btn-secondary h-9 px-3 rounded-lg font-medium focus-ring">저장된 비밀번호 삭제</button>' : ''}
            <button type="button" onclick="savePayslipMailSettings(false)" class="btn-primary h-9 px-4 rounded-lg font-medium focus-ring">설정 저장</button>
          </div>`
        : ''
    }`;
}

async function openPayslipMailSettings(): Promise<void> {
  // 메일 발송 설정은 네비게이션의 설정 메뉴에 있다
  if (activeKpiDrawer) closeKpiDrawer();
  switchTab('settings');
  await loadSettingsPayrollCards();
  document.getElementById('settings-payslip-mail')?.scrollIntoView({ behavior: 'smooth', block: 'center' });
}

async function loadSettingsPayrollCards(): Promise<void> {
  const tierSel = document.getElementById('cfg-ins-size-tier') as HTMLSelectElement | null;
  if (tierSel) tierSel.value = String(companyProfile.insSizeTier || 'AUTO');
  const iaciEl = document.getElementById('cfg-iaci-rate') as HTMLInputElement | null;
  if (iaciEl) iaciEl.value = String(companyProfile.iaciRatePct ?? 1.47);
  renderInsuranceBasisSummary();
  if (!hasPerm('payroll')) {
    const box = document.getElementById('settings-payslip-mail');
    if (box) box.innerHTML = '<div class="text-[var(--muted-foreground)]">급여·보너스 권한이 있는 계정만 볼 수 있습니다.</div>';
    return;
  }
  await loadPayslipMailConfig(true);
  renderPayslipMailSettings();
}

function renderInsuranceBasisSummary(): void {
  const box = document.getElementById('settings-ins-basis-summary');
  if (!box) return;
  const ins = getActiveInsuranceRates();
  box.innerHTML = `<div class="text-[var(--foreground)] font-medium mb-1">현재 적용 요율</div>${escHtml(insuranceBasisText(ins))}<div class="mt-1.5">고용보험 사업주 부담은 실업급여 ${pctLabel(ins.eiWorkerRate)}에 사업장 규모별 고용안정·직업능력개발 요율을 더합니다(보험료징수법 시행령 제12조). 산재보험은 전액 사업주 부담이며 근로복지공단이 통지한 사업종류별 요율을 입력하세요. 대표·등기임원은 고용·산재보험에서 제외합니다.</div>`;
}

async function saveInsuranceBasisSettings(): Promise<void> {
  const tier = (document.getElementById('cfg-ins-size-tier') as HTMLSelectElement | null)?.value || 'AUTO';
  const iaci = Number((document.getElementById('cfg-iaci-rate') as HTMLInputElement | null)?.value || 0);
  if (!(iaci > 0 && iaci < 20)) {
    showToast('산재보험료율은 0보다 크고 20% 미만으로 입력하세요.');
    return;
  }
  try {
    await apiPut('/api/company', { insSizeTier: tier, iaciRatePct: iaci });
    companyProfile.insSizeTier = tier;
    companyProfile.iaciRatePct = iaci;
    renderInsuranceBasisSummary();
    renderPayrollSim();
    showToast('4대보험 적용 기준을 저장했습니다. 급여 계산에 바로 반영됩니다.');
  } catch (err: any) {
    showToast(err?.message || '4대보험 적용 기준 저장 실패');
  }
}

async function savePayslipMailSettings(clearPassword: boolean): Promise<void> {
  const v = (id: string) => ((document.getElementById(id) as HTMLInputElement | null)?.value || '').trim();
  const body: any = {
    mode: v('pm-mode') || 'SIMULATE',
    security: v('pm-security') || 'STARTTLS',
    smtpHost: v('pm-host'),
    smtpPort: Number(v('pm-port')) || 587,
    username: v('pm-user'),
    senderName: v('pm-sender-name'),
    senderEmail: v('pm-sender-email'),
    replyTo: v('pm-reply'),
    subjectTemplate: v('pm-subject'),
    bodyIntro: v('pm-intro'),
    clearPassword,
  };
  const pw = (document.getElementById('pm-pass') as HTMLInputElement | null)?.value || '';
  if (pw) body.password = pw;
  try {
    const res = await apiPut<any>('/api/payroll/payslip-mail/config', body);
    payslipMailConfig = res.config || null;
    renderPayslipMailSettings();
    showToast(payslipMailConfig?.mode === 'SMTP' ? '메일 발송 설정을 저장했습니다. 이제 실제로 발송됩니다.' : '메일 발송 설정을 저장했습니다 (모의 발송).');
  } catch (err: any) {
    showToast(`메일 발송 설정 저장 실패: ${err?.message || err}`);
  }
}

// 근태에서 산정한 직원별 연장·야간·휴일수당 (급여 결산과 같은 값을 명세서에 넣는다)
const payrollOvertimeCache: Record<string, Record<string, number>> = {};
const payrollOvertimeLoading = new Set<string>();

function ensurePayrollOvertime(ym: string): void {
  if (payrollOvertimeCache[ym] || payrollOvertimeLoading.has(ym) || !hasPerm('payroll_view')) return;
  payrollOvertimeLoading.add(ym);
  apiGet<any>(`/api/payroll/attendance?workYm=${encodeURIComponent(ym)}`)
    .then((res) => {
      const map: Record<string, number> = {};
      for (const r of res?.employees || []) map[String(r.empId)] = (map[String(r.empId)] || 0) + (Number(r.overtimePayKrw) || 0);
      payrollOvertimeCache[ym] = map;
      renderPayrollSim();
    })
    .catch(() => {
      payrollOvertimeCache[ym] = {};
    })
    .finally(() => payrollOvertimeLoading.delete(ym));
}

function invalidatePayrollOvertime(ym?: string): void {
  if (ym) delete payrollOvertimeCache[ym];
  else Object.keys(payrollOvertimeCache).forEach((k) => delete payrollOvertimeCache[k]);
}

function renderPayrollSim(): void {
  const slider = document.getElementById('bonus-slider') as HTMLInputElement | null;
  if (!slider) return;
  const yearNum = Number(dashYear) || 2026;
  const otYm = `${String(yearNum).padStart(4, '0')}-${String(payrollMonth).padStart(2, '0')}`;
  ensurePayrollOvertime(otYm);
  const otMap = payrollOvertimeCache[otYm] || {};
  const monthEmps = getMonthActiveEmployees(yearNum, payrollMonth);
  const prevMonthCount = payrollMonth > 1 ? getMonthActiveEmployees(yearNum, payrollMonth - 1).length : monthEmps.length;
  const deltaHead = payrollMonth > 1 ? monthEmps.length - prevMonthCount : 0;
  const B = getEffectiveMonthBonusTotal();
  document.getElementById('bonus-display')!.textContent = fmt(B);
  const summaryBar = document.getElementById('payroll-summary-bar');

  if (monthEmps.length === 0) {
    document.getElementById('payroll-tbody')!.innerHTML =
      `<tr><td colspan="10" class="py-6 px-4 text-center text-[var(--muted-foreground)]">${yearNum}년 ${payrollMonth}월 재직 중인 임직원이 없습니다. 상단 '+ 직원 등록'으로 추가하세요.</td></tr>`;
    payslipRecords = {};
    payslipSelected.clear();
    updatePayslipBatchBar();
    if (summaryBar) summaryBar.innerHTML = `<span class="text-[var(--muted-foreground)]">${payrollMonth}월 재직 인원이 0명입니다.</span>`;
    document.getElementById('sim-ins-delta')!.textContent = fmt(0);
    document.getElementById('sim-tax-saving')!.textContent = fmt(0);
    document.getElementById('sim-net-cashout')!.textContent = fmt(0);
    return;
  }

  const ins = getActiveInsuranceRates();
  const isIndiv = companyProfile.bizType === 'INDIVIDUAL';
  const monthCalc = monthEmps.map((e) => {
    const isOwner = e.rawType === 'CORP_CEO' || e.rawType === 'SOLE_OWNER';
    const rawBase = Number(e.base) || 0;
    // 소득세법 시행령 제12조·제17조의2: 식대·자가운전보조금·연구보조비는 월 20만원까지만 비과세
    const rawNonTax =
      Math.min(200000, Number(e.meal) || 0) +
      Math.min(200000, Number(e.carAllowance) || 0) +
      (Number(e.childcareAllowance) || 0) +
      Math.min(200000, Number(e.researchAllowance) || 0);
    const { workedDays, daysInMonth } = calcMonthProration(e, yearNum, payrollMonth);
    const isProrated = workedDays < daysInMonth;
    const base = isProrated ? floor10(Math.floor((rawBase * workedDays) / daysInMonth)) : rawBase;
    const nonTaxTotal = isProrated ? Math.min(base, floor10(Math.floor((rawNonTax * workedDays) / daysInMonth))) : rawNonTax;
    return { e, isOwner, rawBase, base, nonTaxTotal, workedDays, daysInMonth, isProrated };
  });
  const totalBase = monthCalc.reduce((s, item) => s + item.base, 0);
  const staffCount = monthCalc.filter((item) => !item.isOwner).length;

  let companyBase = 0;
  let companyNonTax = 0;
  let companyBonus = 0;
  let companyEmpDeduct = 0;
  let companyNetPay = 0;
  let companyErIns = 0;
  let companyOt = 0;
  let ownerBonusTotal = 0;

  // 상여 배분: 직원별로 반올림하면 합계가 총액과 1원씩 어긋나므로 최대잔여법으로 총액을 정확히 맞춘다
  const bonusWeights = monthCalc.map((item) =>
    bonusMode === 'PROPORTIONAL' && totalBase > 0 ? item.base : bonusMode === 'STAFF_ONLY' ? (item.isOwner ? 0 : 1) : 1
  );
  const bonusAlloc = bonusMode === 'INDIVIDUAL' ? monthCalc.map(() => 0) : allocateByWeights(B, bonusWeights);
  // 상단 '추가 4대보험'은 실제 재직자 기준으로, 상여가 없을 때와 비교한 사업주 부담 증가분이다
  let simBonusInsWeighted = 0;
  payslipRecords = {};

  document.getElementById('payroll-tbody')!.innerHTML = monthCalc
    .map(({ e, isOwner, rawBase, base, nonTaxTotal, workedDays, daysInMonth, isProrated }, rowIdx) => {
      const skipSoleOwner = isIndiv && isOwner;
      const monthlyTaxable = Math.max(0, base - nonTaxTotal);

      const monthBonus = bonusMode === 'INDIVIDUAL' ? Number(e.customBonus) || 0 : bonusAlloc[rowIdx] || 0;
      const ot = Math.max(0, Number(otMap[String(e.id)]) || 0);
      // 건강·장기요양·고용·산재는 당월 보수(급여+상여+연장수당) 기준, 국민연금은 기준소득월액 기준
      const insPay = monthlyTaxable + monthBonus + ot;
      if (isOwner) ownerBonusTotal += monthBonus;

      // Employer 4대보험 (당월 급여 + 상여 합산, backend calculate_monthly_payroll_settlement와 동일 수식)
      const npsBase = Math.min(ins.npsCap, Math.max(ins.npsMin, monthlyTaxable));
      const npsAfter = Math.min(ins.npsCap, Math.max(ins.npsMin, monthlyTaxable + monthBonus / 12));
      const npsEr = skipSoleOwner ? 0 : floor10(npsBase * ins.npsRate) + floor10(12 * Math.max(0, npsAfter - npsBase) * ins.npsRate);
      const nhisBaseEr = skipSoleOwner ? 0 : floor10(insPay * ins.nhisRate);
      const ltcEr = skipSoleOwner ? 0 : floor10(nhisBaseEr * ins.ltcRateOfNhis);
      // 대표·등기임원은 고용보험·산재보험 적용 대상이 아니다 (근로자성이 없는 임원)
      const noEiIaci = isOwner || String(e.rawType || '').toUpperCase() === 'EXECUTIVE';
      const eiUnempEr = noEiIaci ? 0 : floor10(insPay * ins.eiWorkerRate);
      const eiStabEr = noEiIaci ? 0 : floor10(insPay * ins.eiStabRate);
      const eiEr = eiUnempEr + eiStabEr;
      const iaciEr = noEiIaci ? 0 : floor10(insPay * ins.iaciRate);
      const erInsTotal = npsEr + nhisBaseEr + ltcEr + eiEr + iaciEr;

      // Worker deductions (국민연금·건강보험·장기요양·고용보험·간이소득세)
      const empNps = skipSoleOwner ? 0 : floor10(npsBase * ins.npsRate);
      const empNhis = skipSoleOwner ? 0 : floor10(insPay * ins.nhisRate);
      const empLtc = skipSoleOwner ? 0 : floor10(empNhis * ins.ltcRateOfNhis);
      const empEi = noEiIaci ? 0 : floor10(insPay * ins.eiWorkerRate);
      const empInsOnly = empNps + empNhis + empLtc + empEi;
      // 원천징수 연환산에는 정기 급여분 보험료만 12배하고, 상여·연장수당으로 늘어난 보험료는 한 번만 공제한다
      const regNhis = skipSoleOwner ? 0 : floor10(monthlyTaxable * ins.nhisRate);
      const empInsRegular = empNps + regNhis + (skipSoleOwner ? 0 : floor10(regNhis * ins.ltcRateOfNhis)) + (noEiIaci ? 0 : floor10(monthlyTaxable * ins.eiWorkerRate));
      const taxParts = skipSoleOwner
        ? { incomeTax: 0, localTax: 0 }
        : withholdingParts(monthlyTaxable, monthBonus + ot, Number(e.dep) || 1, empInsRegular, Math.max(0, empInsOnly - empInsRegular));
      const empTax = taxParts.incomeTax + taxParts.localTax;
      const empDeductTotal = empInsOnly + empTax;
      const netPay = Math.max(0, base + monthBonus + ot - empDeductTotal);

      // 상세 급여명세서 (지급 내역은 기본급과 수당으로 나누고, 공제 내역은 4대보험·소득세·지방소득세로 나눈다)
      const prorate = (v: number) => (isProrated ? floor10(Math.floor(((Number(v) || 0) * workedDays) / daysInMonth)) : Number(v) || 0);
      let remainForAllow = base;
      const allowItems: Array<{ label: string; amount: number }> = [];
      for (const [label, raw] of [
        ['식대', e.meal],
        ['자가운전보조금', e.carAllowance],
        ['보육수당', e.childcareAllowance],
        ['연구보조비', e.researchAllowance],
      ] as Array<[string, number]>) {
        const amt = Math.min(remainForAllow, prorate(raw));
        if (amt > 0) {
          allowItems.push({ label, amount: amt });
          remainForAllow -= amt;
        }
      }
      const earnings = [{ label: isProrated ? `기본급(일할 ${workedDays}/${daysInMonth}일)` : '기본급', amount: remainForAllow }, ...allowItems];
      if (ot > 0) earnings.push({ label: '연장·야간·휴일수당', amount: ot });
      if (monthBonus > 0) earnings.push({ label: '상여', amount: monthBonus });
      const deductions = [
        { label: `국민연금 ${pctLabel(ins.npsRate)}`, amount: empNps },
        { label: `건강보험 ${pctLabel(ins.nhisRate)}`, amount: empNhis },
        { label: `장기요양 ${pctLabel(ins.ltcRateOfNhis)}`, amount: empLtc },
        { label: `고용보험 ${pctLabel(ins.eiWorkerRate)}`, amount: empEi },
        { label: '소득세', amount: taxParts.incomeTax },
        { label: '지방소득세', amount: taxParts.localTax },
      ].filter((d) => d.amount > 0);
      const employerItems = [
        { label: `국민연금 ${pctLabel(ins.npsRate)}`, amount: skipSoleOwner ? 0 : floor10(npsBase * ins.npsRate) },
        // 상여로 다음 해 기준소득월액이 오르면 12개월간 늘어나는 회사 부담분을 미리 잡는다
        { label: '국민연금 상여 반영 증가분 (12개월 추정)', amount: skipSoleOwner ? 0 : npsEr - floor10(npsBase * ins.npsRate) },
        { label: `건강보험 ${pctLabel(ins.nhisRate)}`, amount: nhisBaseEr },
        { label: `장기요양 건보료의 ${pctLabel(ins.ltcRateOfNhis)}`, amount: ltcEr },
        { label: `고용보험 실업급여 ${pctLabel(ins.eiWorkerRate)}`, amount: eiUnempEr },
        { label: `고용안정·직업능력개발 ${pctLabel(ins.eiStabRate)}`, amount: eiStabEr },
        { label: `산재보험 ${pctLabel(ins.iaciRate)}`, amount: iaciEr },
      ];
      payslipRecords[e.id] = {
        empId: String(e.id),
        name: String(e.name || ''),
        deptName: String(e.deptName || ''),
        jobGrade: String(e.jobGrade || ''),
        hireDate: String(e.hireDate || ''),
        email: String(e.email || ''),
        typeLabel: String(typeDisplay(e, skipSoleOwner)),
        year: yearNum,
        month: payrollMonth,
        earnings,
        deductions,
        grossPay: base + monthBonus + ot,
        deductTotal: empDeductTotal,
        netPay,
        taxableMonthly: monthlyTaxable,
        nonTaxTotal,
        dependents: Number(e.dep) || 1,
        employer: { nps: npsEr, nhis: nhisBaseEr, ltc: ltcEr, ei: eiEr, iaci: iaciEr, total: erInsTotal },
        employerItems,
        basis: `${insuranceBasisText(ins)}${noEiIaci ? ' · 대표·임원은 고용·산재보험 제외' : ''}`,
      };

      companyBase += base;
      companyNonTax += nonTaxTotal;
      companyBonus += monthBonus;
      companyEmpDeduct += empDeductTotal;
      companyNetPay += netPay;
      companyErIns += erInsTotal;
      companyOt += ot;

      // 상여가 없을 때의 사업주 부담과 비교한 증가분 (위 표와 같은 수식)
      const erNoBonus =
        (skipSoleOwner ? 0 : floor10(npsBase * ins.npsRate)) +
        (skipSoleOwner ? 0 : floor10((monthlyTaxable + ot) * ins.nhisRate) + floor10(floor10((monthlyTaxable + ot) * ins.nhisRate) * ins.ltcRateOfNhis)) +
        (noEiIaci ? 0 : floor10((monthlyTaxable + ot) * ins.eiWorkerRate) + floor10((monthlyTaxable + ot) * ins.eiStabRate) + floor10((monthlyTaxable + ot) * ins.iaciRate));
      simBonusInsWeighted += Math.max(0, erInsTotal - erNoBonus);

      const typeDisplayLabel = typeDisplay(e, skipSoleOwner);
      const nonTaxTitle = `식대 ${fmt(e.meal || 0)} · 차량 ${fmt(e.carAllowance || 0)} · 보육 ${fmt(e.childcareAllowance || 0)} · 연구 ${fmt(e.researchAllowance || 0)}`;
      const isNewThisMonth = String(e.hireDate || '').slice(0, 7) === `${String(yearNum).padStart(4, '0')}-${String(payrollMonth).padStart(2, '0')}`;
      const newBadge = isNewThisMonth
        ? '<span class="ml-1 px-1.5 py-0.5 rounded bg-[var(--success)]/15 text-[var(--success)] text-[10px] font-medium">입사</span>'
        : '';
      const prorationBadge = isProrated
        ? `<span class="ml-1 px-1.5 py-0.5 rounded bg-[var(--warning)]/15 text-[var(--warning)] text-[10px] font-medium" title="일할계산: 월 ${fmt(rawBase)} × ${workedDays}/${daysInMonth}일">일할 ${workedDays}/${daysInMonth}</span>`
        : '';

      const checked = payslipSelected.has(String(e.id)) ? 'checked' : '';
      return `<tr onclick="openEditEmployeeModal('${escHtml(e.id)}')" title="클릭하여 임직원 급여·비과세·보너스·입사/퇴사일 수정" class="cursor-pointer hover:bg-[var(--content)]/80 transition-colors">
        <td class="py-2.5 pl-4 pr-1 w-8" onclick="event.stopPropagation()"><input type="checkbox" ${checked} onclick="event.stopPropagation(); togglePayslipSelect('${escHtml(e.id)}', this.checked)" aria-label="${escHtml(e.name)} 급여명세서 선택" class="w-4 h-4 align-middle accent-[var(--primary)] cursor-pointer" /></td>
        <td class="py-2.5 px-3 whitespace-nowrap"><span class="tabular-nums text-[var(--muted-foreground)]">${escHtml(e.id)}</span> <span class="font-medium">${escHtml(e.name)}</span>${newBadge}${prorationBadge}</td>
        <td class="py-2.5 px-3 whitespace-nowrap">${escHtml(typeDisplayLabel)}</td>
        <td class="py-2.5 px-3 text-right tabular-nums whitespace-nowrap" title="${isProrated ? escHtml(`일할계산: ${fmt(rawBase)} × ${workedDays}/${daysInMonth}일`) : ''}">${fmt(base)}${ot > 0 ? `<div class="text-[10px] text-[var(--muted-foreground)]">+ 연장수당 ${fmt(ot)}</div>` : ''}</td>
        <td class="py-2.5 px-3 text-right tabular-nums whitespace-nowrap text-[var(--primary)]" title="${escHtml(nonTaxTitle)}">${fmt(nonTaxTotal)}</td>
        <td class="py-2.5 px-3 text-right tabular-nums font-medium whitespace-nowrap">${fmt(monthBonus)}</td>
        <td class="py-2.5 px-3 text-right tabular-nums whitespace-nowrap text-[var(--muted-foreground)] align-top">${fmt(empDeductTotal)}${
          payrollDeductDetail
            ? `<div class="mt-1 space-y-0.5 text-[10px] font-normal">${deductions.map((d) => `<div class="flex justify-between gap-3"><span>${escHtml(d.label)}</span><span>${fmt(d.amount)}</span></div>`).join('')}</div>`
            : ''
        }</td>
        <td class="py-2.5 px-3 text-right tabular-nums font-semibold whitespace-nowrap text-[var(--success)]">${fmt(netPay)}</td>
        <td class="py-2.5 px-3 text-right tabular-nums whitespace-nowrap align-top">${fmt(erInsTotal)}${
          payrollDeductDetail
            ? `<div class="mt-1 space-y-0.5 text-[10px] font-normal text-[var(--muted-foreground)]">${employerItems.filter((d) => d.amount > 0).map((d) => `<div class="flex justify-between gap-3"><span>${escHtml(d.label)}</span><span>${fmt(d.amount)}</span></div>`).join('')}</div>`
            : ''
        }</td>
        <td class="py-2 px-4 text-center whitespace-nowrap" onclick="event.stopPropagation()">
          <button type="button" onclick="event.stopPropagation(); openPayslipDrawer('${escHtml(e.id)}')" aria-label="${escHtml(e.name)} 급여명세서 보기"
            class="btn-secondary h-7 px-2.5 rounded-md inline-flex items-center gap-1 font-medium focus-ring hover:border-[var(--primary)]">${svgIcon('file-text', 13)}<span>보기</span></button>
        </td>
      </tr>`;
    })
    .join('');
  for (const id of Array.from(payslipSelected)) if (!payslipRecords[id]) payslipSelected.delete(id);
  updatePayslipBatchBar();
  if (activeKpiDrawer?.startsWith('PAYSLIP:')) renderPayslipDrawer(activeKpiDrawer.slice(8), true);

  lastPayrollPreview = { count: monthCalc.length, gross: companyBase + companyBonus, bonus: companyBonus, ot: companyOt, erIns: companyErIns };
  if (summaryBar) {
    const companyGross = companyBase + companyBonus;
    const companyTotalCost = companyGross + companyOt + companyErIns;
    const deltaLabel =
      deltaHead > 0
        ? ` <span class="text-[var(--success)]">(전월 대비 +${deltaHead}명)</span>`
        : deltaHead < 0
        ? ` <span class="text-[var(--warning)]">(전월 대비 ${deltaHead}명)</span>`
        : '';
    summaryBar.innerHTML = `
      <span class="font-semibold text-[var(--primary)]">${payrollMonth}월 재직 ${monthEmps.length}명${deltaLabel}</span>
      <div class="flex flex-wrap items-center gap-x-4 gap-y-1 text-[var(--muted-foreground)]">
        <span>급여+상여 <strong class="text-[var(--foreground)]">${fmt(companyGross)}</strong></span>
        ${companyOt > 0 ? `<span>연장수당 <strong class="text-[var(--foreground)]">${fmt(companyOt)}</strong></span>` : ''}
        <span>비과세 <strong class="text-[var(--primary)]">${fmt(companyNonTax)}</strong></span>
        <span>근로자 공제 <strong class="text-[var(--foreground)]">${fmt(companyEmpDeduct)}</strong></span>
        <span>실수령액 <strong class="text-[var(--success)]">${fmt(companyNetPay)}</strong></span>
        <span>사업주 4대보험 <strong class="text-[var(--foreground)]">${fmt(companyErIns)}</strong></span>
        <span>총 인건비 <strong class="text-[var(--primary)]">${fmt(companyTotalCost)}</strong></span>
        <button type="button" onclick="togglePayrollDeductDetail()" class="btn-secondary h-7 px-2 rounded-md font-medium">${payrollDeductDetail ? '공제 상세 접기' : '공제 상세 보기'}</button>
      </div>
      <div class="w-full text-[10px] text-[var(--muted-foreground)]">적용 기준: ${escHtml(insuranceBasisText(ins))}. 규모·산재요율은 설정에서 바꿀 수 있습니다.</div>`;
  }

  const insDelta = floor10(simBonusInsWeighted);
  const annualRevAll = ledgerRows.filter((r) => isActiveYearRow(r) && isPostedRow(r) && r.type === '매출').reduce((s, r) => s + r.supply, 0);
  const annualCostAll = ledgerRows.filter((r) => isActiveYearRow(r) && isPostedRow(r) && r.type !== '매출').reduce((s, r) => s + (r.deduct === 'N' ? r.supply + r.vat : r.supply), 0);
  const deductibleBonus = isIndiv ? Math.max(0, B - Math.round(ownerBonusTotal)) : B;
  const simYear = Number(dashYear) || new Date().getFullYear();
  const postedPayRow = ledgerRows.find((r) => isPostedRow(r) && r.id === `PAY-${simYear}-${String(payrollMonth).padStart(2, '0')}`);
  const postedBonusMatch = postedPayRow ? String(postedPayRow.desc || '').match(/상여\(([\d,]+)원\)/) : null;
  const postedBonus = postedBonusMatch ? Number(postedBonusMatch[1].replace(/,/g, '')) : 0;
  const postedBonusIns = B > 0 && postedBonus > 0 ? Math.round(insDelta * Math.min(1, postedBonus / B)) : 0;
  // 이미 전기된 이번 달 상여(와 그 4대보험)는 원장 비용에 들어가 있으므로 되돌린 뒤 시뮬레이션 상여를 다시 뺀다
  const profitBefore = Math.max(0, annualRevAll - annualCostAll + postedBonus + postedBonusIns);
  const profitAfter = Math.max(0, profitBefore - deductibleBonus - insDelta);
  const taxSaving = calcEntityTaxBreakdown(profitBefore).total - calcEntityTaxBreakdown(profitAfter).total;
  const netCash = B + insDelta - taxSaving;

  document.getElementById('sim-post-taxbase')!.textContent = fmt(profitAfter);
  document.getElementById('sim-ins-delta')!.textContent = fmt(insDelta);
  document.getElementById('sim-tax-saving')!.textContent = fmt(taxSaving);
  document.getElementById('sim-net-cashout')!.textContent = fmt(netCash);

  const bar = document.getElementById('tax-bracket-bar')!;
  const threshold = companyProfile.bizType === 'INDIVIDUAL' ? 88000000 : 200000000;
  bar.style.width = Math.min(100, Math.round((profitAfter / (threshold * 1.5)) * 100)) + '%';
  const isLowBracket = profitAfter <= threshold;
  bar.style.background = isLowBracket ? 'var(--success)' : 'var(--warning)';
  document.getElementById('tax-bracket-label')!.textContent =
    companyProfile.bizType === 'INDIVIDUAL'
      ? isLowBracket
        ? '8,800만 이하 (6~24%)'
        : '8,800만 초과 (35%+)'
      : isLowBracket
        ? `2억 이하 (${Math.round(corpTaxRates()[0] * 100)}% 구간)`
        : `2억 초과 (${Math.round(corpTaxRates()[1] * 100)}% 구간)`;
  generateBonusAdvisory(true);
}

let lastPayrollPreview = { count: 0, gross: 0, bonus: 0, ot: 0, erIns: 0 };

// 같은 달에 급여 결산 외에 직접 입력한 인건비 전표가 있으면 이중 계상 경고에 쓴다
function otherLaborRowsInMonth(year: number, month: number): any[] {
  const ym = `${String(year).padStart(4, '0')}-${String(month).padStart(2, '0')}`;
  return ledgerRows.filter(
    (r) =>
      String(r.date || '').startsWith(ym) &&
      r.type !== '매출' &&
      !/^(PAY|INS)-/.test(String(r.id || '')) &&
      isPostedRow(r) &&
      (String(r.acct || '').includes('인건비') || String(r.acct || '').includes('급여') || /급여/.test(String(r.vendor || '')))
  );
}

async function postMonthlyPayrollToLedger(): Promise<void> {
  const yearNum = Number(dashYear) || 2026;
  const B = getEffectiveMonthBonusTotal();
  const p = lastPayrollPreview;
  const dup = otherLaborRowsInMonth(yearNum, payrollMonth);
  const dupNote = dup.length
    ? `\n\n주의: 이 달에 직접 입력한 인건비 전표 ${dup.length}건(${fmt(dup.reduce((s, r) => s + (Number(r.supply) || 0), 0))})이 이미 확정돼 있습니다. 같은 급여라면 이중 계상되니 한쪽을 지우거나 확정을 풀어 주세요.`
    : '';
  if (
    !window.confirm(
      `${yearNum}년 ${payrollMonth}월 급여를 원장에 등록합니다.\n\n재직 ${p.count}명 · 급여+상여 ${fmt(p.gross)} (상여 ${fmt(p.bonus)})${p.ot ? ` · 연장수당 ${fmt(p.ot)}` : ''} · 사업주 4대보험 ${fmt(p.erIns)}\n\n확인을 누르면 확정 전표로 원장에 등록되어 대시보드·재무제표·세금 계산에 바로 반영됩니다. 같은 달을 이미 반영했다면 이번 금액으로 바뀝니다.${dupNote}`
    )
  )
    return;
  try {
    const res = await apiPost<{
      ok: boolean;
      year: number;
      month: number;
      employeeCount: number;
      grossPay: number;
      grossBonus: number;
      overtimePayKrw?: number;
      employerIns: number;
      rows: any[];
      schedule: Record<string, { mode: string; total: number }>;
    }>('/api/payroll/post-ledger', {
      year: yearNum,
      month: payrollMonth,
      bonusMode,
      bonusTotal: B
    });
    if (res.schedule) payrollBonusSchedule = res.schedule;
    for (const row of res.rows || []) {
      const idx = ledgerRows.findIndex((r) => r.id === row.id);
      if (idx >= 0) ledgerRows[idx] = row;
      else ledgerRows.unshift(row);
    }
    syncYearOptions(String(yearNum));
    renderLedger();
    renderDashboard();
    const otAmt = Number(res.overtimePayKrw || 0);
    const otNote = otAmt > 0 ? ` + 연장수당(${fmt(otAmt)})` : '';
    showToast(`${yearNum}년 ${payrollMonth}월(${res.employeeCount}명) 급여·상여(${fmt(res.grossPay)})${otNote} + 4대보험(${fmt(res.employerIns)}) 결산 반영 완료 (대시보드·재무제표 반영)`);
  } catch (err: any) {
    showToast(err?.message || '급여 결산 반영 중 오류가 발생했습니다');
  }
}

async function postAnnualPayrollToLedger(): Promise<void> {
  const yearNum = Number(dashYear) || 2026;
  if (
    !window.confirm(
      `${yearNum}년 1~12월 급여를 월별 인원변동과 월별 보너스 설정대로 원장에 등록합니다. 현재 ${payrollMonth}월 보너스 설정(${fmt(getEffectiveMonthBonusTotal())})도 함께 저장됩니다.\n\n확인을 누르면 12개월 모두 확정 전표로 등록되어 대시보드·재무제표·세금 계산에 바로 반영됩니다.`
    )
  )
    return;
  try {
    await apiPut('/api/payroll/bonus-schedule', {
      month: payrollMonth,
      mode: bonusMode,
      total: getEffectiveMonthBonusTotal()
    }).catch(() => {});
    const res = await apiPost<{
      ok: boolean;
      year: number;
      monthsPosted: number;
      annualGrossPay: number;
      annualEmployerIns: number;
      rows: any[];
    }>('/api/payroll/post-year-ledger', { year: yearNum });
    for (const row of res.rows || []) {
      const idx = ledgerRows.findIndex((r) => r.id === row.id);
      if (idx >= 0) ledgerRows[idx] = row;
      else ledgerRows.unshift(row);
    }
    syncYearOptions(String(yearNum));
    renderLedger();
    renderDashboard();
    showToast(`${yearNum}년 1~12월 급여 결산 반영 완료 (연간 급여 ${fmt(res.annualGrossPay)} · 사업주 4대보험 ${fmt(res.annualEmployerIns)})`);
  } catch (err: any) {
    showToast(err?.message || '연간 급여 일괄 결산 반영 실패');
  }
}

function generateBonusAdvisory(silent = false): void {
  const B = getEffectiveMonthBonusTotal();
  const risk = B >= 70000000 ? '높음' : B >= 50000000 ? '보통' : '낮음';
  const badge = document.getElementById('sim-risk-badge')!;
  badge.textContent = `유동성 위험: ${risk}`;
  badge.style.color = risk === '낮음' ? 'var(--success)' : risk === '보통' ? 'var(--warning)' : 'var(--error)';
  document.getElementById('sim-advisory-text')!.innerHTML =
    B <= 45000000
      ? `<div>▸ ${payrollMonth}월 보너스 ${fmt(B)} 지급은 과세표준 2억원 경계(${Math.round(corpTaxRates()[1] * 100)}% 구간) 절감 효과가 뛰어납니다</div><div>↳ 익년 1분기 고정비 유보 여력이 안정적입니다</div><div>↳ 당해 연도 손금 귀속을 위해 지급 월 결산 반영을 권장합니다</div>`
      : `<div>▸ ${payrollMonth}월 보너스 ${fmt(B)} 지급 시 2억원 이하 구간 이후 절세 한계효율이 ${Math.round(corpTaxRates()[0] * 100)}%로 낮아집니다</div><div>↳ 현금 유보 유지를 위해 3,500만~4,000만원 선 분할 지급을 검토하세요</div>`;
  if (!silent) showToast('보너스·절세 의사결정 의견이 갱신되었습니다');
}

const GRANT_CATEGORY_FILTERS = [
  '창업',
  '초기창업',
  '재창업',
  '기술창업',
  '국가R&D',
  '지자체R&D',
  '세제혜택',
  '근로자혜택',
  '복지혜택',
  '정부 지원',
  '지자체 지원'
] as const;

function setGrantFilter(filter: string): void {
  grantFilter = filter;
  renderGrants();
}

async function syncGrantsNow(silent = false): Promise<void> {
  const btn = document.getElementById('btn-sync-grants') as HTMLButtonElement | null;
  if (btn) btn.disabled = true;
  try {
    const res = await apiPost<{ grants: any[]; grantSyncMeta: any; syncedCount: number; liveCount: number; aiVerified?: boolean }>('/api/grants/sync', {});
    grants = res.grants || [];
    grantSyncMeta = res.grantSyncMeta || null;
    renderGrants();
    renderDashboard();
    renderHeaderActions(currentTab);
    if (!silent) {
      showToast(
        res.aiVerified
          ? `절세AI 2차 검증 완료 · 맞춤 지원사업 ${grants.length}건`
          : `맞춤 지원사업 ${grants.length}건 동기화 완료`
      );
    }
  } catch (err: any) {
    if (!silent) showToast(err?.message || '지원사업 공고 동기화에 실패했습니다.');
  } finally {
    if (btn) btn.disabled = false;
  }
}

function getConfiguredSitesSummary(): string {
  const sites: string[] = [];
  if (companyProfile.hqRegion) sites.push(`본사 ${companyProfile.hqRegion}`);
  if (companyProfile.labRegion) sites.push(`연구소 ${companyProfile.labRegion}`);
  if (companyProfile.factoryRegion) sites.push(`공장 ${companyProfile.factoryRegion}`);
  return sites.length > 0 ? sites.join(' · ') : '소재지 미지정 (전국 공고만 매칭)';
}

function renderGrants(): void {
  const syncEl = document.getElementById('grants-sync-meta');
  if (syncEl) {
    if (grantSyncMeta?.lastSyncAt) {
      const lastDate = grantSyncMeta.lastSyncAt.slice(0, 10);
      const nextDate = grantSyncMeta.nextSyncAt ? grantSyncMeta.nextSyncAt.slice(0, 10) : '-';
      const aiNote = grantSyncMeta.aiVerified ? ' · 절세AI 2차 검증 적용' : '';
      syncEl.textContent = `최근 점검 ${lastDate} · 다음 주간 점검 ${nextDate} · ${grants.length}건${aiNote}`;
    } else {
      syncEl.textContent = `매칭 ${grants.length}건 (주간 자동 점검 및 '공고 동기화'로 즉시 갱신)`;
    }
  }

  const critEl = document.getElementById('grants-match-criteria');
  if (critEl) {
    const activeEmps = employeesSample.filter((e) => e.status !== 'RESIGNED' && !e.resignDate);
    const youthCnt = activeEmps.filter((e) => String(e.youth || '').toUpperCase() === 'Y').length;
    const bizLabel = companyProfile.bizType === 'CORP' ? '법인사업자' : '개인사업자';
    const smeLabel = companyProfile.isSme ? '중소기업' : '일반기업';
    const sitesText = getConfiguredSitesSummary();
    const extraInfo = [
      companyProfile.mainProducts ? `제품 ${companyProfile.mainProducts}` : '',
      companyProfile.businessField ? `분야 ${companyProfile.businessField}` : ''
    ].filter(Boolean).join(' · ');
    critEl.innerHTML = `▸ 매칭 기준: <span class="text-[var(--foreground)] font-medium">${escHtml(sitesText)}</span> · ${bizLabel}(${smeLabel}) · 업종 <span class="text-[var(--foreground)]">${escHtml(companyProfile.businessCode)}</span>${extraInfo ? ` · <span class="text-[var(--foreground)]">${escHtml(extraInfo)}</span>` : ''} · 인증 <span class="text-[var(--foreground)]">${escHtml(companyProfile.certifications)}</span> · 재직 ${activeEmps.length}명(청년 ${youthCnt}명)`;
  }

  const filterBar = document.getElementById('grants-filter-bar');
  if (filterBar) {
    const btns: Array<{ id: string; label: string }> = [
      { id: 'ALL', label: `전체 (${grants.length})` },
      { id: 'APPLIED', label: `반영 중 (${grants.filter((g) => g.apply).length})` },
      ...GRANT_CATEGORY_FILTERS.map((cat) => ({
        id: cat,
        label: `${cat} (${grants.filter((g) => (g.category || g.detail?.category) === cat).length})`
      }))
    ];
    filterBar.innerHTML = btns
      .map(
        (b) => `<button type="button" onclick="setGrantFilter('${b.id}')" class="px-2.5 py-1 rounded-full border text-xs font-medium transition-colors ${
          grantFilter === b.id ? 'bg-[var(--primary)] text-[var(--primary-foreground)] border-[var(--primary)]' : 'bg-[var(--content)] text-[var(--muted-foreground)] border-[var(--card-border)] hover:border-[var(--primary)]'
        }">${b.label}</button>`
      )
      .join('');
  }

  const todayMs = new Date(new Date().toISOString().slice(0, 10)).getTime();
  const visible = grants.filter((g) => {
    if (grantFilter === 'ALL') return true;
    if (grantFilter === 'APPLIED') return Boolean(g.apply);
    return (g.category || g.detail?.category) === grantFilter;
  });

  const listEl = document.getElementById('grants-list');
  if (!listEl) return;
  if (visible.length === 0) {
    listEl.innerHTML = `<div class="col-span-full p-8 rounded-xl bg-[var(--card)] border border-[var(--border)] text-center text-xs text-[var(--muted-foreground)]">선택한 조건에 해당하는 공고가 없습니다. 우측 상단 '공고 동기화' 또는 설정의 본사·연구소·공장 소재지를 확인하세요.</div>`;
    return;
  }

  listEl.innerHTML = visible
    .map((g) => {
      const idx = grants.indexOf(g);
      const dlMs = new Date(String(g.deadline || '').slice(0, 10)).getTime();
      const dDays = !isNaN(dlMs) ? Math.ceil((dlMs - todayMs) / 86400000) : null;
      const dBadge =
        dDays === null
          ? ''
          : dDays <= 14
            ? `<span class="px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-400 border border-amber-500/30 text-[11px] font-medium tabular-nums">D-${Math.max(0, dDays)}</span>`
            : `<span class="px-1.5 py-0.5 rounded bg-[var(--content)] text-[var(--muted-foreground)] border border-[var(--card-border)] text-[11px] tabular-nums">D-${dDays}</span>`;
      const safeUrl = /^https?:\/\//i.test(String(g.url || '')) ? escHtml(g.url) : '';
      const aiLabel = g.detail?.aiVerified ? '절세AI 검토' : '적합도';
      const catLabel = g.category || g.detail?.category || '';
      return `
    <div onclick="openGrantDrawer('${escHtml(g.id)}')" onkeydown="if(event.key==='Enter'||event.key===' '){event.preventDefault();openGrantDrawer('${escHtml(g.id)}');}" role="button" tabindex="0"
      class="p-5 rounded-xl bg-[var(--card)] border border-[var(--border)] hover:border-[var(--primary)] transition-colors cursor-pointer flex flex-col justify-between gap-4 focus-ring">
      <div class="space-y-3">
        <div class="flex items-center justify-between gap-2 text-xs">
          <div class="flex items-center gap-1.5 min-w-0">
            ${catLabel ? `<span class="px-1.5 py-0.5 rounded bg-[var(--primary)]/12 border border-[var(--primary)]/30 text-[var(--primary)] font-medium shrink-0">${escHtml(catLabel)}</span>` : ''}
            <span class="px-1.5 py-0.5 rounded bg-[var(--content)] border border-[var(--card-border)] text-[var(--foreground)] font-medium shrink-0">${escHtml(g.source)}</span>
            <span class="text-[var(--muted-foreground)] truncate">${escHtml(g.agency)}</span>
          </div>
          <span class="tabular-nums font-semibold text-[var(--primary)] shrink-0">${aiLabel} ${g.score}점</span>
        </div>
        <div class="h-1 rounded-full bg-[var(--content)] overflow-hidden"><div class="h-full rounded-full bg-[var(--primary)]" style="width:${g.score}%"></div></div>
        <div class="flex items-start justify-between gap-2">
          <h3 class="text-sm font-semibold leading-snug">${escHtml(g.title)}</h3>
          ${dBadge}
        </div>
        <div class="pl-3 border-l-2 border-[var(--card-border)] space-y-1 text-xs text-[var(--muted-foreground)] leading-relaxed">
          <div>▸ ${escHtml(g.summary)}</div>
          <div>↳ 세무 처리: <span class="text-[var(--foreground)] font-medium">${escHtml(g.treatment)}</span> · <span class="text-[var(--primary)]">클릭하여 상세 보기</span></div>
        </div>
      </div>
      <div class="pt-3 border-t border-[var(--card-border)] flex items-center justify-between gap-2 text-xs">
        <div>
          <div class="font-medium tabular-nums">${fmt(g.benefit)} <span class="text-[var(--muted-foreground)]">(${escHtml(g.treatment)})</span></div>
          <div class="text-[var(--muted-foreground)] tabular-nums mt-0.5 flex items-center gap-2">
            <span>마감 ${escHtml(g.deadline)}</span>
            ${safeUrl ? `<a href="${safeUrl}" target="_blank" rel="noopener noreferrer" onclick="event.stopPropagation()" class="text-[var(--primary)] hover:underline">공고원문 ↗</a>` : ''}
          </div>
        </div>
        <button type="button" onclick="event.stopPropagation(); toggleGrantApply(${idx})" class="h-8 px-3 rounded-lg inline-flex items-center gap-1.5 font-medium focus-ring shrink-0 ${g.apply ? 'btn-primary' : 'btn-secondary'}">
          ${svgIcon(g.apply ? 'check' : 'sliders', 16)}<span>${g.apply ? '반영 중' : '반영'}</span>
        </button>
      </div>
    </div>`;
    })
    .join('');
}

async function toggleGrantApplyById(grantId: string, desired?: boolean): Promise<void> {
  const g = grants.find((item) => item.id === grantId);
  if (!g) return;
  const next = typeof desired === 'boolean' ? desired : !g.apply;
  if (g.apply === next) return;
  try {
    await apiPatch(`/api/grants/${encodeURIComponent(g.id)}`, { apply: next });
    g.apply = next;
    renderGrants();
    renderDashboard();
    renderHeaderActions(currentTab);
    showToast(next ? `'${g.title}' 지원사업이 결산·세무 시뮬레이션에 반영되었습니다` : `'${g.title}' 반영이 해제되었습니다`);
  } catch (err: any) {
    showToast(err?.message || '지원사업 변경 실패');
  }
}

async function toggleGrantApply(idx: number): Promise<void> {
  const g = grants[idx];
  if (!g) return;
  await toggleGrantApplyById(g.id);
}

function setRateFilter(cat: string): void {
  rateCatFilter = cat;
  renderTaxRates();
}

function renderTaxRates(): void {
  const cats = [
    { id: 'ALL', label: '전체' },
    { id: 'CORP_TAX', label: '법인세' },
    { id: 'NPS', label: '국민연금' },
    { id: 'NHIS', label: '건강보험' },
    { id: 'EI', label: '고용보험' }
  ];
  document.getElementById('rate-filter-group')!.innerHTML = cats
    .map((c) => {
      const on = rateCatFilter === c.id;
      return `<button onclick="setRateFilter('${c.id}')" class="px-2.5 py-1 rounded-md text-xs font-medium transition-colors"
        style="background:${on ? 'var(--primary)' : 'var(--content)'}; color:${on ? 'var(--primary-foreground)' : 'var(--muted-foreground)'}">${c.label}</button>`;
    })
    .join('');

  document.getElementById('sidebar-draft-count')!.textContent = `${draftRates.length}건`;
  document.getElementById('mobile-draft-count')!.textContent = `${draftRates.length}건`;
  const sidebarDraftDot = document.getElementById('sidebar-draft-dot');
  if (sidebarDraftDot) {
    sidebarDraftDot.classList.toggle('dash-pulse-warn', draftRates.length > 0);
    sidebarDraftDot.style.background = draftRates.length > 0 ? 'var(--warning)' : 'var(--success)';
  }

  const draftWrap = document.getElementById('draft-rates-wrap')!;
  draftWrap.innerHTML =
    draftRates.length === 0
      ? `<div class="text-xs text-[var(--muted-foreground)] py-2">승인 대기 중인 개정 초안이 없습니다.</div>`
      : draftRates
          .map(
            (d, i) => `<div class="p-3.5 rounded-lg bg-[var(--content)] border border-[var(--card-border)] flex flex-wrap items-center justify-between gap-3 text-xs">
            <div class="space-y-1.5">
              <div class="flex flex-wrap items-center gap-2">
                <span class="font-semibold">${escHtml(d.cat)} · 시행일 <span class="tabular-nums text-[var(--primary)]">${escHtml(d.effFrom)}</span></span>
                <span class="px-2 py-0.5 rounded bg-[var(--success)]/15 text-[var(--success)] font-medium">${escHtml(d.checkStatus)}</span>
              </div>
              <div class="pl-3 border-l-2 border-[var(--card-border)] space-y-0.5 text-[var(--muted-foreground)]">
                <div>▸ 변경: ${escHtml(d.oldVal)} → <strong class="text-[var(--foreground)]">${escHtml(d.newVal)}</strong></div>
                <div>↳ 근거: ${escHtml(d.basis)}</div>
              </div>
            </div>
            ${
              hasPerm('taxrates_edit')
                ? `<button onclick="approveDraft(${i})" class="btn-primary h-8 px-3 rounded-lg inline-flex items-center gap-1.5 font-medium shrink-0 focus-ring">
                    ${svgIcon('check', 16)}<span>승인</span>
                  </button>`
                : `<span class="px-2.5 py-1 rounded-lg bg-[var(--card)] border border-[var(--border)] text-[var(--muted-foreground)] font-medium shrink-0">승인 권한 필요</span>`
            }
          </div>`
          )
          .join('');

  const rows = activeRates.filter((r) => rateCatFilter === 'ALL' || r.cat.includes(rateCatFilter));
  document.getElementById('active-rates-tbody')!.innerHTML = rows
    .map(
      (r) => `<tr>
      <td class="py-2.5 px-4 font-medium tabular-nums whitespace-nowrap">${escHtml(r.id)}</td>
      <td class="py-2.5 px-3 whitespace-nowrap">${escHtml(r.cat)}</td>
      <td class="py-2.5 px-3 tabular-nums whitespace-nowrap">${escHtml(r.period)}</td>
      <td class="py-2.5 px-3 text-right tabular-nums font-medium whitespace-nowrap">${escHtml(r.val)}</td>
      <td class="py-2.5 px-3 text-[var(--muted-foreground)] max-w-[180px]"><div class="cell-clamp-2 leading-tight">${escHtml(r.basis)}</div></td>
      <td class="py-2.5 px-4 text-center whitespace-nowrap"><span class="inline-flex items-center gap-1 text-[var(--success)] font-medium"><span class="w-1.5 h-1.5 rounded-full bg-[var(--success)]"></span>적용 중</span></td>
    </tr>`
    )
    .join('');
}

async function approveDraft(idx: number): Promise<void> {
  const item = draftRates[idx];
  if (!item) return;
  try {
    const res = await apiPost<{ approved: any; closedDate: string }>(`/api/tax-rates/${encodeURIComponent(item.id)}/approve`);
    draftRates.splice(idx, 1);
    activeRates.forEach((r) => {
      if (r.key === item.key && String(r.period).endsWith('9999-12-31')) {
        const start = String(r.period).split(' ~ ')[0];
        r.period = `${start} ~ ${res.closedDate}`;
      }
    });
    activeRates.unshift(res.approved);
    renderTaxRates();
    renderPayrollSim();
    showToast(`${item.id} 승인 완료: 기존 종료일(${res.closedDate}) 마감 후 데이터베이스 반영`);
  } catch (err: any) {
    showToast(err?.message || '세율 승인 실패');
  }
}

// ==================== 9. 입력 모달 ====================
function openEntryModal(mode: string): void {
  modalMode = mode;
  const modal = document.getElementById('entry-modal')!;
  const title = document.getElementById('modal-title')!;
  const form = document.getElementById('modal-form')!;

  if (mode === 'ledger') {
    title.textContent = '매출 · 매입 · 비용 · 취소 개별 입력';
    const acctOpt = ACCOUNT_GROUPS.map((g) => `<optgroup label="${g.group}">${g.items.filter((i) => i !== '미분류').map((a) => `<option>${a}</option>`).join('')}</optgroup>`).join('');
    form.innerHTML = `
      <div class="pl-2.5 border-l-2 border-[var(--card-border)] text-[var(--muted-foreground)]">↳ 세금계산서(발행·수신·취소), 법인카드, 은행이체, 현금영수증 개별 입력</div>
      <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">거래 구분</span>
          <select name="type" onchange="if(this.value.includes('취소')){this.form.evidence.value='수정세금계산서(취소)';} autoSuggestDeduct(this.form);" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]">
            <option value="비용">비용 (판관비·경비)</option>
            <option value="매입">매입 (원재료·상품)</option>
            <option value="매출">매출</option>
            <option value="매출취소">매출취소 (수정세금계산서)</option>
            <option value="매입취소">매입취소 (수정세금계산서)</option>
          </select>
        </label>
        <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">증빙 유형</span>
          <select name="evidence" onchange="autoSuggestDeduct(this.form)" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]">
            <option value="법인카드">법인카드</option>
            <option value="전자세금계산서">전자세금계산서</option>
            <option value="수정세금계산서(취소)">수정세금계산서(취소)</option>
            <option value="계좌이체·은행">계좌이체·은행</option>
            <option value="현금영수증">현금영수증</option>
            <option value="간이영수증·현금">간이영수증·현금</option>
            <option value="계약서·기타">계약서·기타</option>
          </select>
        </label>
      </div>
      <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">거래일자</span>
          <input name="date" type="date" value="${dashYear}-12-12" required class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]" />
        </label>
        <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">세무·회계 계정과목</span>
          <select name="acct" onchange="autoSuggestDeduct(this.form)" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]">${acctOpt}</select>
        </label>
      </div>
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">거래처 / 가맹점명</span>
        <input name="vendor" type="text" placeholder="예: (주)한국렌탈, 코레일, 청담한우" required class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]" />
      </label>
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">적요 (사용·취소 내역)</span>
        <input name="desc" type="text" placeholder="예: 영업팀 차량 렌트료 / 워크숍 식대 / 계약 해제 취소" required class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]" />
      </label>
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">연결 프로젝트 코드 (선택)</span>
        <input name="projectCode" type="text" placeholder="예: PRJ-2026-001 (프로젝트 손익 자동 집계용)" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)] uppercase" />
      </label>
      <div class="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
        <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">공급가액</span>
          <input name="supply" type="number" value="300000" required oninput="this.form.vat.value = (this.form.evidence.value==='간이영수증·현금' || this.form.evidence.value==='계좌이체·은행') ? 0 : Math.round(Number(this.value)*0.1)" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)] tabular-nums" />
        </label>
        <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">부가세</span>
          <input name="vat" type="number" value="30000" required class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)] tabular-nums" />
        </label>
        <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">부가세 공제</span>
          <select name="deduct" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]">
            <option value="Y">공제 (Y)</option><option value="N">불공제 (N)</option>
          </select>
        </label>
      </div>
      <div id="tax-hint-box" class="hidden pl-2.5 border-l-2 border-[var(--warning)] text-[var(--warning)]"></div>
      <div class="pt-2 flex justify-end gap-2">
        <button type="button" onclick="closeEntryModal()" class="btn-secondary h-9 px-3 rounded-lg font-medium">취소</button>
        <button type="submit" class="btn-primary h-9 px-4 rounded-lg font-medium">원장에 등록</button>
      </div>`;
  } else if (mode === 'import') {
    title.textContent = '은행·법인카드·국세청 파일 일괄 가져오기 (CSV · XLS · XLSX)';
    form.innerHTML = `
      <div class="pl-2.5 border-l-2 border-[var(--card-border)] space-y-1 text-[var(--muted-foreground)]">
        <div>▸ 은행 거래내역, 법인카드 사용/취소, 국세청 세금계산서(발행·수신·취소) <strong>CSV · XLS · XLSX</strong> 파일을 그대로 업로드합니다</div>
        <div>↳ 업로드된 항목은 '자동 분류' 버튼으로 계정과목과 공제 여부를 일괄 정리할 수 있습니다</div>
      </div>
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">자료 출처 · 구분 선택</span>
        <select name="sourceType" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]">
          <option value="HOMETAX_SALES">국세청 전자세금계산서 — 발행 (매출)</option>
          <option value="HOMETAX_PURCHASE">국세청 전자세금계산서 — 수신 (매입)</option>
          <option value="HOMETAX_CANCEL">국세청 전자세금계산서 — 취소 · 수정 (마이너스)</option>
          <option value="CARD">법인카드 사용 · 승인취소 명세서</option>
          <option value="BANK">은행 계좌 입출금 거래내역</option>
          <option value="CASH">현금 · 간이영수증 지출결의서 시트</option>
        </select>
      </label>
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">파일 선택 (.csv, .xls, .xlsx — 미선택 시 출처별 샘플 적재)</span>
        <input name="csvFile" type="file" accept=".csv,.xls,.xlsx,.txt" class="w-full px-2.5 py-2 rounded-lg bg-[var(--content)] border border-[var(--border)]" />
      </label>
      <div class="pt-2 flex justify-end gap-2">
        <button type="button" onclick="closeEntryModal()" class="btn-secondary h-9 px-3 rounded-lg font-medium">취소</button>
        <button type="submit" class="btn-primary h-9 px-4 rounded-lg font-medium">원장 가져오기</button>
      </div>`;
  } else if (mode === 'employee') {
    title.textContent = '임직원 급여 마스터 등록';
    form.innerHTML = buildEmployeeModalFieldsHtml();
  } else if (mode === 'rate') {
    title.textContent = '세율 · 4대보험 요율 직접 추가';
    form.innerHTML = `
      <div class="grid grid-cols-2 gap-3">
        <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">코드 (RULE_ID)</span><input name="id" required placeholder="예: IACI_2026_SW" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]" /></label>
        <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">항목</span>
          <select name="cat" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]">
            <option value="산재보험 (IACI)">산재보험 (IACI)</option><option value="건강보험 (NHIS)">건강보험 (NHIS)</option>
            <option value="국민연금 (NPS)">국민연금 (NPS)</option><option value="고용보험 (EI)">고용보험 (EI)</option><option value="법인세 (CORP_TAX)">법인세 (CORP_TAX)</option>
          </select>
        </label>
      </div>
      <div class="grid grid-cols-2 gap-3">
        <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">시행 시작일</span><input name="effFrom" type="date" value="2026-01-01" required class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]" /></label>
        <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">요율 · 한도</span><input name="val" required placeholder="예: 0.7% (사업주)" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]" /></label>
      </div>
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">근거 법령·고시</span><input name="basis" required placeholder="예: 고용노동부 고시 제2026-88호" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]" /></label>
      <div class="pt-2 flex justify-end gap-2">
        <button type="button" onclick="closeEntryModal()" class="btn-secondary h-9 px-3 rounded-lg font-medium">취소</button>
        <button type="submit" class="btn-primary h-9 px-4 rounded-lg font-medium">기준표에 추가</button>
      </div>`;
  }
  modal.classList.remove('hidden');
  modal.classList.add('flex');
}

function closeEntryModal(): void {
  editingEmployeeId = null;
  editingUserId = null;
  const modal = document.getElementById('entry-modal')!;
  modal.classList.add('hidden');
  modal.classList.remove('flex');
}

function buildEmployeeModalFieldsHtml(emp?: any): string {
  const isEdit = Boolean(emp);
  const rawType = emp?.rawType || 'REGULAR';
  const youth = emp?.youth || 'N';
  const yearNum = Number(dashYear) || 2026;
  const defaultHire = `${yearNum}-${String(payrollMonth).padStart(2, '0')}-01`;
  const hireVal = emp?.hireDate || defaultHire;
  const resignVal = emp?.resignDate || '';
  return `
    <div class="pl-2.5 border-l-2 border-[var(--card-border)] text-[var(--muted-foreground)]">↳ 입사일부터 이후 월에 자동 이월 반영되며, 퇴사일 지정 시 해당 월 이후부터 제외됩니다</div>
    <div class="grid grid-cols-2 gap-3">
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">성명</span><input name="name" required value="${escHtml(emp?.name || '')}" placeholder="예: 김신입" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]" /></label>
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">직종 구분</span>
        <select name="rawType" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]">
          <option value="REGULAR" ${rawType === 'REGULAR' ? 'selected' : ''}>일반 근로자</option>
          <option value="EXECUTIVE" ${rawType === 'EXECUTIVE' ? 'selected' : ''}>임원</option>
          <option value="CORP_CEO" ${rawType === 'CORP_CEO' ? 'selected' : ''}>법인 대표이사</option>
          <option value="SOLE_OWNER" ${rawType === 'SOLE_OWNER' ? 'selected' : ''}>개인 대표</option>
          <option value="CONTRACT" ${rawType === 'CONTRACT' ? 'selected' : ''}>계약직</option>
        </select>
      </label>
    </div>
    <div class="grid grid-cols-2 gap-3">
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">입사일 (적용 시작)</span><input name="hireDate" type="date" value="${escHtml(hireVal)}" required class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)] tabular-nums" /></label>
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">퇴사일 (미입력 시 계속 재직)</span><input name="resignDate" type="date" value="${escHtml(resignVal)}" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)] tabular-nums" /></label>
    </div>
    <div class="grid grid-cols-2 gap-3">
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">청년 여부</span>
        <select name="youth" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]">
          <option value="Y" ${youth === 'Y' ? 'selected' : ''}>청년 (만 15~34세)</option>
          <option value="N" ${youth !== 'Y' ? 'selected' : ''}>일반</option>
        </select>
      </label>
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">부양가족 수 (본인 포함)</span><input name="dep" type="number" min="1" max="20" value="${Number(emp?.dep) || 1}" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)] tabular-nums" /></label>
    </div>
    <div class="grid grid-cols-2 gap-3">
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">월 급여총액</span><input name="base" type="number" min="0" value="${emp ? Number(emp.base) || 0 : 3500000}" required class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)] tabular-nums" /></label>
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">비과세 식대 (월 20만 한도)</span><input name="meal" type="number" min="0" value="${emp ? Number(emp.meal) || 0 : 200000}" required class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)] tabular-nums" /></label>
    </div>
    <div class="grid grid-cols-2 sm:grid-cols-3 gap-2.5">
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">차량 지원 (자가운전)</span><input name="carAllowance" type="number" min="0" value="${Number(emp?.carAllowance) || 0}" required class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)] tabular-nums" /></label>
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">출산·보육수당</span><input name="childcareAllowance" type="number" min="0" value="${Number(emp?.childcareAllowance) || 0}" required class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)] tabular-nums" /></label>
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">연구보조비</span><input name="researchAllowance" type="number" min="0" value="${Number(emp?.researchAllowance) || 0}" required class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)] tabular-nums" /></label>
    </div>
    <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">개인별 보너스 ('개인별 배분' 선택 시 당월 지급액 · 없으면 0)</span>
      <input name="customBonus" type="number" min="0" value="${Number(emp?.customBonus) || 0}" required class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)] tabular-nums" />
    </label>
    <div class="pt-2 flex flex-wrap items-center justify-between gap-2">
      <button type="button" onclick="resetEmployeeModalForm(this)" title="${isEdit ? '저장된 값으로 되돌립니다' : '입력한 내용을 처음 값으로 되돌립니다'}" class="btn-secondary h-9 px-3 rounded-lg font-medium">초기화</button>
      <div class="flex items-center gap-2">
        <button type="button" onclick="closeEntryModal()" class="btn-secondary h-9 px-3 rounded-lg font-medium">취소</button>
        <button type="submit" class="btn-primary h-9 px-4 rounded-lg font-medium">${isEdit ? '수정 저장' : '직원 추가'}</button>
      </div>
    </div>`;
}

// 임직원 편집 창의 입력값을 처음 열었을 때의 값(편집은 저장된 값, 등록은 기본값)으로 되돌린다
function resetEmployeeModalForm(btn: HTMLElement): void {
  const form = btn.closest('form') as HTMLFormElement | null;
  if (!form) return;
  form.reset();
  showToast(editingEmployeeId ? '저장된 값으로 되돌렸습니다' : '입력한 내용을 초기화했습니다');
}

async function resignEditingEmployeeFromMonth(): Promise<void> {
  if (!editingEmployeeId || payrollMonth <= 1) return;
  const emp = employeesSample.find((e) => e.id === editingEmployeeId);
  if (!emp) return;
  const yearNum = Number(dashYear) || 2026;
  const lastDayPrevMonth = new Date(yearNum, payrollMonth - 1, 0);
  const resignIso = `${lastDayPrevMonth.getFullYear()}-${String(lastDayPrevMonth.getMonth() + 1).padStart(2, '0')}-${String(lastDayPrevMonth.getDate()).padStart(2, '0')}`;
  try {
    const res = await apiPut<{ employee: any }>(`/api/employees/${encodeURIComponent(editingEmployeeId)}`, {
      name: emp.name,
      rawType: emp.rawType,
      youth: emp.youth,
      dep: Number(emp.dep) || 1,
      base: Number(emp.base) || 0,
      meal: Number(emp.meal) || 0,
      carAllowance: Number(emp.carAllowance) || 0,
      childcareAllowance: Number(emp.childcareAllowance) || 0,
      researchAllowance: Number(emp.researchAllowance) || 0,
      customBonus: Number(emp.customBonus) || 0,
      hireDate: emp.hireDate || `${yearNum}-01-01`,
      resignDate: resignIso
    });
    const idx = employeesSample.findIndex((item) => item.id === editingEmployeeId);
    if (idx >= 0) employeesSample[idx] = res.employee;
    closeEntryModal();
    renderPayrollSim();
    showToast(`${res.employee.name} 님은 ${payrollMonth}월부터 퇴사 처리되었습니다 (1~${payrollMonth - 1}월 기록 유지)`);
  } catch (err: any) {
    showToast(err?.message || '퇴사 처리 중 오류가 발생했습니다');
  }
}

function openEditEmployeeModal(empId: string): void {
  const emp = employeesSample.find((e) => e.id === empId);
  if (!emp) return;
  modalMode = 'employee_edit';
  editingEmployeeId = emp.id;
  const modal = document.getElementById('entry-modal')!;
  const title = document.getElementById('modal-title')!;
  const form = document.getElementById('modal-form')!;

  title.textContent = `임직원 급여 · 비과세 · 보너스 편집 (${emp.id})`;
  form.innerHTML = buildEmployeeModalFieldsHtml(emp);
  modal.classList.remove('hidden');
  modal.classList.add('flex');
}

async function deleteEditingEmployee(): Promise<void> {
  if (!editingEmployeeId) return;
  const emp = employeesSample.find((e) => e.id === editingEmployeeId);
  const label = emp ? `${emp.name} (${emp.id})` : editingEmployeeId;
  if (!window.confirm(`${label} 임직원을 급여 마스터에서 삭제하시겠습니까?`)) return;
  try {
    await apiDelete(`/api/employees/${encodeURIComponent(editingEmployeeId)}`);
    employeesSample = employeesSample.filter((e) => e.id !== editingEmployeeId);
    closeEntryModal();
    renderPayrollSim();
    showToast(`${label} 임직원이 삭제되었습니다`);
  } catch (err: any) {
    showToast(err?.message || '임직원 삭제 중 오류가 발생했습니다');
  }
}

function autoSuggestDeduct(form: any): void {
  const ev = form.evidence.value;
  const acct = form.acct.value;
  const hint = document.getElementById('tax-hint-box')!;
  if (ev === '간이영수증·현금' || ev === '계좌이체·은행' || acct === '접대비' || acct === '차량유지비' || acct === '차량 렌트(임차료)') {
    form.deduct.value = 'N';
    if (ev === '간이영수증·현금') {
      form.vat.value = 0;
      hint.textContent = '↳ 간이영수증·현금은 부가세 불공제 처리되며, 건당 3만원 초과 시 증빙불비가산세(2%) 유의';
    } else if (ev === '계좌이체·은행') {
      form.vat.value = 0;
      hint.textContent = '↳ 은행 계좌이체는 세금계산서·현금영수증 별도 수취 시에만 매입세액 공제가 가능합니다';
    } else {
      hint.textContent = `↳ '${acct}' 항목은 세법상 매입세액 불공제 대상으로 자동 설정되었습니다`;
    }
    hint.classList.remove('hidden');
  } else {
    form.deduct.value = 'Y';
    hint.classList.add('hidden');
  }
}

async function submitEntryModal(e: Event): Promise<void> {
  e.preventDefault();
  const formEl = e.target as HTMLFormElement;
  const fd = new FormData(formEl);

  try {
    if (modalMode === 'ledger') {
      const vendor = String(fd.get('vendor') || '').trim();
      const desc = String(fd.get('desc') || '').trim();
      if (!vendor) {
        showToast('거래처 / 가맹점명을 입력하세요');
        return;
      }
      const res = await apiPost<{ row: any; budgetCheck?: any }>('/api/ledger', {
        date: fd.get('date'),
        evidence: fd.get('evidence'),
        type: fd.get('type'),
        vendor,
        desc,
        supply: Number(fd.get('supply')),
        vat: Number(fd.get('vat')),
        acct: fd.get('acct'),
        deduct: fd.get('deduct'),
        projectCode: String(fd.get('projectCode') || '').trim().toUpperCase(),
      });
      ledgerRows.unshift(res.row);
      syncYearOptions(String(res.row?.date || '').slice(0, 4));
      setDashPeriodType(dashPeriodType);
      renderLedger();
      if (res.budgetCheck?.isOver) {
        showToast(`원장 등록 완료 (경고: ${res.budgetCheck.accountCode} 예산 초과 ${res.budgetCheck.utilizationPct}%)`);
      } else if (res.budgetCheck?.isWarn) {
        showToast(`원장 등록 완료 (주의: ${res.budgetCheck.accountCode} 예산 소진 ${res.budgetCheck.utilizationPct}%)`);
      } else {
        showToast('입력한 비용·전표가 데이터베이스 원장에 등록되었습니다');
      }
    } else if (modalMode === 'import') {
      const src = String(fd.get('sourceType') || 'HOMETAX_PURCHASE');
      const fileInput = formEl.querySelector('input[name="csvFile"]') as HTMLInputElement | null;
      let res: { imported: number; rows: any[] };
      if (fileInput?.files && fileInput.files[0]) {
        const upForm = new FormData();
        upForm.append('file', fileInput.files[0]);
        upForm.append('sourceType', src);
        res = await apiPostForm<{ imported: number; rows: any[] }>('/api/ledger/import-file', upForm);
      } else {
        const samples: Record<string, string> = {
          HOMETAX_SALES:
            '작성일자,공급받는자 상호,품목명,공급가액,세액\n2026-12-12,(주)클라우드파트너스,AI 세무 모듈 연간 구독,5000000,500000',
          HOMETAX_PURCHASE:
            '작성일자,공급자 상호,품목명,공급가액,세액\n2026-12-12,(주)오피스렌탈,복합기·서버랙 월 장비 렌트,420000,42000\n2026-12-12,메가존클라우드,클라우드 서버 호스팅,850000,85000',
          HOMETAX_CANCEL:
            '작성일자,구분,공급받는자 상호,품목명,공급가액,세액\n2026-12-12,매출,계약해제거래처,용역 계약 취소 수정세금계산서,-1000000,-100000',
          CARD: '이용일자,가맹점명,사용내역,공급가액,부가세,승인상태\n2026-12-12,네이버 검색광고,연말 프로모션 판촉비,600000,60000,정상\n2026-12-12,SK렌터카,지방 출장 차량 렌트 취소,-240000,-24000,승인취소',
          BANK: '거래일자,보낸분/받는분,적요,입금액,출금액\n2026-12-12,(주)한빛솔루션,정기 용역대금 입금,3300000,0\n2026-12-12,강남빌딩관리단,12월 사무실 관리비 이체,0,950000',
          CASH: '일자,증빙,구분,거래처,적요,공급가액,부가세\n2026-12-12,간이영수증·현금,비용,현금지출(영수증),고객사 방문 퀵서비스·주차비,28000,0'
        };
        const csvText = samples[src] || samples.HOMETAX_PURCHASE;
        res = await apiPost<{ imported: number; rows: any[] }>('/api/ledger/import-csv', { csvText, sourceType: src });
      }
      res.rows.forEach((r) => ledgerRows.unshift(r));
      const firstYear = res.rows.length > 0 ? String(res.rows[0]?.date || '').slice(0, 4) : undefined;
      syncYearOptions(firstYear);
      setDashPeriodType(dashPeriodType);
      renderLedger();
      showToast(`${res.imported}건이 데이터베이스 원장으로 가져와졌습니다.`);
    } else if (modalMode === 'employee') {
      const res = await apiPost<{ employee: any }>('/api/employees', {
        name: fd.get('name'),
        rawType: fd.get('rawType'),
        youth: fd.get('youth'),
        dep: Number(fd.get('dep')),
        base: Number(fd.get('base')),
        meal: Number(fd.get('meal')),
        carAllowance: Number(fd.get('carAllowance') || 0),
        childcareAllowance: Number(fd.get('childcareAllowance') || 0),
        researchAllowance: Number(fd.get('researchAllowance') || 0),
        customBonus: Number(fd.get('customBonus') || 0),
        hireDate: String(fd.get('hireDate') || ''),
        resignDate: String(fd.get('resignDate') || '')
      });
      employeesSample.unshift(res.employee);
      renderPayrollSim();
      showToast(`${res.employee.name} 님이 ${String(res.employee.hireDate).slice(0, 7)}부터 급여 마스터에 반영되었습니다`);
    } else if (modalMode === 'employee_edit' && editingEmployeeId) {
      const res = await apiPut<{ employee: any }>(`/api/employees/${encodeURIComponent(editingEmployeeId)}`, {
        name: fd.get('name'),
        rawType: fd.get('rawType'),
        youth: fd.get('youth'),
        dep: Number(fd.get('dep')),
        base: Number(fd.get('base')),
        meal: Number(fd.get('meal')),
        carAllowance: Number(fd.get('carAllowance') || 0),
        childcareAllowance: Number(fd.get('childcareAllowance') || 0),
        researchAllowance: Number(fd.get('researchAllowance') || 0),
        customBonus: Number(fd.get('customBonus') || 0),
        hireDate: String(fd.get('hireDate') || ''),
        resignDate: String(fd.get('resignDate') || '')
      });
      const idx = employeesSample.findIndex((emp) => emp.id === editingEmployeeId);
      if (idx >= 0) employeesSample[idx] = res.employee;
      renderPayrollSim();
      showToast(`${res.employee.name} 님 급여 정보가 수정되었습니다`);
    } else if (modalMode === 'user_edit' && editingUserId !== null) {
      const name = String(fd.get('name') || '').trim();
      const role = String(fd.get('role') || '경리담당').trim();
      const accessLevelVal = fd.get('accessLevel');
      const isActiveVal = fd.get('isActive');
      const newPassword = String(fd.get('newPassword') || '');
      const selectedPerms = fd.getAll('perms').map((v) => String(v));
      if (!name) {
        showToast('성명을 입력하세요');
        return;
      }
      if (newPassword && newPassword.length < 4) {
        showToast('새 비밀번호는 4자 이상 입력하세요');
        return;
      }
      const payload: any = { name, role };
      if (accessLevelVal !== null) {
        const lvl = String(accessLevelVal);
        payload.accessLevel = lvl;
        if (lvl === 'USER') payload.permissions = selectedPerms;
      } else {
        payload.permissions = selectedPerms;
      }
      if (isActiveVal !== null) payload.isActive = String(isActiveVal) === 'true';
      if (newPassword) payload.newPassword = newPassword;
      const res = await apiPatch<{ user: any }>(`/api/auth/users/${editingUserId}`, payload);
      if (res.user?.isSelf) {
        currentUser = { ...currentUser, ...res.user };
        syncCurrentUserAccess(currentUser);
        renderAuthState();
        applyAccessControlUi();
      }
      await loadManagedUsers();
      showToast(`${res.user?.name || name} 계정 정보가 수정되었습니다`);
    } else if (modalMode === 'rate') {
      const res = await apiPost<{ rate: any }>('/api/tax-rates', {
        id: fd.get('id'),
        cat: fd.get('cat'),
        effFrom: fd.get('effFrom'),
        val: fd.get('val'),
        basis: fd.get('basis')
      });
      activeRates.unshift(res.rate);
      renderTaxRates();
      showToast(`${res.rate.id} 요율이 기준표에 저장되었습니다`);
    } else if (modalMode === 'wf_create') {
      const title = String(fd.get('title') || '').trim();
      const blueprintCode = String(fd.get('blueprintCode') || 'ENG-02').trim();
      const priority = String(fd.get('priority') || 'NORMAL').trim();
      const body = String(fd.get('body') || '').trim();
      if (!title) {
        showToast('워크플로우 제목을 입력하세요');
        return;
      }
      const res = await apiPost<{ case: WorkflowCaseDetail }>('/api/workflow/cases', { blueprintCode, title, priority, body });
      selectedWorkflowCaseId = res.case.id;
      await loadWorkflowRadar();
      setWorkflowSubTab('GRAPH');
      showToast(`${res.case.caseNo} 워크플로우가 시작되었습니다`);
    } else if (modalMode === 'wf_resubmit' && selectedWorkflowCaseId) {
      const strategy = String(fd.get('strategy') || 'RESET_AFFECTED');
      const body = String(fd.get('body') || '').trim();
      const res = await apiPost<{ case: WorkflowCaseDetail }>(`/api/workflow/cases/${encodeURIComponent(selectedWorkflowCaseId)}/resubmit`, { strategy, body });
      await loadWorkflowRadar();
      openWorkflowCaseGraph(res.case.id);
      showToast(`Cycle #${res.case.cycle} 재상신되었습니다`);
    }
    closeEntryModal();
  } catch (err: any) {
    showToast(err?.message || '등록 중 오류가 발생했습니다');
  }
}

// ==================== 10. 우측 KPI 상세 슬라이딩 창 & 드래그 리사이즈 ====================
function setDrawerSubFilter(filterKey: string): void {
  activeDrawerSubFilter = activeDrawerSubFilter === filterKey ? 'ALL' : filterKey;
  if (activeKpiDrawer) renderKpiDrawerContent(activeKpiDrawer);
}

function openStatementItemDrawer(key: string): void {
  if (key === 'REV') {
    openKpiDrawer('REVENUE');
    return;
  }
  if (key === 'OP') {
    openKpiDrawer('OP_PROFIT');
    return;
  }
  if (key === 'TAX' || key === 'NI' || key === 'EBT' || key === 'TOTAL_COMP') {
    openKpiDrawer('NET_PROFIT');
    return;
  }
  pendingDrawerFromReport = true;
  openKpiDrawer(`STMT:${key}`);
}

function openTaxCheckDrawer(checkId: string): void {
  openKpiDrawer(`TAX_CHECK:${checkId}`);
}

function openKpiDrawer(type: string): void {
  // 재무보고서 항목에서 연 상세 창은 보고서 기간으로, 대시보드 카드에서 연 창은 대시보드 기간으로 보여 준다
  kpiDrawerFromReport = pendingDrawerFromReport;
  pendingDrawerFromReport = false;
  if (activeKpiDrawer !== type) {
    activeDrawerSubFilter = 'ALL';
  }
  activeKpiDrawer = type;
  renderKpiDrawerContent(type);
  const overlay = document.getElementById('kpi-drawer-overlay')!;
  const drawer = document.getElementById('kpi-drawer')!;
  overlay.classList.remove('hidden');
  drawer.setAttribute('aria-hidden', 'false');
  requestAnimationFrame(() => {
    if (activeKpiDrawer) drawer.classList.remove('translate-x-full');
  });
  pushOverlayHistory('drawer');
}

function closeKpiDrawer(): void {
  activeKpiDrawer = null;
  kpiDrawerFromReport = false;
  activeDrawerSubFilter = 'ALL';
  const hdrActions = document.getElementById('drawer-header-actions');
  if (hdrActions) hdrActions.innerHTML = '';
  const overlay = document.getElementById('kpi-drawer-overlay')!;
  const drawer = document.getElementById('kpi-drawer');
  if (!drawer) return;
  if (drawer.dataset.prevWidth) {
    drawer.style.width = drawer.dataset.prevWidth;
    delete drawer.dataset.prevWidth;
  }
  drawer.classList.add('translate-x-full');
  drawer.setAttribute('aria-hidden', 'true');
  popOverlayHistory('drawer');
  setTimeout(() => {
    if (!activeKpiDrawer) overlay.classList.add('hidden');
  }, 200);
}

function renderGrantDrawerContent(grantId: string): void {
  const g = grants.find((item) => item.id === grantId);
  if (!g) {
    closeKpiDrawer();
    return;
  }
  const hdrActions = document.getElementById('drawer-header-actions');
  if (hdrActions) {
    hdrActions.innerHTML = `
      <button type="button" onclick="toggleGrantApplyById('${escHtml(g.id)}', true)" class="h-8 px-3 rounded-lg text-xs font-medium inline-flex items-center gap-1 focus-ring ${
        g.apply ? 'btn-primary' : 'btn-secondary hover:border-[var(--primary)]'
      }">${svgIcon('check', 14)}<span>${g.apply ? '반영 중' : '반영'}</span></button>
      <button type="button" onclick="toggleGrantApplyById('${escHtml(g.id)}', false)" class="h-8 px-3 rounded-lg text-xs font-medium inline-flex items-center gap-1 focus-ring ${
        !g.apply ? 'btn-secondary border-[var(--primary)]/50 text-[var(--foreground)]' : 'btn-secondary'
      }"><span>미반영</span></button>`;
  }

  const det = g.detail || {};
  const catLabel = g.category || det.category || '';
  document.getElementById('drawer-period-badge')!.textContent = `${catLabel ? catLabel + ' · ' : ''}${g.source} · 적합도 ${g.score}점`;
  document.getElementById('drawer-title')!.textContent = g.title;
  document.getElementById('drawer-subtitle')!.textContent = `${g.agency} · 마감 ${g.deadline} · ${g.treatment}`;

  const checks: Array<{ label: string; ok: boolean; note: string }> = Array.isArray(det.eligibilityChecks)
    ? det.eligibilityChecks
    : [{ label: '기업 조건', ok: true, note: g.summary }];
  const docs: string[] = Array.isArray(det.requiredDocs) ? det.requiredDocs : ['사업자등록증 사본', '중소기업 확인서', '최근 재무제표'];
  const safeUrl = /^https?:\/\//i.test(String(g.url || '')) ? escHtml(g.url) : '';
  const stats = getSelectedPeriodStats();
  const curTaxSum = computeDashboardTaxSummary(stats);

  document.getElementById('drawer-body')!.innerHTML = `
    <div class="p-4 rounded-xl bg-[var(--content)] border border-[var(--card-border)] flex items-center justify-between gap-3">
      <div>
        <div class="text-[var(--muted-foreground)]">${det.aiVerified ? '절세AI 2차 검증 적합도' : '기업 조건 적합도 점수'}</div>
        <div class="text-xl font-semibold tabular-nums text-[var(--primary)] mt-0.5">${g.score}점 <span class="text-xs font-normal text-[var(--muted-foreground)]">/ 100점</span></div>
      </div>
      <div class="text-right">
        <div class="text-[var(--muted-foreground)]">연간 예상 수혜</div>
        <div class="text-base font-semibold tabular-nums text-[var(--foreground)] mt-0.5">${fmt(g.benefit)}</div>
      </div>
    </div>

    <div class="space-y-1.5">
      <div class="font-semibold text-[var(--foreground)]">${det.aiVerified ? '절세AI 검토 의견' : '기업 조건 상세 검토'}</div>
      <div class="p-3.5 rounded-xl bg-[var(--content)]/60 border border-[var(--card-border)] space-y-2 leading-relaxed">
        <div class="text-[var(--foreground)]">${escHtml(det.opinion || g.summary)}</div>
        <div class="text-[11px] text-[var(--muted-foreground)] pt-1.5 border-t border-[var(--card-border)]">▸ 점수 산정 근거: ${escHtml(det.scoreBasis || '업종·소재지·보유 인증·인력 요건 종합 산출')}</div>
      </div>
    </div>

    <div class="space-y-1.5">
      <div class="font-semibold text-[var(--foreground)]">자격 요건 검증 (${escHtml(getConfiguredSitesSummary())})</div>
      <div class="rounded-xl border border-[var(--card-border)] divide-y divide-[var(--card-border)]">
        ${checks
          .map(
            (c) => `<div class="px-3.5 py-2.5 flex items-start justify-between gap-3">
              <div class="min-w-0">
                <div class="font-medium text-[var(--foreground)]">${escHtml(c.label)}</div>
                <div class="text-[var(--muted-foreground)] mt-0.5">${escHtml(c.note)}</div>
              </div>
              <span class="px-2 py-0.5 rounded text-[11px] font-medium shrink-0 ${
                c.ok ? 'bg-emerald-500/15 text-emerald-400 border border-emerald-500/30' : 'bg-amber-500/15 text-amber-400 border border-amber-500/30'
              }">${c.ok ? '충족' : '확인필요'}</span>
            </div>`
          )
          .join('')}
      </div>
    </div>

    <div class="space-y-1.5">
      <div class="font-semibold text-[var(--foreground)]">결산 · 세무 반영 내역</div>
      <div class="p-3.5 rounded-xl bg-[var(--content)]/60 border border-[var(--card-border)] space-y-1.5 leading-relaxed">
        <div>▸ 세무 구분: <span class="font-medium text-[var(--foreground)]">${escHtml(g.treatment)}</span> (${g.apply ? '<span class="text-emerald-400 font-medium">현재 결산 반영 중</span>' : '미반영 상태'})</div>
        <div class="text-[var(--muted-foreground)]">↳ ${escHtml(det.taxImpactDetail || '')}</div>
        <div class="text-[var(--muted-foreground)] pt-1 border-t border-[var(--card-border)] tabular-nums">↳ 반영 적용 시 현재 조회기간(${escHtml(stats.shortLabel)}) 예상 세후 순이익: <strong class="text-[var(--foreground)]">${fmt(curTaxSum.net)}</strong></div>
      </div>
    </div>

    <div class="space-y-1.5">
      <div class="font-semibold text-[var(--foreground)]">신청 시 주요 준비 서류</div>
      <div class="p-3.5 rounded-xl bg-[var(--content)]/60 border border-[var(--card-border)] space-y-1 text-[var(--muted-foreground)]">
        ${docs.map((d) => `<div>• ${escHtml(d)}</div>`).join('')}
      </div>
    </div>

    ${
      safeUrl
        ? `<div class="pt-1 flex justify-end"><a href="${safeUrl}" target="_blank" rel="noopener noreferrer" class="btn-secondary px-3.5 py-2 rounded-lg inline-flex items-center gap-1.5 font-medium">공고 원문 페이지 열기 ↗</a></div>`
        : ''
    }
  `;
}

function openGrantDrawer(grantId: string): void {
  activeKpiDrawer = `GRANT:${grantId}`;
  renderGrantDrawerContent(grantId);
  const overlay = document.getElementById('kpi-drawer-overlay')!;
  const drawer = document.getElementById('kpi-drawer')!;
  overlay.classList.remove('hidden');
  drawer.setAttribute('aria-hidden', 'false');
  requestAnimationFrame(() => {
    if (activeKpiDrawer) drawer.classList.remove('translate-x-full');
  });
  pushOverlayHistory('drawer');
}

function renderDrawerLedgerTable(heading: string, rows: any[], showVatCol = false): string {
  const sorted = [...rows].sort((a, b) => b.date.localeCompare(a.date) || b.id.localeCompare(a.id));
  const rowCostAmt = (r: any) => (r.type !== '매출' && r.deduct === 'N' ? (Number(r.supply) || 0) + (Number(r.vat) || 0) : Number(r.supply) || 0);
  const sumRecognized = sorted.reduce((s, r) => s + rowCostAmt(r), 0);
  const sumDeductVat = sorted.reduce((s, r) => s + (r.deduct === 'Y' ? Number(r.vat) || 0 : 0), 0);
  const sumAllVat = sorted.reduce((s, r) => s + (Number(r.vat) || 0), 0);
  return `
    <div class="space-y-2">
      <div class="flex items-center justify-between">
        <span class="font-semibold">${escHtml(heading)}</span>
        <span class="text-[var(--muted-foreground)] tabular-nums">${sorted.length}건 · 합계 ${fmt(showVatCol ? sumDeductVat : sumRecognized)}</span>
      </div>
      ${
        sorted.length === 0
          ? `<div class="p-4 rounded-lg bg-[var(--content)] text-center text-[var(--muted-foreground)]">선택한 기간에 해당하는 전표 내역이 없습니다.</div>`
          : `<div class="rounded-xl border border-[var(--card-border)] overflow-x-auto">
            <table class="w-full text-left border-collapse text-xs">
              <thead><tr class="border-b border-[var(--border)] bg-[var(--content)] text-[var(--muted-foreground)]">
                <th class="py-2 px-3 font-medium">일자 / 증빙</th><th class="py-2 px-3 font-medium">거래처 · 계정</th>
                <th class="py-2 px-3 text-right font-medium">${showVatCol ? '부가세 / 공제' : '인식금액'}</th>
              </tr></thead>
              <tbody class="divide-y divide-[var(--card-border)]">${sorted
                .map(
                  (r) => `<tr>
                  <td class="py-2 px-3 whitespace-nowrap"><div class="tabular-nums font-medium leading-tight">${escHtml(r.date)}</div><div class="text-[var(--muted-foreground)] leading-tight">↳ ${escHtml(r.evidence)}</div></td>
                  <td class="py-2 px-3 max-w-[180px]"><div class="font-medium truncate leading-tight">${escHtml(r.vendor)}</div><div class="text-[var(--muted-foreground)] truncate leading-tight">↳ ${escHtml(r.acct)}</div></td>
                  <td class="py-2 px-3 text-right tabular-nums whitespace-nowrap">${showVatCol ? `<div class="leading-tight">${fmt(r.vat)}</div><div class="leading-tight ${r.deduct === 'Y' ? 'text-[var(--success)]' : 'text-[var(--error)]'}">${r.deduct === 'Y' ? '공제' : '불공제'}</div>` : `<div class="leading-tight">${fmt(rowCostAmt(r))}</div>`}</td>
                </tr>`
                )
                .join('')}</tbody>
              <tfoot><tr class="border-t border-[var(--border)] bg-[var(--content)] font-semibold">
                <td colspan="2" class="py-2.5 px-3">합계 (${sorted.length}건)</td>
                <td class="py-2.5 px-3 text-right tabular-nums whitespace-nowrap text-[var(--primary)]">${showVatCol ? `공제 ${fmt(sumDeductVat)} / 총 ${fmt(sumAllVat)}` : fmt(sumRecognized)}</td>
              </tr></tfoot>
            </table>
          </div>`
      }
    </div>`;
}

function renderDrawerAcctBars(
  heading: string,
  rows: any[],
  rowCostFn: (r: any) => number,
  totalBase: number
): string {
  const byAcct: Record<string, number> = {};
  rows.forEach((r) => {
    const key = String(r.acct || '미분류');
    byAcct[key] = (byAcct[key] || 0) + rowCostFn(r);
  });
  const entries = Object.entries(byAcct).sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]));
  if (entries.length === 0) return '';
  return `
    <div class="space-y-1.5">
      <div class="flex items-center justify-between text-[11px] text-[var(--muted-foreground)]">
        <span>${escHtml(heading)} (항목 클릭 시 하단 전표 필터링)</span>
        ${activeDrawerSubFilter !== 'ALL' ? `<button type="button" onclick="setDrawerSubFilter('ALL')" class="text-[var(--primary)] font-medium hover:underline">전체 보기</button>` : ''}
      </div>
      <div class="rounded-xl border border-[var(--card-border)] overflow-hidden divide-y divide-[var(--card-border)]">
        ${entries
          .map(([acct, amt]) => {
            const fKey = `ACCT:${acct}`;
            const active = activeDrawerSubFilter === fKey;
            const pct = totalBase > 0 ? Math.min(100, Math.max(0, Math.round((amt / totalBase) * 100))) : 0;
            const encodedKey = escHtml(fKey).replace(/'/g, '&#39;');
            return `<button type="button" onclick="setDrawerSubFilter('${encodedKey}')" class="w-full text-left p-3 space-y-1 cursor-pointer transition-colors ${
              active ? 'bg-[var(--primary)]/12 border-l-2 border-[var(--primary)]' : 'hover:bg-[var(--content)]/60'
            }">
              <div class="flex justify-between gap-2"><span>${escHtml(acct)}</span><span class="tabular-nums font-medium">${fmt(amt)} (${pct}%)</span></div>
              <div class="h-1 rounded-full bg-[var(--content)] overflow-hidden"><div class="h-full bg-[var(--primary)]" style="width:${pct}%"></div></div>
            </button>`;
          })
          .join('')}
      </div>
    </div>`;
}

function renderStatementItemDrawerContent(key: string, stats: any): string {
  const m = lastStatementMetrics;
  const titleEl = document.getElementById('drawer-title')!;
  const subEl = document.getElementById('drawer-subtitle')!;
  const periodRows = stats.periodRows || [];
  const rowCost = (r: any) => (r.type !== '매출' && r.deduct === 'N' ? (Number(r.supply) || 0) + (Number(r.vat) || 0) : Number(r.supply) || 0);

  if (key === 'GROSS') {
    const marginPct = stats.revenue > 0 ? ((m.gross / stats.revenue) * 100).toFixed(1) : '0.0';
    titleEl.textContent = `${stats.shortLabel} 매출총이익 상세`;
    subEl.textContent = '매출액 − 매출원가 (매입·외주용역비) 산출 내역';
    const baseRows = periodRows.filter((r: any) => r.type === '매출' || classifyCostBucket(r) === 'PURCHASE');
    const filteredRows =
      activeDrawerSubFilter === 'REV'
        ? baseRows.filter((r: any) => r.type === '매출')
        : activeDrawerSubFilter === 'COGS'
          ? baseRows.filter((r: any) => classifyCostBucket(r) === 'PURCHASE')
          : baseRows;
    const revActive = activeDrawerSubFilter === 'REV';
    const cogsActive = activeDrawerSubFilter === 'COGS';
    return `
      <div class="p-4 rounded-xl bg-[var(--content)] border border-[var(--card-border)] flex items-center justify-between">
        <div><div class="text-[var(--muted-foreground)]">매출총이익</div><div class="text-xl font-semibold tabular-nums mt-0.5">${fmt(m.gross)}</div></div>
        <span class="px-2.5 py-1 rounded-md bg-[var(--card)] border border-[var(--border)] font-semibold tabular-nums">매출총이익률 ${marginPct}%</span>
      </div>
      <div class="space-y-1.5">
        <div class="flex items-center justify-between text-[11px] text-[var(--muted-foreground)]">
          <span>구성 항목 (클릭 시 하단 해당 전표만 표시)</span>
          ${activeDrawerSubFilter !== 'ALL' ? `<button type="button" onclick="setDrawerSubFilter('ALL')" class="text-[var(--primary)] font-medium hover:underline">전체 보기</button>` : ''}
        </div>
        <div class="rounded-xl border border-[var(--card-border)] overflow-hidden divide-y divide-[var(--card-border)]">
          <button type="button" onclick="setDrawerSubFilter('REV')" class="w-full text-left p-3 space-y-1 cursor-pointer transition-colors ${revActive ? 'bg-[var(--primary)]/12 border-l-2 border-[var(--primary)]' : 'hover:bg-[var(--content)]/60'}">
            <div class="flex justify-between"><span>(+) 매출액</span><span class="tabular-nums font-medium">${fmt(m.rev)}</span></div>
            <div class="h-1 rounded-full bg-[var(--content)] overflow-hidden"><div class="h-full bg-[var(--primary)]" style="width:100%"></div></div>
          </button>
          <button type="button" onclick="setDrawerSubFilter('COGS')" class="w-full text-left p-3 space-y-1 cursor-pointer transition-colors ${cogsActive ? 'bg-[var(--primary)]/12 border-l-2 border-[var(--primary)]' : 'hover:bg-[var(--content)]/60'}">
            <div class="flex justify-between"><span>(-) 매출원가 (매입·외주용역)</span><span class="tabular-nums font-medium">${fmt(m.cogs)} (${m.rev > 0 ? Math.round((m.cogs / m.rev) * 100) : 0}%)</span></div>
            <div class="h-1 rounded-full bg-[var(--content)] overflow-hidden"><div class="h-full bg-[var(--primary)]" style="width:${m.rev > 0 ? Math.min(100, Math.round((m.cogs / m.rev) * 100)) : 0}%"></div></div>
          </button>
        </div>
      </div>
      ${renderDrawerLedgerTable(revActive ? '매출 전표 목록' : cogsActive ? '매출원가(매입·외주) 전표 목록' : '매출·매출원가 전체 전표 목록', filteredRows)}`;
  }

  const bucketSpecs: Record<string, { title: string; sub: string; rows: any[]; total: number }> = {
    COGS: {
      title: `${stats.shortLabel} 매출원가 상세`,
      sub: '원재료·상품매입 및 외주용역비 계정별 상세 내역',
      rows: periodRows.filter((r: any) => classifyCostBucket(r) === 'PURCHASE'),
      total: m.cogs
    },
    SGA: {
      title: `${stats.shortLabel} 판매비와관리비 상세`,
      sub: '인건비·관리비·판매판촉접대·차량장비 유지비 전체 내역',
      rows: periodRows.filter((r: any) => r.type !== '매출' && classifyCostBucket(r) !== 'PURCHASE'),
      total: m.sga
    },
    LABOR: {
      title: `${stats.shortLabel} 인건비 · 직원복지비 상세`,
      sub: '급여·상여·4대보험 사업주부담·복리후생비 전표 내역',
      rows: periodRows.filter((r: any) => classifyCostBucket(r) === 'LABOR'),
      total: m.labor
    },
    ADMIN: {
      title: `${stats.shortLabel} 일반 관리비 · 지급수수료 상세`,
      sub: '임차료·지급수수료·통신·소모품·일반 관리비 전표 내역',
      rows: periodRows.filter((r: any) => classifyCostBucket(r) === 'ADMIN'),
      total: m.admin
    },
    SALES: {
      title: `${stats.shortLabel} 판매·판촉·접대·출장비 상세`,
      sub: '영업활동 판촉비·광고선전비·접대비·여비교통비 전표 내역',
      rows: periodRows.filter((r: any) => classifyCostBucket(r) === 'SALES'),
      total: m.sales
    },
    RENT: {
      title: `${stats.shortLabel} 차량·장비 렌트 및 유지비 상세`,
      sub: '업무용 승용차 유류·수선·리스·장비 렌트 전표 내역',
      rows: periodRows.filter((r: any) => classifyCostBucket(r) === 'RENT'),
      total: m.rent
    }
  };

  if (bucketSpecs[key]) {
    const spec = bucketSpecs[key];
    titleEl.textContent = spec.title;
    subEl.textContent = spec.sub;
    const acctFilter = activeDrawerSubFilter.startsWith('ACCT:') ? activeDrawerSubFilter.slice(5) : '';
    const filtered = acctFilter ? spec.rows.filter((r: any) => String(r.acct || '미분류') === acctFilter) : spec.rows;
    const sharePct = stats.totalCost > 0 ? Math.round((spec.total / stats.totalCost) * 100) : 0;
    return `
      <div class="p-4 rounded-xl bg-[var(--content)] border border-[var(--card-border)] flex items-center justify-between">
        <div><div class="text-[var(--muted-foreground)]">${escHtml(spec.title)}</div><div class="text-xl font-semibold tabular-nums mt-0.5">${fmt(spec.total)}</div></div>
        <span class="px-2.5 py-1 rounded-md bg-[var(--card)] border border-[var(--border)] tabular-nums font-medium">총 비용 대비 ${sharePct}% · ${spec.rows.length}건</span>
      </div>
      ${renderDrawerAcctBars('계정과목별 구성', spec.rows, rowCost, spec.total)}
      ${renderDrawerLedgerTable(acctFilter ? `${acctFilter} 전표 목록` : '해당 계정 전체 전표 목록', filtered)}`;
  }

  if (key === 'NON_OP') {
    titleEl.textContent = `${stats.shortLabel} 영업외수익·비용 상세`;
    subEl.textContent = '시뮬레이션 반영 중인 정부·지자체 지원사업 수혜 내역';
    const appliedGrants = includeGrantsInDash ? grants.filter((g) => g.apply) : [];
    const ratio = (stats.monthsCount || 12) / 12;
    return `
      <div class="p-4 rounded-xl bg-[var(--content)] border border-[var(--card-border)] flex items-center justify-between">
        <div><div class="text-[var(--muted-foreground)]">영업외수익·지원사업 수혜 순액</div><div class="text-xl font-semibold tabular-nums text-[var(--primary)] mt-0.5">${fmt(m.nonOpNet)}</div></div>
        <span class="px-2.5 py-1 rounded-md bg-[var(--card)] border border-[var(--border)] font-medium">반영 중 ${appliedGrants.length}건</span>
      </div>
      ${
        appliedGrants.length === 0
          ? `<div class="p-4 rounded-xl bg-[var(--content)]/60 border border-[var(--card-border)] text-center text-[var(--muted-foreground)]">현재 결산에 반영된 익금산입·비용절감 지원사업이 없습니다.</div>`
          : `<div class="rounded-xl border border-[var(--card-border)] divide-y divide-[var(--card-border)]">${appliedGrants
              .map(
                (g) => `<button type="button" onclick="openGrantDrawer('${escHtml(g.id)}')" class="w-full text-left px-3.5 py-2.5 hover:bg-[var(--content)]/60 flex items-center justify-between gap-2 cursor-pointer transition-colors">
                  <div class="min-w-0"><div class="font-medium truncate">${escHtml(g.title)}</div><div class="text-[var(--muted-foreground)]">${escHtml(g.source)} · ${escHtml(g.treatment)}</div></div>
                  <span class="tabular-nums font-semibold text-[var(--primary)] shrink-0">${fmt(Math.round(g.benefit * ratio))}</span>
                </button>`
              )
              .join('')}</div>`
      }`;
  }

  const stmtSpecs: Record<string, { title: string; sub: string; cur: number | string; prev: number | string; formula: string; items: Array<{ label: string; cur: number | string; prev?: number | string; drill?: string }> }> = {
    ASSETS: {
      title: '자산총계 상세 구성',
      sub: '유동자산 + 비유동자산 = 부채총계 + 자본총계',
      cur: m.totalAsset,
      prev: m.prevAsset,
      formula: '유동자산 + 비유동자산',
      items: [
        { label: 'I. 유동자산', cur: m.currAsset, prev: m.prevCurrAsset, drill: 'CURR_ASSET' },
        { label: '↳ 현금및현금성자산', cur: m.endCash, prev: m.beginCash, drill: 'CASH' },
        { label: '↳ 매출채권 및 기타유동자산', cur: m.dispReceivables, prev: m.dispPrevReceivables, drill: 'RECEIVABLES' },
        { label: 'II. 비유동자산 (유형·무형·보증금)', cur: m.nonCurrAsset, prev: m.prevNonCurrAsset, drill: 'NON_CURR_ASSET' }
      ]
    },
    CURR_ASSET: {
      title: '유동자산 상세',
      sub: '1년 이내 현금화 가능한 자산',
      cur: m.currAsset,
      prev: m.prevCurrAsset,
      formula: '현금및현금성자산 + 매출채권',
      items: [
        { label: '현금및현금성자산', cur: m.endCash, prev: m.beginCash, drill: 'CASH' },
        { label: '매출채권 및 기타유동자산', cur: m.dispReceivables, prev: m.dispPrevReceivables, drill: 'RECEIVABLES' }
      ]
    },
    CASH: {
      title: '현금및현금성자산 상세 (현금흐름 연동)',
      sub: '기초 현금 + 당기 영업·투자·재무 현금흐름 순증감',
      cur: m.endCash,
      prev: m.beginCash,
      formula: '기초현금 + 영업CF + 투자CF + 재무CF',
      items: [
        { label: '기초 현금및현금성자산', cur: m.beginCash, prev: m.prevBeginCash, drill: 'CF_BEGIN' },
        { label: 'I. 영업활동 현금흐름', cur: m.cfOp, prev: m.prevCfOp, drill: 'CF_OP' },
        { label: 'II. 투자활동 현금흐름', cur: m.cfInv, prev: m.prevCfInv, drill: 'CF_INV' },
        { label: 'III. 재무활동 현금흐름', cur: m.cfFin, prev: m.prevCfFin, drill: 'CF_FIN' }
      ]
    },
    RECEIVABLES: {
      title: '매출채권 및 기타유동자산 상세',
      sub: '단기 회수 예정 외상매출금·선급금 계정',
      cur: m.dispReceivables,
      prev: m.dispPrevReceivables,
      formula: '미회수 매출채권 + 선급비용',
      items: [{ label: '매출액 참고 (당기 영업수익)', cur: m.rev, prev: m.prevRev, drill: 'REV' }]
    },
    NON_CURR_ASSET: {
      title: '비유동자산 상세',
      sub: '장기 영업용 유형·무형자산 및 임차보증금',
      cur: m.nonCurrAsset,
      prev: m.prevNonCurrAsset,
      formula: '유형자산 + 무형자산 + 임차보증금',
      items: [{ label: '비유동자산 합계', cur: m.nonCurrAsset, prev: m.prevNonCurrAsset }]
    },
    LIAB: {
      title: '부채총계 상세 구성',
      sub: '유동부채 + 비유동부채',
      cur: m.totalLiab,
      prev: m.prevLiab,
      formula: '유동부채 + 비유동부채',
      items: [
        { label: 'I. 유동부채 (매입채무·미지급세금)', cur: m.currLiab, prev: m.prevCurrLiab, drill: 'CURR_LIAB' },
        { label: 'II. 비유동부채 (장기차입·충당부채)', cur: m.nonCurrLiab, prev: m.prevNonCurrLiab, drill: 'NON_CURR_LIAB' },
        { label: '참고: 부채비율 (부채 ÷ 자본)', cur: m.debtRatio, prev: m.prevDebtRatio, drill: 'DEBT_RATIO' }
      ]
    },
    CURR_LIAB: {
      title: '유동부채 상세',
      sub: '1년 내 상환 예정 매입채무·미지급법인세·미지급비용',
      cur: m.currLiab,
      prev: m.prevCurrLiab,
      formula: '외상매입금 + 미지급세금 + 단기차입금',
      items: [{ label: '예상 납부 법인세/소득세 참고', cur: m.tax, prev: m.prevTax, drill: 'TAX' }]
    },
    NON_CURR_LIAB: {
      title: '비유동부채 상세',
      sub: '1년 이후 상환 예정 장기차입금 및 퇴직급여충당부채',
      cur: m.nonCurrLiab,
      prev: m.prevNonCurrLiab,
      formula: '장기차입금 + 퇴직급여충당부채',
      items: [{ label: '비유동부채 합계', cur: m.nonCurrLiab, prev: m.prevNonCurrLiab }]
    },
    EQUITY: {
      title: '자본총계 상세 구성',
      sub: '납입자본 + 잉여금 + 당기순이익 누적 이익잉여금',
      cur: m.totalEquity,
      prev: m.prevEq,
      formula: '자본금 + 자본잉여금 + 이익잉여금 + 기타포괄손익',
      items: [
        { label: '자본금', cur: m.capStock, prev: m.capStock, drill: 'CAP_STOCK' },
        { label: '자본잉여금 및 기타포괄손익', cur: m.capSurplus + m.oci, prev: m.capSurplus, drill: 'CAP_SURPLUS' },
        { label: '기초 이익잉여금 (전기말)', cur: m.prevRetained, prev: m.prevRetained, drill: 'CE_BEGIN' },
        { label: '당기순이익 가산', cur: m.ni, prev: m.prevNi, drill: 'NI' }
      ]
    },
    LIAB_EQUITY: {
      title: '부채와 자본 총계 (대차평균 검증)',
      sub: '대차평균의 원리에 의해 자산총계와 항상 일치합니다',
      cur: m.totalLiab + m.totalEquity,
      prev: m.prevAsset,
      formula: '부채총계 + 자본총계 = 자산총계',
      items: [
        { label: '부채총계', cur: m.totalLiab, prev: m.prevLiab, drill: 'LIAB' },
        { label: '자본총계', cur: m.totalEquity, prev: m.prevEq, drill: 'EQUITY' },
        { label: '자산총계 (대조)', cur: m.totalAsset, prev: m.prevAsset, drill: 'ASSETS' }
      ]
    },
    CAP_STOCK: {
      title: '자본금 상세',
      sub: '주주가 납입한 기본 자본금',
      cur: m.capStock,
      prev: m.capStock,
      formula: '발행주식수 × 1주당 액면가',
      items: [{ label: '납입 자본금', cur: m.capStock, prev: m.capStock }]
    },
    CAP_SURPLUS: {
      title: '자본잉여금 및 기타포괄손익누계 상세',
      sub: '주식발행초과금 등 자본잉여금 및 기타포괄손익 합계',
      cur: m.capSurplus + m.oci,
      prev: m.capSurplus,
      formula: '자본잉여금 + 기타포괄손익누계액',
      items: [
        { label: '자본잉여금', cur: m.capSurplus, prev: m.capSurplus },
        { label: '기타포괄손익', cur: m.oci, prev: m.prevOci, drill: 'OCI' }
      ]
    },
    RETAINED: {
      title: '이익잉여금 상세',
      sub: '전기말 이익잉여금에 당기순이익을 합산한 사내 유보 이익',
      cur: m.endRetained,
      prev: m.prevRetained,
      formula: '전기말 이익잉여금 + 당기순이익',
      items: [
        { label: '기초 이익잉여금', cur: m.prevRetained, prev: m.prevRetained },
        { label: '당기순이익 반영', cur: m.ni, prev: m.prevNi, drill: 'NI' }
      ]
    },
    CE_BEGIN: {
      title: '기초자본 (전기말) 상세',
      sub: '직전 회계연도 결산 기준 자본총계',
      cur: m.prevEq,
      prev: m.prevEq,
      formula: '자본금 + 자본잉여금 + 전기말 이익잉여금',
      items: [
        { label: '자본금', cur: m.capStock },
        { label: '자본잉여금', cur: m.capSurplus },
        { label: '전기말 이익잉여금', cur: m.prevRetained }
      ]
    },
    OCI: {
      title: '기타포괄손익 상세',
      sub: '당기손익 외 자본 직접 반영 평가손익',
      cur: m.oci,
      prev: m.prevOci,
      formula: '평가손익 합계',
      items: [{ label: '기타포괄손익', cur: m.oci, prev: m.prevOci }]
    },
    DEBT_RATIO: {
      title: '부채비율 상세 분석',
      sub: '자기자본 대비 타인자본 비율 (통상 200% 이하 재무 안정)',
      cur: m.debtRatio,
      prev: m.prevDebtRatio,
      formula: '(부채총계 ÷ 자본총계) × 100',
      items: [
        { label: '부채총계', cur: m.totalLiab, prev: m.prevLiab, drill: 'LIAB' },
        { label: '자본총계', cur: m.totalEquity, prev: m.prevEq, drill: 'EQUITY' }
      ]
    },
    OP_PCT: {
      title: '영업이익률 상세 분석',
      sub: `매출 대비 영업이익 비율 (목표 ${companyProfile.targetOpMarginPct}%)`,
      cur: m.opPct,
      prev: m.prevOpPct,
      formula: '(영업이익 ÷ 매출액) × 100',
      items: [
        { label: '매출액', cur: m.rev, prev: m.prevRev, drill: 'REV' },
        { label: '영업이익', cur: m.op, prev: m.prevOp, drill: 'OP' }
      ]
    },
    CF_OP: {
      title: '영업활동 현금흐름 상세',
      sub: '당기순이익 출발 간접법 영업현금흐름 산출',
      cur: m.cfOp,
      prev: m.prevCfOp,
      formula: '당기순이익 + 비현금비용 가산 + 운전자본 변동',
      items: [
        { label: '당기순이익', cur: m.ni, prev: m.prevNi, drill: 'NI' },
        { label: '감가상각비 등 비현금비용 가산', cur: m.cfNonCash, prev: m.prevCfNonCash, drill: 'CF_NONCASH' },
        { label: '운전자본 변동', cur: m.cfWc, prev: m.prevCfWc, drill: 'CF_WC' }
      ]
    },
    CF_NONCASH: {
      title: '비현금비용 조정 상세',
      sub: '현금 유출이 없는 감가상각비·무형자산상각비 가산 항목',
      cur: m.cfNonCash,
      prev: m.prevCfNonCash,
      formula: '유형자산 감가상각비 + 무형자산 상각비',
      items: [{ label: '비현금비용 가산액', cur: m.cfNonCash, prev: m.prevCfNonCash }]
    },
    CF_WC: {
      title: '운전자본 변동 상세',
      sub: '매출채권·매입채무·미지급비용 증감에 따른 현금 조정',
      cur: m.cfWc,
      prev: m.prevCfWc,
      formula: '−Δ매출채권 + Δ매입채무·미지급금',
      items: [{ label: '운전자본 순변동', cur: m.cfWc, prev: m.prevCfWc }]
    },
    CF_INV: {
      title: '투자활동 현금흐름 상세',
      sub: '업무용 장비·개발비·보증금 취득 및 처분 현금흐름',
      cur: m.cfInv,
      prev: m.prevCfInv,
      formula: '투자자산 처분유입 − 자산 취득지출',
      items: [{ label: '유형·무형자산 취득 순액', cur: m.cfInv, prev: m.prevCfInv }]
    },
    CF_FIN: {
      title: '재무활동 현금흐름 상세',
      sub: '차입금 조달·상환 및 배당금 지급 내역',
      cur: m.cfFin,
      prev: m.prevCfFin,
      formula: '차입금 증가 − 원금 상환 − 배당 지급',
      items: [{ label: '차입·상환 순액', cur: m.cfFin, prev: m.prevCfFin }]
    },
    CF_NET: {
      title: '현금및현금성자산 순증감 상세',
      sub: '영업 + 투자 + 재무 활동 현금흐름 합계',
      cur: m.netCashFlow,
      prev: m.prevNetCash,
      formula: '영업CF + 투자CF + 재무CF',
      items: [
        { label: 'I. 영업활동 현금흐름', cur: m.cfOp, prev: m.prevCfOp, drill: 'CF_OP' },
        { label: 'II. 투자활동 현금흐름', cur: m.cfInv, prev: m.prevCfInv, drill: 'CF_INV' },
        { label: 'III. 재무활동 현금흐름', cur: m.cfFin, prev: m.prevCfFin, drill: 'CF_FIN' }
      ]
    },
    CF_BEGIN: {
      title: '기초 현금및현금성자산 상세',
      sub: '회계기간 개시 시점 보유 현금성자산',
      cur: m.beginCash,
      prev: m.prevBeginCash,
      formula: '전기말 기말 현금및현금성자산',
      items: [{ label: '기초 현금', cur: m.beginCash, prev: m.prevBeginCash }]
    }
  };

  const s = stmtSpecs[key] || {
    title: '재무제표 항목 상세',
    sub: `${m.scopeName || '별도'} 기준 상세 내역`,
    cur: '-',
    prev: '-',
    formula: '-',
    items: []
  };
  titleEl.textContent = s.title;
  subEl.textContent = s.sub;
  const curText = typeof s.cur === 'number' ? fmt(s.cur) : String(s.cur);
  const prevText = typeof s.prev === 'number' ? fmt(s.prev) : String(s.prev);
  return `
    <div class="p-4 rounded-xl bg-[var(--content)] border border-[var(--card-border)] flex items-center justify-between gap-3">
      <div><div class="text-[var(--muted-foreground)]">당기 (${escHtml(stats.shortLabel)})</div><div class="text-xl font-semibold tabular-nums mt-0.5">${curText}</div></div>
      <div class="text-right"><div class="text-[var(--muted-foreground)]">전기 비교</div><div class="text-sm font-semibold tabular-nums text-[var(--muted-foreground)] mt-0.5">${prevText}</div></div>
    </div>
    <div class="pl-3 border-l-2 border-[var(--card-border)] text-[var(--muted-foreground)]">▸ 계산식: <span class="text-[var(--foreground)] font-medium">${escHtml(s.formula)}</span></div>
    ${
      s.items.length > 0
        ? `<div class="rounded-xl border border-[var(--card-border)] divide-y divide-[var(--card-border)]">${s.items
            .map((it) => {
              const vStr = typeof it.cur === 'number' ? fmt(it.cur) : String(it.cur);
              if (it.drill) {
                return `<button type="button" onclick="openStatementItemDrawer('${it.drill}')" class="w-full text-left px-3.5 py-2.5 hover:bg-[var(--content)]/60 flex items-center justify-between gap-2 cursor-pointer transition-colors">
                  <span>${escHtml(it.label)}</span>
                  <span class="tabular-nums font-medium text-[var(--primary)]">${vStr} ▸</span>
                </button>`;
              }
              return `<div class="px-3.5 py-2.5 flex items-center justify-between gap-2"><span>${escHtml(it.label)}</span><span class="tabular-nums font-medium">${vStr}</span></div>`;
            })
            .join('')}</div>`
        : ''
    }`;
}

function renderTaxCheckDrawerContent(checkId: string, stats: any): string {
  const titleEl = document.getElementById('drawer-title')!;
  const subEl = document.getElementById('drawer-subtitle')!;
  const taxSum = computeDashboardTaxSummary(stats);
  const chk = computeTaxCheckData(stats, taxSum.grantIncomeAdd);
  const checks = computeTaxAdjustments(stats, taxSum.taxable, taxSum.grantIncomeAdd);
  const card = checks.find((c) => c.id === checkId) || checks[0];
  if (!card) return '';

  titleEl.textContent = card.title;
  subEl.textContent = `${card.law} · ${card.status}`;

  const renderStepRows = (rows: Array<{ label: string; value: string; tone?: string }>) => `
    <div class="rounded-xl border border-[var(--card-border)] overflow-hidden">
      <div class="px-3.5 py-2 bg-[var(--content)] border-b border-[var(--border)] text-[11px] font-semibold text-[var(--muted-foreground)]">항목별 계산 상세 (실시간 원장 기준)</div>
      <div class="divide-y divide-[var(--card-border)] text-xs">
        ${rows
          .map(
            (r) => `<div class="px-3.5 py-2 flex items-center justify-between gap-3">
              <span class="text-[var(--muted-foreground)]">${escHtml(r.label)}</span>
              <span class="tabular-nums font-medium ${r.tone || 'text-[var(--foreground)]'}">${escHtml(r.value)}</span>
            </div>`
          )
          .join('')}
      </div>
    </div>`;

  let steps: Array<{ label: string; value: string; tone?: string }> = [];
  let tableHeading = '관련 원장 전표 내역';
  let tableRows: any[] = [];
  let showVatCol = false;
  let emptyNote = '선택한 기간에 해당하는 전표 내역이 없습니다.';
  let jumpTab: 'ledger' | 'settings' = 'ledger';
  let jumpLabel = '매입·매출·비용에서 전표 수정';

  if (checkId === 'ENT') {
    steps = [
      { label: `기본 한도 (${companyProfile.isSme ? '중소기업' : '일반기업'})`, value: fmt(chk.ent.base) },
      { label: `수입금액(연 매출 ${fmt(chk.annualRev)}) 추가 한도`, value: `+${fmt(chk.ent.revAdd)}` },
      { label: `조회기간(${stats.monthsCount}개월) 적용 한도`, value: fmt(chk.ent.periodLimit), tone: 'text-[var(--primary)] font-semibold' },
      { label: '적격증빙 접대비 지출 합계', value: fmt(chk.qualifiedEntUsed) },
      { label: '3만원 초과 비적격 접대비 (전액 손금불산입)', value: fmt(chk.nonQualEntDisallowed), tone: chk.nonQualEntDisallowed > 0 ? 'text-[var(--error)]' : '' },
      { label: '총 세무조정 손금불산입액', value: fmt(chk.entDisallowed), tone: chk.entDisallowed > 0 ? 'text-[var(--error)] font-semibold' : 'text-[var(--success)]' }
    ];
    tableHeading = '접대비 지출 전표 목록';
    tableRows = chk.entRows;
  } else if (checkId === 'VEHICLE') {
    steps = [
      { label: '보유 업무용 승용차 / 운행기록부 작성', value: `${chk.car.count}대 · ${companyProfile.vehicleLogWritten ? '작성 적용 (연 800만 한도)' : '미작성 (연 1,500만 한도)'}` },
      { label: `조회기간(${stats.monthsCount}개월) 세법상 손금 한도`, value: fmt(chk.car.periodLimit), tone: 'text-[var(--primary)] font-semibold' },
      { label: '차량 렌트(임차료) 합계', value: fmt(chk.carRentCost) },
      { label: '차량유지비(유류·수선·보험) 합계', value: fmt(chk.carMaintCost) },
      {
        label: companyProfile.vehicleLogWritten ? '감가상각비 상당액 (렌트 70% 적용)' : '차량관련비용 총액',
        value: fmt(chk.carEvalUsed)
      },
      { label: '한도 초과 손금불산입 예상액', value: fmt(chk.carDisallowed), tone: chk.carDisallowed > 0 ? 'text-[var(--error)] font-semibold' : 'text-[var(--success)]' }
    ];
    tableHeading = '차량유지비 · 차량 렌트 전표 목록';
    tableRows = chk.carRows;
    jumpTab = 'settings';
    jumpLabel = '설정에서 차량 대수·운행기록부 여부 조정';
  } else if (checkId === 'BRACKET') {
    const threshold = chk.isIndivMode ? 88000000 : 200000000;
    steps = [
      { label: '조회기간 영업이익 (원장 기준)', value: fmt(stats.opProfit) },
      { label: '+ 손금불산입 (접대비·업무용승용차·기부금·가지급금·퇴직급여충당금)', value: `+${fmt(chk.entDisallowed + chk.carDisallowed + chk.donationDisallowed + chk.provisionalInterest + chk.sevProvisionDisallowed)}` },
      { label: '+ 익금산입 지원사업 수혜금', value: `+${fmt(taxSum.grantIncomeAdd)}` },
      { label: '= 추정 과세표준', value: fmt(taxSum.taxable), tone: 'text-[var(--primary)] font-semibold' },
      { label: `저율 구간 기준선 (${chk.isIndivMode ? '24% 이하 8,800만' : `${Math.round(corpTaxRates()[0] * 100)}% 구간 2억`})`, value: fmt(threshold) },
      { label: `산출 ${taxSum.taxInfo.taxLabel} → 공제 후 총 세금 (지방세 포함)`, value: `${fmt(taxSum.taxInfo.national)} → ${fmt(taxSum.finalTaxTotal)}`, tone: 'text-[var(--foreground)] font-semibold' }
    ];
    tableHeading = '세무조정(손금불산입) 영향 전표 목록';
    tableRows = [...chk.entRows, ...chk.carRows, ...chk.donationRows, ...chk.provisionalRows, ...chk.sevProvisionRows];
    emptyNote = '세무조정 대상(접대비·차량·기부금·가지급금·퇴직급여충당금) 전표가 없습니다.';
  } else if (checkId === 'EVIDENCE') {
    steps = [
      { label: '3만원 초과 비적격(간이영수증·현금) 건수', value: `${chk.nonQualRows.length}건` },
      { label: '비적격 지출 총액 (인건비·4대보험·기부금 제외)', value: fmt(chk.nonQualSum) },
      { label: '이 중 접대비 (3만원 초과 전액 손금불산입)', value: fmt(chk.nonQualEntSum), tone: chk.nonQualEntSum > 0 ? 'text-[var(--error)]' : '' },
      { label: '일반경비 가산세 대상액 (총액 − 접대비)', value: fmt(Math.max(0, chk.nonQualSum - chk.nonQualEntSum)) },
      { label: '예상 증빙불비 가산세 (2%)', value: fmt(chk.nonQualPenalty), tone: chk.nonQualPenalty > 0 ? 'text-[var(--warning)] font-semibold' : 'text-[var(--success)]' }
    ];
    tableHeading = '3만원 초과 비적격증빙 전표 목록';
    tableRows = chk.nonQualRows;
  } else if (checkId === 'VAT_ND') {
    const deductVat = Number(stats.vatIn) || 0;
    steps = [
      { label: '매입세액 불공제 전표 건수 (세액 > 0원)', value: `${chk.nonDeductRows.length}건` },
      { label: '면세·인건비 등 세액 0원 불공제 전표 (참고)', value: `${chk.zeroVatNonDeductCnt}건` },
      { label: '불공제 매입세액 합계 (원가·경비 자동 산입)', value: fmt(chk.nonDeductVat), tone: 'text-[var(--primary)] font-semibold' },
      { label: '부가세 공제 가능 매입세액', value: fmt(deductVat), tone: 'text-[var(--success)]' },
      { label: '예상 부가가치세 납부세액', value: fmt(stats.estVat) }
    ];
    tableHeading = '부가세 매입세액 불공제 전표 목록 (세액 > 0)';
    tableRows = chk.nonDeductRows;
    showVatCol = true;
    emptyNote = '세액이 발생한 불공제 매입 전표가 없습니다.';
  } else if (checkId === 'SINCERE') {
    steps = [
      { label: '당해 연도 누적 매출액', value: fmt(chk.annualRev), tone: 'text-[var(--primary)] font-semibold' },
      { label: '성실신고확인 대상 기준 (서비스·IT업)', value: fmt(500000000) },
      { label: '기준 도달률', value: `${Math.min(999, Math.round((chk.annualRev / 500000000) * 100))}%` },
      { label: '성실신고확인비용 세액공제 한도', value: '확인수수료의 60% (연 120만원)' }
    ];
    tableHeading = '매출 전표 목록';
    tableRows = (stats.periodRows || []).filter((r: any) => r.type === '매출');
  } else if (checkId === 'PROVISIONAL') {
    steps = [
      { label: '가지급금·특수관계인 대여 의심 전표', value: `${chk.provisionalRows.length}건` },
      { label: '가지급금 합계액', value: fmt(chk.provisionalSum), tone: chk.provisionalSum > 0 ? 'text-[var(--warning)] font-semibold' : 'text-[var(--success)]' },
      { label: '적용 법정 이자율 (당좌대출이자율)', value: '연 4.6%' },
      { label: `조회기간(${stats.monthsCount}개월) 추정 인정이자 익금산입`, value: fmt(chk.provisionalInterest), tone: chk.provisionalInterest > 0 ? 'text-[var(--error)] font-semibold' : 'text-[var(--success)]' }
    ];
    tableHeading = '가지급금 · 특수관계인 대여 전표 목록';
    tableRows = chk.provisionalRows;
    emptyNote = '현재 조회기간에 가지급금 또는 대표자 인출 전표가 없어 인정이자 위험이 0원입니다.';
  } else {
    steps = [
      { label: '차감 전 기준소득금액 (영업이익 + 기부금 + 익금산입)', value: fmt(chk.donationBaseIncome) },
      { label: `법정 일반기부금 한도율 (${chk.isIndivMode ? '개인 30%' : '법인 10%'})`, value: `${Math.round(chk.donationRate * 100)}%` },
      { label: '일반기부금 손금 한도액', value: fmt(chk.donationLimit), tone: 'text-[var(--primary)] font-semibold' },
      { label: '지출한 기부금 합계', value: fmt(chk.donationUsed) },
      { label: '한도 초과액 (10년 이월공제 대상)', value: fmt(chk.donationDisallowed), tone: chk.donationDisallowed > 0 ? 'text-[var(--error)] font-semibold' : 'text-[var(--success)]' }
    ];
    tableHeading = '기부금 지출 전표 목록';
    tableRows = chk.donationRows;
    emptyNote = '기부금 계정 전표가 없습니다. 임원 상여금 지급 시 정관·주주총회 지급규정을 함께 점검하세요.';
  }

  return `
    <div class="p-4 rounded-xl bg-[var(--content)] border border-[var(--card-border)] flex items-center justify-between gap-3">
      <div class="min-w-0">
        <div class="text-[var(--muted-foreground)]">${escHtml(card.law)}</div>
        <div class="text-lg font-semibold tabular-nums mt-0.5 truncate">${escHtml(card.valueText)}</div>
      </div>
      <span class="px-2.5 py-1 rounded-md text-xs font-medium shrink-0 border border-[var(--border)] bg-[var(--card)]" style="color:${card.colorVar}">${escHtml(card.status)}</span>
    </div>
    ${renderStepRows(steps)}
    <div class="p-3.5 rounded-xl bg-[var(--content)]/60 border border-[var(--card-border)] space-y-1.5 text-xs leading-relaxed">
      <div class="font-semibold text-[var(--foreground)]">산출 산식 · 실무 점검 가이드</div>
      <div class="text-[var(--muted-foreground)]">▸ ${escHtml(card.desc)}</div>
      <div class="text-[var(--primary)] font-medium">↳ 산식: ${escHtml(card.formula)}</div>
      <div class="text-[var(--muted-foreground)]">↳ 실무 가이드: ${escHtml(card.actionHint)}</div>
    </div>
    ${
      tableRows.length > 0
        ? renderDrawerLedgerTable(tableHeading, tableRows, showVatCol)
        : `<div class="space-y-2"><div class="font-semibold">${escHtml(tableHeading)}</div><div class="p-4 rounded-lg bg-[var(--content)] text-center text-[var(--muted-foreground)]">${escHtml(emptyNote)}</div></div>`
    }
    <div class="flex justify-end pt-1">
      <button type="button" onclick="closeKpiDrawer(); switchTab('${jumpTab}');" class="btn-secondary px-3.5 py-2 rounded-lg text-xs font-medium inline-flex items-center gap-1.5 cursor-pointer">${escHtml(jumpLabel)} ↗</button>
    </div>`;
}

function renderKpiDrawerContent(type: string): void {
  if (type.startsWith('PAYSLIP:')) {
    renderPayslipDrawer(type.slice(8), true);
    return;
  }
  const hdrActions = document.getElementById('drawer-header-actions');
  if (hdrActions) hdrActions.innerHTML = '';
  const stats = kpiDrawerFromReport ? getReportPeriodStats() : getSelectedPeriodStats();
  document.getElementById('drawer-period-badge')!.textContent = stats.label;
  const titleEl = document.getElementById('drawer-title')!;
  const subEl = document.getElementById('drawer-subtitle')!;
  const bodyEl = document.getElementById('drawer-body')!;
  const periodRows = stats.periodRows;

  let html = '';
  if (type.startsWith('MULTI_DOC:')) {
    const kind = (type.slice(10) as MultiDocKind) || 'SO';
    const labels: Record<MultiDocKind, string> = {
      QUOTE: '다품목 견적서(Quote) 작성',
      SO: '다품목 수주(SO) 작성',
      PO: '다품목 구매발주(PO) 작성'
    };
    titleEl.textContent = labels[kind];
    subEl.textContent = '품목·현재고 자동조회 및 다중 행 일괄 등록';
    document.getElementById('drawer-period-badge')!.textContent = '다품목 빠른 작성';
    void ensurePickerCatalogLoaded().then(() => {
      const ed = getMultiLineDocEditor();
      ed.init(kind, erpPickerCatalog);
      ed.renderDrawerContent(bodyEl);
    });
    return;
  } else if (type.startsWith('IMPORT_DOC:')) {
    const kind = (type.slice(11) as ImportDocKind) || 'SO';
    const labels: Record<ImportDocKind, string> = {
      SO: '수주 (SO) 파일 일괄 입력',
      QUOTE: '견적 (Quote) 파일 일괄 입력',
      PO: '구매발주 (PO) 파일 일괄 입력'
    };
    titleEl.textContent = labels[kind];
    subEl.textContent = '엑셀·CSV·워드(DOCX)·한글(HWPX/HWP)·PDF 양식을 자동 분석해 일괄 등록합니다.';
    document.getElementById('drawer-period-badge')!.textContent = '스마트 파일 입력';
    const ctrl = getErpDocImportController();
    ctrl.init(kind);
    ctrl.renderDrawerContent(bodyEl);
    return;
  } else if (type.startsWith('QUICK_PARTNER:')) {
    const parts = type.slice(14).split(':');
    renderQuickPartnerDrawer(parts[0] || '', parts[1] || 'CUSTOMER', titleEl, subEl, document.getElementById('drawer-period-badge')!, bodyEl);
    return;
  } else if (type.startsWith('QUICK_ITEM:')) {
    const parts = type.slice(11).split(':');
    renderQuickItemDrawer(parts[0] || '', parts[1] || '', parts[2] || 'SO', titleEl, subEl, document.getElementById('drawer-period-badge')!, bodyEl);
    return;
  } else if (type.startsWith('EDIT_ERP_DOC:')) {
    const parts = type.slice(13).split(':');
    renderEditErpDocDrawer(parts[0] || 'SO', parts[1] || '', parts[2] || '', titleEl, subEl, document.getElementById('drawer-period-badge')!, bodyEl);
    return;
  } else if (type === 'DATA_ALERTS') {
    titleEl.textContent = '누락 · 오류 입력 데이터 점검';
    subEl.textContent = '항목을 클릭하면 해당 화면의 입력/수정 창으로 바로 이동합니다.';
    document.getElementById('drawer-period-badge')!.textContent = '입력점검';
    renderDataAlertsDrawer(bodyEl);
    return;
  } else if (type === 'NOTIF_CENTER') {
    titleEl.textContent = '전사 ERP 통합 알림센터';
    subEl.textContent = '입력점검 · 결재병목 · 재고부족 · 장기체화 · 여신 · 품질 · 정기점검 현황';
    document.getElementById('drawer-period-badge')!.textContent = '알림센터';
    renderNotificationCenterDrawer(bodyEl);
    return;
  } else if (type.startsWith('SERIAL_TIMELINE:')) {
    const serialNo = type.slice(16).trim();
    titleEl.textContent = `시리얼 생애주기 타임라인 (${serialNo})`;
    subEl.textContent = '생산(WO) → 품질검사 → 수주/출하 → 정기점검(PM) → AS/RMA · NCR 전 과정 추적';
    document.getElementById('drawer-period-badge')!.textContent = 'Lifecycle';
    bodyEl.innerHTML = `<div class="p-4 text-xs text-[var(--muted-foreground)]">생애주기 이력을 조회 중입니다...</div>`;
    void loadSerialTimelineIntoDrawer(serialNo, bodyEl);
    return;
  } else if (type.startsWith('ERP_RETURN:')) {
    const rest = type.slice(11);
    const sep = rest.indexOf(':');
    const kind = (sep >= 0 ? rest.slice(0, sep) : 'SALES_RETURN') as 'SALES_RETURN' | 'PURCHASE_RETURN';
    const docId = sep >= 0 ? rest.slice(sep + 1) : '';
    renderErpReturnDrawer(kind, docId, titleEl, subEl, document.getElementById('drawer-period-badge')!, bodyEl);
    return;
  } else if (type.startsWith('DOC_FLOW:')) {
    const rest = type.slice(9);
    const colonIdx = rest.indexOf(':');
    const docType = colonIdx >= 0 ? rest.slice(0, colonIdx) : 'SO';
    const docId = colonIdx >= 0 ? rest.slice(colonIdx + 1) : rest;
    titleEl.textContent = `문서 연결 흐름 (${docType})`;
    subEl.textContent = '견적 → 수주 → 생산 → 출하/입고 → 원장전표 → 정산/품질 추적';
    document.getElementById('drawer-period-badge')!.textContent = 'Document Flow';
    bodyEl.innerHTML = `<div class="p-4 text-xs text-[var(--muted-foreground)]">문서 연결 이력을 조회 중입니다...</div>`;
    void loadDocumentFlowIntoDrawer(docType, docId, bodyEl, titleEl);
    return;
  } else if (type.startsWith('WF_NODE:')) {
    const parts = type.slice(8).split(':');
    html = renderWorkflowNodeDrawerContent(parts[0] || '', parts[1] || '');
  } else if (type.startsWith('TAX_CHECK:')) {
    html = renderTaxCheckDrawerContent(type.slice(10), stats);
  } else if (type.startsWith('STMT:')) {
    html = renderStatementItemDrawerContent(type.slice(5), stats);
  } else if (type === 'REVENUE') {
    titleEl.textContent = `${stats.shortLabel} 매출액 상세 내역`;
    subEl.textContent = '공급가액 기준 매출 집계 및 세금계산서·카드·현금영수증 전체 목록';
    const revRows = periodRows.filter((r: any) => r.type === '매출');
    const isTaxInv = (r: any) => r.evidence === '전자세금계산서' || r.evidence === '수정세금계산서(취소)';
    const taxInvRev = revRows.filter(isTaxInv).reduce((s: number, r: any) => s + r.supply, 0);
    const filteredRev =
      activeDrawerSubFilter === 'TAX_INV'
        ? revRows.filter(isTaxInv)
        : activeDrawerSubFilter === 'OTHER'
          ? revRows.filter((r: any) => !isTaxInv(r))
          : revRows;
    html = `
      <div class="p-4 rounded-xl bg-[var(--content)] border border-[var(--card-border)] flex items-center justify-between">
        <div><div class="text-[var(--muted-foreground)]">조회 기간 총 매출액</div><div class="text-xl font-semibold tabular-nums mt-0.5">${fmt(stats.revenue)}</div></div>
        <span class="px-2.5 py-1 rounded-md bg-[var(--success)]/15 text-[var(--success)] font-medium">전표 ${revRows.length}건</span>
      </div>
      <div class="space-y-1.5">
        <div class="flex items-center justify-between text-[11px] text-[var(--muted-foreground)]">
          <span>증빙 구분 (클릭 시 하단 해당 목록만 표시)</span>
          ${activeDrawerSubFilter !== 'ALL' ? `<button type="button" onclick="setDrawerSubFilter('ALL')" class="text-[var(--primary)] font-medium hover:underline">전체 보기</button>` : ''}
        </div>
        <div class="rounded-xl border border-[var(--card-border)] divide-y divide-[var(--card-border)]">
          <button type="button" onclick="setDrawerSubFilter('TAX_INV')" class="w-full text-left px-3.5 py-2.5 flex justify-between cursor-pointer transition-colors ${activeDrawerSubFilter === 'TAX_INV' ? 'bg-[var(--primary)]/12 border-l-2 border-[var(--primary)]' : 'hover:bg-[var(--content)]/60'}">
            <span>▸ 전자세금계산서 매출</span><span class="tabular-nums text-[var(--foreground)] font-medium">${fmt(taxInvRev)}</span>
          </button>
          <button type="button" onclick="setDrawerSubFilter('OTHER')" class="w-full text-left px-3.5 py-2.5 flex justify-between cursor-pointer transition-colors ${activeDrawerSubFilter === 'OTHER' ? 'bg-[var(--primary)]/12 border-l-2 border-[var(--primary)]' : 'hover:bg-[var(--content)]/60'}">
            <span>↳ 카드 · 현금영수증 등 매출</span><span class="tabular-nums text-[var(--foreground)] font-medium">${fmt(stats.revenue - taxInvRev)}</span>
          </button>
        </div>
      </div>
      ${renderDrawerLedgerTable(activeDrawerSubFilter === 'TAX_INV' ? '전자세금계산서 매출 전표' : activeDrawerSubFilter === 'OTHER' ? '카드·현금영수증 매출 전표' : '매출 전표 전체 목록', filteredRev)}`;
  } else if (type === 'OP_PROFIT') {
    titleEl.textContent = `${stats.shortLabel} 영업이익 · 비용 상세`;
    subEl.textContent = '매출에서 원가·인건비·관리비·판촉비·임차료를 차감한 내역';
    const expRows = periodRows.filter((r: any) => r.type !== '매출');
    const marginPct = stats.revenue > 0 ? ((stats.opProfit / stats.revenue) * 100).toFixed(1) : '0.0';
    const items: Array<{ key: 'PURCHASE' | 'LABOR' | 'ADMIN' | 'SALES' | 'RENT'; name: string; val: number }> = [
      { key: 'PURCHASE', name: '매출원가 (매입·외주)', val: stats.cogs },
      { key: 'LABOR', name: '인건비 · 직원복지비', val: stats.labor },
      { key: 'ADMIN', name: '일반 관리비 · 지급수수료', val: stats.admin },
      { key: 'SALES', name: '판매·판촉·접대·출장비', val: stats.sales },
      { key: 'RENT', name: '차량·장비 렌트 및 유지', val: stats.rent }
    ];
    const activeItem = items.find((it) => it.key === activeDrawerSubFilter);
    const filteredExpRows = activeItem ? expRows.filter((r: any) => classifyCostBucket(r) === activeItem.key) : expRows;
    html = `
      <div class="p-4 rounded-xl bg-[var(--content)] border border-[var(--card-border)] flex items-center justify-between">
        <div><div class="text-[var(--muted-foreground)]">조회 기간 영업이익</div><div class="text-xl font-semibold tabular-nums mt-0.5">${fmt(stats.opProfit)}</div></div>
        <span class="px-2.5 py-1 rounded-md bg-[var(--card)] border border-[var(--border)] font-semibold tabular-nums">영업이익률 ${marginPct}%</span>
      </div>
      <div class="space-y-1.5">
        <div class="flex items-center justify-between text-[11px] text-[var(--muted-foreground)]">
          <span>비용 항목 (클릭 시 하단에 해당 전표만 표시)</span>
          ${activeItem ? `<button type="button" onclick="setDrawerSubFilter('ALL')" class="text-[var(--primary)] font-medium hover:underline">전체 보기</button>` : ''}
        </div>
        <div class="rounded-xl border border-[var(--card-border)] overflow-hidden divide-y divide-[var(--card-border)]">
          ${items
            .map((it) => {
              const pct = stats.totalCost > 0 ? Math.round((it.val / stats.totalCost) * 100) : 0;
              const isSelected = activeDrawerSubFilter === it.key;
              return `<button type="button" onclick="setDrawerSubFilter('${it.key}')" class="w-full text-left p-3 space-y-1 cursor-pointer transition-colors ${
                isSelected ? 'bg-[var(--primary)]/12 border-l-2 border-[var(--primary)]' : 'hover:bg-[var(--content)]/60'
              }"><div class="flex justify-between"><span>${it.name}</span><span class="tabular-nums font-medium">${fmt(it.val)} (${pct}%)</span></div><div class="h-1 rounded-full bg-[var(--content)] overflow-hidden"><div class="h-full bg-[var(--primary)]" style="width:${pct}%"></div></div></button>`;
            })
            .join('')}
        </div>
      </div>
      ${renderDrawerLedgerTable(activeItem ? `${activeItem.name} 전표 목록` : '비용·매입 전표 전체 목록', filteredExpRows)}`;
  } else if (type === 'VAT') {
    titleEl.textContent = `${stats.shortLabel} 예상 부가가치세 상세`;
    subEl.textContent =
      companyProfile.vatType === 'EXEMPT'
        ? '면세사업자 (부가세 신고·납부 면제)'
        : companyProfile.vatType === 'SIMPLIFIED'
          ? '간이과세자 = (공급대가×부가가치율 30%×10%) − (적격매입×0.5%)'
          : '매출세액 − 공제가능 매입세액 − 개인 신용카드발행공제(해당 시)';
    const vatAllRows = periodRows.filter((r: any) => r.type !== '매출');
    const filteredVatRows =
      activeDrawerSubFilter === 'OUT'
        ? periodRows.filter((r: any) => r.type === '매출')
        : activeDrawerSubFilter === 'DEDUCT_Y'
          ? vatAllRows.filter((r: any) => r.deduct === 'Y')
          : activeDrawerSubFilter === 'DEDUCT_N'
            ? vatAllRows.filter((r: any) => r.deduct === 'N')
            : vatAllRows;
    html = `
      <div class="p-4 rounded-xl bg-[var(--content)] border border-[var(--card-border)] space-y-2">
        <div class="flex justify-between items-center"><span class="text-[var(--muted-foreground)]">예상 납부 부가세</span><span class="text-xl font-semibold tabular-nums">${fmt(stats.estVat)}</span></div>
        <div class="flex items-center justify-between text-[11px] text-[var(--muted-foreground)] pt-1">
          <span>항목 클릭 시 하단 전표 필터링</span>
          ${activeDrawerSubFilter !== 'ALL' ? `<button type="button" onclick="setDrawerSubFilter('ALL')" class="text-[var(--primary)] font-medium hover:underline">전체 보기</button>` : ''}
        </div>
        <div class="rounded-lg border border-[var(--card-border)] divide-y divide-[var(--card-border)] text-[var(--muted-foreground)]">
          ${
            companyProfile.vatType === 'SIMPLIFIED'
              ? `<button type="button" onclick="setDrawerSubFilter('OUT')" class="w-full text-left px-3 py-2 flex justify-between cursor-pointer ${activeDrawerSubFilter === 'OUT' ? 'bg-[var(--primary)]/12 text-[var(--foreground)]' : 'hover:bg-[var(--card)]/50'}"><span>▸ 간이과세 산출세액 (공급대가×30%×10%)</span><span class="tabular-nums text-[var(--foreground)]">${fmt(stats.simplifiedOut)}</span></button>
                 <button type="button" onclick="setDrawerSubFilter('DEDUCT_Y')" class="w-full text-left px-3 py-2 flex justify-between cursor-pointer ${activeDrawerSubFilter === 'DEDUCT_Y' ? 'bg-[var(--primary)]/12 text-[var(--foreground)]' : 'hover:bg-[var(--card)]/50'}"><span>↳ 매입세액공제 (적격매입×0.5%)</span><span class="tabular-nums text-[var(--success)]">-${fmt(stats.simplifiedCredit)}</span></button>`
              : `<button type="button" onclick="setDrawerSubFilter('OUT')" class="w-full text-left px-3 py-2 flex justify-between cursor-pointer ${activeDrawerSubFilter === 'OUT' ? 'bg-[var(--primary)]/12 text-[var(--foreground)]' : 'hover:bg-[var(--card)]/50'}"><span>▸ 매출세액 합계</span><span class="tabular-nums text-[var(--foreground)]">${fmt(stats.vatOut)}</span></button>
                 <button type="button" onclick="setDrawerSubFilter('DEDUCT_Y')" class="w-full text-left px-3 py-2 flex justify-between cursor-pointer ${activeDrawerSubFilter === 'DEDUCT_Y' ? 'bg-[var(--primary)]/12 text-[var(--foreground)]' : 'hover:bg-[var(--card)]/50'}"><span>↳ 공제가능 매입세액 차감</span><span class="tabular-nums text-[var(--success)]">-${fmt(stats.vatIn)}</span></button>
                 <button type="button" onclick="setDrawerSubFilter('DEDUCT_N')" class="w-full text-left px-3 py-2 flex justify-between cursor-pointer ${activeDrawerSubFilter === 'DEDUCT_N' ? 'bg-[var(--primary)]/12 text-[var(--foreground)]' : 'hover:bg-[var(--card)]/50'}"><span>↳ 불공제 매입·비용 제외</span><span class="tabular-nums text-[var(--error)]">${vatAllRows.filter((r: any) => r.deduct === 'N').length}건</span></button>
                 ${stats.cardIssuanceCredit > 0 ? `<div class="px-3 py-2 flex justify-between"><span>↳ 개인사업자 신용카드발행공제 (1.3%)</span><span class="tabular-nums text-[var(--success)]">-${fmt(stats.cardIssuanceCredit)}</span></div>` : ''}`
          }
        </div>
      </div>
      ${renderDrawerLedgerTable(
        activeDrawerSubFilter === 'OUT'
          ? '매출 부가세 전표 목록'
          : activeDrawerSubFilter === 'DEDUCT_Y'
            ? '부가세 공제 매입·비용 목록'
            : activeDrawerSubFilter === 'DEDUCT_N'
              ? '부가세 불공제 매입·비용 목록'
              : '매입·비용 부가세 공제 여부 목록',
        filteredVatRows,
        true
      )}`;
  } else if (type === 'TAX_LIMITS') {
    const taxSum = computeDashboardTaxSummary(stats);
    titleEl.textContent = `${stats.shortLabel} 한도 · 세무조정 전체 점검 (7종)`;
    subEl.textContent = '법인세법·소득세법·부가가치세법 기준 손금불산입 및 가산세 위험 진단 (항목 클릭 시 상세 이동)';
    const checks = computeTaxAdjustments(stats, taxSum.taxable, taxSum.grantIncomeAdd);
    html = `<div class="space-y-3">${checks
      .map(
        (c, idx) => `<button type="button" onclick="openTaxCheckDrawer('${c.id}')" class="w-full text-left p-3.5 rounded-xl bg-[var(--content)]/60 border border-[var(--card-border)] hover:border-[var(--primary)]/50 space-y-2 cursor-pointer transition-colors">
        <div class="flex items-center justify-between gap-2"><div class="flex items-center gap-2 font-semibold"><span class="w-2 h-2 rounded-full shrink-0" style="background:${c.colorVar}"></span><span>${idx + 1}. ${c.title} ›</span></div><span class="px-2 py-0.5 rounded bg-[var(--card)] border border-[var(--border)] font-medium" style="color:${c.colorVar}">${c.status}</span></div>
        <div class="flex items-center justify-between text-[var(--muted-foreground)]"><span>${c.law}</span><span class="tabular-nums font-semibold text-[var(--foreground)]">${c.valueText}</span></div>
        <div class="h-1.5 rounded-full bg-[var(--card)] overflow-hidden"><div class="h-full rounded-full" style="width:${c.pct.toFixed(1)}%; background:${c.colorVar}"></div></div>
        <div class="pl-2.5 border-l-2 border-[var(--card-border)] space-y-1 text-[var(--muted-foreground)]"><div>▸ ${c.desc}</div><div class="text-[var(--primary)] font-medium">↳ 산식: ${c.formula}</div><div>↳ 절세 가이드: ${c.actionHint}</div></div>
      </button>`
      )
      .join('')}</div>`;
  } else {
    const taxSum = computeDashboardTaxSummary(stats);
    const { entDisallowed, carDisallowed, donationDisallowed, provisionalInterest, sevProvisionDisallowed, grantIncomeAdd, totalCreditsApplied, voucherSaving, nonTax, taxable, taxInfo, minTaxFloor, finalNational, finalLocal, finalTaxTotal, net } = taxSum;
    const totalDisallowedSum = entDisallowed + carDisallowed + donationDisallowed + provisionalInterest + (sevProvisionDisallowed || 0);
    titleEl.textContent = `${stats.shortLabel} 세후 순이익 · ${taxInfo.taxLabel} 상세`;
    subEl.textContent = `세무조정(한도초과) · 지원사업 · ${taxInfo.taxLabel} · 지방소득세(10%) 반영`;
    html = `
      <div class="p-4 rounded-xl bg-[var(--content)] border border-[var(--card-border)] flex items-center justify-between">
        <div><div class="text-[var(--muted-foreground)]">예상 세후 순이익</div><div class="text-xl font-semibold tabular-nums text-[var(--primary)] mt-0.5">${fmt(net)}</div></div>
        <span class="px-2.5 py-1 rounded-md bg-[var(--card)] border border-[var(--border)] tabular-nums font-medium">총 세금 -${fmt(finalTaxTotal)}</span>
      </div>
      <div class="rounded-xl border border-[var(--card-border)] overflow-hidden">
        <table class="w-full text-left border-collapse text-xs">
          <thead><tr class="border-b border-[var(--border)] bg-[var(--content)] text-[var(--muted-foreground)]"><th class="py-2.5 px-3 font-medium">산출 단계</th><th class="py-2.5 px-3 text-right font-medium">금액</th></tr></thead>
          <tbody class="divide-y divide-[var(--card-border)]">
            <tr><td class="py-2 px-3">영업이익 (보너스 전)</td><td class="py-2 px-3 text-right tabular-nums">${fmt(stats.opProfit)}</td></tr>
            <tr><td class="py-2 px-3 pl-6 text-[var(--muted-foreground)]">↳ 익금산입 지원금 가산</td><td class="py-2 px-3 text-right tabular-nums">+${fmt(grantIncomeAdd)}</td></tr>
            ${totalDisallowedSum > 0 ? `<tr><td class="py-2 px-3 pl-6 text-[var(--warning)]">↳ 한도초과 손금불산입 (접대비·차량·기부금·인정이자·퇴직급여충당금)</td><td class="py-2 px-3 text-right tabular-nums text-[var(--warning)]">+${fmt(totalDisallowedSum)}</td></tr>` : ''}
            <tr class="font-medium bg-[var(--content)]/50"><td class="py-2 px-3">${taxInfo.taxLabel} 과세표준</td><td class="py-2 px-3 text-right tabular-nums">${fmt(taxable)}</td></tr>
            <tr><td class="py-2 px-3">산출 ${taxInfo.taxLabel}</td><td class="py-2 px-3 text-right tabular-nums">${fmt(taxInfo.national)}</td></tr>
            <tr><td class="py-2 px-3 pl-6 text-[var(--success)]">↳ R&amp;D 등 세액공제 차감</td><td class="py-2 px-3 text-right tabular-nums text-[var(--success)]">-${fmt(totalCreditsApplied)}</td></tr>
            ${minTaxFloor > 0 ? `<tr><td class="py-2 px-3 pl-6 text-[var(--muted-foreground)]">↳ 참고: 중소기업 최저한세 (7%)</td><td class="py-2 px-3 text-right tabular-nums text-[var(--muted-foreground)]">${fmt(minTaxFloor)}</td></tr>` : ''}
            ${voucherSaving + nonTax > 0 ? `<tr><td class="py-2 px-3 pl-6 text-[var(--success)]">↳ 비용절감·비과세 지원금 가산</td><td class="py-2 px-3 text-right tabular-nums text-[var(--success)]">+${fmt(voucherSaving + nonTax)}</td></tr>` : ''}
            <tr><td class="py-2 px-3">최종 납부 ${taxInfo.taxLabel} (국세)</td><td class="py-2 px-3 text-right tabular-nums text-[var(--error)]">-${fmt(finalNational)}</td></tr>
            <tr><td class="py-2 px-3">지방소득세 (국세의 10%)</td><td class="py-2 px-3 text-right tabular-nums text-[var(--error)]">-${fmt(finalLocal)}</td></tr>
            <tr class="font-semibold bg-[var(--content)]"><td class="py-2.5 px-3">최종 세후 순이익</td><td class="py-2.5 px-3 text-right tabular-nums text-[var(--primary)]">${fmt(net)}</td></tr>
          </tbody>
        </table>
      </div>`;
  }
  bodyEl.innerHTML = html;
}

// 드로어 드래그 리사이즈
(function initDrawerResizer() {
  const resizer = document.getElementById('kpi-drawer-resizer');
  const drawer = document.getElementById('kpi-drawer');
  if (!resizer || !drawer) return;
  // 손가락 드래그: 브라우저 스크롤·뒤로가기 제스처를 막고(touch-action:none) 포인터를 붙잡아 프레임마다 너비를 바꾼다
  let resizing = false;
  let startX = 0;
  let startW = 0;
  let pendingW = 0;
  let raf = 0;
  const apply = () => {
    raf = 0;
    drawer.style.width = `${pendingW}px`;
  };
  resizer.addEventListener('pointerdown', (e) => {
    e.preventDefault();
    resizing = true;
    startX = e.clientX;
    startW = drawer.getBoundingClientRect().width;
    drawer.classList.add('drawer-touch-resizing');
    drawer.style.transition = 'none';
    document.body.style.userSelect = 'none';
    try {
      resizer.setPointerCapture(e.pointerId);
    } catch {}
  });
  resizer.addEventListener('pointermove', (e) => {
    if (!resizing) return;
    e.preventDefault();
    const maxW = Math.min(1100, window.innerWidth - 24);
    pendingW = Math.round(Math.max(320, Math.min(maxW, startW + (startX - e.clientX))));
    if (!raf) raf = requestAnimationFrame(apply);
  });
  const end = () => {
    if (!resizing) return;
    if (raf) {
      cancelAnimationFrame(raf);
      apply();
    }
    resizing = false;
    drawer.classList.remove('drawer-touch-resizing');
    drawer.style.transition = '';
    document.body.style.userSelect = '';
  };
  resizer.addEventListener('pointerup', end);
  resizer.addEventListener('pointercancel', end);
  resizer.addEventListener('lostpointercapture', end);
})();

// ==================== 11. 계정 팝오버 & 프로필 (보라·형광색 배제) ====================
const AVATAR_COLORS = ['#0F766E', '#1E3A5F', '#1D4ED8', '#B45309', '#9A3412', '#3F3F46'];
const AVATAR_ICONS = [
  { id: '', label: '글자' },
  { id: 'user', label: '사용자' },
  { id: 'briefcase', label: '비즈니스' },
  { id: 'shield', label: '보안' },
  { id: 'star', label: '별' },
  { id: 'smile', label: '스마일' }
];

function setAvatar(el: HTMLElement | null, user: any, iconSize = 18): void {
  if (!el || !user) return;
  const imgUrl = safeImgSrc(user.avatarImg);
  if (imgUrl) {
    el.style.background = 'transparent';
    el.innerHTML = `<img src="${imgUrl}" alt="${escHtml(user.name)}" class="w-full h-full object-cover" />`;
  } else if (user.avatarIcon) {
    el.style.background = user.color || '#0F766E';
    el.style.color = '#FFFFFF';
    el.innerHTML = svgIcon(user.avatarIcon, iconSize);
  } else {
    el.style.background = user.color || '#0F766E';
    el.style.color = '#FFFFFF';
    el.textContent = (user.name || user.email || '?').slice(0, 1).toUpperCase();
  }
}

function renderAuthState(): void {
  const shell = document.getElementById('app-shell')!;
  const gate = document.getElementById('logged-out-view')!;
  if (!currentUser) {
    closeAccountPopover();
    shell.classList.add('hidden');
    gate.classList.remove('hidden');
    return;
  }
  gate.classList.add('hidden');
  shell.classList.remove('hidden');
  setAvatar(document.getElementById('sidebar-avatar'), currentUser, 17);
  setAvatar(document.getElementById('mobile-avatar'), currentUser, 16);
  document.getElementById('sidebar-user-name')!.textContent = currentUser.name;
  document.getElementById('sidebar-user-role')!.textContent = `${currentUser.role} · ${isCurrentUserAdmin ? '관리자' : '사용자'} · ${currentUser.kind}`;
}

function renderAvatarPicker(): void {
  if (!currentUser) return;
  document.getElementById('avatar-icon-choices')!.innerHTML = AVATAR_ICONS.map((ic) => {
    const active = !currentUser.avatarImg && (currentUser.avatarIcon || '') === ic.id;
    return `<button type="button" onclick="selectAvatarIcon('${ic.id}')"
      class="h-8 px-2.5 rounded-lg border text-xs inline-flex items-center gap-1.5 transition-colors ${active ? 'bg-[var(--primary)] text-[var(--primary-foreground)] border-transparent' : 'bg-[var(--card)] border-[var(--border)] hover:bg-[var(--content)]'}">
      ${ic.id ? svgIcon(ic.id, 14) : '<span class="font-semibold">가</span>'}<span>${ic.label}</span>
    </button>`;
  }).join('');
  document.getElementById('avatar-color-choices')!.innerHTML = AVATAR_COLORS.map((c) => {
    const active = currentUser.color === c && !currentUser.avatarImg;
    return `<button type="button" onclick="selectAvatarColor('${c}')" aria-label="색상 선택"
      class="w-6 h-6 rounded-full transition-transform ${active ? 'ring-2 ring-[var(--foreground)] scale-110' : ''}" style="background:${c}"></button>`;
  }).join('');
}

function toggleAvatarPicker(): void {
  const p = document.getElementById('pop-avatar-picker')!;
  p.classList.toggle('hidden');
  if (!p.classList.contains('hidden')) renderAvatarPicker();
}

async function selectAvatarIcon(iconId: string): Promise<void> {
  currentUser.avatarIcon = iconId;
  currentUser.avatarImg = '';
  renderAuthState();
  setAvatar(document.getElementById('pop-avatar'), currentUser, 22);
  renderAvatarPicker();
  await apiPut('/api/auth/profile', { avatarIcon: iconId, avatarImg: '' }).catch(() => {});
}

async function selectAvatarColor(color: string): Promise<void> {
  currentUser.color = color;
  currentUser.avatarImg = '';
  renderAuthState();
  setAvatar(document.getElementById('pop-avatar'), currentUser, 22);
  renderAvatarPicker();
  await apiPut('/api/auth/profile', { avatarColor: color, avatarImg: '' }).catch(() => {});
}

function handleAvatarUpload(input: HTMLInputElement): void {
  const file = input.files && input.files[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = async (ev) => {
    currentUser.avatarImg = String(ev.target?.result || '');
    renderAuthState();
    setAvatar(document.getElementById('pop-avatar'), currentUser, 22);
    renderAvatarPicker();
    await apiPut('/api/auth/profile', { avatarImg: currentUser.avatarImg }).catch(() => {});
    showToast('프로필 사진이 저장되었습니다');
  };
  reader.readAsDataURL(file);
}

function toggleAccountPopover(e: Event, anchor: string): void {
  e.stopPropagation();
  const pop = document.getElementById('account-popover')!;
  if (!pop.classList.contains('hidden')) {
    closeAccountPopover();
    return;
  }
  if (!currentUser) return;
  setAvatar(document.getElementById('pop-avatar'), currentUser, 22);
  document.getElementById('pop-name')!.textContent = currentUser.name;
  document.getElementById('pop-email')!.textContent = currentUser.email;
  document.getElementById('pop-role-badge')!.textContent = `${currentUser.role} (${currentUser.kind})`;
  pop.style.left = '';
  pop.style.right = '';
  pop.style.top = '';
  pop.style.bottom = '';
  if (anchor === 'desktop' && window.innerWidth >= 1024) {
    pop.style.left = '16px';
    pop.style.bottom = '72px';
  } else {
    pop.style.right = '12px';
    pop.style.top = '56px';
  }
  pop.classList.remove('hidden');
}

function closeAccountPopover(): void {
  document.getElementById('account-popover')?.classList.add('hidden');
  document.getElementById('pop-avatar-picker')?.classList.add('hidden');
}

async function logoutUser(): Promise<void> {
  await apiPost('/api/auth/logout').catch(() => {});
  currentUser = null;
  renderAuthState();
  showToast('로그아웃되었습니다');
}

document.addEventListener('click', (e) => {
  const pop = document.getElementById('account-popover');
  if (pop && !pop.classList.contains('hidden') && !(e.target as HTMLElement).closest('#account-popover')) {
    closeAccountPopover();
  }
});

// ==================== 12. 회사 프로필 & 설정 & CSV 내보내기 ====================
function renderCompanyBrand(): void {
  const name = companyProfile.name || '회사명 미설정';
  const safeName = escHtml(name);
  const logoSrc = safeImgSrc(companyProfile.logoImg);
  const logoMarkup = logoSrc
    ? `<img src="${logoSrc}" alt="${safeName}" class="w-full h-full object-cover" />`
    : `<span class="text-xs font-semibold text-[var(--primary)]">${escHtml(name.replace(/^\(주\)/, '').slice(0, 2))}</span>`;
  const prevEl = document.getElementById('cfg-logo-preview');
  if (prevEl) prevEl.innerHTML = logoMarkup;
  const reportEl = document.getElementById('report-company-brand');
  if (reportEl) {
    reportEl.innerHTML = `<span class="w-7 h-7 rounded-lg border border-[var(--border)] bg-[var(--content)] inline-flex items-center justify-center overflow-hidden shrink-0">${logoMarkup}</span><span class="text-sm font-semibold text-[var(--primary)]">${safeName}</span><span class="text-[var(--border)]">|</span>`;
  }
}

function updateCompanyName(val: string): void {
  companyProfile.name = val.trim();
  renderCompanyBrand();
}

function handleCompanyLogoUpload(input: HTMLInputElement): void {
  const file = input.files && input.files[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = (ev) => {
    companyProfile.logoImg = String(ev.target?.result || '');
    renderCompanyBrand();
    showToast('로고가 반영되었습니다. 우측 상단 저장을 눌러 DB에 저장하세요.');
  };
  reader.readAsDataURL(file);
}

function resetCompanyLogo(): void {
  companyProfile.logoImg = '';
  renderCompanyBrand();
  showToast('회사 로고가 기본 뱃지로 초기화되었습니다');
}

const REGION_CHOICES: Array<[string, string]> = [
  ['서울', '서울특별시'],
  ['경기', '경기도'],
  ['인천', '인천광역시'],
  ['부산', '부산광역시'],
  ['대구', '대구광역시'],
  ['대전', '대전광역시'],
  ['광주', '광주광역시'],
  ['울산', '울산광역시'],
  ['세종', '세종특별자치시'],
  ['강원', '강원특별자치도'],
  ['충북', '충청북도'],
  ['충남', '충청남도'],
  ['전북', '전북특별자치도'],
  ['전남', '전라남도'],
  ['경북', '경상북도'],
  ['경남', '경상남도'],
  ['제주', '제주특별자치도'],
  ['전국', '전국 공통']
];

function hydrateRegionSelects(): void {
  ['cfg-hq-region', 'cfg-lab-region', 'cfg-factory-region'].forEach((id) => {
    const sel = document.getElementById(id) as HTMLSelectElement | null;
    if (!sel || sel.options.length > 2) return;
    REGION_CHOICES.forEach(([val, label]) => {
      const opt = document.createElement('option');
      opt.value = val;
      opt.textContent = label;
      sel.appendChild(opt);
    });
  });
}

async function updateBizTaxConfig(): Promise<void> {
  companyProfile.bizType = (document.getElementById('cfg-biz-type') as HTMLSelectElement)?.value || 'CORP';
  companyProfile.vatType = (document.getElementById('cfg-vat-type') as HTMLSelectElement)?.value || 'GENERAL';
  companyProfile.isSme = ((document.getElementById('cfg-is-sme') as HTMLSelectElement)?.value || 'true') === 'true';
  const m = Number((document.getElementById('cfg-target-margin') as HTMLInputElement)?.value || 15);
  if (!isNaN(m) && m >= 1 && m <= 80) companyProfile.targetOpMarginPct = Math.round(m * 10) / 10;
  const c = parseInt((document.getElementById('cfg-vehicle-count') as HTMLInputElement)?.value || '2', 10);
  if (!isNaN(c) && c >= 0 && c <= 50) companyProfile.vehicleCount = c;
  companyProfile.vehicleLogWritten = ((document.getElementById('cfg-vehicle-log') as HTMLSelectElement)?.value || 'false') === 'true';
  companyProfile.hqRegion = (document.getElementById('cfg-hq-region') as HTMLSelectElement)?.value ?? '';
  companyProfile.labRegion = (document.getElementById('cfg-lab-region') as HTMLSelectElement)?.value ?? '';
  companyProfile.factoryRegion = (document.getElementById('cfg-factory-region') as HTMLSelectElement)?.value ?? '';
  companyProfile.region = companyProfile.hqRegion;
  companyProfile.companyStage = (document.getElementById('cfg-company-stage') as HTMLSelectElement)?.value || 'GENERAL_SME';
  companyProfile.mainProducts = ((document.getElementById('cfg-main-products') as HTMLInputElement)?.value || '').trim();
  companyProfile.businessField = ((document.getElementById('cfg-business-field') as HTMLInputElement)?.value || '').trim();

  renderDashboard();
  renderPayrollSim();
  await apiPut('/api/company', companyProfile).catch(() => {});
  await syncGrantsNow(true);
  showToast(`세무·소재지·사업 분야 저장 및 맞춤 지원사업(${grants.length}건) 갱신 완료`);
}

async function saveCompanyProfile(): Promise<void> {
  companyProfile.name = (document.getElementById('cfg-company-name') as HTMLInputElement)?.value.trim() || companyProfile.name;
  companyProfile.businessCode = (document.getElementById('cfg-biz-code') as HTMLInputElement)?.value.trim() || companyProfile.businessCode;
  companyProfile.companyStage = (document.getElementById('cfg-company-stage') as HTMLSelectElement)?.value || 'GENERAL_SME';
  companyProfile.mainProducts = ((document.getElementById('cfg-main-products') as HTMLInputElement)?.value || '').trim();
  companyProfile.businessField = ((document.getElementById('cfg-business-field') as HTMLInputElement)?.value || '').trim();
  companyProfile.hqRegion = (document.getElementById('cfg-hq-region') as HTMLSelectElement)?.value ?? '';
  companyProfile.labRegion = (document.getElementById('cfg-lab-region') as HTMLSelectElement)?.value ?? '';
  companyProfile.factoryRegion = (document.getElementById('cfg-factory-region') as HTMLSelectElement)?.value ?? '';
  companyProfile.region = companyProfile.hqRegion;
  companyProfile.certifications = (document.getElementById('cfg-certs') as HTMLInputElement)?.value.trim() || companyProfile.certifications;
  companyProfile.adminEmail = (document.getElementById('cfg-admin-email') as HTMLInputElement)?.value.trim() || companyProfile.adminEmail;
  const bizKeyEl = document.getElementById('cfg-bizinfo-key') as HTMLInputElement | null;
  const bizKeyVal = (bizKeyEl?.value || '').trim();
  const payload: Record<string, any> = { ...companyProfile };
  if (bizKeyVal) payload.bizinfoApiKey = bizKeyVal;
  renderCompanyBrand();
  await apiPut('/api/company', payload).catch(() => {});
  if (bizKeyEl && bizKeyVal) {
    bizKeyEl.value = '';
    bizKeyEl.placeholder = '저장됨 — 변경 시에만 입력';
  }
  await syncGrantsNow(true);
  showToast(`'${companyProfile.name}' 정보 저장 및 맞춤 지원사업(${grants.length}건) 재매칭 완료`);
}

function syncCompanyInputs(): void {
  hydrateRegionSelects();
  const setV = (id: string, v: any) => {
    const el = document.getElementById(id) as HTMLInputElement | HTMLSelectElement | null;
    if (el && v !== undefined && v !== null) el.value = String(v);
  };
  setV('cfg-company-name', companyProfile.name);
  setV('cfg-biz-type', companyProfile.bizType);
  setV('cfg-vat-type', companyProfile.vatType);
  setV('cfg-is-sme', companyProfile.isSme ? 'true' : 'false');
  setV('cfg-target-margin', companyProfile.targetOpMarginPct);
  setV('cfg-vehicle-count', companyProfile.vehicleCount);
  setV('cfg-vehicle-log', companyProfile.vehicleLogWritten ? 'true' : 'false');
  setV('cfg-biz-code', companyProfile.businessCode);
  setV('cfg-company-stage', companyProfile.companyStage || 'GENERAL_SME');
  setV('cfg-main-products', companyProfile.mainProducts || '');
  setV('cfg-business-field', companyProfile.businessField || '');
  setV('cfg-hq-region', companyProfile.hqRegion ?? companyProfile.region ?? '');
  setV('cfg-lab-region', companyProfile.labRegion ?? '');
  setV('cfg-factory-region', companyProfile.factoryRegion ?? '');
  setV('cfg-certs', companyProfile.certifications);
  setV('cfg-admin-email', companyProfile.adminEmail);
  const activeEmps = employeesSample.filter((e) => e.status !== 'RESIGNED' && !e.resignDate);
  const youthCnt = activeEmps.filter((e) => String(e.youth || '').toUpperCase() === 'Y').length;
  const ratio = activeEmps.length > 0 ? Math.round((youthCnt / activeEmps.length) * 100) : 0;
  setV('cfg-emp-summary', `${activeEmps.length}명 / 청년 ${youthCnt}명 (${ratio}%)`);
}

function downloadDbBackup(): void {
  window.location.href = '/api/backup/export';
  showToast('DB 백업 JSON 다운로드를 시작합니다');
}

let managedUsers: any[] = [];

function renderPermissionCheckboxes(selectedKeys: string[], inputName: string): string {
  const selSet = new Set(selectedKeys);
  return PERMISSION_CATALOG.map((p) => {
    const on = selSet.has(p.key);
    return `
      <label class="p-2 rounded-lg bg-[var(--card)] border border-[var(--card-border)] hover:border-[var(--primary)]/50 flex items-start gap-2 cursor-pointer transition-colors">
        <input type="checkbox" name="${inputName}" value="${p.key}" ${on ? 'checked' : ''} class="mt-0.5 accent-[var(--primary)] shrink-0" />
        <div class="min-w-0 leading-tight">
          <div class="font-medium text-[var(--foreground)]">${escHtml(p.label)}</div>
          <div class="text-[11px] text-[var(--muted-foreground)] mt-0.5">${escHtml(p.desc)}</div>
        </div>
      </label>`;
  }).join('');
}

function renderNewUserPermCheckboxes(selectedKeys = DEFAULT_USER_PERMISSIONS): void {
  const wrap = document.getElementById('new-user-perms-list');
  if (!wrap) return;
  wrap.innerHTML = renderPermissionCheckboxes(selectedKeys, 'new-user-perm');
}

function onNewUserAccessLevelChange(): void {
  const lvl = (document.getElementById('new-user-access-level') as HTMLSelectElement | null)?.value || 'USER';
  const box = document.getElementById('new-user-perms-box');
  if (box) box.classList.toggle('hidden', lvl === 'ADMIN');
}

function applyJobRolesCatalog(roles: any[]): void {
  if (!Array.isArray(roles) || roles.length === 0) return;
  jobRolesCatalog = roles;
  USER_ROLES = roles.filter((r) => r.isActive !== false).map((r) => String(r.name));
  syncRoleDropdowns();
}

function syncRoleDropdowns(): void {
  const newSel = document.getElementById('new-user-role') as HTMLSelectElement | null;
  if (newSel && USER_ROLES.length > 0) {
    const prev = newSel.value;
    newSel.innerHTML = USER_ROLES.map((r) => `<option value="${escHtml(r)}">${escHtml(r)}</option>`).join('');
    if (prev && USER_ROLES.includes(prev)) newSel.value = prev;
    else if (USER_ROLES.includes('경리담당')) newSel.value = '경리담당';
  }
  const editSel = document.querySelector<HTMLSelectElement>('#modal-form select[name="role"]');
  if (editSel && USER_ROLES.length > 0) {
    const prev = editSel.value;
    const opts = USER_ROLES.includes(prev) ? USER_ROLES : prev ? [prev, ...USER_ROLES] : USER_ROLES;
    editSel.innerHTML = opts.map((r) => `<option value="${escHtml(r)}">${escHtml(r)}</option>`).join('');
    if (prev) editSel.value = prev;
  }
}

function syncNewUserAccessLevelFromRole(): void {
  const roleVal = (document.getElementById('new-user-role') as HTMLSelectElement | null)?.value || '경리담당';
  const roleObj = jobRolesCatalog.find((r) => r.name === roleVal);
  const lvlEl = document.getElementById('new-user-access-level') as HTMLSelectElement | null;
  const targetLevel = roleObj ? String(roleObj.defaultAccessLevel || 'USER') : ADMIN_ROLE_SET.has(roleVal) ? 'ADMIN' : 'USER';
  if (lvlEl) {
    lvlEl.value = targetLevel;
    onNewUserAccessLevelChange();
  }
  if (targetLevel === 'USER' && roleObj && Array.isArray(roleObj.defaultPermissions) && roleObj.defaultPermissions.length > 0) {
    renderNewUserPermCheckboxes(roleObj.defaultPermissions);
  }
}

function setNewUserPermPreset(preset: 'DEFAULT' | 'READONLY' | 'ALL'): void {
  const keys =
    preset === 'ALL'
      ? PERMISSION_CATALOG.map((p) => p.key)
      : preset === 'READONLY'
        ? ['dashboard', 'ledger_view', 'taxrates_view', 'grants', 'ai_chat']
        : DEFAULT_USER_PERMISSIONS;
  renderNewUserPermCheckboxes(keys);
}

function onEditUserAccessLevelChange(): void {
  const lvlEl = document.querySelector<HTMLSelectElement>('#modal-form select[name="accessLevel"]');
  const box = document.getElementById('edit-user-perms-box');
  if (!lvlEl || !box) return;
  box.classList.toggle('hidden', lvlEl.value === 'ADMIN');
}

function renderManagedUsers(): void {
  const tbody = document.getElementById('managed-users-tbody');
  if (!tbody) return;
  const createRow = document.getElementById('admin-create-user-row');
  if (createRow) {
    createRow.classList.toggle('hidden', !isCurrentUserAdmin);
    if (isCurrentUserAdmin) {
      const listEl = document.getElementById('new-user-perms-list');
      if (listEl && !listEl.children.length) renderNewUserPermCheckboxes(DEFAULT_USER_PERMISSIONS);
      onNewUserAccessLevelChange();
    }
  }
  const cntEl = document.getElementById('server-users-count');
  if (cntEl && isCurrentUserAdmin) cntEl.textContent = `${managedUsers.length}명`;
  const permLabelMap = new Map(PERMISSION_CATALOG.map((p) => [p.key, p.label]));
  tbody.innerHTML = managedUsers
    .map((u) => {
      const uid = Number(u.id);
      const isUAdmin = typeof u.isAdmin === 'boolean' ? u.isAdmin : String(u.accessLevel || '') === 'ADMIN' || ADMIN_ROLE_SET.has(String(u.role || ''));
      const perms: string[] = Array.isArray(u.permissions) ? u.permissions : [];
      const permLabels = perms.map((k) => permLabelMap.get(k) || k);
      const permCell = isUAdmin
        ? `<div class="inline-flex items-center gap-1.5"><span class="px-2 py-0.5 rounded bg-[var(--primary)]/15 text-[var(--primary)] font-semibold">관리자</span><span class="text-[var(--muted-foreground)]">모든 데이터·기능</span></div>`
        : `<div class="flex flex-wrap items-center gap-1 max-w-[320px]"><span class="px-2 py-0.5 rounded bg-[var(--content)] border border-[var(--border)] font-semibold shrink-0">사용자 (${perms.length}개)</span><span class="text-[var(--muted-foreground)] truncate" title="${escHtml(permLabels.join(', '))}">${escHtml(permLabels.slice(0, 3).join(', ') + (permLabels.length > 3 ? ` 외 ${permLabels.length - 3}건` : '') || '권한 없음')}</span></div>`;
      const authBadges = [
        u.hasPassword ? `<span class="px-1.5 py-0.5 rounded bg-[var(--primary)]/15 text-[var(--primary)] font-medium">이메일·PW</span>` : '',
        u.googleLinked ? `<span class="px-1.5 py-0.5 rounded bg-[var(--content)] border border-[var(--border)] text-[var(--foreground)] font-medium">Google</span>` : ''
      ]
        .filter(Boolean)
        .join(' ');
      const activeBadge = u.isActive
        ? `<span class="text-[var(--success)] font-medium">활성</span>`
        : `<span class="text-[var(--muted-foreground)]">비활성</span>`;
      let actionBtns = `<span class="text-[var(--muted-foreground)]">${u.isSelf ? '현재 접속 중' : '-'}</span>`;
      if (isCurrentUserAdmin) {
        actionBtns = u.isSelf
          ? `<div class="inline-flex items-center gap-1.5">
              <button type="button" onclick="event.stopPropagation(); openEditManagedUserModal(${uid})" class="btn-secondary h-7 px-2 rounded-md text-[11px] font-medium">편집</button>
              <span class="text-[var(--muted-foreground)] text-[11px]">현재 접속 중</span>
            </div>`
          : `<div class="inline-flex items-center gap-1.5">
              <button type="button" onclick="event.stopPropagation(); openEditManagedUserModal(${uid})" class="btn-secondary h-7 px-2 rounded-md text-[11px] font-medium">편집</button>
              <button type="button" onclick="event.stopPropagation(); toggleManagedUserActive(${uid}, ${!u.isActive})" class="btn-secondary h-7 px-2 rounded-md text-[11px] font-medium">${u.isActive ? '잠금' : '해제'}</button>
              <button type="button" onclick="event.stopPropagation(); deleteManagedUser(${uid})" class="btn-secondary h-7 px-2 rounded-md text-[11px] font-medium text-[var(--error)]">삭제</button>
            </div>`;
      }
      const rowAttrs = isCurrentUserAdmin
        ? `onclick="openEditManagedUserModal(${uid})" title="클릭하여 계정 정보·권한·비밀번호 수정 또는 삭제" class="cursor-pointer hover:bg-[var(--content)]/80 transition-colors"`
        : '';
      return `<tr ${rowAttrs}>
        <td class="py-2 px-3 tabular-nums whitespace-nowrap">${escHtml(u.email)}</td>
        <td class="py-2 px-3 whitespace-nowrap font-medium">${escHtml(u.name)}</td>
        <td class="py-2 px-3 whitespace-nowrap">${escHtml(u.role)}</td>
        <td class="py-2 px-3">${permCell}</td>
        <td class="py-2 px-3 whitespace-nowrap"><div class="inline-flex items-center gap-1">${authBadges || '-'} · ${activeBadge}</div></td>
        <td class="py-2 px-3 text-right whitespace-nowrap">${actionBtns}</td>
      </tr>`;
    })
    .join('');
}

async function loadManagedUsers(): Promise<void> {
  try {
    const res = await apiGet<{ isAdmin?: boolean; permissionCatalog?: PermissionDef[]; defaultUserPermissions?: string[]; jobRoles?: any[]; users: any[] }>('/api/auth/users');
    isCurrentUserAdmin = Boolean(res.isAdmin);
    if (Array.isArray(res.permissionCatalog) && res.permissionCatalog.length > 0) {
      PERMISSION_CATALOG = res.permissionCatalog;
    }
    if (Array.isArray(res.defaultUserPermissions)) {
      DEFAULT_USER_PERMISSIONS = res.defaultUserPermissions;
    }
    if (Array.isArray(res.jobRoles) && res.jobRoles.length > 0) {
      applyJobRolesCatalog(res.jobRoles);
    }
    managedUsers = res.users || [];
    const selfRow = managedUsers.find((item) => item.isSelf);
    if (selfRow) {
      currentUser = { ...currentUser, ...selfRow };
      syncCurrentUserAccess(currentUser);
      renderAuthState();
    }
    renderManagedUsers();
  } catch {}
}

function openEditManagedUserModal(userId: number): void {
  if (!isCurrentUserAdmin) return;
  const u = managedUsers.find((item) => Number(item.id) === Number(userId));
  if (!u) return;
  modalMode = 'user_edit';
  editingUserId = Number(u.id);
  const modal = document.getElementById('entry-modal')!;
  const title = document.getElementById('modal-title')!;
  const form = document.getElementById('modal-form')!;

  const isUAdmin = typeof u.isAdmin === 'boolean' ? u.isAdmin : String(u.accessLevel || '') === 'ADMIN' || ADMIN_ROLE_SET.has(String(u.role || ''));
  const accessLevel = isUAdmin ? 'ADMIN' : 'USER';
  const curPerms: string[] = Array.isArray(u.permissions) ? u.permissions : DEFAULT_USER_PERMISSIONS;
  const roleList = USER_ROLES.includes(String(u.role || '')) ? USER_ROLES : [String(u.role || ''), ...USER_ROLES].filter(Boolean);
  const roleOpts = roleList.map((r) => `<option value="${escHtml(r)}" ${u.role === r ? 'selected' : ''}>${escHtml(r)}</option>`).join('');
  title.textContent = `계정 · 접근 권한 편집 (${u.email})`;
  form.innerHTML = `
    <div class="pl-2.5 border-l-2 border-[var(--card-border)] text-[var(--muted-foreground)]">↳ 관리자 권한으로 계정의 권한 구분(관리자/사용자), 허용 기능, 상태·비밀번호를 수정합니다</div>
    <div class="space-y-1">
      <div class="text-[var(--muted-foreground)]">이메일</div>
      <div class="px-2.5 py-1.5 rounded-lg bg-[var(--content)]/60 border border-[var(--card-border)] tabular-nums text-[var(--foreground)]">${escHtml(u.email)}</div>
    </div>
    <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">성명</span>
        <input name="name" required value="${escHtml(u.name)}" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]" />
      </label>
      <label class="space-y-1 block"><div class="flex items-center justify-between"><span class="text-[var(--muted-foreground)]">직무 역할</span><button type="button" onclick="openJobRolesModal()" class="text-[11px] font-medium text-[var(--primary)] hover:underline">역할 편집</button></div>
        <select name="role" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]">${roleOpts}</select>
      </label>
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">권한 구분</span>
        <select name="accessLevel" onchange="onEditUserAccessLevelChange()" ${u.isSelf ? 'disabled' : ''} class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]">
          <option value="USER" ${accessLevel === 'USER' ? 'selected' : ''}>사용자 (권한 지정)</option>
          <option value="ADMIN" ${accessLevel === 'ADMIN' ? 'selected' : ''}>관리자 (전체 권한)</option>
        </select>
      </label>
    </div>
    <div id="edit-user-perms-box" class="p-3 rounded-lg bg-[var(--content)]/50 border border-[var(--card-border)] space-y-2 ${accessLevel === 'ADMIN' ? 'hidden' : ''}">
      <div class="font-medium text-[var(--foreground)]">사용자 허용 기능 선택 <span class="text-[11px] font-normal text-[var(--muted-foreground)]">(체크한 메뉴·기능만 접근 가능)</span></div>
      <div class="grid grid-cols-1 sm:grid-cols-2 gap-2 max-h-56 overflow-y-auto pr-1">
        ${renderPermissionCheckboxes(curPerms, 'perms')}
      </div>
    </div>
    <div class="grid grid-cols-2 gap-3">
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">계정 상태</span>
        <select name="isActive" ${u.isSelf ? 'disabled' : ''} class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]">
          <option value="true" ${u.isActive ? 'selected' : ''}>활성</option>
          <option value="false" ${!u.isActive ? 'selected' : ''}>잠금 (비활성)</option>
        </select>
      </label>
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">새 비밀번호 변경 (선택)</span>
        <input name="newPassword" type="password" minlength="4" placeholder="변경 시에만 4자 이상 입력" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]" />
      </label>
    </div>
    <div class="pt-2 flex items-center ${u.isSelf ? 'justify-end' : 'justify-between'} gap-2">
      ${u.isSelf ? '' : '<button type="button" onclick="deleteEditingManagedUser()" class="btn-secondary h-9 px-3 rounded-lg font-medium text-[var(--error)]">계정 삭제</button>'}
      <div class="flex items-center gap-2">
        <button type="button" onclick="closeEntryModal()" class="btn-secondary h-9 px-3 rounded-lg font-medium">취소</button>
        <button type="submit" class="btn-primary h-9 px-4 rounded-lg font-medium">수정 저장</button>
      </div>
    </div>`;
  modal.classList.remove('hidden');
  modal.classList.add('flex');
}

async function deleteEditingManagedUser(): Promise<void> {
  if (editingUserId === null) return;
  const u = managedUsers.find((item) => Number(item.id) === editingUserId);
  const label = u ? `${u.name} (${u.email})` : String(editingUserId);
  if (!window.confirm(`${label} 계정을 삭제하시겠습니까?`)) return;
  try {
    await apiDelete(`/api/auth/users/${editingUserId}`);
    closeEntryModal();
    await loadManagedUsers();
    showToast(`${label} 계정이 삭제되었습니다`);
  } catch (err: any) {
    showToast(err?.message || '계정 삭제 실패');
  }
}

async function saveMyPassword(): Promise<void> {
  const curEl = document.getElementById('my-pw-current') as HTMLInputElement | null;
  const newEl = document.getElementById('my-pw-new') as HTMLInputElement | null;
  const currentPassword = curEl?.value || '';
  const newPassword = newEl?.value || '';
  if (newPassword.length < 4) {
    showToast('새 비밀번호는 4자 이상 입력하세요');
    return;
  }
  try {
    const res = await apiPut<{ ok: boolean; user: any }>('/api/auth/password', { currentPassword, newPassword });
    if (res.user) currentUser = res.user;
    if (curEl) curEl.value = '';
    if (newEl) newEl.value = '';
    await loadManagedUsers();
    showToast('이메일 로그인 비밀번호가 저장되었습니다');
  } catch (err: any) {
    showToast(err?.message || '비밀번호 변경 실패');
  }
}

async function createManagedUser(): Promise<void> {
  const emailEl = document.getElementById('new-user-email') as HTMLInputElement | null;
  const nameEl = document.getElementById('new-user-name') as HTMLInputElement | null;
  const roleEl = document.getElementById('new-user-role') as HTMLSelectElement | null;
  const accessEl = document.getElementById('new-user-access-level') as HTMLSelectElement | null;
  const pwEl = document.getElementById('new-user-password') as HTMLInputElement | null;
  const email = (emailEl?.value || '').trim();
  const name = (nameEl?.value || '').trim();
  const role = roleEl?.value || '경리담당';
  const accessLevel = (accessEl?.value === 'ADMIN' ? 'ADMIN' : 'USER') as 'ADMIN' | 'USER';
  const permissions = Array.from(document.querySelectorAll<HTMLInputElement>('#new-user-perms-list input[name="new-user-perm"]:checked')).map((el) => el.value);
  const password = pwEl?.value || '';
  if (!email.includes('@') || password.length < 4) {
    showToast('이메일 주소와 4자 이상의 비밀번호를 입력하세요');
    return;
  }
  try {
    await apiPost('/api/auth/users', { email, name: name || email.split('@')[0], role, accessLevel, permissions, password });
    if (emailEl) emailEl.value = '';
    if (nameEl) nameEl.value = '';
    if (pwEl) pwEl.value = '';
    await loadManagedUsers();
    showToast(`${email} 계정이 추가되었습니다`);
  } catch (err: any) {
    showToast(err?.message || '계정 추가 실패');
  }
}

async function toggleManagedUserActive(userId: number, isActive: boolean): Promise<void> {
  try {
    await apiPatch(`/api/auth/users/${userId}`, { isActive });
    await loadManagedUsers();
    showToast(isActive ? '계정 잠금이 해제되었습니다' : '계정이 비활성화되었습니다');
  } catch (err: any) {
    showToast(err?.message || '계정 상태 변경 실패');
  }
}

async function deleteManagedUser(userId: number): Promise<void> {
  try {
    await apiDelete(`/api/auth/users/${userId}`);
    await loadManagedUsers();
    showToast('계정이 삭제되었습니다');
  } catch (err: any) {
    showToast(err?.message || '계정 삭제 실패');
  }
}

function exportFinancialReportCsv(): void {
  const rpt = lastFinancialReport || {};
  const csvQ = (v: unknown) => `"${String(v ?? '').replace(/"/g, '""')}"`;
  const lines = [
    '\uFEFF항목,값',
    `회사명,${csvQ(companyProfile.name)}`,
    `조회기간,${csvQ(rpt.periodLabel || '')}`,
    `구분,${csvQ(rpt.scopeName || '')}`,
    `자산총계,${rpt.totalAsset || 0}`,
    `부채총계,${rpt.totalLiab || 0}`,
    `자본총계,${rpt.totalEquity || 0}`,
    `매출액,${rpt.rev || 0}`,
    `영업이익,${rpt.op || 0}`,
    `당기순이익,${rpt.ni || 0}`,
    `부채비율,${rpt.debtRatio || '-'}`
  ].join('\n');
  const blob = new Blob([lines], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = 'jeolsemiein-financial-report.csv';
  a.click();
  URL.revokeObjectURL(url);
  showToast('재무보고서 CSV 파일을 저장했습니다');
}

// ==================== 13. 절세AI API 챗봇 ====================
const aiConfig: any = {
  provider: 'gemini',
  fallback: 'openai',
  model: '',
  fallbackModel: '',
  keys: { gemini: '', openai: '', claude: '', custom: '' },
  hasKeys: { gemini: false, openai: false, claude: false, custom: false },
  maskedKeys: { gemini: '', openai: '', claude: '', custom: '' },
  endpoint: ''
};
let aiMessages: any[] = [];
let aiSessions: any[] = [];
let activeAiSessionId = '';
let aiSessionSearchQuery = '';
let aiSessionSortOrder: 'desc' | 'asc' = (() => {
  try {
    return localStorage.getItem('jeolse.ai.sessionSort') === 'asc' ? 'asc' : 'desc';
  } catch {
    return 'desc';
  }
})();
let aiSessionCtxTargetId = '';
let aiSessionSearchTimer: number | null = null;
const AI_WELCOME_MESSAGE = {
  role: 'assistant',
  source: '절세AI 백엔드 엔진',
  text: '안녕하세요! **절세AI**입니다.\n\n메뉴 안내, 세무·회계 용어, 계산식, 지원사업, 세율 및 현재 집계된 재무보고서 수치를 바로 질문해 보세요.'
};

function applyServerAiSettings(aiSettings: any): void {
  if (!aiSettings || typeof aiSettings !== 'object') return;
  if (aiSettings.provider) aiConfig.provider = aiSettings.provider;
  if (aiSettings.fallback) aiConfig.fallback = aiSettings.fallback;
  aiConfig.model = aiSettings.model || '';
  aiConfig.fallbackModel = aiSettings.fallbackModel || '';
  aiConfig.endpoint = aiSettings.endpoint || '';
  aiConfig.hasKeys = { gemini: false, openai: false, claude: false, custom: false, ...(aiSettings.hasKeys || {}) };
  aiConfig.maskedKeys = { gemini: '', openai: '', claude: '', custom: '', ...(aiSettings.maskedKeys || {}) };

  const keyPlaceholders: Record<string, [string, string]> = {
    gemini: ['cfg-ai-key-gemini', '미입력 시 절세AI 내장 실시간 엔진 동작'],
    openai: ['cfg-ai-key-openai', 'API 키 입력 시 OpenAI 호환 호출'],
    claude: ['cfg-ai-key-claude', '미등록 — 변경 시 입력']
  };
  Object.entries(keyPlaceholders).forEach(([prov, [elId, defPh]]) => {
    const el = document.getElementById(elId) as HTMLInputElement | null;
    if (!el) return;
    el.placeholder = aiConfig.hasKeys?.[prov]
      ? `저장됨 (${aiConfig.maskedKeys?.[prov] || '등록됨'}) — 변경 시에만 입력`
      : defPh;
  });
  syncAiUiFromConfig();
}

function syncAiUiFromConfig(): void {
  const pSet = document.getElementById('cfg-ai-provider') as HTMLSelectElement | null;
  const fSet = document.getElementById('cfg-ai-fallback') as HTMLSelectElement | null;
  if (pSet) pSet.value = aiConfig.provider;
  if (fSet) fSet.value = aiConfig.fallback;
  const mSet = document.getElementById('cfg-ai-model') as HTMLInputElement | null;
  const fmSet = document.getElementById('cfg-ai-fallback-model') as HTMLInputElement | null;
  if (mSet) mSet.value = aiConfig.model || '';
  if (fmSet) fmSet.value = aiConfig.fallbackModel || '';
}

function collectAiFormPayload(_source = 'settings'): Record<string, any> {
  const provider = (document.getElementById('cfg-ai-provider') as HTMLSelectElement)?.value || 'gemini';
  const fallback = (document.getElementById('cfg-ai-fallback') as HTMLSelectElement)?.value || 'openai';
  const model = ((document.getElementById('cfg-ai-model') as HTMLInputElement)?.value || '').trim();
  const fallbackModel = ((document.getElementById('cfg-ai-fallback-model') as HTMLInputElement)?.value || '').trim();
  const keys: Record<string, string> = {};
  const gKey = ((document.getElementById('cfg-ai-key-gemini') as HTMLInputElement)?.value || '').trim();
  const oKey = ((document.getElementById('cfg-ai-key-openai') as HTMLInputElement)?.value || '').trim();
  const cKey = ((document.getElementById('cfg-ai-key-claude') as HTMLInputElement)?.value || '').trim();
  if (gKey) keys.gemini = gKey;
  if (oKey) keys.openai = oKey;
  if (cKey) keys.claude = cKey;
  return { provider, fallback, model, fallbackModel, keys };
}

async function saveAiApiConfig(source = 'settings'): Promise<void> {
  const payload = collectAiFormPayload(source);
  try {
    const res = await apiPut<{ aiSettings: any }>('/api/settings/ai', payload);
    aiConfig.keys = { gemini: '', openai: '', claude: '', custom: '' };
    ['cfg-ai-key-gemini', 'cfg-ai-key-openai', 'cfg-ai-key-claude'].forEach((id) => {
      const inp = document.getElementById(id) as HTMLInputElement | null;
      if (inp) inp.value = '';
    });
    applyServerAiSettings(res.aiSettings);
    showToast(`절세AI 설정 데이터베이스 저장 완료 (${aiConfig.provider.toUpperCase()}${aiConfig.model ? ' / ' + aiConfig.model : ''})`);
  } catch (err: any) {
    showToast(err?.message || 'AI 설정 저장에 실패했습니다.');
  }
}

async function testAiConnection(source = 'settings'): Promise<void> {
  const payload = collectAiFormPayload(source);
  const statusBox = document.getElementById('cfg-ai-test-status');
  const btn = document.getElementById('btn-test-ai-conn') as HTMLButtonElement | null;
  if (btn) btn.disabled = true;
  if (statusBox) {
    statusBox.className = 'px-3 py-2 rounded-lg border border-[var(--border)] bg-[var(--content)] text-[var(--muted-foreground)] text-xs leading-relaxed';
    statusBox.textContent = '외부 AI API 실제 연결 및 응답을 테스트하는 중입니다...';
  }
  try {
    const res = await apiPost<{ ok: boolean; provider: string; model: string; latencyMs: number; message: string }>('/api/ai/test', payload);
    if (statusBox) {
      statusBox.className = res.ok
        ? 'px-3 py-2 rounded-lg border border-emerald-500/40 bg-emerald-500/10 text-emerald-300 text-xs leading-relaxed'
        : 'px-3 py-2 rounded-lg border border-rose-500/40 bg-rose-500/10 text-rose-300 text-xs leading-relaxed';
      statusBox.textContent = res.message;
    }
    showToast(res.message);
  } catch (err: any) {
    const msg = err?.message || '연결 테스트 요청에 실패했습니다.';
    if (statusBox) {
      statusBox.className = 'px-3 py-2 rounded-lg border border-rose-500/40 bg-rose-500/10 text-rose-300 text-xs leading-relaxed';
      statusBox.textContent = msg;
    }
    showToast(msg);
  } finally {
    if (btn) btn.disabled = false;
  }
}

// ==================== 절세AI 창: 휴대폰·태블릿 화면 배치와 손가락 크기 조절 ====================
// stack: 휴대폰·태블릿 세로. 화면 너비를 다 쓰고, 위쪽 테두리를 끌어 높이를 바꾸며 아래는 키보드 바로 위(키보드가 없으면 화면 끝)에 붙는다.
// float: 태블릿 가로. 오른쪽 아래에 떠 있고 왼쪽·위·왼쪽 위 모서리로 크기를 바꾼다. 키보드가 올라오면 키보드 위 보이는 영역을 꽉 채우고, 내려가면 원래 크기로 돌아간다.
// desktop: 마우스 환경. 기존 동작 그대로.
let aiStackTop = -1; // 보이는 화면 위쪽에서 창 위쪽까지 거리 (px)
let aiFloatW = 0;
let aiFloatH = 0;
let aiLayoutRaf = 0;

function isTouchDevice(): boolean {
  return window.matchMedia('(pointer: coarse)').matches;
}

function aiPanelLayoutMode(): 'stack' | 'float' | 'desktop' {
  const w = window.innerWidth;
  if (w < 640) return 'stack';
  if (!isTouchDevice()) return 'desktop';
  return window.innerHeight > window.innerWidth ? 'stack' : 'float';
}

function visibleViewportBox(): { top: number; height: number; bottomGap: number; keyboard: boolean } {
  const vv = window.visualViewport;
  const top = Math.max(0, vv?.offsetTop || 0);
  const height = Math.round(vv?.height || window.innerHeight);
  const bottomGap = Math.max(0, Math.round(window.innerHeight - (top + height)));
  // 화면 아래 150px 넘게 가려지면 입력 키보드가 올라온 것으로 본다
  const keyboard = window.innerHeight - height > 150;
  return { top, height, bottomGap, keyboard };
}

function layoutJeolseAiPanel(): void {
  const panel = document.getElementById('jeolse-ai-panel');
  if (!panel || panel.classList.contains('hidden')) return;
  const mode = aiPanelLayoutMode();
  const prev = panel.dataset.touchLayout || '';
  const s = panel.style;
  if (mode === 'desktop') {
    if (prev) {
      ['top', 'bottom', 'left', 'right', 'width', 'height', 'maxWidth', 'maxHeight'].forEach((k) => ((s as any)[k] = ''));
      delete panel.dataset.touchLayout;
    }
    return;
  }
  panel.dataset.touchLayout = mode;
  const vp = visibleViewportBox();
  const margin = 8;
  s.maxWidth = 'none';
  s.maxHeight = 'none';
  if (mode === 'stack') {
    const phone = window.innerWidth < 640;
    if (aiStackTop < 0 || prev !== 'stack') {
      // 휴대폰은 보이는 영역 전체, 태블릿 세로는 화면 위쪽 1/4 아래부터 시작
      aiStackTop = phone ? margin : Math.round(window.innerHeight * 0.25);
    }
    const minH = 240;
    const top = Math.max(margin, Math.min(aiStackTop, vp.height - minH - margin));
    s.left = `${margin}px`;
    s.right = `${margin}px`;
    s.width = 'auto';
    s.top = `${vp.top + top}px`;
    s.bottom = `${vp.bottomGap + margin}px`;
    s.height = 'auto';
    return;
  }
  // float (태블릿 가로)
  if (!aiFloatW || prev !== 'float') {
    const r = panel.getBoundingClientRect();
    aiFloatW = Math.round(Math.min(Math.max(r.width, 420), window.innerWidth - 24));
    aiFloatH = Math.round(Math.min(Math.max(r.height, 360), window.innerHeight - 24));
  }
  const w = Math.min(aiFloatW, window.innerWidth - 2 * margin);
  s.left = 'auto';
  s.right = '16px';
  s.width = `${w}px`;
  if (vp.keyboard) {
    // 키보드가 올라오면 키보드 위로 보이는 영역을 꽉 채운다
    s.top = `${vp.top + margin}px`;
    s.bottom = `${vp.bottomGap + margin}px`;
    s.height = 'auto';
  } else {
    s.top = 'auto';
    s.bottom = '16px';
    s.height = `${Math.min(aiFloatH, window.innerHeight - 32)}px`;
  }
}

function scheduleJeolseAiLayout(): void {
  if (aiLayoutRaf) return;
  aiLayoutRaf = requestAnimationFrame(() => {
    aiLayoutRaf = 0;
    layoutJeolseAiPanel();
  });
}

function initJeolseAiResize(): void {
  const panel = document.getElementById('jeolse-ai-panel');
  const hLeft = document.getElementById('ai-resize-left');
  const hTop = document.getElementById('ai-resize-top');
  const hTl = document.getElementById('ai-resize-tl');
  if (!panel) return;

  let mode: 'left' | 'top' | 'tl' | null = null;
  let layout: 'stack' | 'float' | 'desktop' = 'desktop';
  let startX = 0;
  let startY = 0;
  let startW = 0;
  let startH = 0;
  let startTop = 0;
  let lastX = 0;
  let lastY = 0;
  let raf = 0;
  let activeHandle: HTMLElement | null = null;

  const apply = () => {
    raf = 0;
    if (!mode) return;
    const dx = startX - lastX;
    const dy = startY - lastY;
    if (layout === 'stack') {
      // 위쪽 테두리를 아래로 끌면 창이 작아지고 위로 끌면 커진다
      const vp = visibleViewportBox();
      aiStackTop = Math.round(Math.max(8, Math.min(vp.height - 248, startTop - dy)));
      layoutJeolseAiPanel();
      return;
    }
    if (mode === 'left' || mode === 'tl') {
      const maxW = Math.min(1000, window.innerWidth - 24);
      const nextW = Math.round(Math.max(320, Math.min(maxW, startW + dx)));
      panel.style.width = `${nextW}px`;
      if (layout === 'float') aiFloatW = nextW;
    }
    if (mode === 'top' || mode === 'tl') {
      const maxH = Math.max(360, window.innerHeight - 24);
      const nextH = Math.round(Math.max(360, Math.min(maxH, startH + dy)));
      if (layout === 'float' && visibleViewportBox().keyboard) {
        // 키보드가 올라온 동안에는 보이는 영역을 채우므로 높이는 키보드가 내려간 뒤 크기로만 기억한다
        aiFloatH = nextH;
      } else {
        panel.style.height = `${nextH}px`;
        if (layout === 'float') aiFloatH = nextH;
      }
    }
  };

  const startResize = (dir: 'left' | 'top' | 'tl', e: PointerEvent) => {
    if (e.pointerType === 'mouse' && e.button !== 0) return;
    e.preventDefault();
    layout = aiPanelLayoutMode();
    if (layout === 'stack' && dir !== 'top') return;
    const rect = panel.getBoundingClientRect();
    mode = dir;
    startX = lastX = e.clientX;
    startY = lastY = e.clientY;
    startW = rect.width;
    startH = rect.height;
    startTop = aiStackTop < 0 ? 8 : aiStackTop;
    activeHandle = e.currentTarget as HTMLElement;
    try {
      activeHandle.setPointerCapture(e.pointerId);
    } catch {}
    panel.classList.add('ai-touch-resizing');
    document.body.style.userSelect = 'none';
  };

  const onMove = (e: PointerEvent) => {
    if (!mode) return;
    e.preventDefault();
    lastX = e.clientX;
    lastY = e.clientY;
    if (!raf) raf = requestAnimationFrame(apply);
  };

  const end = () => {
    if (!mode) return;
    if (raf) {
      // 손을 떼기 직전 움직임까지 반영한다
      cancelAnimationFrame(raf);
      apply();
    }
    mode = null;
    activeHandle = null;
    panel.classList.remove('ai-touch-resizing');
    document.body.style.userSelect = '';
  };

  [
    [hLeft, 'left'],
    [hTop, 'top'],
    [hTl, 'tl'],
  ].forEach(([el, dir]) => {
    const h = el as HTMLElement | null;
    if (!h) return;
    h.addEventListener('pointerdown', (e) => startResize(dir as 'left' | 'top' | 'tl', e));
    h.addEventListener('pointermove', onMove);
    h.addEventListener('pointerup', end);
    h.addEventListener('pointercancel', end);
    h.addEventListener('lostpointercapture', end);
  });

  // 키보드가 올라오거나 내려갈 때, 화면을 돌릴 때 창 위치를 다시 맞춘다
  window.visualViewport?.addEventListener('resize', scheduleJeolseAiLayout);
  window.visualViewport?.addEventListener('scroll', scheduleJeolseAiLayout);
  window.addEventListener('resize', scheduleJeolseAiLayout);
  window.addEventListener('orientationchange', () => {
    aiStackTop = -1;
    aiFloatW = 0;
    setTimeout(layoutJeolseAiPanel, 250);
  });
  const input = document.getElementById('ai-chat-input');
  input?.addEventListener('focus', () => {
    // 키보드 애니메이션이 끝날 때까지 몇 번 더 맞춘다
    [80, 250, 500].forEach((ms) => setTimeout(layoutJeolseAiPanel, ms));
  });
  input?.addEventListener('blur', () => {
    [80, 250, 500].forEach((ms) => setTimeout(layoutJeolseAiPanel, ms));
  });
}

function initMainSidebarResizer(): void {
  const sidebar = document.getElementById('desktop-sidebar');
  const resizer = document.getElementById('main-sidebar-resizer');
  if (!sidebar || !resizer) return;
  try {
    const saved = Number(localStorage.getItem('jeolse.main.sidebarW') || 0);
    if (Number.isFinite(saved) && saved >= 190 && saved <= 360 && !sidebarCollapsed) {
      sidebar.style.width = `${Math.round(saved)}px`;
    }
  } catch {
    // ignore
  }
  let dragging = false;
  let startX = 0;
  let startW = 256;

  resizer.addEventListener('pointerdown', (e) => {
    if (sidebarCollapsed) return;
    e.preventDefault();
    try {
      resizer.setPointerCapture(e.pointerId);
    } catch {}
    dragging = true;
    startX = e.clientX;
    startW = sidebar.getBoundingClientRect().width || 256;
    resizer.setAttribute('data-dragging', 'true');
    sidebar.style.transition = 'none'; // 끄는 동안 너비 애니메이션을 꺼서 손가락·마우스를 바로 따라오게 한다
    document.body.style.userSelect = 'none';
    document.body.style.cursor = 'col-resize';
  });

  resizer.addEventListener('pointermove', (e) => {
    if (!dragging) return;
    const nextW = Math.max(190, Math.min(360, startW + (e.clientX - startX)));
    sidebar.style.width = `${Math.round(nextW)}px`;
  });

  const endDrag = () => {
    if (!dragging) return;
    dragging = false;
    resizer.removeAttribute('data-dragging');
    sidebar.style.transition = '';
    document.body.style.userSelect = '';
    document.body.style.cursor = '';
    try {
      const w = parseInt(sidebar.style.width || '256', 10);
      if (Number.isFinite(w)) localStorage.setItem('jeolse.main.sidebarW', String(w));
    } catch {
      // ignore
    }
  };
  ['pointerup', 'pointercancel', 'lostpointercapture'].forEach((evt) => resizer.addEventListener(evt, endDrag));
}

function initAiSidebarResizer(): void {
  const sidebar = document.getElementById('ai-sessions-sidebar');
  const resizer = document.getElementById('ai-sidebar-resizer');
  if (!sidebar || !resizer) return;
  try {
    const saved = localStorage.getItem('jeolse.ai.sidebarW');
    if (saved) {
      const n = Number(saved);
      if (Number.isFinite(n) && n >= 150 && n <= 360) sidebar.style.width = `${Math.round(n)}px`;
    }
  } catch {
    // ignore
  }
  let dragging = false;
  let startX = 0;
  let startW = 215;

  resizer.addEventListener('pointerdown', (e) => {
    e.preventDefault();
    try {
      resizer.setPointerCapture(e.pointerId);
    } catch {}
    dragging = true;
    startX = e.clientX;
    startW = sidebar.getBoundingClientRect().width || 215;
    resizer.setAttribute('data-dragging', 'true');
    sidebar.style.transition = 'none'; // 끄는 동안 너비 애니메이션을 꺼서 손가락·마우스를 바로 따라오게 한다
    document.body.style.userSelect = 'none';
    document.body.style.cursor = 'col-resize';
  });

  resizer.addEventListener('pointermove', (e) => {
    if (!dragging) return;
    const panel = document.getElementById('jeolse-ai-panel');
    const maxW = Math.min(360, Math.max(180, (panel?.getBoundingClientRect().width || 740) - 260));
    const nextW = Math.max(150, Math.min(maxW, startW + (e.clientX - startX)));
    sidebar.style.width = `${Math.round(nextW)}px`;
  });

  const endDrag = () => {
    if (!dragging) return;
    dragging = false;
    resizer.removeAttribute('data-dragging');
    sidebar.style.transition = '';
    document.body.style.userSelect = '';
    document.body.style.cursor = '';
    try {
      const w = parseInt(sidebar.style.width || '215', 10);
      if (Number.isFinite(w)) localStorage.setItem('jeolse.ai.sidebarW', String(w));
    } catch {
      // ignore
    }
  };
  ['pointerup', 'pointercancel', 'lostpointercapture'].forEach((evt) => resizer.addEventListener(evt, endDrag));
}

// ==================== 손가락 끌어서 놓기 (HTML5 드래그를 지원하지 않는 휴대폰·태블릿용) ====================
// ondragstart 가 달린 요소를 길게 누르면(약 0.25초) 끌기가 시작된다. 그 전에 손가락이 움직이면 평소처럼 화면이 스크롤된다.
// 끌기 중에는 손가락 아래 요소에 dragover/dragleave/drop 이벤트를 만들어 보내므로, 마우스용 처리 함수를 그대로 쓴다.
function initTouchDragDrop(): void {
  const LONG_PRESS_MS = 250;
  const MOVE_TOLERANCE = 8;
  let pressTimer = 0;
  let source: HTMLElement | null = null;
  let startX = 0;
  let startY = 0;
  let curX = 0;
  let curY = 0;
  let dragging = false;
  let dt: DataTransfer | null = null;
  let ghost: HTMLElement | null = null;
  let ghostOffX = 0;
  let ghostOffY = 0;
  let overEl: HTMLElement | null = null;
  let overAccepted = false;
  let raf = 0;
  let suppressClickUntil = 0;

  const makeDragEvent = (type: string, cancelable: boolean, related: Element | null = null): DragEvent => {
    const init: any = { bubbles: true, cancelable, clientX: curX, clientY: curY, dataTransfer: dt, relatedTarget: related };
    try {
      return new DragEvent(type, init);
    } catch {
      const ev: any = new Event(type, { bubbles: true, cancelable });
      ev.dataTransfer = dt;
      ev.clientX = curX;
      ev.clientY = curY;
      return ev as DragEvent;
    }
  };

  const reset = () => {
    window.clearTimeout(pressTimer);
    pressTimer = 0;
    if (raf) cancelAnimationFrame(raf);
    raf = 0;
    ghost?.remove();
    ghost = null;
    source?.classList.remove('touch-dnd-lifted');
    source = null;
    dragging = false;
    dt = null;
    overEl = null;
    overAccepted = false;
    document.body.classList.remove('touch-dnd-active');
  };

  const dropTargetAt = (x: number, y: number): HTMLElement | null => {
    const el = document.elementFromPoint(x, y) as HTMLElement | null;
    return (el?.closest('[ondrop]') as HTMLElement | null) || null;
  };

  // 화면 가장자리에 손가락이 가까우면 조직도 영역과 페이지를 함께 스크롤한다
  const autoScroll = () => {
    const edge = 48;
    const speed = 14;
    const box = source?.closest('.overflow-auto, .overflow-y-auto, .overflow-x-auto') as HTMLElement | null;
    if (box) {
      const r = box.getBoundingClientRect();
      if (curX < r.left + edge) box.scrollLeft -= speed;
      else if (curX > r.right - edge) box.scrollLeft += speed;
      if (curY < r.top + edge && curY > r.top) box.scrollTop -= speed;
      else if (curY > r.bottom - edge && curY < r.bottom) box.scrollTop += speed;
    }
    const vh = window.visualViewport?.height || window.innerHeight;
    if (curY < edge) window.scrollBy(0, -speed);
    else if (curY > vh - edge) window.scrollBy(0, speed);
  };

  const frame = () => {
    raf = 0;
    if (!dragging) return;
    if (ghost) ghost.style.transform = `translate3d(${Math.round(curX - ghostOffX)}px, ${Math.round(curY - ghostOffY)}px, 0) scale(1.03)`;
    const target = dropTargetAt(curX, curY);
    if (target !== overEl) {
      if (overEl) overEl.dispatchEvent(makeDragEvent('dragleave', false, target));
      overEl = target;
      overAccepted = false;
    }
    if (overEl) {
      const ev = makeDragEvent('dragover', true);
      overEl.dispatchEvent(ev);
      overAccepted = ev.defaultPrevented;
    }
    autoScroll();
    raf = requestAnimationFrame(frame);
  };

  const beginDrag = () => {
    if (!source) return;
    dragging = true;
    dt = new DataTransfer();
    document.body.classList.add('touch-dnd-active');
    source.dispatchEvent(makeDragEvent('dragstart', true));
    const node = (source.classList.contains('org-link-handle') ? source.closest('.org-node') : source) as HTMLElement | null;
    const r = (node || source).getBoundingClientRect();
    ghost = (node || source).cloneNode(true) as HTMLElement;
    ghost.classList.add('touch-dnd-ghost');
    ghost.classList.remove('org-dragging', 'org-drop-hover', 'org-invalid');
    ghost.style.width = `${r.width}px`;
    ghostOffX = Math.min(r.width / 2, startX - r.left);
    ghostOffY = Math.min(24, Math.max(8, startY - r.top));
    document.body.appendChild(ghost);
    source.classList.add('touch-dnd-lifted');
    try {
      navigator.vibrate?.(12);
    } catch {}
    raf = requestAnimationFrame(frame);
  };

  document.addEventListener(
    'touchstart',
    (e) => {
      if (e.touches.length !== 1) {
        if (dragging) {
          source?.dispatchEvent(makeDragEvent('dragend', false));
        }
        reset();
        return;
      }
      const el = (e.target as HTMLElement | null)?.closest('[ondragstart]') as HTMLElement | null;
      if (!el || el.getAttribute('data-touch-dnd') === 'off') return;
      reset();
      source = el;
      source.classList.add('touch-dnd-source');
      startX = curX = e.touches[0].clientX;
      startY = curY = e.touches[0].clientY;
      pressTimer = window.setTimeout(beginDrag, LONG_PRESS_MS);
    },
    { passive: true },
  );

  document.addEventListener(
    'touchmove',
    (e) => {
      if (!source) return;
      const t = e.touches[0];
      curX = t.clientX;
      curY = t.clientY;
      if (!dragging) {
        // 길게 누르기 전에 움직이면 스크롤로 보고 끌기를 취소한다
        if (Math.abs(curX - startX) > MOVE_TOLERANCE || Math.abs(curY - startY) > MOVE_TOLERANCE) reset();
        return;
      }
      if (e.cancelable) e.preventDefault();
      // 손가락이 움직일 때마다 바로 반영하고, 가장자리 자동 스크롤은 화면 갱신 주기로 이어 간다
      if (raf) cancelAnimationFrame(raf);
      frame();
    },
    { passive: false },
  );

  const finish = (e: TouchEvent, cancelled: boolean) => {
    if (!source) return;
    if (!dragging) {
      reset();
      return;
    }
    if (e.cancelable) e.preventDefault();
    suppressClickUntil = Date.now() + 400;
    const target = dropTargetAt(curX, curY) || overEl;
    if (!cancelled && target) {
      const over = makeDragEvent('dragover', true);
      target.dispatchEvent(over);
      if (over.defaultPrevented || overAccepted) target.dispatchEvent(makeDragEvent('drop', true));
      else target.dispatchEvent(makeDragEvent('dragleave', false));
    }
    const src = source;
    reset();
    src.dispatchEvent(makeDragEvent('dragend', false));
  };
  document.addEventListener('touchend', (e) => finish(e, false), { passive: false });
  document.addEventListener('touchcancel', (e) => finish(e, true), { passive: false });

  // 끌어서 놓은 직후 손을 뗄 때 생기는 클릭(메뉴 열기 등)과 길게 누르기 메뉴를 막는다
  document.addEventListener(
    'click',
    (e) => {
      if (Date.now() < suppressClickUntil) {
        e.preventDefault();
        e.stopPropagation();
      }
    },
    true,
  );
  document.addEventListener('contextmenu', (e) => {
    if (source || dragging) e.preventDefault();
  });
  // 브라우저 자체 HTML5 끌기와 겹치지 않게, 터치로 시작된 기본 dragstart 는 무시한다
  document.addEventListener(
    'dragstart',
    (e) => {
      if (source && e.isTrusted) e.preventDefault();
    },
    true,
  );
}

function toggleAiSessionsSidebar(): void {
  const sidebar = document.getElementById('ai-sessions-sidebar');
  if (!sidebar) return;
  const hiddenMobile = sidebar.classList.contains('hidden');
  if (window.innerWidth < 640) {
    sidebar.classList.toggle('hidden', !hiddenMobile);
    sidebar.classList.toggle('flex', hiddenMobile);
  } else {
    const collapsed = sidebar.style.display === 'none';
    sidebar.style.display = collapsed ? '' : 'none';
  }
}

function closeAiSessionMenu(): void {
  aiSessionCtxTargetId = '';
  document.getElementById('ai-session-ctx-menu')?.classList.add('hidden');
}

function openAiSessionMenu(sessionId: string, ev: MouseEvent): void {
  ev.stopPropagation();
  const menu = document.getElementById('ai-session-ctx-menu');
  if (!menu) return;
  if (aiSessionCtxTargetId === sessionId && !menu.classList.contains('hidden')) {
    closeAiSessionMenu();
    return;
  }
  aiSessionCtxTargetId = sessionId;
  const target = aiSessions.find((s) => s.id === sessionId);
  const pinLabel = document.getElementById('ai-ctx-pin-label');
  if (pinLabel) pinLabel.textContent = target?.isPinned ? '고정 해제' : '상단 고정';
  const rect = (ev.currentTarget as HTMLElement).getBoundingClientRect();
  menu.classList.remove('hidden');
  menu.style.left = `${Math.max(8, Math.min(window.innerWidth - 120, rect.right - 112))}px`;
  menu.style.top = `${Math.max(8, Math.min(window.innerHeight - 104, rect.bottom + 4))}px`;
}

function syncActiveSessionBadge(): void {
  const badge = document.getElementById('ai-active-session-badge');
  if (!badge) return;
  const cur = aiSessions.find((s) => s.id === activeAiSessionId);
  badge.textContent = cur?.title || '새 대화';
}

function syncAiSessionsSortBtn(): void {
  const btn = document.getElementById('ai-sessions-sort-btn');
  if (!btn) return;
  btn.textContent = aiSessionSortOrder === 'desc' ? '최근 대화 ↓' : '오래된 순 ↑';
}

function toggleAiSessionsSortOrder(): void {
  aiSessionSortOrder = aiSessionSortOrder === 'desc' ? 'asc' : 'desc';
  try {
    localStorage.setItem('jeolse.ai.sessionSort', aiSessionSortOrder);
  } catch {
    // ignore
  }
  syncAiSessionsSortBtn();
  renderAiSessionsList();
  void loadAiSessions(aiSessionSearchQuery);
}

function renderAiSessionsList(): void {
  syncAiSessionsSortBtn();
  const listEl = document.getElementById('ai-sessions-list');
  const cntEl = document.getElementById('ai-sessions-count');
  if (cntEl) cntEl.textContent = `${aiSessions.length}건`;
  syncActiveSessionBadge();
  if (!listEl) return;
  if (aiSessions.length === 0) {
    listEl.innerHTML = `<div class="p-3 text-center text-[11px] text-[var(--muted-foreground)] leading-relaxed">${
      aiSessionSearchQuery ? '검색된 대화가 없습니다.' : '질문을 입력하면 최근 대화가 자동 저장됩니다.'
    }</div>`;
    return;
  }
  const ordered = [...aiSessions].sort((a, b) => {
    const pinDiff = Number(Boolean(b.isPinned)) - Number(Boolean(a.isPinned));
    if (pinDiff !== 0) return pinDiff;
    const ta = Date.parse(String(a.updatedAt || a.createdAt || '')) || 0;
    const tb = Date.parse(String(b.updatedAt || b.createdAt || '')) || 0;
    return aiSessionSortOrder === 'asc' ? ta - tb : tb - ta;
  });
  listEl.innerHTML = ordered
    .map((s) => {
      const active = s.id === activeAiSessionId;
      const dateStr = String(s.updatedAt || s.createdAt || '').slice(0, 10);
      return `<div onclick="selectAiSession('${escHtml(s.id)}')" class="group relative p-2 rounded-lg border cursor-pointer transition-colors ${
        active
          ? 'bg-[var(--primary)]/12 border-[var(--primary)]/45'
          : 'bg-transparent border-transparent hover:bg-[var(--content)] hover:border-[var(--card-border)]'
      }">
        <div class="flex items-start justify-between gap-1">
          <div class="min-w-0 flex-1">
            <div class="font-medium text-[11px] leading-snug truncate flex items-center gap-1">
              ${s.isPinned ? '<span title="고정됨" class="text-[var(--warning)] shrink-0">📌</span>' : ''}
              <span class="truncate">${escHtml(s.title || '새 대화')}</span>
            </div>
            <div class="text-[10px] text-[var(--muted-foreground)] tabular-nums mt-0.5 flex items-center gap-1.5">
              <span>${escHtml(dateStr || '오늘')}</span>
              <span>·</span>
              <span>${Number(s.messageCount || 0)}개 메시지</span>
            </div>
          </div>
          <button type="button" onclick="openAiSessionMenu('${escHtml(s.id)}', event)" aria-label="대화 옵션"
            class="opacity-70 group-hover:opacity-100 w-5 h-5 rounded hover:bg-[var(--card)] inline-flex items-center justify-center text-[var(--muted-foreground)] shrink-0">⋮</button>
        </div>
      </div>`;
    })
    .join('');
}

async function loadAiSessions(query = aiSessionSearchQuery): Promise<void> {
  if (!currentUser) return;
  try {
    const params = new URLSearchParams();
    const qStr = String(query || '').trim();
    if (qStr) params.set('q', qStr);
    params.set('sort', aiSessionSortOrder);
    const res = await apiGet<{ sessions: any[] }>(`/api/ai/sessions?${params.toString()}`);
    aiSessions = res.sessions || [];
    renderAiSessionsList();
  } catch {
    // Non-fatal
  }
}

function onAiSessionSearchInput(val: string): void {
  aiSessionSearchQuery = val || '';
  if (aiSessionSearchTimer !== null) window.clearTimeout(aiSessionSearchTimer);
  aiSessionSearchTimer = window.setTimeout(() => {
    void loadAiSessions(aiSessionSearchQuery);
  }, 180);
}

async function selectAiSession(sessionId: string): Promise<void> {
  if (!sessionId) return;
  closeAiSessionMenu();
  try {
    const res = await apiGet<{ session: any }>(`/api/ai/sessions/${encodeURIComponent(sessionId)}`);
    if (res?.session) {
      activeAiSessionId = res.session.id;
      aiMessages = Array.isArray(res.session.messages) && res.session.messages.length > 0 ? res.session.messages : [{ ...AI_WELCOME_MESSAGE }];
      renderJeolseAiMessages();
      renderAiSessionsList();
    }
  } catch (err: any) {
    showToast(err?.message || '대화를 불러오지 못했습니다.');
  }
}

async function saveActiveAiSession(): Promise<void> {
  if (!currentUser) return;
  const persistMsgs = aiMessages.filter((m) => m && m.text && !String(m.text).endsWith('조회 중입니다...'));
  if (!persistMsgs.some((m) => m.role === 'user')) return;
  try {
    if (!activeAiSessionId) {
      const created = await apiPost<{ session: any }>('/api/ai/sessions', { messages: persistMsgs });
      if (created?.session) {
        activeAiSessionId = created.session.id;
      }
    } else {
      await apiPut<{ session: any }>(`/api/ai/sessions/${encodeURIComponent(activeAiSessionId)}`, {
        messages: persistMsgs
      });
    }
    await loadAiSessions(aiSessionSearchQuery);
  } catch (err: any) {
    console.warn('[JeolseAI] session save failed:', err);
  }
}

async function startNewJeolseAiSession(): Promise<void> {
  closeAiSessionMenu();
  if (!activeAiSessionId && aiMessages.some((m) => m.role === 'user')) {
    await saveActiveAiSession();
  }
  activeAiSessionId = '';
  aiMessages = [{ ...AI_WELCOME_MESSAGE }];
  renderJeolseAiMessages();
  renderAiSessionsList();
  setTimeout(() => document.getElementById('ai-chat-input')?.focus(), 40);
}

async function togglePinAiSession(): Promise<void> {
  const id = aiSessionCtxTargetId;
  closeAiSessionMenu();
  const target = aiSessions.find((s) => s.id === id);
  if (!id || !target) return;
  try {
    await apiPut(`/api/ai/sessions/${encodeURIComponent(id)}`, { isPinned: !target.isPinned });
    await loadAiSessions(aiSessionSearchQuery);
  } catch (err: any) {
    showToast(err?.message || '고정 변경 실패');
  }
}

async function renameAiSession(): Promise<void> {
  const id = aiSessionCtxTargetId;
  closeAiSessionMenu();
  const target = aiSessions.find((s) => s.id === id);
  if (!id || !target) return;
  const nextTitle = window.prompt('저장된 대화 이름 변경', String(target.title || ''));
  if (!nextTitle || !nextTitle.trim()) return;
  try {
    await apiPut(`/api/ai/sessions/${encodeURIComponent(id)}`, { title: nextTitle.trim() });
    await loadAiSessions(aiSessionSearchQuery);
  } catch (err: any) {
    showToast(err?.message || '이름 변경 실패');
  }
}

async function deleteAiSession(): Promise<void> {
  const id = aiSessionCtxTargetId;
  closeAiSessionMenu();
  if (!id) return;
  try {
    await apiDelete(`/api/ai/sessions/${encodeURIComponent(id)}`);
    if (activeAiSessionId === id) {
      activeAiSessionId = '';
      aiMessages = [{ ...AI_WELCOME_MESSAGE }];
      renderJeolseAiMessages();
    }
    await loadAiSessions(aiSessionSearchQuery);
    showToast('저장된 대화가 삭제되었습니다.');
  } catch (err: any) {
    showToast(err?.message || '대화 삭제 실패');
  }
}

function toggleJeolseAi(force?: boolean): void {
  const panel = document.getElementById('jeolse-ai-panel');
  if (!panel) return;
  const open = typeof force === 'boolean' ? force : panel.classList.contains('hidden');
  panel.classList.toggle('hidden', !open);
  if (open) {
    layoutJeolseAiPanel();
    if (aiMessages.length === 0) {
      aiMessages = [{ ...AI_WELCOME_MESSAGE }];
      renderJeolseAiMessages();
    }
    void loadAiSessions(aiSessionSearchQuery);
    setTimeout(() => document.getElementById('ai-chat-input')?.focus(), 50);
  } else {
    closeAiSessionMenu();
  }
}

async function clearJeolseAiChat(): Promise<void> {
  await startNewJeolseAiSession();
  showToast('이전 대화는 최근 대화 목록에 유지되고 새 대화를 시작했습니다.');
}

function formatAiInlineMarkdown(escapedText: string): string {
  const codeSpans: string[] = [];
  let s = escapedText.replace(/`([^`\n]+)`/g, (_m, code) => {
    const idx = codeSpans.length;
    codeSpans.push(
      `<code class="px-1.5 py-0.5 rounded bg-[var(--content)] border border-[var(--card-border)] text-[var(--foreground)] font-mono text-[11px]">${code}</code>`
    );
    return `\u0000CODE${idx}\u0000`;
  });
  s = s
    .replace(/\*\*(.+?)\*\*/g, '<strong class="font-semibold text-[var(--foreground)]">$1</strong>')
    .replace(/__(.+?)__/g, '<strong class="font-semibold text-[var(--foreground)]">$1</strong>')
    .replace(/(^|[\s(>])\*([^*\n]+?)\*(?=[\s.,:;!?()<]|$)/g, '$1<em class="italic text-[var(--foreground)]/90">$2</em>')
    .replace(/\u0000CODE(\d+)\u0000/g, (_m, idx) => codeSpans[Number(idx)] || '');
  return s;
}

function renderAiMarkdown(raw: string): string {
  const escaped = String(raw || '')
    .replace(/\r\n?/g, '\n')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;');
  const lines = escaped.split('\n');
  const blocks: string[] = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];
    const trimmed = line.trim();

    if (!trimmed) {
      i += 1;
      continue;
    }

    if (trimmed.startsWith('```')) {
      const codeLines: string[] = [];
      i += 1;
      while (i < lines.length && !lines[i].trim().startsWith('```')) {
        codeLines.push(lines[i]);
        i += 1;
      }
      if (i < lines.length) i += 1;
      blocks.push(
        `<pre class="my-1.5 p-2.5 rounded-lg bg-[var(--content)] border border-[var(--card-border)] overflow-x-auto text-[11px] font-mono text-[var(--foreground)] leading-relaxed"><code>${codeLines.join('\n')}</code></pre>`
      );
      continue;
    }

    if (/^([-*_])\1{2,}$/.test(trimmed)) {
      blocks.push('<hr class="my-2.5 border-0 border-t border-[var(--card-border)]" />');
      i += 1;
      continue;
    }

    const headingMatch = trimmed.match(/^(#{1,4})\s+(.+)$/);
    if (headingMatch) {
      const level = headingMatch[1].length;
      const body = formatAiInlineMarkdown(headingMatch[2].trim());
      const cls =
        level <= 2
          ? 'mt-2.5 mb-1 text-[13px] font-semibold text-[var(--foreground)]'
          : 'mt-2 mb-0.5 text-xs font-semibold text-[var(--foreground)]';
      blocks.push(`<h${Math.min(4, Math.max(3, level))} class="${cls}">${body}</h${Math.min(4, Math.max(3, level))}>`);
      i += 1;
      continue;
    }

    if (trimmed.startsWith('|') && trimmed.endsWith('|') && trimmed.length > 2) {
      const tableLines: string[] = [];
      while (i < lines.length) {
        const t = lines[i].trim();
        if (!(t.startsWith('|') && t.endsWith('|'))) break;
        tableLines.push(t);
        i += 1;
      }
      const parseRow = (row: string) =>
        row
          .slice(1, -1)
          .split('|')
          .map((c) => c.trim());
      const rows = tableLines.filter((r) => !/^\|[\s:-]+(\|[\s:-]+)*\|$/.test(r));
      if (rows.length > 0) {
        const headerCells = parseRow(rows[0])
          .map((c) => `<th class="px-2 py-1 text-left font-semibold text-[var(--foreground)] bg-[var(--content)] border-b border-[var(--card-border)]">${formatAiInlineMarkdown(c)}</th>`)
          .join('');
        const bodyRows = rows
          .slice(1)
          .map(
            (r) =>
              `<tr class="border-b border-[var(--card-border)]/60 last:border-b-0">${parseRow(r)
                .map((c) => `<td class="px-2 py-1 text-[var(--muted-foreground)]">${formatAiInlineMarkdown(c)}</td>`)
                .join('')}</tr>`
          )
          .join('');
        blocks.push(
          `<div class="my-1.5 overflow-x-auto rounded-lg border border-[var(--card-border)]"><table class="w-full text-[11px] border-collapse"><thead><tr>${headerCells}</tr></thead><tbody>${bodyRows}</tbody></table></div>`
        );
        continue;
      }
    }

    if (trimmed.startsWith('&gt;')) {
      const quoteLines: string[] = [];
      while (i < lines.length && lines[i].trim().startsWith('&gt;')) {
        quoteLines.push(formatAiInlineMarkdown(lines[i].trim().replace(/^&gt;\s?/, '')));
        i += 1;
      }
      blocks.push(
        `<blockquote class="my-1.5 pl-2.5 py-1 border-l-2 border-[var(--border)] bg-[var(--content)]/60 rounded-r-md text-[var(--muted-foreground)] leading-relaxed space-y-0.5">${quoteLines.map((q) => `<div>${q}</div>`).join('')}</blockquote>`
      );
      continue;
    }

    const ulMatch = line.match(/^(\s*)(?:[-*•▸↳])\s+(.+)$/);
    if (ulMatch) {
      const listItems: string[] = [];
      while (i < lines.length) {
        const m = lines[i].match(/^(\s*)(?:[-*•▸↳])\s+(.+)$/);
        if (!m) break;
        const indentLen = m[1].replace(/\t/g, '  ').length;
        const nested = indentLen >= 2;
        const content = formatAiInlineMarkdown(m[2].trim());
        if (nested) {
          listItems.push(
            `<div class="flex items-start gap-1.5 pl-5 border-l border-[var(--card-border)] ml-2 leading-relaxed"><span class="text-[var(--muted-foreground)]/80 shrink-0 select-none">↳</span><div class="min-w-0 flex-1">${content}</div></div>`
          );
        } else {
          listItems.push(
            `<div class="flex items-start gap-1.5 pl-2 leading-relaxed"><span class="text-[var(--muted-foreground)] shrink-0 select-none">•</span><div class="min-w-0 flex-1">${content}</div></div>`
          );
        }
        i += 1;
      }
      blocks.push(`<div class="my-1 space-y-1">${listItems.join('')}</div>`);
      continue;
    }

    const olMatch = line.match(/^(\s*)(\d+)\.\s+(.+)$/);
    if (olMatch) {
      const listItems: string[] = [];
      while (i < lines.length) {
        const m = lines[i].match(/^(\s*)(\d+)\.\s+(.+)$/);
        if (!m) break;
        const indentLen = m[1].replace(/\t/g, '  ').length;
        const pad = indentLen >= 2 ? 'pl-5' : 'pl-2';
        listItems.push(
          `<div class="flex items-start gap-1.5 ${pad} leading-relaxed"><span class="font-semibold tabular-nums text-[var(--foreground)] shrink-0">${m[2]}.</span><div class="min-w-0 flex-1">${formatAiInlineMarkdown(m[3].trim())}</div></div>`
        );
        i += 1;
      }
      blocks.push(`<div class="my-1 space-y-1">${listItems.join('')}</div>`);
      continue;
    }

    blocks.push(`<p class="leading-relaxed">${formatAiInlineMarkdown(trimmed)}</p>`);
    i += 1;
  }

  return blocks.join('');
}

function renderJeolseAiMessages(): void {
  const box = document.getElementById('ai-chat-messages');
  if (!box) return;
  box.innerHTML = aiMessages
    .map((m, idx) => {
      if (m.role === 'user') {
        return `<div class="flex justify-end"><div class="max-w-[85%] px-3 py-2 rounded-2xl rounded-tr-sm bg-[var(--primary)] text-[var(--primary-foreground)] leading-relaxed">${escHtml(m.text).replace(/\n/g, '<br>')}</div></div>`;
      }
      const acts: ErpDeepLinkAction[] = Array.isArray(m.actions) ? m.actions : [];
      const actionsHtml =
        acts.length > 0
          ? `<div class="mt-2.5 pt-2 border-t border-[var(--card-border)] flex flex-wrap gap-1.5">${acts
              .map(
                (a, aIdx) =>
                  `<button type="button" onclick="executeAiDeepLink(${idx}, ${aIdx})" class="px-2.5 py-1 rounded-lg bg-[var(--content)] border border-[var(--border)] hover:border-[var(--primary)] text-[11px] font-medium text-[var(--primary)] inline-flex items-center gap-1 transition-colors">
                    <span>${escHtml(a.label)}</span>${a.badge ? `<span class="text-[10px] opacity-80">(${escHtml(a.badge)})</span>` : ''} <span>›</span>
                  </button>`
              )
              .join('')}</div>`
          : '';
      return `<div class="flex justify-start"><div class="max-w-[94%] px-3.5 py-2.5 rounded-2xl rounded-tl-sm bg-[var(--card)] border border-[var(--border)] shadow-sm leading-relaxed"><div class="text-[var(--muted-foreground)] space-y-1.5">${renderAiMarkdown(m.text)}</div>${
        m.intakeDraft ? renderIntakeConfirmCardHtml(idx, m.intakeDraft, escHtml) : ''
      }${actionsHtml}</div></div>`;
    })
    .join('');
  box.scrollTop = box.scrollHeight;
}

let cmdPaletteCtrl: CommandPaletteController | null = null;

function navigateToErpDeepLink(action: ErpDeepLinkAction): void {
  if (!action?.tab) return;
  const sub = String(action.subTab || '').toUpperCase();
  if (sub === 'DATA_ALERTS') {
    openDataAlertsDrawer();
    return;
  }
  switchTab(action.tab);
  if (action.tab === 'workflow') {
    if (sub === 'STUDIO') {
      openWorkflowBlueprintInStudio(action.entityId || '');
    } else if (sub === 'GRAPH' && action.entityId) {
      openWorkflowCaseGraph(action.entityId);
    } else if (sub === 'RADAR' || sub === 'MY' || sub === 'COMPLETED') {
      setWorkflowSubTab(sub as any);
    }
  } else if (action.tab === 'mdm' && (sub === 'ITEMS' || sub === 'PARTNERS' || sub === 'PERIOD' || sub === 'ASSETS' || sub === 'CASHFLOW' || sub === 'BUDGET' || sub === 'PROJECT' || sub === 'AUDIT')) {
    setMdmSubTab(sub);
  } else if (action.tab === 'hr' && (sub === 'ORG' || sub === 'PROFILE' || sub === 'ATTEND' || sub === 'RETIRE' || sub === 'TALENT')) {
    setHrSubTab(sub as 'ORG' | 'PROFILE' | 'ATTEND' | 'RETIRE' | 'TALENT');
  } else if (action.tab === 'payroll' && sub === 'ATTEND' && canAccessTab('hr')) {
    // Sprint 7-3: 근태·연차 딥링크는 인사·HR > 출퇴근·주 52시간 화면으로 연결한다.
    switchTab('hr');
    setHrSubTab('ATTEND');
  } else if (action.tab === 'payroll' && (sub === 'PAYROLL' || sub === 'ATTEND')) {
    setPayrollSubTab(sub as any);
  } else if (action.tab === 'expenses' || (action.tab === 'payroll' && (sub === 'EXPENSE' || sub.startsWith('EXPENSE_')))) {
    switchTab('expenses');
    setExpenseSubTab(sub.startsWith('EXPENSE_') ? (sub.replace('EXPENSE_', '') as any) : 'MAIN');
  } else if (action.tab === 'engineering' && (sub === 'BOM' || sub === 'IMPACT' || sub === 'ECO')) {
    setEngSubTab(sub);
  } else if (action.tab === 'purchasing' && (sub === 'PO' || sub === 'PR' || sub === 'AP' || sub === 'VENDOR')) {
    setPurchSubTab(sub);
  } else if (action.tab === 'inventory' && (sub === 'SUMMARY' || sub === 'LOTS' || sub === 'TXNS' || sub === 'COUNT' || sub === 'LEDGER' || sub === 'AGING')) {
    setInvSubTab(sub);
    if (sub === 'LOTS' && action.entityId) {
      const traceInput = document.getElementById('inv-trace-lot-input') as HTMLInputElement | null;
      if (traceInput) {
        traceInput.value = action.entityId;
        void searchInventoryLotTrace();
      }
    }
  } else if (action.tab === 'sales' && (sub === 'SO' || sub === 'QUOTE' || sub === 'AR' || sub === 'PRICES')) {
    setSalesSubTab(sub);
  } else if (action.tab === 'production' && (sub === 'WO' || sub === 'MRP' || sub === 'ROUTING' || sub === 'GANTT' || sub === 'SUB')) {
    setProdSubTab(sub);
  } else if (action.tab === 'quality' && (sub === 'NCR' || sub === 'INSP' || sub === 'GAUGE' || sub === 'SPC')) {
    setQcSubTab(sub);
  } else if (action.tab === 'as' && (sub === 'RMA' || sub === 'ASSETS' || sub === 'SBOM' || sub === 'PM')) {
    setAsSubTab(sub);
  }
  showToast(`${action.label || action.tab} 화면으로 이동했습니다`);
}

function executeAiDeepLink(msgIdx: number, actIdx: number): void {
  const act = aiMessages[msgIdx]?.actions?.[actIdx];
  if (act) navigateToErpDeepLink(act);
}

function getCommandPalette(): CommandPaletteController {
  if (!cmdPaletteCtrl) {
    cmdPaletteCtrl = new CommandPaletteController({
      apiGet,
      escHtml,
      isAppReady: () => Boolean(currentUser),
      getQuickTabs: () => TABS.filter((t) => canAccessTab(t.id)).map((t) => ({ id: t.id, label: t.label, meta: t.meta })),
      onNavigate: (action) => navigateToErpDeepLink(action),
      onAskAi: (question) => {
        toggleJeolseAi(true);
        void askJeolseAi(question);
      }
    });
  }
  return cmdPaletteCtrl;
}

function openCommandPalette(initialQuery = ''): void {
  if (!currentUser) return;
  getCommandPalette().open(initialQuery);
}

function closeCommandPalette(): void {
  getCommandPalette().close();
}

let aiPendingAttachFile: File | null = null;

function onAiAttachFileSelected(inp: HTMLInputElement): void {
  const f = inp.files?.[0] || null;
  aiPendingAttachFile = f;
  const bar = document.getElementById('ai-attach-chip-bar');
  const lbl = document.getElementById('ai-attach-chip-name');
  if (f && bar && lbl) {
    lbl.textContent = `📎 ${f.name} (${Math.max(1, Math.round(f.size / 1024))} KB)`;
    bar.classList.remove('hidden');
  } else {
    bar?.classList.add('hidden');
  }
}

function clearAiAttachment(): void {
  aiPendingAttachFile = null;
  const inp = document.getElementById('ai-attach-file') as HTMLInputElement | null;
  if (inp) inp.value = '';
  document.getElementById('ai-attach-chip-bar')?.classList.add('hidden');
}

async function commitAiIntakeCard(msgIdx: number): Promise<void> {
  const msg = aiMessages[msgIdx];
  const draft: SmartIntakeDraft | undefined = msg?.intakeDraft;
  if (!draft) return;

  const val = (suffix: string) => (document.getElementById(`intake-f-${msgIdx}-${suffix}`) as HTMLInputElement | HTMLSelectElement | null)?.value;
  const updatedFields: Record<string, any> = { ...(draft.fields || {}) };
  if (draft.kind === 'LEDGER') {
    updatedFields.date = val('date') || updatedFields.date;
    updatedFields.type = val('type') || updatedFields.type;
    updatedFields.vendor = (val('vendor') || '').trim();
    updatedFields.supply = Number(val('supply') || 0);
    updatedFields.vat = Number(val('vat') || 0);
    updatedFields.evidence = (val('evidence') || '법인카드').trim();
    updatedFields.desc = (val('desc') || updatedFields.vendor).trim();
  } else {
    updatedFields.partnerCode = (val('partner') || '').trim();
    updatedFields.itemCode = (val('item') || '').trim().toUpperCase();
    updatedFields.qty = Number(val('qty') || 1);
    updatedFields.unitPrice = Number(val('unitPrice') || 0);
    updatedFields.currency = (val('currency') || 'KRW').trim().toUpperCase();
    updatedFields.dueDate = val('dueDate') || updatedFields.dueDate;
  }

  try {
    const res = await apiPost<any>('/api/ai/intake/commit', {
      kind: draft.kind,
      fields: updatedFields
    });
    draft.fields = updatedFields;
    draft.status = 'COMMITTED';
    draft.commitMessage = res.message;
    draft.commitTab = res.tab;
    draft.docNo = res.docNo;
    if (res.kind === 'LEDGER' && res.created) {
      ledgerRows.unshift(res.created);
      renderLedger();
      renderDashboard(false);
    } else if (res.kind === 'SALES_ORDER') {
      void loadSalesOverview();
    } else if (res.kind === 'PURCHASE_ORDER') {
      void loadPurchasingOverview();
    }
    renderJeolseAiMessages();
    void saveActiveAiSession();
    showToast(res.message || '원샷 등록이 완료되었습니다.');
  } catch (err: any) {
    showToast(err?.message || '원샷 등록 실패');
  }
}

function cancelAiIntakeCard(msgIdx: number): void {
  const draft: SmartIntakeDraft | undefined = aiMessages[msgIdx]?.intakeDraft;
  if (!draft) return;
  draft.status = 'CANCELLED';
  renderJeolseAiMessages();
  void saveActiveAiSession();
}

async function askJeolseAi(text: string): Promise<void> {
  const q = (text || '').trim();
  const attached = aiPendingAttachFile;
  if (!q && !attached) return;

  if (attached || isSmartIntakeIntent(q)) {
    const userLabel = attached ? `${q ? q + '\n' : ''}📎 ${attached.name}` : q;
    clearAiAttachment();
    aiMessages.push({ role: 'user', text: userLabel });
    aiMessages.push({ role: 'assistant', source: '절세AI 원샷 입력', text: '입력 내용과 기준정보를 분석 중입니다...' });
    renderJeolseAiMessages();
    try {
      let res: { draft: SmartIntakeDraft };
      if (attached) {
        const fd = new FormData();
        fd.append('file', attached);
        fd.append('prompt', q);
        res = await apiPostForm<{ draft: SmartIntakeDraft }>('/api/ai/intake/parse-file', fd);
      } else {
        res = await apiPost<{ draft: SmartIntakeDraft }>('/api/ai/intake/parse', { text: q });
      }
      aiMessages[aiMessages.length - 1] = {
        role: 'assistant',
        source: '절세AI 원샷 입력',
        text: `아래 내용으로 **${res.draft.summary}** 초안을 준비했습니다. 항목 확인 후 **확인 · 즉시 등록**을 눌러 반영하세요.`,
        intakeDraft: res.draft
      };
    } catch (err: any) {
      aiMessages[aiMessages.length - 1] = { role: 'assistant', source: '오류', text: err?.message || '스마트 입력 분석에 실패했습니다.' };
    }
    renderJeolseAiMessages();
    void saveActiveAiSession();
    return;
  }

  const recentHistory = aiMessages
    .slice(1)
    .filter((m) => m.text && (m.role === 'user' || m.role === 'assistant'))
    .slice(-12)
    .map((m) => ({ role: m.role, text: String(m.text).slice(0, 700) }));
  aiMessages.push({ role: 'user', text: q });
  const companyLabel = (companyProfile.name || '기업').trim();
  aiMessages.push({ role: 'assistant', source: '절세AI', text: `${companyLabel} 원장 및 재무 데이터를 조회 중입니다...` });
  renderJeolseAiMessages();

  const stats = getSelectedPeriodStats();
  const taxSum = computeDashboardTaxSummary(stats);
  const nonEmptyKeys: Record<string, string> = {};
  Object.entries(aiConfig.keys || {}).forEach(([k, v]) => {
    const trimmed = String(v || '').trim();
    if (trimmed) nonEmptyKeys[k] = trimmed;
  });
  const runtimeAiPayload: Record<string, any> = {
    provider: aiConfig.provider,
    fallback: aiConfig.fallback,
    model: aiConfig.model,
    fallbackModel: aiConfig.fallbackModel,
    endpoint: aiConfig.endpoint,
    keys: nonEmptyKeys
  };
  try {
    const res = await apiPost<{ source: string; answer: string; actions?: ErpDeepLinkAction[]; sessionId?: string }>('/api/ai/chat', {
      question: q,
      history: recentHistory,
      sessionId: activeAiSessionId || undefined,
      context: {
        company: companyProfile.name,
        bizType: companyProfile.bizType,
        isSme: companyProfile.isSme,
        employeeCount: employeesSample.length,
        selectedYear: Number(dashYear) || new Date().getFullYear(),
        selectedPeriodType: dashPeriodType,
        selectedPeriodLabel: stats.label,
        selectedMonths: (stats.months || []).map((m: number) => Number(m) + 1),
        revenue: stats.revenue,
        opProfit: stats.opProfit,
        estVat: stats.estVat,
        netProfit: taxSum.net,
        report: lastFinancialReport,
        activeRates: (activeRates || []).slice(0, 20).map((r: any) => ({ id: r.id, cat: r.cat, val: r.val, basis: r.basis })),
        draftRates: (draftRates || []).slice(0, 10).map((r: any) => ({ id: r.id, cat: r.cat, val: r.val, basis: r.basis })),
        grants: (grants || []).slice(0, 10).map((g: any) => ({ title: g.title, agency: g.agency, deadline: g.deadline, benefit: g.benefit, apply: Boolean(g.apply) }))
      },
      aiConfig: runtimeAiPayload
    });
    aiMessages[aiMessages.length - 1] = {
      role: 'assistant',
      source: res.source,
      text: res.answer,
      actions: res.actions || []
    };
    renderJeolseAiMessages();
    if (res.sessionId) {
      activeAiSessionId = res.sessionId;
      await loadAiSessions(aiSessionSearchQuery);
    } else {
      await saveActiveAiSession();
    }
    return;
  } catch (err: any) {
    aiMessages[aiMessages.length - 1] = { role: 'assistant', source: '오류', text: err?.message || 'AI 응답에 실패했습니다.' };
  }
  renderJeolseAiMessages();
  await saveActiveAiSession();
}

function syncAiTextareaHeight(): void {
  const inp = document.getElementById('ai-chat-input') as HTMLTextAreaElement | null;
  if (!inp) return;
  inp.style.height = 'auto';
  inp.style.height = `${Math.min(112, Math.max(24, inp.scrollHeight))}px`;
}

function initJeolseAiComposerEvents(): void {
  const inp = document.getElementById('ai-chat-input') as HTMLTextAreaElement | null;
  if (!inp) return;
  inp.addEventListener('input', syncAiTextareaHeight);
  inp.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey && !(e as any).isComposing) {
      e.preventDefault();
      const val = inp.value;
      inp.value = '';
      syncAiTextareaHeight();
      void askJeolseAi(val);
    }
  });
}

function submitJeolseAi(e: Event): void {
  e.preventDefault();
  const inp = document.getElementById('ai-chat-input') as HTMLTextAreaElement | null;
  if (!inp) return;
  const val = inp.value;
  inp.value = '';
  syncAiTextareaHeight();
  void askJeolseAi(val);
}

// ==================== 13B. ERP Phase 1: 그래픽 DAG 워크플로우 · 병목 레이더 · MDM · TechMentor PLM 연계 ====================
let workflowRadarData: any = null;
let workflowSubTab: 'RADAR' | 'GRAPH' | 'MY' | 'STUDIO' = 'RADAR';
let selectedWorkflowCaseId = '';
let selectedWorkflowDeptFilter = '';
let workflowGraphZoom = 1.0;
let workflowDirectory: DirectoryUser[] = [];
let workflowStudioCtrl: WorkflowStudioController | null = null;

function getWorkflowStudio(): WorkflowStudioController {
  if (!workflowStudioCtrl) {
    workflowStudioCtrl = new WorkflowStudioController({
      apiFetch: <T = any>(path: string, init?: RequestInit) => apiRequest<T>('/api' + path, init),
      escHtml,
      showToast: (msg, _isErr) => showToast(msg),
      onBlueprintsChanged: async () => {
        await loadWorkflowRadar();
      }
    });
  }
  return workflowStudioCtrl;
}

async function ensureWorkflowDirectory(): Promise<void> {
  if (workflowDirectory.length > 0 || !hasPerm('workflow_use')) return;
  try {
    const res = await apiGet<{ users: DirectoryUser[] }>('/api/workflow/directory');
    workflowDirectory = res.users || [];
  } catch {
    // non-fatal
  }
}

const DASH_WF_PAGE_SIZE = 3;
let dashWfPage = 1;
let completedWfPage = 1;
let cachedCompletedWfItems: any[] = [];
let editingCompletedCaseId = '';

function renderTechMentorPagination(
  currentPage: number,
  totalPages: number,
  totalItems: number,
  pageSize: number,
  handlerName: string
): string {
  if (totalItems <= 0) return '';
  const cur = Math.max(1, Math.min(totalPages, currentPage));
  const startItem = (cur - 1) * pageSize + 1;
  const endItem = Math.min(totalItems, cur * pageSize);

  const navBtn = (label: string, target: number, disabled: boolean) =>
    `<button type="button" ${disabled ? 'disabled' : `onclick="${handlerName}(${target})"`} class="px-1.5 py-0.5 rounded transition-colors ${disabled ? 'opacity-35 cursor-default text-[var(--muted-foreground)]' : 'text-[var(--primary)] hover:bg-[var(--content)] font-medium cursor-pointer'}">${label}</button>`;

  const pages: number[] = [];
  const winStart = Math.max(1, cur - 2);
  const winEnd = Math.min(totalPages, winStart + 4);
  for (let p = Math.max(1, winEnd - 4); p <= winEnd; p++) pages.push(p);

  const pageBtns = pages
    .map(
      (p) =>
        `<button type="button" onclick="${handlerName}(${p})" class="px-2 py-0.5 rounded transition-colors tabular-nums ${p === cur ? 'text-[var(--primary)] font-bold bg-[var(--primary)]/10 border border-[var(--primary)]/40' : 'text-[var(--muted-foreground)] hover:text-[var(--foreground)] hover:bg-[var(--content)]'}">${p}</button>`
    )
    .join('');

  return `<div class="inline-flex flex-wrap items-center justify-center gap-1 select-none">
    ${navBtn('&lt;&lt;', 1, cur <= 1)}
    ${navBtn('&lt;', Math.max(1, cur - 1), cur <= 1)}
    ${pageBtns}
    ${navBtn('&gt;', Math.min(totalPages, cur + 1), cur >= totalPages)}
    ${navBtn('&gt;&gt;', totalPages, cur >= totalPages)}
    <span class="ml-2 text-[11px] text-[var(--muted-foreground)] tabular-nums">${startItem}-${endItem} / 전체 ${totalItems}건</span>
  </div>`;
}

function setDashWfPage(page: number): void {
  dashWfPage = Math.max(1, page);
  renderDashboardWorkflowProgress();
}

function setWorkflowSubTab(tab: 'RADAR' | 'GRAPH' | 'MY' | 'STUDIO' | 'COMPLETED'): void {
  workflowSubTab = tab as any;
  (['RADAR', 'GRAPH', 'MY', 'STUDIO', 'COMPLETED'] as const).forEach((t) => {
    const btn = document.getElementById('wf-sub-' + t);
    const view = document.getElementById('wf-view-' + t);
    const on = t === tab;
    if (btn) {
      btn.style.background = on ? 'var(--primary)' : 'var(--content)';
      btn.style.color = on ? 'var(--primary-foreground)' : 'var(--muted-foreground)';
    }
    view?.classList.toggle('hidden', !on);
  });
  if (tab === 'GRAPH' && workflowRadarData?.cases?.length) {
    if (!selectedWorkflowCaseId || !workflowRadarData.cases.some((c: any) => c.id === selectedWorkflowCaseId)) {
      selectedWorkflowCaseId = workflowRadarData.cases[0].id;
    }
    renderWorkflowGraphView();
  } else if (tab === 'STUDIO') {
    void getWorkflowStudio().mount();
  } else if (tab === 'COMPLETED') {
    void loadCompletedWorkflows(1);
  }
}

function openWorkflowBlueprintInStudio(bpIdOrCode: string): void {
  setWorkflowSubTab('STUDIO');
  void getWorkflowStudio().mount(bpIdOrCode);
}

function zoomWorkflowGraph(delta: number): void {
  workflowGraphZoom = delta === 0 ? 1.0 : Math.max(0.65, Math.min(1.6, Number((workflowGraphZoom + delta).toFixed(2))));
  const lbl = document.getElementById('wf-zoom-label');
  if (lbl) lbl.textContent = `${Math.round(workflowGraphZoom * 100)}%`;
  renderWorkflowGraphView();
}

function filterWorkflowByDept(dept: string): void {
  selectedWorkflowDeptFilter = selectedWorkflowDeptFilter === dept ? '' : dept;
  renderWorkflowRadarView();
}

function openWorkflowCaseGraph(caseId: string): void {
  selectedWorkflowCaseId = caseId;
  setWorkflowSubTab('GRAPH');
  renderWorkflowGraphView();
}

async function loadWorkflowRadar(): Promise<void> {
  if (!hasPerm('workflow_use')) return;
  try {
    await ensureWorkflowDirectory();
    workflowRadarData = await apiGet<any>('/api/workflow/radar');
    if (!selectedWorkflowCaseId && workflowRadarData?.cases?.length) {
      const bn = workflowRadarData.cases.find((c: any) => c.hasBottleneck);
      selectedWorkflowCaseId = (bn || workflowRadarData.cases[0]).id;
    }
    renderWorkflowRadarView();
    renderWorkflowMyAndBlueprints();
    renderDashboardWorkflowProgress();
    if (workflowSubTab === 'GRAPH') renderWorkflowGraphView();
    renderNavigation();
    document.querySelectorAll<HTMLElement>('[data-nav]').forEach((btn) => {
      const active = btn.getAttribute('data-nav') === currentTab;
      btn.style.background = active ? 'var(--content)' : 'transparent';
      btn.style.color = active ? 'var(--foreground)' : 'var(--muted-foreground)';
      btn.style.boxShadow = active ? 'inset 0 0 0 1px var(--border)' : 'none';
    });
  } catch (err: any) {
    showToast(err?.message || '워크플로우 조회 실패');
  }
}

function renderDashboardWorkflowProgress(): void {
  const card = document.getElementById('dash-wf-progress-card');
  const grid = document.getElementById('dash-wf-pipelines');
  const pager = document.getElementById('dash-wf-pagination');
  if (!card || !grid) return;
  if (!hasPerm('workflow_use') || !workflowRadarData) {
    card.classList.add('hidden');
    return;
  }
  const cases: any[] = workflowRadarData.cases || [];
  const kpis = workflowRadarData.kpis || {};
  const scope = workflowRadarData.visibilityScope === 'ADMIN_ALL' ? '전사 전체 · 관리자' : '내 참여 업무만 표시';
  const scopeEl = document.getElementById('dash-wf-scope-badge');
  if (scopeEl) {
    const archTxt = Number(kpis.archivedCompletedCount || 0) > 0 ? ` · 완료보관 ${kpis.archivedCompletedCount}건` : '';
    scopeEl.textContent = `${scope} (${cases.length}건 · 완료 1개월 노출${archTxt})`;
  }
  const pillsEl = document.getElementById('dash-wf-kpi-pills');
  if (pillsEl) {
    pillsEl.innerHTML = [
      `<span class="px-2 py-0.5 rounded bg-[var(--content)] border border-[var(--card-border)] tabular-nums">진행 ${kpis.activeCases || 0}</span>`,
      `<span class="px-2 py-0.5 rounded ${Number(kpis.bottleneckCases || 0) > 0 ? 'bg-[var(--error)]/15 text-[var(--error)] font-semibold' : 'bg-[var(--content)] text-[var(--muted-foreground)]'} tabular-nums">병목 ${kpis.bottleneckCases || 0}</span>`,
      `<span class="px-2 py-0.5 rounded bg-[var(--primary)]/12 text-[var(--primary)] font-semibold tabular-nums">내 결재 ${kpis.myPendingCount || 0}</span>`,
    ].join('');
  }
  card.classList.remove('hidden');
  if (cases.length === 0) {
    grid.innerHTML = `<div class="p-3 rounded-lg bg-[var(--content)] text-center text-[var(--muted-foreground)]">현재 계정이 참여 중인 진행·최근 1개월 내 완료 워크플로우가 없습니다.</div>`;
    if (pager) pager.innerHTML = '';
    return;
  }
  const sorted = [...cases].sort((a, b) => {
    const aDone = a.state === 'SUCCEEDED' || a.state === 'REJECTED' || a.state === 'CANCELLED' ? 1 : 0;
    const bDone = b.state === 'SUCCEEDED' || b.state === 'REJECTED' || b.state === 'CANCELLED' ? 1 : 0;
    if (aDone !== bDone) return aDone - bDone;
    return Number(Boolean(b.hasBottleneck)) - Number(Boolean(a.hasBottleneck));
  });
  const totalPages = Math.max(1, Math.ceil(sorted.length / DASH_WF_PAGE_SIZE));
  if (dashWfPage > totalPages) dashWfPage = totalPages;
  const pageSlice = sorted.slice((dashWfPage - 1) * DASH_WF_PAGE_SIZE, dashWfPage * DASH_WF_PAGE_SIZE);

  grid.innerHTML = pageSlice
    .map((c) => {
      const nodes: any[] = (c.nodes || []).slice(0, 6);
      const chain = nodes
        .map((n, i) => {
          const vs = String(n.visualState || n.state || 'WAITING');
          const dotCls =
            vs === 'COMPLETED' || vs === 'APPROVED'
              ? 'bg-[var(--success)] border-[var(--success)] text-[var(--foreground)]'
              : vs === 'BOTTLENECK' || vs === 'REJECTED'
                ? 'bg-[var(--error)] border-[var(--error)] dash-pulse-warn text-[var(--foreground)]'
                : vs === 'ACTIVE' || vs === 'PENDING'
                  ? 'bg-[var(--primary)] border-[var(--primary)] text-[var(--foreground)]'
                  : 'bg-[var(--card)] border-[var(--border)] text-[var(--muted-foreground)]';
          const shortTitle = escHtml(String(n.title || n.dept || '').slice(0, 12));
          const arrow = i < nodes.length - 1 ? `<span class="text-[var(--muted-foreground)] px-0.5">→</span>` : '';
          return `<div class="inline-flex items-center gap-1 px-2 py-1 rounded-md border ${vs === 'ACTIVE' || vs === 'PENDING' ? 'border-[var(--primary)]/50 bg-[var(--primary)]/10' : 'border-[var(--card-border)] bg-[var(--content)]'} whitespace-nowrap" title="${escHtml(n.dept || '')} · ${escHtml(n.assigneeName || '미지정')} (${escHtml(vs)})">
            <span class="w-2 h-2 rounded-full border ${dotCls} shrink-0"></span>
            <span class="text-[11px] font-medium">${shortTitle}</span>
          </div>${arrow}`;
        })
        .join('');
      return `<div onclick="openEcoWorkflowGraph('${escHtml(c.id)}')" class="p-2.5 rounded-lg bg-[var(--content)]/60 border border-[var(--card-border)] hover:border-[var(--primary)] cursor-pointer transition-colors space-y-1.5">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <div class="flex items-center gap-2 min-w-0">
            <span class="font-mono font-semibold text-[var(--primary)] shrink-0">${escHtml(c.caseNo)}</span>
            <span class="font-medium truncate">${escHtml(c.title)}</span>
          </div>
          <div class="flex items-center gap-1.5 shrink-0 text-[11px]">
            ${c.hasBottleneck ? `<span class="px-1.5 py-0.5 rounded bg-[var(--error)]/15 text-[var(--error)] font-semibold">병목 ${c.maxBottleneckScore || 0}점</span>` : ''}
            <span class="px-1.5 py-0.5 rounded bg-[var(--card)] border border-[var(--border)]">${escHtml(c.state)}</span>
          </div>
        </div>
        <div class="flex items-center gap-1 overflow-x-auto pb-0.5">${chain}</div>
      </div>`;
    })
    .join('');

  if (pager) {
    pager.innerHTML = renderTechMentorPagination(dashWfPage, totalPages, sorted.length, DASH_WF_PAGE_SIZE, 'setDashWfPage');
  }
}

async function loadCompletedWorkflows(page = 1): Promise<void> {
  if (!hasPerm('workflow_use')) return;
  completedWfPage = Math.max(1, page);
  const q = (document.getElementById('wf-comp-q') as HTMLInputElement | null)?.value.trim() || '';
  const archiveScope = (document.getElementById('wf-comp-archive') as HTMLSelectElement | null)?.value || 'ALL';
  const status = (document.getElementById('wf-comp-status') as HTMLSelectElement | null)?.value || 'ALL';
  const dateFrom = (document.getElementById('wf-comp-from') as HTMLInputElement | null)?.value || '';
  const dateTo = (document.getElementById('wf-comp-to') as HTMLInputElement | null)?.value || '';

  const qs = new URLSearchParams({
    q,
    archiveScope,
    status,
    dateFrom,
    dateTo,
    page: String(completedWfPage),
    pageSize: '8',
  });
  try {
    const res = await apiGet<any>(`/api/workflow/completed?${qs.toString()}`);
    cachedCompletedWfItems = res.items || [];
    const scopeEl = document.getElementById('wf-comp-scope-badge');
    if (scopeEl) {
      scopeEl.textContent = res.isAdmin
        ? '관리자 전사 완료 보관함 (수정·삭제 권한)'
        : '내 참여 완료 보관함 (열람 전용)';
    }
    const sumEl = document.getElementById('wf-comp-summary-badge');
    if (sumEl) {
      sumEl.textContent = `검색 ${res.total || 0}건 (1개월 초과 ${res.over1MonthCount || 0}건 · 최근 1개월 ${res.recent1MonthCount || 0}건)`;
    }
    const tbody = document.getElementById('wf-comp-tbody');
    if (tbody) {
      tbody.innerHTML =
        cachedCompletedWfItems.length === 0
          ? `<tr><td colspan="5" class="py-8 text-center text-[var(--muted-foreground)]">조건에 해당하는 완료된 워크플로우가 없습니다.</td></tr>`
          : cachedCompletedWfItems
              .map((c) => {
                const compDay = String(c.completedAt || c.updatedAt || '').slice(0, 10) || '-';
                const nodesTxt = (c.nodes || [])
                  .slice(0, 4)
                  .map((n: any) => `${n.title}(${n.assigneeName || '미배정'})`)
                  .join(' → ');
                const archBadge = c.isArchivedOver1Month
                  ? `<span class="px-1.5 py-0.5 rounded bg-[var(--content)] border border-[var(--card-border)] text-[10px] text-[var(--muted-foreground)]">1개월 초과 이관</span>`
                  : `<span class="px-1.5 py-0.5 rounded bg-[var(--success)]/15 text-[var(--success)] text-[10px]">최근 1개월</span>`;
                const stateCls =
                  c.state === 'SUCCEEDED'
                    ? 'bg-[var(--success)]/15 text-[var(--success)]'
                    : c.state === 'REJECTED'
                      ? 'bg-[var(--error)]/15 text-[var(--error)]'
                      : 'bg-[var(--warning)]/15 text-[var(--warning)]';
                const adminBtns = res.isAdmin
                  ? `<button type="button" onclick="openCompletedWorkflowModal('${escHtml(c.id)}', true)" class="btn-secondary h-6 px-2 rounded text-[10px]">수정</button><button type="button" onclick="deleteCompletedWorkflowRow('${escHtml(c.id)}', '${escHtml(c.caseNo)}')" class="btn-secondary h-6 px-2 rounded text-[10px] text-[var(--error)]">삭제</button>`
                  : '';
                return `<tr class="hover:bg-[var(--content)]/50">
                  <td class="py-2.5 px-3 whitespace-nowrap"><div class="font-mono font-semibold text-[var(--primary)]">${escHtml(c.caseNo)}</div><div class="text-[10px] text-[var(--muted-foreground)] tabular-nums">${escHtml(compDay)}</div></td>
                  <td class="py-2.5 px-3"><div class="font-medium">${escHtml(c.title)}</div><div class="text-[10px] text-[var(--muted-foreground)]">${escHtml(c.blueprintCode)} · 기안 ${escHtml(c.authorName || '-')} · v${c.version || 1}</div></td>
                  <td class="py-2.5 px-3 max-w-xs truncate text-[11px] text-[var(--muted-foreground)]" title="${escHtml(nodesTxt)}">${escHtml(nodesTxt || '-')}</td>
                  <td class="py-2.5 px-3"><div class="flex flex-wrap items-center gap-1"><span class="px-1.5 py-0.5 rounded text-[10px] font-semibold ${stateCls}">${escHtml(c.state)}</span>${archBadge}</div>${c.archiveNote ? `<div class="text-[10px] text-[var(--muted-foreground)] mt-0.5 truncate max-w-[200px]">${escHtml(c.archiveNote)}</div>` : ''}</td>
                  <td class="py-2.5 px-3 text-right whitespace-nowrap"><div class="table-action-group"><button type="button" onclick="openCompletedWorkflowModal('${escHtml(c.id)}', false)" class="btn-secondary h-6 px-2 rounded text-[10px]">열람</button>${adminBtns}</div></td>
                </tr>`;
              })
              .join('');
    }
    const pager = document.getElementById('wf-comp-pagination');
    if (pager) {
      pager.innerHTML = renderTechMentorPagination(res.page || 1, res.totalPages || 1, res.total || 0, res.pageSize || 8, 'loadCompletedWorkflows');
    }
  } catch (err: any) {
    showToast(err?.message || '완료된 워크플로우 조회 실패');
  }
}

function closeCompletedWorkflowModal(): void {
  editingCompletedCaseId = '';
  document.getElementById('wf-completed-modal')?.classList.add('hidden');
}

function openCompletedWorkflowModal(caseId: string, editMode = false): void {
  const c = cachedCompletedWfItems.find((x) => x.id === caseId);
  if (!c) return;
  editingCompletedCaseId = c.id;
  const modal = document.getElementById('wf-completed-modal');
  const titleEl = document.getElementById('wf-comp-modal-title');
  const metaEl = document.getElementById('wf-comp-modal-meta');
  const bodyEl = document.getElementById('wf-comp-modal-body');
  const editSec = document.getElementById('wf-comp-edit-section');
  if (!modal || !bodyEl) return;

  if (titleEl) titleEl.textContent = `[${c.caseNo}] ${c.title}`;
  if (metaEl) metaEl.textContent = `${c.blueprintCode} · 기안자 ${c.authorName || '-'} · 완료 ${String(c.completedAt || '').slice(0, 16).replace('T', ' ')} · ${c.state}`;

  const stepsHtml = (c.nodes || [])
    .map(
      (n: any) => `<div class="p-2 rounded-lg bg-[var(--content)] border border-[var(--card-border)] flex items-center justify-between gap-2">
        <div><span class="font-medium">${escHtml(n.title)}</span> <span class="text-[var(--muted-foreground)]">(${escHtml(n.dept || '')} · ${escHtml(n.assigneeName || '미배정')})</span></div>
        <span class="px-1.5 py-0.5 rounded bg-[var(--card)] border border-[var(--card-border)] text-[10px]">${escHtml(n.state)}</span>
      </div>`
    )
    .join('');
  const eventsHtml = (c.events || [])
    .slice(-8)
    .map(
      (e: any) => `<div class="text-[11px] flex items-center justify-between gap-2 py-1 border-b border-[var(--card-border)]/60">
        <span><strong>${escHtml(e.actorName || '-')}</strong> · ${escHtml(e.action)} ${e.comment ? `— ${escHtml(e.comment)}` : ''}</span>
        <span class="text-[10px] text-[var(--muted-foreground)] tabular-nums">${escHtml(String(e.createdAt || '').slice(0, 16).replace('T', ' '))}</span>
      </div>`
    )
    .join('');

  bodyEl.innerHTML = `
    <div class="p-3 rounded-xl bg-[var(--content)] border border-[var(--card-border)] space-y-1">
      <div class="text-[11px] text-[var(--muted-foreground)]">기안 내용 · 보관 메모</div>
      <div class="whitespace-pre-wrap">${escHtml(c.body || '기록된 본문이 없습니다.')}</div>
      ${c.archiveNote ? `<div class="pt-1 text-[11px] text-[var(--primary)]">보관 메모: ${escHtml(c.archiveNote)}</div>` : ''}
    </div>
    <div class="space-y-1.5"><div class="font-semibold">결재 단계 이력</div>${stepsHtml}</div>
    <div class="space-y-1"><div class="font-semibold">감사 타임라인</div>${eventsHtml || '<div class="text-[var(--muted-foreground)]">이력이 없습니다.</div>'}</div>
  `;

  const canEdit = Boolean(isCurrentUserAdmin);
  if (editSec) {
    editSec.classList.toggle('hidden', !canEdit);
    if (canEdit) {
      const tIn = document.getElementById('wf-comp-edit-title') as HTMLInputElement | null;
      const sIn = document.getElementById('wf-comp-edit-state') as HTMLSelectElement | null;
      const pIn = document.getElementById('wf-comp-edit-priority') as HTMLSelectElement | null;
      const nIn = document.getElementById('wf-comp-edit-note') as HTMLInputElement | null;
      const bIn = document.getElementById('wf-comp-edit-body') as HTMLTextAreaElement | null;
      const delBtn = document.getElementById('wf-comp-edit-delete-btn');
      if (tIn) tIn.value = c.title || '';
      if (sIn) sIn.value = c.state || 'SUCCEEDED';
      if (pIn) pIn.value = c.priority || 'NORMAL';
      if (nIn) nIn.value = c.archiveNote || '';
      if (bIn) bIn.value = c.body || '';
      if (delBtn) delBtn.onclick = () => void deleteCompletedWorkflowRow(c.id, c.caseNo);
      if (editMode && tIn) setTimeout(() => tIn.focus(), 50);
    }
  }
  modal.classList.remove('hidden');
}

async function saveCompletedWorkflowEdit(): Promise<void> {
  if (!editingCompletedCaseId) return;
  try {
    await apiPut(`/api/workflow/completed/${encodeURIComponent(editingCompletedCaseId)}`, {
      title: (document.getElementById('wf-comp-edit-title') as HTMLInputElement | null)?.value.trim() || '',
      state: (document.getElementById('wf-comp-edit-state') as HTMLSelectElement | null)?.value || 'SUCCEEDED',
      priority: (document.getElementById('wf-comp-edit-priority') as HTMLSelectElement | null)?.value || 'NORMAL',
      archiveNote: (document.getElementById('wf-comp-edit-note') as HTMLInputElement | null)?.value.trim() || '',
      body: (document.getElementById('wf-comp-edit-body') as HTMLTextAreaElement | null)?.value || '',
    });
    closeCompletedWorkflowModal();
    await loadCompletedWorkflows(completedWfPage);
    await loadWorkflowRadar();
    showToast('완료된 워크플로우 내용을 수정했습니다.');
  } catch (err: any) {
    showToast(err?.message || '완료 워크플로우 수정 실패');
  }
}

async function deleteCompletedWorkflowRow(caseId: string, caseNo: string): Promise<void> {
  if (!confirm(`[${caseNo}] 완료된 워크플로우 이력을 삭제하시겠습니까?`)) return;
  try {
    await apiDelete(`/api/workflow/completed/${encodeURIComponent(caseId)}`);
    closeCompletedWorkflowModal();
    await loadCompletedWorkflows(completedWfPage);
    await loadWorkflowRadar();
    showToast(`[${caseNo}] 완료 워크플로우가 삭제되었습니다.`);
  } catch (err: any) {
    showToast(err?.message || '완료 워크플로우 삭제 실패');
  }
}

function renderWorkflowRadarView(): void {
  if (!workflowRadarData) return;
  const kpis = workflowRadarData.kpis || {};
  const activeEl = document.getElementById('wf-kpi-active');
  if (activeEl) activeEl.textContent = `${kpis.activeCases || 0}건`;
  const totalEl = document.getElementById('wf-kpi-total-sub');
  if (totalEl) totalEl.textContent = `전체 ${kpis.totalCases || 0}건 등록`;
  const bnEl = document.getElementById('wf-kpi-bottleneck');
  if (bnEl) bnEl.textContent = `${kpis.bottleneckCases || 0}건`;
  const leadEl = document.getElementById('wf-kpi-lead');
  if (leadEl) leadEl.textContent = `${kpis.avgLeadHours || 0}h`;
  const slaEl = document.getElementById('wf-kpi-sla');
  if (slaEl) slaEl.textContent = `${kpis.slaCompliancePct ?? 100}%`;
  const myPEl = document.getElementById('wf-kpi-mypending');
  if (myPEl) myPEl.textContent = `내 결재 대기 ${kpis.myPendingCount || 0}건`;

  const deptWrap = document.getElementById('wf-dept-ranking');
  if (deptWrap) {
    const depts: any[] = workflowRadarData.deptRanking || [];
    deptWrap.innerHTML =
      depts.length === 0
        ? `<div class="text-[var(--muted-foreground)] py-4 text-center">집계된 부서 태스크가 없습니다.</div>`
        : depts
            .map((d) => {
              const on = selectedWorkflowDeptFilter === d.dept;
              const isBn = d.bottleneckCount > 0;
              return `<button type="button" onclick="filterWorkflowByDept('${escHtml(d.dept)}')" class="w-full text-left p-2.5 rounded-lg border transition-colors ${
                on ? 'bg-[var(--primary)]/12 border-[var(--primary)]' : 'bg-[var(--content)]/60 border-[var(--card-border)] hover:border-[var(--border)]'
              }">
                <div class="flex items-center justify-between gap-2">
                  <span class="font-semibold">${escHtml(d.dept)}</span>
                  <div class="flex items-center gap-1.5 tabular-nums">
                    ${isBn ? `<span class="px-1.5 py-0.5 rounded bg-[var(--error)]/15 text-[var(--error)] font-semibold">병목 ${d.bottleneckCount}건</span>` : ''}
                    <span class="px-1.5 py-0.5 rounded bg-[var(--card)] border border-[var(--border)] text-[var(--muted-foreground)]">대기 ${d.pendingCount}건</span>
                  </div>
                </div>
                <div class="text-[11px] text-[var(--muted-foreground)] mt-1 flex justify-between tabular-nums">
                  <span>평균 처리 ${d.avgHours}h</span>
                  <span class="${d.overdueHours > 0 ? 'text-[var(--error)] font-medium' : ''}">${d.overdueHours > 0 ? `SLA 초과 +${d.overdueHours}h` : 'SLA 정상'}</span>
                </div>
              </button>`;
            })
            .join('');
  }

  const filterVal = (document.getElementById('wf-case-filter') as HTMLSelectElement | null)?.value || 'ALL';
  const cases: WorkflowCaseDetail[] = workflowRadarData.cases || [];
  const filtered = cases.filter((c: any) => {
    if (selectedWorkflowDeptFilter && !c.nodes.some((n: any) => n.dept === selectedWorkflowDeptFilter && n.state !== 'APPROVED' && n.state !== 'REFERENCE')) {
      return false;
    }
    if (filterVal === 'BOTTLENECK') return c.hasBottleneck;
    if (filterVal === 'ACTIVE') return c.state === 'ACTIVE' || c.state === 'REWORK';
    if (filterVal === 'TECHMENTOR') return c.externalSource === 'TECHMENTOR';
    if (filterVal === 'SUCCEEDED') return c.state === 'SUCCEEDED';
    return true;
  });

  const listWrap = document.getElementById('wf-case-list');
  if (listWrap) {
    listWrap.innerHTML =
      filtered.length === 0
        ? `<div class="p-6 text-center text-[var(--muted-foreground)]">조건에 일치하는 워크플로우 케이스가 없습니다.</div>`
        : filtered
            .map((c: any) => {
              const stateBadge =
                c.state === 'SUCCEEDED'
                  ? `<span class="px-2 py-0.5 rounded bg-[var(--success)]/15 text-[var(--success)] font-medium">완료</span>`
                  : c.state === 'REWORK'
                    ? `<span class="px-2 py-0.5 rounded bg-[var(--warning)]/15 text-[var(--warning)] font-medium">반려 · 재작업</span>`
                    : `<span class="px-2 py-0.5 rounded bg-[var(--primary)]/15 text-[var(--primary)] font-medium">진행 중</span>`;
              const bnSummary = c.hasBottleneck
                ? `<span class="px-2 py-0.5 rounded bg-[var(--error)]/15 text-[var(--error)] font-semibold">병목: ${c.bottleneckNodes.map((b: any) => `${b.dept}(${b.title})`).join(', ')}</span>`
                : `<span class="text-[var(--muted-foreground)]">진행률 ${c.progressPct}% (${c.doneCount}/${c.totalNodesCount})</span>`;
              return `<button type="button" onclick="openWorkflowCaseGraph('${escHtml(c.id)}')" class="w-full text-left p-3 rounded-lg bg-[var(--content)]/60 border border-[var(--card-border)] hover:border-[var(--primary)]/60 space-y-1.5 transition-colors">
                <div class="flex flex-wrap items-center justify-between gap-2">
                  <div class="flex items-center gap-1.5 min-w-0">
                    <span class="px-1.5 py-0.5 rounded bg-[var(--card)] border border-[var(--border)] font-mono text-[11px] shrink-0">${escHtml(c.blueprintCode)}</span>
                    ${c.externalSource === 'TECHMENTOR' ? `<span class="px-1.5 py-0.5 rounded bg-[var(--warning)]/15 text-[var(--warning)] text-[11px] font-medium shrink-0">TechMentor</span>` : ''}
                    <span class="font-semibold truncate">${escHtml(c.title)}</span>
                  </div>
                  ${stateBadge}
                </div>
                <div class="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                  <span class="text-[var(--muted-foreground)] tabular-nums">${escHtml(c.caseNo)} · Cycle #${c.cycle} · ${c.totalAgeHours}h 경과</span>
                  ${bnSummary}
                </div>
                <div class="h-1.5 rounded-full bg-[var(--card)] overflow-hidden"><div class="h-full rounded-full" style="width:${c.progressPct}%; background:${c.hasBottleneck ? 'var(--error)' : 'var(--primary)'}"></div></div>
              </button>`;
            })
            .join('');
  }
}

function renderWorkflowGraphView(): void {
  if (!workflowRadarData) return;
  const cases: WorkflowCaseDetail[] = workflowRadarData.cases || [];
  const selEl = document.getElementById('wf-graph-case-select') as HTMLSelectElement | null;
  if (selEl) {
    selEl.innerHTML = cases
      .map((c) => `<option value="${escHtml(c.id)}" ${c.id === selectedWorkflowCaseId ? 'selected' : ''}>[${escHtml(c.caseNo)}] ${escHtml(c.title)}</option>`)
      .join('');
  }
  const detail = cases.find((c) => c.id === selectedWorkflowCaseId) || cases[0];
  const stageEl = document.getElementById('wf-dag-stage');
  if (!detail || !stageEl) return;
  selectedWorkflowCaseId = detail.id;

  const badgesEl = document.getElementById('wf-graph-badges');
  if (badgesEl) {
    badgesEl.innerHTML = [
      `<span class="px-2 py-0.5 rounded bg-[var(--content)] border border-[var(--border)] tabular-nums">Cycle #${detail.cycle}</span>`,
      `<span class="px-2 py-0.5 rounded bg-[var(--content)] border border-[var(--border)]">${escHtml(detail.state)}</span>`,
      detail.externalSource === 'TECHMENTOR' ? `<span class="px-2 py-0.5 rounded bg-[var(--warning)]/15 text-[var(--warning)] font-medium">TechMentor 연계 (${escHtml(detail.externalCaseId)})</span>` : '',
      (detail as any).hasBottleneck ? `<span class="px-2 py-0.5 rounded bg-[var(--error)]/15 text-[var(--error)] font-semibold">병목 ${(detail as any).bottleneckNodes.length}건 감지</span>` : ''
    ]
      .filter(Boolean)
      .join('');
  }
  const resubBtn = document.getElementById('wf-btn-resubmit');
  resubBtn?.classList.toggle('hidden', detail.state !== 'REWORK');

  const metaEl = document.getElementById('wf-graph-meta');
  if (metaEl) {
    const hashShort = detail.manifestHash ? `${detail.manifestHash.slice(0, 12)}…` : '-';
    metaEl.innerHTML = `
      <span>▸ ${escHtml((detail as any).body || '설명 없음')}</span>
      <span class="tabular-nums shrink-0">진행 ${(detail as any).doneCount}/${(detail as any).totalNodesCount} (${(detail as any).progressPct}%) · Hash ${escHtml(hashShort)}</span>`;
  }
  const activeTaskId = activeKpiDrawer?.startsWith('WF_NODE:') ? activeKpiDrawer.split(':')[2] || '' : '';
  stageEl.innerHTML = renderWorkflowDagSvg(detail, workflowGraphZoom, activeTaskId);
}

function renderWorkflowMyAndBlueprints(): void {
  if (!workflowRadarData) return;
  const tasks: any[] = workflowRadarData.myTasks || [];
  const cntBadge = document.getElementById('wf-my-count-badge');
  if (cntBadge) cntBadge.textContent = `${tasks.length}건`;

  const tbody = document.getElementById('wf-my-tasks-tbody');
  if (tbody) {
    tbody.innerHTML =
      tasks.length === 0
        ? `<tr><td colspan="5" class="py-6 text-center text-[var(--muted-foreground)]">현재 대기 중인 결재·검토 태스크가 없습니다.</td></tr>`
        : tasks
            .map(
              (t) => `<tr onclick="openWorkflowNodeDrawer('${escHtml(t.caseId)}', '${escHtml(t.taskId)}')" class="hover:bg-[var(--content)]/60 cursor-pointer">
                <td class="py-2.5 px-3"><div class="font-medium">${escHtml(t.caseTitle)}</div><div class="text-[11px] text-[var(--muted-foreground)] tabular-nums">${escHtml(t.caseNo)} · Cycle #${t.cycle}</div></td>
                <td class="py-2.5 px-3 whitespace-nowrap"><span class="font-medium">${escHtml(t.title)}</span> <span class="text-[11px] text-[var(--muted-foreground)]">[${t.systemOwner === 'TECHMENTOR' ? 'TechMentor' : '절세ERP'}]</span></td>
                <td class="py-2.5 px-3 whitespace-nowrap">${escHtml(t.dept)} · ${escHtml(t.assigneeName)}</td>
                <td class="py-2.5 px-3 whitespace-nowrap">${t.visualState === 'BOTTLENECK' ? `<span class="px-2 py-0.5 rounded bg-[var(--error)]/15 text-[var(--error)] font-semibold">병목 +${t.overdueHours}h</span>` : `<span class="px-2 py-0.5 rounded bg-[var(--primary)]/15 text-[var(--primary)] font-medium">${escHtml(t.state)}</span>`}</td>
                <td class="py-2.5 px-3 text-right whitespace-nowrap"><button type="button" onclick="event.stopPropagation(); openWorkflowNodeDrawer('${escHtml(t.caseId)}', '${escHtml(t.taskId)}')" class="btn-secondary h-7 px-2.5 rounded font-medium">검토·결재 ›</button></td>
              </tr>`
            )
            .join('');
  }

  const bps: any[] = workflowRadarData.blueprints || [];
  const bpBadge = document.getElementById('wf-bp-count-badge');
  if (bpBadge) bpBadge.textContent = `${bps.length}종`;
  const bpTbody = document.getElementById('wf-blueprints-tbody');
  if (bpTbody) {
    bpTbody.innerHTML = bps
      .map(
        (b) => `<tr class="hover:bg-[var(--content)]/60">
          <td class="py-2.5 px-3 font-mono font-semibold whitespace-nowrap">${escHtml(b.code)}</td>
          <td class="py-2.5 px-3"><div class="font-medium">${escHtml(b.name)}</div><div class="text-[11px] text-[var(--muted-foreground)]">${escHtml(b.description)}</div></td>
          <td class="py-2.5 px-3 tabular-nums whitespace-nowrap">${(b.definition?.nodes || []).length}노드</td>
          <td class="py-2.5 px-3 whitespace-nowrap"><span class="px-2 py-0.5 rounded bg-[var(--success)]/15 text-[var(--success)] font-medium">v${b.version} · ${escHtml(b.state)}</span></td>
          <td class="py-2.5 px-3 text-right whitespace-nowrap space-x-1">
            <button type="button" onclick="openWorkflowBlueprintInStudio('${escHtml(b.id)}')" class="btn-secondary h-7 px-2.5 rounded font-medium">스튜디오 편집</button>
            <button type="button" onclick="openCreateWorkflowCaseModal('${escHtml(b.code)}')" class="btn-secondary h-7 px-2.5 rounded font-medium">기안</button>
          </td>
        </tr>`
      )
      .join('');
  }
}

function openWorkflowNodeDrawer(caseId: string, taskId: string): void {
  selectedWorkflowCaseId = caseId;
  void ensureWorkflowDirectory().then(() => {
    if (activeKpiDrawer?.startsWith('WF_NODE:')) renderKpiDrawerContent(activeKpiDrawer);
  });
  openKpiDrawer(`WF_NODE:${caseId}:${taskId}`);
  if (workflowSubTab === 'GRAPH') renderWorkflowGraphView();
}

function renderWorkflowNodeDrawerContent(caseId: string, taskId: string): string {
  const titleEl = document.getElementById('drawer-title')!;
  const subEl = document.getElementById('drawer-subtitle')!;
  document.getElementById('drawer-period-badge')!.textContent = '워크플로우 노드 상세 · 프로세스 변경';
  const detail: any = (workflowRadarData?.cases || []).find((c: any) => c.id === caseId);
  if (!detail) {
    titleEl.textContent = '워크플로우 상세';
    subEl.textContent = '';
    return `<div class="p-4 text-[var(--muted-foreground)]">케이스 정보를 불러오는 중입니다.</div>`;
  }
  const node: WorkflowNodeItem | undefined = (detail.nodes || []).find((n: WorkflowNodeItem) => n.taskId === taskId) || detail.nodes?.[0];
  if (!node) return '';

  titleEl.textContent = `${node.title} (${node.dept})`;
  subEl.textContent = `${detail.caseNo} · ${detail.blueprintCode} · Cycle #${detail.cycle}`;

  const canAct = node.state === 'PENDING' || node.state === 'ON_HOLD';
  const caseMutable = detail.state === 'ACTIVE' || detail.state === 'REWORK';
  const isAdminUser = isCurrentUserAdmin;
  const reqDocs: string[] = detail.requiredDocuments || [];
  const factsEntries = Object.entries(detail.facts || {});

  const dirOpts = workflowDirectory
    .map(
      (u) =>
        `<option value="${u.id}" ${node.assigneeId === u.id ? 'selected' : ''}>${escHtml(u.name)} (${escHtml(u.role)})</option>`
    )
    .join('');

  const returnTargets = (detail.nodes || []).filter(
    (n: WorkflowNodeItem) => n.nodeType !== 'CC' && n.key !== node.key
  );
  const returnOpts = returnTargets
    .map((n: WorkflowNodeItem) => `<option value="${escHtml(n.key)}">${escHtml(n.title)} (${escHtml(n.state)})</option>`)
    .join('');

  return `
    <div class="p-4 rounded-xl bg-[var(--content)] border border-[var(--card-border)] flex items-center justify-between gap-3">
      <div>
        <div class="text-[var(--muted-foreground)]">${node.systemOwner === 'TECHMENTOR' ? 'TechMentor PLM 노드' : '절세미인 ERP 노드'} · ${escHtml(node.nodeType)}</div>
        <div class="text-base font-semibold mt-0.5">${escHtml(node.assigneeName)} <span class="text-xs font-normal text-[var(--muted-foreground)]">(${escHtml(node.role)})</span></div>
      </div>
      <span class="px-2.5 py-1 rounded-md text-xs font-semibold bg-[var(--card)] border border-[var(--border)]" style="color:${
        node.visualState === 'BOTTLENECK' ? 'var(--error)' : node.visualState === 'DONE' ? 'var(--success)' : 'var(--primary)'
      }">${escHtml(node.state)}</span>
    </div>

    <div class="rounded-xl border border-[var(--card-border)] divide-y divide-[var(--card-border)] text-xs">
      <div class="px-3.5 py-2 flex justify-between"><span class="text-[var(--muted-foreground)]">경과 / 기준 SLA</span><span class="tabular-nums font-medium">${node.elapsedHours}h / ${node.slaHours}h ${node.overdueHours > 0 ? `(<span class="text-[var(--error)]">+${node.overdueHours}h 초과</span>)` : ''}</span></div>
      <div class="px-3.5 py-2 flex justify-between"><span class="text-[var(--muted-foreground)]">병목 진단 점수</span><span class="tabular-nums font-semibold ${node.bottleneckScore >= 30 ? 'text-[var(--error)]' : 'text-[var(--success)]'}">${node.bottleneckScore}점 ${node.bottleneckReasons.length ? `(${node.bottleneckReasons.join(', ')})` : '(정상)'}</span></div>
      ${node.holdReason ? `<div class="px-3.5 py-2 text-[var(--warning)]">사유: ${escHtml(node.holdReason)}</div>` : ''}
    </div>

    ${
      canAct
        ? `<div class="p-3.5 rounded-xl bg-[var(--content)]/60 border border-[var(--card-border)] space-y-2.5 text-xs">
            <div class="font-semibold">결재 · 병목 해소 액션</div>
            <input id="wf-drawer-comment" type="text" placeholder="검토 의견, 보류/반려 사유 또는 독촉 메시지 입력" class="w-full px-3 py-1.5 rounded-lg bg-[var(--card)] border border-[var(--border)]" />
            <div class="flex flex-wrap gap-1.5">
              <button type="button" onclick="executeWorkflowTaskAction('${escHtml(detail.id)}', '${escHtml(node.taskId)}', 'APPROVE', ${node.version})" class="btn-primary h-8 px-3 rounded-lg font-medium">승인</button>
              ${node.state === 'PENDING' ? `<button type="button" onclick="executeWorkflowTaskAction('${escHtml(detail.id)}', '${escHtml(node.taskId)}', 'HOLD', ${node.version})" class="btn-secondary h-8 px-3 rounded-lg font-medium">보류</button>` : `<button type="button" onclick="executeWorkflowTaskAction('${escHtml(detail.id)}', '${escHtml(node.taskId)}', 'RESUME', ${node.version})" class="btn-secondary h-8 px-3 rounded-lg font-medium">재개</button>`}
              <button type="button" onclick="executeWorkflowTaskAction('${escHtml(detail.id)}', '${escHtml(node.taskId)}', 'NUDGE', ${node.version})" class="btn-secondary h-8 px-3 rounded-lg font-medium">독촉 알림</button>
              <button type="button" onclick="executeWorkflowTaskAction('${escHtml(detail.id)}', '${escHtml(node.taskId)}', 'REJECT', ${node.version})" class="btn-secondary h-8 px-3 rounded-lg font-medium text-[var(--error)]">반려(REWORK)</button>
            </div>
          </div>`
        : ''
    }

    ${
      caseMutable
        ? `<div class="p-3.5 rounded-xl bg-[var(--card)] border border-[var(--card-border)] space-y-3 text-xs">
            <div class="font-semibold">진행 중 프로세스 동적 변경 (회송 · 담당자 · 노드 추가/삭제)</div>
            ${
              isAdminUser && dirOpts
                ? `<div class="space-y-1.5">
                    <div class="text-[11px] text-[var(--muted-foreground)]">1) 현재 단계 담당자 지정/변경</div>
                    <div class="flex gap-1.5">
                      <select id="wf-drawer-reassign-user" class="flex-1 px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]">${dirOpts}</select>
                      <button type="button" onclick="executeWorkflowReassign('${escHtml(detail.id)}', '${escHtml(node.taskId)}', ${node.version})" class="btn-secondary h-8 px-3 rounded-lg font-medium shrink-0">담당자 변경</button>
                    </div>
                  </div>`
                : ''
            }
            ${
              returnTargets.length > 0
                ? `<div class="space-y-1.5 pt-2 border-t border-[var(--card-border)]">
                    <div class="text-[11px] text-[var(--muted-foreground)]">2) 특정 선행 단계로 회송 (이후 노드 WAITING 초기화)</div>
                    <div class="flex gap-1.5">
                      <select id="wf-drawer-return-target" class="flex-1 px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]">${returnOpts}</select>
                      <button type="button" onclick="executeWorkflowReturnToNode('${escHtml(detail.id)}', ${detail.version})" class="btn-secondary h-8 px-3 rounded-lg font-medium text-[var(--warning)] shrink-0">선행 회송</button>
                    </div>
                    <input id="wf-drawer-return-reason" type="text" placeholder="회송 사유 입력 (선택)" class="w-full px-2.5 py-1 rounded-lg bg-[var(--content)] border border-[var(--border)]" />
                  </div>`
                : ''
            }
            ${
              isAdminUser
                ? `<div class="space-y-1.5 pt-2 border-t border-[var(--card-border)]">
                    <div class="text-[11px] text-[var(--muted-foreground)]">3) 기준 노드('${escHtml(node.title)}') 주변에 새 단계 삽입</div>
                    <div class="grid grid-cols-2 gap-1.5">
                      <select id="wf-drawer-ins-place" class="px-2 py-1 rounded-lg bg-[var(--content)] border border-[var(--border)]">
                        <option value="AFTER">다음 단계(AFTER)</option>
                        <option value="BEFORE">이전 단계(BEFORE)</option>
                        <option value="PARALLEL">병렬 단계(PARALLEL)</option>
                      </select>
                      <select id="wf-drawer-ins-type" class="px-2 py-1 rounded-lg bg-[var(--content)] border border-[var(--border)]">
                        <option value="REVIEW">검토 (REVIEW)</option>
                        <option value="APPROVE">승인 (APPROVE)</option>
                        <option value="CONSENSUS">합의 (CONSENSUS)</option>
                        <option value="CC">참조 (CC)</option>
                      </select>
                    </div>
                    <div class="grid grid-cols-2 gap-1.5">
                      <input id="wf-drawer-ins-title" type="text" placeholder="추가 단계명 (예: 세무 검토)" class="px-2.5 py-1 rounded-lg bg-[var(--content)] border border-[var(--border)]" />
                      <select id="wf-drawer-ins-user" class="px-2 py-1 rounded-lg bg-[var(--content)] border border-[var(--border)]"><option value="">부서 자동배정</option>${dirOpts}</select>
                    </div>
                    <div class="flex items-center justify-between gap-2">
                      <button type="button" onclick="executeWorkflowInsertNode('${escHtml(detail.id)}', '${escHtml(node.key)}')" class="btn-primary h-7 px-3 rounded-lg font-medium">+ 단계 삽입</button>
                      ${
                        node.state !== 'APPROVED'
                          ? `<button type="button" onclick="executeWorkflowRemoveNode('${escHtml(detail.id)}', '${escHtml(node.taskId)}')" class="btn-secondary h-7 px-2.5 rounded-lg font-medium text-[var(--error)]">현재 단계 제외/삭제</button>`
                          : ''
                      }
                    </div>
                  </div>`
                : ''
            }
          </div>`
        : ''
    }

    ${
      factsEntries.length > 0
        ? `<div class="space-y-1.5 text-xs"><div class="font-semibold">연계 데이터 · 영향 지표</div><div class="rounded-xl border border-[var(--card-border)] divide-y divide-[var(--card-border)]">${factsEntries
            .map(([k, v]) => `<div class="px-3 py-1.5 flex justify-between gap-2"><span class="text-[var(--muted-foreground)]">${escHtml(k)}</span><span class="tabular-nums font-medium text-right">${escHtml(typeof v === 'object' ? JSON.stringify(v) : String(v))}</span></div>`)
            .join('')}</div></div>`
        : ''
    }

    ${
      reqDocs.length > 0
        ? `<div class="space-y-1.5 text-xs"><div class="font-semibold">필수 증빙 서류 (${reqDocs.length}종)</div><div class="p-3 rounded-xl bg-[var(--content)]/60 border border-[var(--card-border)] space-y-1 text-[var(--muted-foreground)]">${reqDocs.map((d) => `<div>• ${escHtml(d)}</div>`).join('')}</div></div>`
        : ''
    }

    <div class="space-y-1.5 text-xs">
      <div class="font-semibold">감사 이력 (${(detail.events || []).length}건)</div>
      <div class="rounded-xl border border-[var(--card-border)] divide-y divide-[var(--card-border)] max-h-48 overflow-y-auto">
        ${(detail.events || [])
          .map((ev: any) => `<div class="px-3 py-2 flex items-start justify-between gap-2"><div><span class="font-medium">${escHtml(ev.action)}</span> · ${escHtml(ev.actorName)}<div class="text-[var(--muted-foreground)]">${escHtml(ev.comment)}</div></div><span class="text-[10px] text-[var(--muted-foreground)] shrink-0">v${ev.caseVersion}</span></div>`)
          .join('')}
      </div>
    </div>`;
}

async function executeWorkflowTaskAction(caseId: string, taskId: string, action: string, expectedVersion: number): Promise<void> {
  const commentEl = document.getElementById('wf-drawer-comment') as HTMLInputElement | null;
  const comment = (commentEl?.value || '').trim();
  try {
    await apiPost<{ case: WorkflowCaseDetail }>(`/api/workflow/cases/${encodeURIComponent(caseId)}/tasks/${encodeURIComponent(taskId)}/action`, {
      action,
      comment,
      expectedVersion
    });
    await loadWorkflowRadar();
    if (activeKpiDrawer?.startsWith('WF_NODE:')) renderKpiDrawerContent(activeKpiDrawer);
    showToast(`태스크가 ${action} 처리되었습니다`);
  } catch (err: any) {
    showToast(err?.message || '워크플로우 처리 실패');
  }
}

async function executeWorkflowReassign(caseId: string, taskId: string, expectedVersion: number): Promise<void> {
  const sel = document.getElementById('wf-drawer-reassign-user') as HTMLSelectElement | null;
  const reassignUserId = Number(sel?.value || 0);
  if (!reassignUserId) return;
  try {
    await apiPost(`/api/workflow/cases/${encodeURIComponent(caseId)}/tasks/${encodeURIComponent(taskId)}/action`, {
      action: 'REASSIGN',
      reassignUserId,
      expectedVersion,
      comment: '드래그 스튜디오/드로어에서 담당자 재배정'
    });
    await loadWorkflowRadar();
    if (activeKpiDrawer?.startsWith('WF_NODE:')) renderKpiDrawerContent(activeKpiDrawer);
    showToast('담당자를 변경했습니다.');
  } catch (err: any) {
    showToast(err?.message || '담당자 변경 실패');
  }
}

async function executeWorkflowReturnToNode(caseId: string, expectedVersion: number): Promise<void> {
  const targetNodeKey = (document.getElementById('wf-drawer-return-target') as HTMLSelectElement | null)?.value || '';
  const reason = (document.getElementById('wf-drawer-return-reason') as HTMLInputElement | null)?.value.trim() || '';
  if (!targetNodeKey) return;
  try {
    await apiPost(`/api/workflow/cases/${encodeURIComponent(caseId)}/return`, {
      targetNodeKey,
      reason,
      expectedVersion
    });
    await loadWorkflowRadar();
    const updatedCase = (workflowRadarData?.cases || []).find((c: any) => c.id === caseId);
    const nextNode = updatedCase?.nodes?.find((n: any) => n.key === targetNodeKey);
    if (nextNode) {
      openKpiDrawer(`WF_NODE:${caseId}:${nextNode.taskId}`);
    } else if (activeKpiDrawer?.startsWith('WF_NODE:')) {
      renderKpiDrawerContent(activeKpiDrawer);
    }
    showToast('선택한 선행 단계로 회송했습니다.');
  } catch (err: any) {
    showToast(err?.message || '선행 회송 실패');
  }
}

async function executeWorkflowInsertNode(caseId: string, anchorNodeKey: string): Promise<void> {
  const placement = (document.getElementById('wf-drawer-ins-place') as HTMLSelectElement | null)?.value || 'AFTER';
  const nodeType = (document.getElementById('wf-drawer-ins-type') as HTMLSelectElement | null)?.value || 'REVIEW';
  const title = (document.getElementById('wf-drawer-ins-title') as HTMLInputElement | null)?.value.trim() || '';
  const uidRaw = (document.getElementById('wf-drawer-ins-user') as HTMLSelectElement | null)?.value || '';
  if (!title) {
    showToast('추가할 단계 이름을 입력하세요.');
    return;
  }
  try {
    await apiPost(`/api/workflow/cases/${encodeURIComponent(caseId)}/nodes`, {
      anchorNodeKey,
      placement,
      title,
      nodeType,
      dept: '공통',
      assigneeId: uidRaw ? Number(uidRaw) : null
    });
    await loadWorkflowRadar();
    if (activeKpiDrawer?.startsWith('WF_NODE:')) renderKpiDrawerContent(activeKpiDrawer);
    showToast(`'${title}' 단계를 추가했습니다.`);
  } catch (err: any) {
    showToast(err?.message || '단계 삽입 실패');
  }
}

async function executeWorkflowRemoveNode(caseId: string, taskId: string): Promise<void> {
  try {
    await apiDelete(`/api/workflow/cases/${encodeURIComponent(caseId)}/tasks/${encodeURIComponent(taskId)}?reason=${encodeURIComponent('프로세스 편집에서 단계 제외')}`);
    await loadWorkflowRadar();
    const updatedCase = (workflowRadarData?.cases || []).find((c: any) => c.id === caseId);
    const fallbackNode = updatedCase?.nodes?.[0];
    if (fallbackNode) {
      openKpiDrawer(`WF_NODE:${caseId}:${fallbackNode.taskId}`);
    } else {
      closeKpiDrawer();
    }
    showToast('선택한 단계를 제외/삭제했습니다.');
  } catch (err: any) {
    showToast(err?.message || '단계 삭제 실패');
  }
}

function openCreateWorkflowCaseModal(preferCode = 'ENG-02'): void {
  modalMode = 'wf_create';
  const modal = document.getElementById('entry-modal')!;
  const title = document.getElementById('modal-title')!;
  const form = document.getElementById('modal-form')!;
  const bps: any[] = workflowRadarData?.blueprints || [];
  const opts = bps.map((b) => `<option value="${escHtml(b.code)}" ${b.code === preferCode ? 'selected' : ''}>[${escHtml(b.code)}] ${escHtml(b.name)}</option>`).join('');
  title.textContent = '새 워크플로우 기안';
  form.innerHTML = `
    <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">표준 워크플로우 선택</span>
      <select name="blueprintCode" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]">${opts}</select>
    </label>
    <div class="grid grid-cols-3 gap-3">
      <label class="col-span-2 space-y-1 block"><span class="text-[var(--muted-foreground)]">기안 제목</span>
        <input name="title" required placeholder="예: 신규 제어기 Rev.C ECO 영향평가" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]" />
      </label>
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">우선순위</span>
        <select name="priority" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]">
          <option value="NORMAL" selected>일반</option><option value="HIGH">높음</option><option value="URGENT">긴급</option>
        </select>
      </label>
    </div>
    <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">상세 내용 · 검토 요청 사항</span>
      <textarea name="body" rows="3" placeholder="변경 배경, 영향 품목, 예산/납기 검토 포인트를 입력하세요" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]"></textarea>
    </label>
    <div class="pt-2 flex justify-end gap-2">
      <button type="button" onclick="closeEntryModal()" class="btn-secondary h-9 px-3 rounded-lg font-medium">취소</button>
      <button type="submit" class="btn-primary h-9 px-4 rounded-lg font-medium">기안 시작</button>
    </div>`;
  modal.classList.remove('hidden');
  modal.classList.add('flex');
}

function openWorkflowResubmitModal(): void {
  if (!selectedWorkflowCaseId) return;
  modalMode = 'wf_resubmit';
  const modal = document.getElementById('entry-modal')!;
  const title = document.getElementById('modal-title')!;
  const form = document.getElementById('modal-form')!;
  title.textContent = '반려 케이스 재상신 (Resubmit)';
  form.innerHTML = `
    <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">재상신 전략 (TechMentor 호환)</span>
      <select name="strategy" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]">
        <option value="RESET_AFFECTED" selected>RESET_AFFECTED — 반려 노드 및 후속 단계만 재검토</option>
        <option value="ONLY_REJECTORS">ONLY_REJECTORS — 반려자만 재검토</option>
        <option value="RESET_ALL">RESET_ALL — 전체 단계 초기화 재검토</option>
      </select>
    </label>
    <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">보완 설명</span>
      <textarea name="body" rows="3" placeholder="반려 사유에 대한 시정·보완 내용을 입력하세요" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]"></textarea>
    </label>
    <div class="pt-2 flex justify-end gap-2">
      <button type="button" onclick="closeEntryModal()" class="btn-secondary h-9 px-3 rounded-lg font-medium">취소</button>
      <button type="submit" class="btn-primary h-9 px-4 rounded-lg font-medium">재상신 실행</button>
    </div>`;
  modal.classList.remove('hidden');
  modal.classList.add('flex');
}

// ---------- MDM · 기준정보 · 월마감 잠금 ----------
let mdmData: any = { items: [], partners: [], currencies: [], periodLocks: [] };

function setMdmSubTab(tab: 'ITEMS' | 'PARTNERS' | 'PERIOD' | 'ASSETS' | 'CASHFLOW' | 'BUDGET' | 'PROJECT' | 'CLOSING' | 'AUDIT'): void {
  (['ITEMS', 'PARTNERS', 'PERIOD', 'ASSETS', 'CASHFLOW', 'BUDGET', 'PROJECT', 'CLOSING', 'AUDIT'] as const).forEach((t) => {
    const btn = document.getElementById('mdm-sub-' + t);
    const view = document.getElementById('mdm-view-' + t);
    const on = t === tab;
    if (btn) {
      btn.style.background = on ? 'var(--primary)' : 'var(--content)';
      btn.style.color = on ? 'var(--primary-foreground)' : 'var(--muted-foreground)';
    }
    view?.classList.toggle('hidden', !on);
  });
  if (tab === 'ASSETS') void loadFixedAssets();
  else if (tab === 'CASHFLOW') void loadCashflow13w();
  else if (tab === 'BUDGET') void loadBudgetBva();
  else if (tab === 'PROJECT') void loadProjectsPnl();
  else if (tab === 'CLOSING') {
    void loadClosingCockpit();
    void loadFxRevaluation();
    void loadDocDispatches();
  } else if (tab === 'AUDIT') void loadAuditLogs();
}

function setPayrollSubTab(tab: 'PAYROLL' | 'ATTEND' | 'EXPENSE' | 'EXPENSE_VEHICLE' | 'EXPENSE_TRIP' | 'EXPENSE_GUARD'): void {
  if (tab === 'EXPENSE' || tab.startsWith('EXPENSE_')) {
    switchTab('expenses');
    setExpenseSubTab(tab.startsWith('EXPENSE_') ? (tab.replace('EXPENSE_', '') as 'VEHICLE' | 'TRIP' | 'GUARD') : 'MAIN');
    return;
  }
  (['PAYROLL', 'ATTEND'] as const).forEach((t) => {
    const btn = document.getElementById('pay-sub-' + t);
    const view = document.getElementById('pay-view-' + t);
    const on = t === tab;
    if (btn) {
      btn.style.background = on ? 'var(--primary)' : 'var(--content)';
      btn.style.color = on ? 'var(--primary-foreground)' : 'var(--muted-foreground)';
    }
    view?.classList.toggle('hidden', !on);
  });
  if (tab === 'ATTEND') {
    void loadHrAttendance();
  }
}

function populatePayrollEmployeeSelectors(): void {
  const empOpts = employeesSample
    .map((e) => `<option value="${escHtml(e.id)}">${escHtml(e.name)} (${escHtml(e.id)})</option>`)
    .join('');
  ['hr-att-emp', 'hr-lv-emp'].forEach((id) => {
    const sel = document.getElementById(id) as HTMLSelectElement | null;
    if (sel && empOpts) {
      const prev = sel.value;
      sel.innerHTML = empOpts;
      if (prev) sel.value = prev;
    }
  });
  const expSel = document.getElementById('exp-emp') as HTMLSelectElement | null;
  if (expSel) {
    const fallbackOpt = currentUser
      ? `<option value="">${escHtml(currentUser.name || currentUser.email || '본인')} (본인)</option>`
      : `<option value="">본인 계정</option>`;
    const prev = expSel.value;
    expSel.innerHTML = empOpts || fallbackOpt;
    if (prev && Array.from(expSel.options).some((o) => o.value === prev)) expSel.value = prev;
  }
}

async function loadHrAttendance(): Promise<void> {
  if (!hasPerm('payroll_view')) return;
  populatePayrollEmployeeSelectors();
  const ym = (document.getElementById('hr-work-ym') as HTMLInputElement | null)?.value || '2026-12';
  try {
    const res = await apiGet<any>(`/api/payroll/attendance?workYm=${encodeURIComponent(ym)}`);
    const sumEl = document.getElementById('hr-ot-summary');
    if (sumEl) sumEl.textContent = `총 연장수당 ${fmt(res.kpis?.totalOvertimePayKrw || 0)} · 승인대기 ${res.kpis?.pendingLeaveCount || 0}건`;

    const attBody = document.getElementById('hr-att-tbody');
    if (attBody) {
      const emps: any[] = res.employees || [];
      attBody.innerHTML =
        emps.length === 0
          ? `<tr><td colspan="6" class="py-6 text-center text-[var(--muted-foreground)]">등록된 직원이 없습니다.</td></tr>`
          : emps
              .map(
                (e) => `<tr class="hover:bg-[var(--content)]/50">
                  <td class="p-2.5"><div class="font-medium">${escHtml(e.empName)}</div><div class="text-[10px] text-[var(--muted-foreground)]">${escHtml(e.empId)} · ${escHtml(e.employmentType)}</div></td>
                  <td class="p-2.5 text-right tabular-nums">${e.workDays}일</td>
                  <td class="p-2.5 text-right tabular-nums">${e.overtimeHours}h / ${e.nightHours}h / ${e.holidayHours}h</td>
                  <td class="p-2.5 text-right tabular-nums font-semibold text-[var(--primary)]">${fmt(e.overtimePayKrw)}</td>
                  <td class="p-2.5 text-right tabular-nums">${e.annualQuotaDays}일</td>
                  <td class="p-2.5 text-right tabular-nums">${e.usedLeaveDays}일 / <strong class="text-[var(--success)]">${e.remainingLeaveDays}일</strong></td>
                </tr>`
              )
              .join('');
    }

    const lvBody = document.getElementById('hr-lv-tbody');
    if (lvBody) {
      const canDecide = hasPerm('payroll_edit');
      const leaves: any[] = res.leaves || [];
      lvBody.innerHTML =
        leaves.length === 0
          ? `<tr><td colspan="6" class="py-6 text-center text-[var(--muted-foreground)]">휴가 신청 이력이 없습니다.</td></tr>`
          : leaves
              .map((lv) => {
                const badgeCls =
                  lv.state === 'APPROVED'
                    ? 'bg-[var(--success)]/15 text-[var(--success)]'
                    : lv.state === 'REJECTED'
                      ? 'bg-[var(--error)]/15 text-[var(--error)]'
                      : 'bg-[var(--warning)]/15 text-[var(--warning)]';
                return `<tr class="hover:bg-[var(--content)]/50">
                  <td class="p-2.5 font-mono">${escHtml(lv.requestNo)}</td>
                  <td class="p-2.5 font-medium">${escHtml(lv.empName)}</td>
                  <td class="p-2.5">${escHtml(lv.leaveType)} · ${escHtml(lv.startDate)} (${lv.days}일)</td>
                  <td class="p-2.5 text-[var(--muted-foreground)]">${escHtml(lv.reason || '-')}</td>
                  <td class="p-2.5"><span class="px-1.5 py-0.5 rounded text-[10px] font-semibold ${badgeCls}">${escHtml(lv.state)}</span></td>
                  <td class="p-2.5 text-right whitespace-nowrap"><div class="table-action-group">${
                    lv.state === 'PENDING' && canDecide
                      ? `<button type="button" onclick="decideLeaveRequest('${escHtml(lv.id)}','APPROVE')" class="btn-primary h-6 px-2 rounded text-[10px]">승인</button><button type="button" onclick="decideLeaveRequest('${escHtml(lv.id)}','REJECT')" class="btn-secondary h-6 px-2 rounded text-[10px] text-[var(--error)]">반려</button>`
                      : '-'
                  }</div></td>
                </tr>`;
              })
              .join('');
    }
  } catch (err: any) {
    showToast(err?.message || '근태·연차 조회 실패');
  }
}

async function saveAttendanceRow(): Promise<void> {
  const empId = (document.getElementById('hr-att-emp') as HTMLSelectElement | null)?.value || '';
  const workYm = (document.getElementById('hr-work-ym') as HTMLInputElement | null)?.value || '2026-12';
  const workDays = Number((document.getElementById('hr-att-days') as HTMLInputElement | null)?.value || 22);
  const overtimeHours = Number((document.getElementById('hr-att-ot') as HTMLInputElement | null)?.value || 0);
  const nightHours = Number((document.getElementById('hr-att-night') as HTMLInputElement | null)?.value || 0);
  const holidayHours = Number((document.getElementById('hr-att-hol') as HTMLInputElement | null)?.value || 0);
  const note = (document.getElementById('hr-att-note') as HTMLInputElement | null)?.value.trim() || '';
  try {
    const res = await apiPost<any>('/api/payroll/attendance', {
      empId,
      workYm,
      workDays,
      overtimeHours,
      nightHours,
      holidayHours,
      note
    });
    await loadHrAttendance();
    invalidatePayrollOvertime();
    renderPayrollSim();
    showToast(`근태 저장 완료 (산정 연장수당 ${fmt(res.overtimePayKrw || 0)})`);
  } catch (err: any) {
    showToast(err?.message || '근태 저장 실패');
  }
}

async function submitLeaveRequest(): Promise<void> {
  const empId = (document.getElementById('hr-lv-emp') as HTMLSelectElement | null)?.value || '';
  const leaveType = (document.getElementById('hr-lv-type') as HTMLSelectElement | null)?.value || 'ANNUAL';
  const days = Number((document.getElementById('hr-lv-days') as HTMLInputElement | null)?.value || 1);
  const startDate = (document.getElementById('hr-lv-start') as HTMLInputElement | null)?.value || '';
  const endDate = (document.getElementById('hr-lv-end') as HTMLInputElement | null)?.value || startDate;
  const reason = (document.getElementById('hr-lv-reason') as HTMLInputElement | null)?.value.trim() || '';
  try {
    const res = await apiPost<any>('/api/payroll/leaves', { empId, leaveType, days, startDate, endDate, reason });
    await loadHrAttendance();
    showToast(`휴가 신청 등록 (${res.leave?.requestNo || ''})`);
  } catch (err: any) {
    showToast(err?.message || '휴가 신청 실패');
  }
}

async function decideLeaveRequest(reqId: string, decision: 'APPROVE' | 'REJECT'): Promise<void> {
  try {
    await apiPost(`/api/payroll/leaves/${encodeURIComponent(reqId)}/decide`, { decision });
    await loadHrAttendance();
    showToast(decision === 'APPROVE' ? '휴가가 승인되어 연차가 차감되었습니다.' : '휴가 신청이 반려되었습니다.');
  } catch (err: any) {
    showToast(err?.message || '휴가 결재 실패');
  }
}

let activeExpenseBatch: any = null;
let activeExpenseReceiptIdx = 0;
let receiptViewerZoom = 1.0;
let receiptViewerRotate = 0;
let cachedDraftBatches: any[] = [];
let pendingSplitRowIdx: number | null = null;

async function loadExpenseCards(): Promise<void> {
  try {
    const res = await apiGet<any>('/api/expenses/cards');
    const el = document.getElementById('exp-cards-list');
    if (!el) return;
    const cards: any[] = res.cards || [];
    el.innerHTML = cards.length
      ? cards
          .map(
            (c) => `<div class="inline-flex items-center gap-2 px-2.5 py-1 rounded-lg bg-[var(--content)] border border-[var(--border)] text-[11px]">
              <span class="font-semibold">${escHtml(c.cardIssuer)}</span>
              <span class="font-mono text-[var(--primary)]">${escHtml(c.cardNoMasked)}</span>
              <span class="px-1.5 py-0.5 rounded bg-[var(--card)] text-[10px]">${c.cardKind === 'PERSONAL_CARD' ? '개인·환급' : '법인카드'}</span>
              <span class="text-[var(--muted-foreground)]">${escHtml(c.ownerName || c.ownerEmail)}</span>
              <button type="button" onclick="deleteExpenseCardRow('${escHtml(c.id)}')" class="text-[var(--error)] hover:underline ml-1">×</button>
            </div>`
          )
          .join('')
      : `<span class="text-[11px] text-[var(--muted-foreground)]">등록된 카드가 없습니다. 법인카드나 개인카드를 등록하거나 아래에서 바로 CSV/엑셀 파일을 올리세요.</span>`;
  } catch {
    // Non-fatal
  }
}

async function saveExpenseCardRow(): Promise<void> {
  const cardIssuer = (document.getElementById('exp-card-issuer') as HTMLSelectElement | null)?.value || '신한';
  const cardKind = (document.getElementById('exp-card-kind') as HTMLSelectElement | null)?.value || 'CORP_CARD';
  const cardLast4 = (document.getElementById('exp-card-last4') as HTMLInputElement | null)?.value.trim() || '';
  const monthlyLimitKrw = Number((document.getElementById('exp-card-limit') as HTMLInputElement | null)?.value || 0);
  try {
    await apiPost('/api/expenses/cards', { cardIssuer, cardKind, cardLast4, monthlyLimitKrw });
    const l4 = document.getElementById('exp-card-last4') as HTMLInputElement | null;
    if (l4) l4.value = '';
    await loadExpenseCards();
    showToast(`${cardIssuer}카드(*${cardLast4}) 등록 완료`);
  } catch (err: any) {
    showToast(err?.message || '카드 등록 실패');
  }
}

async function deleteExpenseCardRow(cardId: string): Promise<void> {
  try {
    await apiDelete(`/api/expenses/cards/${encodeURIComponent(cardId)}`);
    await loadExpenseCards();
    showToast('카드가 삭제되었습니다.');
  } catch (err: any) {
    showToast(err?.message || '카드 삭제 실패');
  }
}

function switchExpenseInputMode(mode: 'csv' | 'ocr' | 'pdf'): void {
  const map: Array<['csv' | 'ocr' | 'pdf', string, string]> = [
    ['csv', 'exp-mode-csv', 'btn-exp-mode-csv'],
    ['ocr', 'exp-mode-ocr', 'btn-exp-mode-ocr'],
    ['pdf', 'exp-mode-pdf', 'btn-exp-mode-pdf'],
  ];
  for (const [m, boxId, btnId] of map) {
    document.getElementById(boxId)?.classList.toggle('hidden', m !== mode);
    const btn = document.getElementById(btnId);
    if (btn) {
      btn.className =
        m === mode
          ? 'px-2.5 py-1 rounded-md text-[11px] font-semibold bg-[var(--primary)] text-[var(--primary-foreground)]'
          : 'px-2.5 py-1 rounded-md text-[11px] font-medium text-[var(--muted-foreground)]';
    }
  }
}

function adjustReceiptViewer(deltaZoom: number, deltaRot: number, reset = false): void {
  if (reset) {
    receiptViewerZoom = 1.0;
    receiptViewerRotate = 0;
  } else {
    receiptViewerZoom = Math.min(2.6, Math.max(0.6, Number((receiptViewerZoom + deltaZoom).toFixed(2))));
    receiptViewerRotate = (receiptViewerRotate + deltaRot) % 360;
  }
  const img = document.getElementById('exp-viewer-img') as HTMLImageElement | null;
  if (img) {
    img.style.transform = `scale(${receiptViewerZoom}) rotate(${receiptViewerRotate}deg)`;
  }
}

function selectExpenseReceiptRow(idx: number): void {
  activeExpenseReceiptIdx = idx;
  receiptViewerZoom = 1.0;
  receiptViewerRotate = 0;
  renderExpenseReceiptViewer();
}

function renderExpenseReceiptViewer(): void {
  const viewer = document.getElementById('exp-receipt-viewer');
  const wrap = document.getElementById('exp-batch-table-wrap');
  const img = document.getElementById('exp-viewer-img') as HTMLImageElement | null;
  const pdfFrame = document.getElementById('exp-viewer-pdf') as HTMLIFrameElement | null;
  const imgTools = document.getElementById('exp-viewer-img-tools');
  const engEl = document.getElementById('exp-viewer-engine');
  const capEl = document.getElementById('exp-viewer-caption');
  if (!viewer || !wrap) return;
  const items: any[] = activeExpenseBatch?.items || [];
  const selected = items[activeExpenseReceiptIdx] || items.find((it) => Boolean(it.previewUrl));
  if (!selected || !selected.previewUrl) {
    viewer.classList.add('hidden');
    wrap.classList.remove('lg:col-span-8');
    wrap.classList.add('lg:col-span-12');
    return;
  }
  viewer.classList.remove('hidden');
  wrap.classList.remove('lg:col-span-12');
  wrap.classList.add('lg:col-span-8');
  const isPdf = selected.previewMime === 'application/pdf' || activeExpenseBatch?.sourceKind === 'SCAN_PDF';
  const pageHash = isPdf && selected.pageNo ? `#page=${Number(selected.pageNo)}` : '';
  if (imgTools) imgTools.classList.toggle('hidden', isPdf);
  if (img) {
    img.classList.toggle('hidden', isPdf);
    if (!isPdf) {
      img.src = selected.previewUrl;
      img.style.transform = `scale(${receiptViewerZoom}) rotate(${receiptViewerRotate}deg)`;
    }
  }
  if (pdfFrame) {
    pdfFrame.classList.toggle('hidden', !isPdf);
    if (isPdf) {
      const targetSrc = `${selected.previewUrl}${pageHash}`;
      if (pdfFrame.getAttribute('data-loaded-src') !== targetSrc) {
        pdfFrame.setAttribute('data-loaded-src', targetSrc);
        pdfFrame.src = targetSrc;
      }
    }
  }
  if (engEl) {
    const pct = Math.round(Number(selected.confidence || 0) * 100);
    engEl.textContent = `${selected.ocrEngine || 'OCR'}${isPdf && selected.pageNo ? ` p.${selected.pageNo}` : ''} · ${pct}%`;
  }
  if (capEl) {
    capEl.innerHTML = `<span>${escHtml(selected.vendor || '가맹점 확인필요')}${selected.bizNo ? ` · ${escHtml(selected.bizNo)}` : ''}</span><span class="font-mono">${escHtml(selected.approvalNo || '승인번호 없음')}</span>`;
  }
}

function renderActiveExpenseBatch(): void {
  const box = document.getElementById('exp-batch-workbench');
  const tbody = document.getElementById('exp-batch-tbody');
  const metaEl = document.getElementById('exp-batch-meta');
  const appBtn = document.getElementById('btn-exp-batch-approve');
  if (!box || !tbody) return;
  if (!activeExpenseBatch || !Array.isArray(activeExpenseBatch.items) || activeExpenseBatch.items.length === 0) {
    box.classList.add('hidden');
    return;
  }
  box.classList.remove('hidden');
  if (appBtn) appBtn.classList.toggle('hidden', !(hasPerm('ledger_edit') || hasPerm('payroll_edit')));
  if (metaEl) {
    const reviewCnt = (activeExpenseBatch.items || []).filter((x: any) => x.needsReview).length;
    metaEl.textContent = `[${activeExpenseBatch.batchNo}] ${activeExpenseBatch.cardIssuer} · 총 ${activeExpenseBatch.parsedRows}건 (중복의심 ${activeExpenseBatch.duplicateRows}건${reviewCnt > 0 ? ` · 보완필요 ${reviewCnt}건` : ''})`;
  }
  if (activeExpenseReceiptIdx >= activeExpenseBatch.items.length) {
    activeExpenseReceiptIdx = 0;
  }
  renderExpenseReceiptViewer();

  const accts = ['출장비(여비교통비)', '직원복지(복리후생비)', '차량유지비', '접대비', '판촉비(광고선전비)', '소모품비', '관리비'];
  const cats: Array<[string, string]> = [
    ['CORP_CARD', '법인카드'],
    ['PERSONAL_CARD', '개인환급'],
    ['VEHICLE', '차량비'],
    ['TRIP', '출장비'],
    ['CASH_SIMPLE', '현금간이'],
  ];
  tbody.innerHTML = activeExpenseBatch.items
    .map((it: any, idx: number) => {
      const confPct = Math.round(Number(it.confidence || 0) * 100);
      const missing: string[] = Array.isArray(it.missingFields) ? it.missingFields : [];
      const dupBadge = it.isDuplicate
        ? `<span class="px-1.5 py-0.5 rounded bg-[var(--error)]/15 text-[var(--error)] text-[10px] font-semibold" title="${escHtml(it.duplicateReason || '')}">중복의심</span>`
        : it.needsReview || missing.length > 0
          ? `<span class="px-1.5 py-0.5 rounded bg-[var(--warning)]/15 text-[var(--warning)] text-[10px] font-semibold" title="누락 또는 신뢰도 확인 필요">보완 ${confPct}%</span>`
          : `<span class="px-1.5 py-0.5 rounded bg-[var(--success)]/15 text-[var(--success)] text-[10px]">신규 ${confPct}%</span>`;
      const acctOpts = accts.map((a) => `<option value="${escHtml(a)}" ${a === it.accountCode ? 'selected' : ''}>${escHtml(a)}</option>`).join('');
      const catOpts = cats.map(([k, lbl]) => `<option value="${k}" ${k === (it.expenseCategory || 'CORP_CARD') ? 'selected' : ''}>${lbl}</option>`).join('');
      const vendorMissing = !String(it.vendor || '').trim();
      const amtMissing = Number(it.supplyAmt || 0) <= 0;
      const isFocused = idx === activeExpenseReceiptIdx && Boolean(it.previewUrl);
      return `<tr onclick="selectExpenseReceiptRow(${idx})" class="${it.isDuplicate ? 'opacity-65' : ''} ${isFocused ? 'bg-[var(--primary)]/5' : ''} hover:bg-[var(--content)]/50">
        <td class="p-2" onclick="event.stopPropagation()"><input type="checkbox" ${it.selected ? 'checked' : ''} onchange="updateExpenseBatchCell(${idx}, 'selected', this.checked)" /></td>
        <td class="p-2 whitespace-nowrap space-y-1"><input type="date" value="${escHtml(it.claimDate || '')}" onchange="updateExpenseBatchCell(${idx}, 'claimDate', this.value)" class="px-1.5 py-0.5 rounded bg-[var(--content)] border border-[var(--border)] tabular-nums text-[11px] block" /><div>${dupBadge}</div></td>
        <td class="p-2 space-y-1"><input type="text" value="${escHtml(it.vendor || '')}" placeholder="가맹점명 필수" onchange="updateExpenseBatchCell(${idx}, 'vendor', this.value)" class="w-36 px-1.5 py-0.5 rounded bg-[var(--content)] border ${vendorMissing ? 'border-[var(--error)]' : 'border-[var(--border)]'} font-medium" /><input type="text" value="${escHtml(it.description || '')}" onchange="updateExpenseBatchCell(${idx}, 'description', this.value)" class="w-36 px-1.5 py-0.5 rounded bg-[var(--content)] border border-[var(--border)] text-[10px] text-[var(--muted-foreground)] block" /></td>
        <td class="p-2 space-y-1"><select onchange="updateExpenseBatchCell(${idx}, 'accountCode', this.value)" class="px-1.5 py-0.5 rounded bg-[var(--content)] border border-[var(--border)] block">${acctOpts}</select><select onchange="updateExpenseBatchCell(${idx}, 'expenseCategory', this.value)" class="px-1.5 py-0.5 rounded bg-[var(--content)] border border-[var(--border)] text-[10px] block">${catOpts}</select></td>
        <td class="p-2"><select onchange="updateExpenseBatchCell(${idx}, 'deduct', this.value)" class="px-1.5 py-1 rounded bg-[var(--content)] border border-[var(--border)]"><option value="Y" ${it.deduct === 'Y' ? 'selected' : ''}>공제(Y)</option><option value="N" ${it.deduct === 'N' ? 'selected' : ''}>불공제(N)</option></select></td>
        <td class="p-2 text-right space-y-1 whitespace-nowrap"><input type="number" min="0" value="${Number(it.supplyAmt || 0)}" onchange="updateExpenseBatchAmount(${idx}, 'supplyAmt', this.value)" class="w-24 px-1.5 py-0.5 rounded bg-[var(--content)] border ${amtMissing ? 'border-[var(--error)]' : 'border-[var(--border)]'} text-right tabular-nums font-semibold block ml-auto" /><input type="number" min="0" value="${Number(it.vatAmt || 0)}" onchange="updateExpenseBatchAmount(${idx}, 'vatAmt', this.value)" class="w-20 px-1.5 py-0.5 rounded bg-[var(--content)] border border-[var(--border)] text-right tabular-nums text-[10px] text-[var(--muted-foreground)] block ml-auto" /></td>
        <td class="p-2 space-y-1 whitespace-nowrap"><input type="text" value="${escHtml(it.projectCode || '')}" onchange="updateExpenseBatchCell(${idx}, 'projectCode', this.value.toUpperCase())" placeholder="PRJ-..." class="w-20 px-1.5 py-0.5 rounded bg-[var(--content)] border border-[var(--border)] uppercase font-mono block" /><div class="table-action-group">${it.previewUrl ? `<button type="button" onclick="event.stopPropagation(); selectExpenseReceiptRow(${idx})" class="btn-secondary h-5 px-1.5 rounded text-[10px]">원본</button>` : ''}<button type="button" onclick="event.stopPropagation(); openSplitExpenseBatchRow(${idx})" class="btn-secondary h-5 px-1.5 rounded text-[10px]">분할</button><button type="button" onclick="event.stopPropagation(); removeExpenseBatchRow(${idx})" class="btn-secondary h-5 px-1.5 rounded text-[10px] text-[var(--error)]">제외</button></div></td>
      </tr>`;
    })
    .join('');
}

function updateExpenseBatchCell(idx: number, field: string, val: any): void {
  if (!activeExpenseBatch?.items?.[idx]) return;
  const it = activeExpenseBatch.items[idx];
  it[field] = val;
  if (field === 'vendor' || field === 'claimDate') {
    const missing: string[] = [];
    if (!String(it.vendor || '').trim()) missing.push('vendor');
    if (!String(it.claimDate || '').trim()) missing.push('claimDate');
    if (Number(it.supplyAmt || 0) <= 0) missing.push('supplyAmt');
    it.missingFields = missing;
    it.needsReview = missing.length > 0 || Number(it.confidence || 0) < 0.75;
    renderActiveExpenseBatch();
  }
}

function updateExpenseBatchAmount(idx: number, field: 'supplyAmt' | 'vatAmt', rawVal: string): void {
  if (!activeExpenseBatch?.items?.[idx]) return;
  const it = activeExpenseBatch.items[idx];
  it[field] = Math.max(0, Math.round(Number(rawVal || 0)));
  it.totalAmt = Number(it.supplyAmt || 0) + Number(it.vatAmt || 0);
  const missing: string[] = [];
  if (!String(it.vendor || '').trim()) missing.push('vendor');
  if (!String(it.claimDate || '').trim()) missing.push('claimDate');
  if (Number(it.supplyAmt || 0) <= 0) missing.push('supplyAmt');
  it.missingFields = missing;
  it.needsReview = missing.length > 0 || Number(it.confidence || 0) < 0.75;
  renderActiveExpenseBatch();
}

function removeExpenseBatchRow(idx: number): void {
  if (!activeExpenseBatch?.items) return;
  activeExpenseBatch.items.splice(idx, 1);
  activeExpenseBatch.parsedRows = activeExpenseBatch.items.length;
  renderActiveExpenseBatch();
}

async function uploadExpenseReceipts(inputId: string): Promise<void> {
  const fileEl = document.getElementById(inputId) as HTMLInputElement | null;
  const files = fileEl?.files;
  if (!files || files.length === 0) {
    showToast('분석할 영수증 이미지를 선택하거나 촬영하세요.');
    return;
  }
  const fd = new FormData();
  for (const f of Array.from(files)) {
    fd.append('files', f);
  }
  fd.append('cardKind', (document.getElementById('exp-ocr-kind') as HTMLSelectElement | null)?.value || 'CORP_CARD');
  fd.append('cardLast4', (document.getElementById('exp-ocr-last4') as HTMLInputElement | null)?.value.trim() || '');
  fd.append('empId', (document.getElementById('exp-emp') as HTMLSelectElement | null)?.value || '');
  fd.append('projectCode', (document.getElementById('exp-ocr-project') as HTMLInputElement | null)?.value.trim().toUpperCase() || '');
  fd.append('ocrTextHint', (document.getElementById('exp-ocr-hint') as HTMLInputElement | null)?.value.trim() || '');
  try {
    const res = await apiPostForm<{ batch: any; receipts: any[] }>('/api/expenses/receipts/scan', fd);
    activeExpenseBatch = res.batch;
    activeExpenseReceiptIdx = 0;
    receiptViewerZoom = 1.0;
    receiptViewerRotate = 0;
    renderActiveExpenseBatch();
    if (fileEl) fileEl.value = '';
    const needCnt = (res.receipts || []).filter((r) => r.needsReview).length;
    showToast(`영수증 ${res.receipts?.length || 0}건 OCR 추출 완료${needCnt > 0 ? ` (확인필요 ${needCnt}건)` : ''}`);
  } catch (err: any) {
    showToast(err?.message || '영수증 이미지 OCR 분석 실패');
  }
}

function openClaimReceiptPreview(url: string, title: string, mime = ''): void {
  const modal = document.getElementById('exp-claim-receipt-modal');
  const img = document.getElementById('exp-modal-img') as HTMLImageElement | null;
  const pdf = document.getElementById('exp-modal-pdf') as HTMLIFrameElement | null;
  const titleEl = document.getElementById('exp-modal-title');
  if (!modal || !url) return;
  const isPdf = mime === 'application/pdf';
  if (img) {
    img.classList.toggle('hidden', isPdf);
    if (!isPdf) img.src = url;
  }
  if (pdf) {
    pdf.classList.toggle('hidden', !isPdf);
    if (isPdf) pdf.src = url;
  }
  if (titleEl) titleEl.textContent = title || '영수증 · PDF 원본 증빙';
  modal.classList.remove('hidden');
}

async function loadDraftExpenseBatches(): Promise<void> {
  const bar = document.getElementById('exp-draft-batches-bar');
  if (!bar) return;
  try {
    const res = await apiGet<{ batches: any[] }>('/api/expenses/batches');
    cachedDraftBatches = (res.batches || []).filter((b) => b.state !== 'COMMITTED').slice(0, 6);
    if (cachedDraftBatches.length === 0) {
      bar.classList.add('hidden');
      bar.classList.remove('flex');
      return;
    }
    bar.classList.remove('hidden');
    bar.classList.add('flex');
    bar.innerHTML =
      `<span class="text-[var(--muted-foreground)] font-medium">임시저장 배치:</span>` +
      cachedDraftBatches
        .map(
          (b) =>
            `<button type="button" onclick="openSavedExpenseBatch('${escHtml(b.id)}')" class="btn-secondary h-6 px-2 rounded text-[10px] font-mono">${escHtml(b.batchNo)} · ${escHtml(b.cardIssuer)}(${b.parsedRows}건)</button>`
        )
        .join('');
  } catch {
    // Non-fatal
  }
}

function openSavedExpenseBatch(batchId: string): void {
  const found = cachedDraftBatches.find((b) => b.id === batchId);
  if (!found) return;
  activeExpenseBatch = JSON.parse(JSON.stringify(found));
  activeExpenseReceiptIdx = 0;
  receiptViewerZoom = 1.0;
  receiptViewerRotate = 0;
  cancelSplitExpenseBatchRow();
  renderActiveExpenseBatch();
  showToast(`[${found.batchNo}] 임시저장 배치를 불러왔습니다.`);
}

async function uploadExpensePdfStatement(): Promise<void> {
  const fileEl = document.getElementById('exp-pdf-file') as HTMLInputElement | null;
  const f = fileEl?.files?.[0];
  if (!f) {
    showToast('분석할 PDF 명세서 또는 스캔 영수증 PDF를 선택하세요.');
    return;
  }
  const fd = new FormData();
  fd.append('file', f);
  fd.append('cardKind', (document.getElementById('exp-pdf-kind') as HTMLSelectElement | null)?.value || 'CORP_CARD');
  fd.append('cardLast4', (document.getElementById('exp-pdf-last4') as HTMLInputElement | null)?.value.trim() || '');
  fd.append('empId', (document.getElementById('exp-emp') as HTMLSelectElement | null)?.value || '');
  fd.append('projectCode', (document.getElementById('exp-pdf-project') as HTMLInputElement | null)?.value.trim().toUpperCase() || '');
  fd.append('pdfTextHint', (document.getElementById('exp-pdf-hint') as HTMLInputElement | null)?.value.trim() || '');
  try {
    const res = await apiPostForm<{ batch: any; pageCount: number; track: string }>('/api/expenses/pdf/scan', fd);
    activeExpenseBatch = res.batch;
    activeExpenseReceiptIdx = 0;
    cancelSplitExpenseBatchRow();
    renderActiveExpenseBatch();
    void loadDraftExpenseBatches();
    if (fileEl) fileEl.value = '';
    const needCnt = (res.batch?.items || []).filter((r: any) => r.needsReview).length;
    showToast(`PDF ${res.pageCount}페이지 분석 완료 · ${res.batch?.parsedRows || 0}건 추출${needCnt > 0 ? ` (보완필요 ${needCnt}건)` : ''}`);
  } catch (err: any) {
    showToast(err?.message || 'PDF 명세서 자동 분석 실패');
  }
}

async function saveActiveExpenseBatchDraft(): Promise<void> {
  if (!activeExpenseBatch?.id) return;
  try {
    const res = await apiPut<{ batch: any }>(`/api/expenses/batches/${encodeURIComponent(activeExpenseBatch.id)}`, {
      items: activeExpenseBatch.items,
    });
    activeExpenseBatch = res.batch;
    renderActiveExpenseBatch();
    void loadDraftExpenseBatches();
    showToast(`[${res.batch.batchNo}] 편집 내용을 임시 저장했습니다.`);
  } catch (err: any) {
    showToast(err?.message || '임시 저장 실패');
  }
}

function applyBulkToExpenseBatch(): void {
  if (!activeExpenseBatch?.items?.length) return;
  const acct = (document.getElementById('exp-bulk-acct') as HTMLSelectElement | null)?.value || '';
  const deduct = (document.getElementById('exp-bulk-deduct') as HTMLSelectElement | null)?.value || '';
  const proj = (document.getElementById('exp-bulk-project') as HTMLInputElement | null)?.value.trim().toUpperCase() || '';
  let changed = 0;
  activeExpenseBatch.items.forEach((it: any) => {
    if (!it.selected) return;
    if (acct) it.accountCode = acct;
    if (deduct) it.deduct = deduct;
    if (proj) it.projectCode = proj;
    changed += 1;
  });
  renderActiveExpenseBatch();
  showToast(`체크된 ${changed}건에 일괄 속성을 반영했습니다.`);
}

function openSplitExpenseBatchRow(idx: number): void {
  const it = activeExpenseBatch?.items?.[idx];
  if (!it) return;
  const total = Number(it.supplyAmt || 0) + Number(it.vatAmt || 0);
  if (total <= 1) {
    showToast('2원 이상의 금액 행만 분할할 수 있습니다.');
    return;
  }
  pendingSplitRowIdx = idx;
  const bar = document.getElementById('exp-split-bar');
  const lbl = document.getElementById('exp-split-target-label');
  const amtEl = document.getElementById('exp-split-amount') as HTMLInputElement | null;
  if (lbl) lbl.textContent = `[행 #${idx + 1} · ${it.vendor || '미입력'}] 합계 ${fmt(total)} 중 분리 금액:`;
  if (amtEl) {
    amtEl.max = String(total - 1);
    amtEl.value = String(Math.max(1, Math.floor(total / 2)));
  }
  if (bar) {
    bar.classList.remove('hidden');
    bar.classList.add('flex');
  }
}

function cancelSplitExpenseBatchRow(): void {
  pendingSplitRowIdx = null;
  const bar = document.getElementById('exp-split-bar');
  if (bar) {
    bar.classList.add('hidden');
    bar.classList.remove('flex');
  }
}

async function confirmSplitExpenseBatchRow(): Promise<void> {
  if (!activeExpenseBatch?.id || pendingSplitRowIdx === null) return;
  const splitTotalKrw = Number((document.getElementById('exp-split-amount') as HTMLInputElement | null)?.value || 0);
  const splitLabel = (document.getElementById('exp-split-label') as HTMLInputElement | null)?.value.trim() || '사적사용·분리';
  const excludeSplitRow = Boolean((document.getElementById('exp-split-exclude') as HTMLInputElement | null)?.checked);
  try {
    await apiPut(`/api/expenses/batches/${encodeURIComponent(activeExpenseBatch.id)}`, {
      items: activeExpenseBatch.items,
    });
    const res = await apiPost<{ batch: any }>(`/api/expenses/batches/${encodeURIComponent(activeExpenseBatch.id)}/split-row`, {
      rowIndex: pendingSplitRowIdx,
      splitTotalKrw,
      splitLabel,
      excludeSplitRow,
    });
    activeExpenseBatch = res.batch;
    cancelSplitExpenseBatchRow();
    renderActiveExpenseBatch();
    showToast('경비 행이 두 건으로 정확히 분할되었습니다.');
  } catch (err: any) {
    showToast(err?.message || '행 분할 실패');
  }
}

function toggleAllExpenseBatchRows(checked: boolean): void {
  if (!activeExpenseBatch?.items) return;
  activeExpenseBatch.items.forEach((it: any) => {
    it.selected = checked;
  });
  renderActiveExpenseBatch();
}

async function uploadExpenseCardStatement(): Promise<void> {
  const fileEl = document.getElementById('exp-batch-file') as HTMLInputElement | null;
  const f = fileEl?.files?.[0];
  if (!f) {
    showToast('업로드할 카드사 CSV 또는 엑셀 파일을 선택하세요.');
    return;
  }
  const fd = new FormData();
  fd.append('file', f);
  fd.append('cardKind', (document.getElementById('exp-batch-kind') as HTMLSelectElement | null)?.value || 'CORP_CARD');
  fd.append('cardLast4', (document.getElementById('exp-batch-last4') as HTMLInputElement | null)?.value.trim() || '');
  fd.append('empId', (document.getElementById('exp-emp') as HTMLSelectElement | null)?.value || '');
  fd.append('projectCode', (document.getElementById('exp-batch-project') as HTMLInputElement | null)?.value.trim().toUpperCase() || '');
  try {
    const res = await apiPostForm<{ batch: any }>('/api/expenses/batches/import-file', fd);
    activeExpenseBatch = res.batch;
    renderActiveExpenseBatch();
    showToast(`${res.batch.cardIssuer}카드 내역 ${res.batch.parsedRows}건을 자동 분석했습니다.`);
  } catch (err: any) {
    showToast(err?.message || '카드내역 파일 분석 실패');
  }
}

async function commitActiveExpenseBatch(autoApprove: boolean): Promise<void> {
  if (!activeExpenseBatch?.id) return;
  const empId = (document.getElementById('exp-emp') as HTMLSelectElement | null)?.value || '';
  try {
    const res = await apiPost<any>(`/api/expenses/batches/${encodeURIComponent(activeExpenseBatch.id)}/commit`, {
      items: activeExpenseBatch.items,
      empId,
      autoApprove,
    });
    activeExpenseBatch = null;
    renderActiveExpenseBatch();
    const fileEl = document.getElementById('exp-batch-file') as HTMLInputElement | null;
    if (fileEl) fileEl.value = '';
    for (const row of res.ledgerRows || []) {
      ledgerRows.unshift(row);
    }
    if ((res.ledgerRows || []).length > 0) {
      renderLedger();
      renderDashboard(false);
    }
    await loadExpenseClaims();
    void loadUnifiedNotifications();
    showToast(`지출결의 ${res.createdCount}건 등록 완료${autoApprove ? ` · 회사 원장 ${res.ledgerRows?.length || 0}건 전기` : ''}`);
  } catch (err: any) {
    showToast(err?.message || '일괄 상신 실패');
  }
}

async function reimburseExpenseClaimRow(claimId: string): Promise<void> {
  try {
    const res = await apiPost<any>(`/api/payroll/expenses/${encodeURIComponent(claimId)}/reimburse`, {});
    await loadExpenseClaims();
    showToast(`${res.claim?.empName || ''} 개인카드 환급 정산 완료`);
  } catch (err: any) {
    showToast(err?.message || '환급 처리 실패');
  }
}

let cachedExpenseClaims: any[] = [];
const selectedExpenseClaimIds = new Set<string>();

function updateExpenseSelectionUi(canApprove = hasPerm('ledger_edit') || hasPerm('payroll_edit')): void {
  const cntEl = document.getElementById('exp-selected-count');
  if (cntEl) cntEl.textContent = `선택 ${selectedExpenseClaimIds.size}건`;
  const checkAll = document.getElementById('exp-claims-check-all') as HTMLInputElement | null;
  if (checkAll) {
    checkAll.checked = cachedExpenseClaims.length > 0 && selectedExpenseClaimIds.size === cachedExpenseClaims.length;
    checkAll.indeterminate = selectedExpenseClaimIds.size > 0 && selectedExpenseClaimIds.size < cachedExpenseClaims.length;
  }
  document.getElementById('btn-exp-bulk-approve')?.classList.toggle('hidden', !canApprove);
  document.getElementById('btn-exp-bulk-reject')?.classList.toggle('hidden', !canApprove);
}

function toggleExpenseClaimSelection(claimId: string, checked: boolean): void {
  if (checked) selectedExpenseClaimIds.add(claimId);
  else selectedExpenseClaimIds.delete(claimId);
  updateExpenseSelectionUi();
}

function toggleAllExpenseClaims(checked: boolean): void {
  selectedExpenseClaimIds.clear();
  if (checked) {
    cachedExpenseClaims.forEach((c) => selectedExpenseClaimIds.add(String(c.id)));
  }
  document.querySelectorAll<HTMLInputElement>('.exp-claim-row-chk').forEach((chk) => {
    chk.checked = checked;
  });
  updateExpenseSelectionUi();
}

async function loadExpenseClaims(): Promise<void> {
  populatePayrollEmployeeSelectors();
  void loadExpenseCards();
  void loadDraftExpenseBatches();
  try {
    const res = await apiGet<any>('/api/payroll/expenses');
    const k = res.kpis || {};
    const scopeEl = document.getElementById('exp-scope-badge');
    if (scopeEl) scopeEl.textContent = k.scopeMode === 'ADMIN_ALL' ? '관리자 전사 경비 조회' : '내 계정 경비만 표시';
    const sumEl = document.getElementById('exp-kpi-summary');
    if (sumEl) {
      sumEl.textContent = `승인대기 ${k.submittedCount || 0}건 · 승인누계 ${fmt(k.approvedAmountKrw || 0)}`;
    }
    const v6Kpis = document.getElementById('exp-v6-kpis');
    if (v6Kpis) {
      v6Kpis.innerHTML = `
        <div class="p-3 rounded-xl bg-[var(--card)] border border-[var(--border)]"><div class="text-[var(--muted-foreground)]">법인카드 청구 누계</div><div class="text-base font-semibold tabular-nums mt-0.5">${fmt(k.corpCardKrw || 0)}</div></div>
        <div class="p-3 rounded-xl bg-[var(--card)] border border-[var(--border)]"><div class="text-[var(--muted-foreground)]">개인카드 미환급액</div><div class="text-base font-semibold tabular-nums mt-0.5 text-[var(--warning)]">${fmt(k.personalUnpaidKrw || 0)}</div></div>
        <div class="p-3 rounded-xl bg-[var(--card)] border border-[var(--border)]"><div class="text-[var(--muted-foreground)]">결재 대기 건수</div><div class="text-base font-semibold tabular-nums mt-0.5">${k.submittedCount || 0}건</div></div>
        <div class="p-3 rounded-xl bg-[var(--card)] border border-[var(--border)]"><div class="text-[var(--muted-foreground)]">회사 원장 합산 누계</div><div class="text-base font-semibold tabular-nums mt-0.5 text-[var(--primary)]">${fmt(k.approvedAmountKrw || 0)}</div></div>`;
    }
    const tbody = document.getElementById('exp-claims-tbody');
    if (!tbody) return;
    const canApprove = hasPerm('ledger_edit') || hasPerm('payroll_edit');
    const claims: any[] = res.claims || [];
    cachedExpenseClaims = claims;
    const validIds = new Set(claims.map((c) => String(c.id)));
    Array.from(selectedExpenseClaimIds).forEach((id) => {
      if (!validIds.has(id)) selectedExpenseClaimIds.delete(id);
    });
    updateExpenseSelectionUi(canApprove);

    tbody.innerHTML =
      claims.length === 0
        ? `<tr><td colspan="8" class="py-6 text-center text-[var(--muted-foreground)]">등록된 경비 지출결의가 없습니다.</td></tr>`
        : claims
            .map((c) => {
              const badgeCls =
                c.state === 'APPROVED'
                  ? 'bg-[var(--success)]/15 text-[var(--success)]'
                  : c.state === 'REJECTED'
                    ? 'bg-[var(--error)]/15 text-[var(--error)]'
                    : 'bg-[var(--warning)]/15 text-[var(--warning)]';
              const reimbTag = c.isReimbursable
                ? `<div class="text-[10px] mt-0.5 font-semibold ${c.reimbState === 'PAID' ? 'text-[var(--success)]' : 'text-[var(--warning)]'}">${c.reimbState === 'PAID' ? '환급완료' : '개인 미환급'}</div>`
                : '';
              const receiptBtn = c.receiptPreviewUrl
                ? `<button type="button" onclick="openClaimReceiptPreview('${escHtml(c.receiptPreviewUrl)}', '${escHtml(c.claimNo)} · ${escHtml(c.vendor)}', '${escHtml(c.receiptMimeType || '')}')" class="btn-secondary h-6 px-2 rounded text-[10px]">${c.receiptMimeType === 'application/pdf' ? 'PDF' : '영수증'}</button>`
                : '';
              const checked = selectedExpenseClaimIds.has(String(c.id)) ? 'checked' : '';
              let rowBtns = receiptBtn;
              if (c.state === 'SUBMITTED') {
                if (canApprove) {
                  rowBtns += `<button type="button" onclick="decideExpenseClaim('${escHtml(c.id)}','APPROVE')" class="btn-primary h-6 px-2 rounded text-[10px]">승인·전기</button><button type="button" onclick="decideExpenseClaim('${escHtml(c.id)}','REJECT')" class="btn-secondary h-6 px-2 rounded text-[10px] text-[var(--error)]">반려</button>`;
                }
                rowBtns += `<button type="button" onclick="openExpenseClaimEditModal('${escHtml(c.id)}')" class="btn-secondary h-6 px-2 rounded text-[10px]">수정</button><button type="button" onclick="deleteExpenseClaimRow('${escHtml(c.id)}')" class="btn-secondary h-6 px-2 rounded text-[10px] text-[var(--error)]">삭제</button>`;
              } else if (c.state === 'REJECTED') {
                rowBtns += `<button type="button" onclick="requestExpenseClaimApproval('${escHtml(c.id)}')" class="btn-primary h-6 px-2 rounded text-[10px]">승인요청</button><button type="button" onclick="openExpenseClaimEditModal('${escHtml(c.id)}')" class="btn-secondary h-6 px-2 rounded text-[10px]">수정</button><button type="button" onclick="deleteExpenseClaimRow('${escHtml(c.id)}')" class="btn-secondary h-6 px-2 rounded text-[10px] text-[var(--error)]">삭제</button>`;
              } else if (c.state === 'APPROVED' && c.isReimbursable && c.reimbState !== 'PAID' && canApprove) {
                rowBtns += `<button type="button" onclick="reimburseExpenseClaimRow('${escHtml(c.id)}')" class="btn-secondary h-6 px-2 rounded text-[10px] text-[var(--primary)]">환급완료</button>`;
              }
              return `<tr class="hover:bg-[var(--content)]/50">
                <td class="p-2.5 text-center"><input type="checkbox" class="exp-claim-row-chk rounded border-[var(--border)] accent-[var(--primary)] cursor-pointer" ${checked} onchange="toggleExpenseClaimSelection('${escHtml(c.id)}', this.checked)" aria-label="${escHtml(c.claimNo)} 선택" /></td>
                <td class="p-2.5 whitespace-nowrap"><div class="font-mono font-semibold">${escHtml(c.claimNo)}</div><div class="text-[10px] text-[var(--muted-foreground)] tabular-nums">${escHtml(c.claimDate)}</div></td>
                <td class="p-2.5 whitespace-nowrap"><div class="font-medium">${escHtml(c.empName)} <span class="text-[10px] text-[var(--muted-foreground)]">${escHtml(c.paymentSource || '법인카드')}${c.cardLast4 ? `(*${escHtml(c.cardLast4)})` : ''}</span></div><div class="text-[10px] font-mono text-[var(--primary)]">${escHtml(c.projectCode || c.ownerEmail || '-')}</div></td>
                <td class="p-2.5 min-w-[160px]"><div class="font-medium">${escHtml(c.vendor)}</div><div class="text-[10px] text-[var(--muted-foreground)]">${escHtml(c.description || '-')}</div></td>
                <td class="p-2.5 whitespace-nowrap"><div>${escHtml(c.accountCode)}</div><div class="text-[10px] text-[var(--muted-foreground)]">부가세 ${c.deduct === 'N' ? '불공제' : '공제'}</div></td>
                <td class="p-2.5 text-right tabular-nums font-semibold whitespace-nowrap">${fmt((c.supplyAmt || 0) + (c.vatAmt || 0))}</td>
                <td class="p-2.5 whitespace-nowrap"><span class="px-1.5 py-0.5 rounded text-[10px] font-semibold ${badgeCls}">${escHtml(c.state)}</span>${c.linkedTxId ? `<div class="font-mono text-[10px] text-[var(--muted-foreground)] mt-0.5">${escHtml(c.linkedTxId)}</div>` : ''}${reimbTag}</td>
                <td class="p-2.5 text-right whitespace-nowrap"><div class="table-action-group">${rowBtns || '-'}</div></td>
              </tr>`;
            })
            .join('');
  } catch (err: any) {
    showToast(err?.message || '지출결의 조회 실패');
  }
}

let lastReimburseBankCsv = '';

function setExpenseSubTab(sub: 'MAIN' | 'VEHICLE' | 'TRIP' | 'GUARD'): void {
  const keys: Array<'MAIN' | 'VEHICLE' | 'TRIP' | 'GUARD'> = ['MAIN', 'VEHICLE', 'TRIP', 'GUARD'];
  for (const k of keys) {
    document.getElementById(`exp-sub-${k}`)?.classList.toggle('hidden', k !== sub);
    const btn = document.getElementById(`btn-exp-sub-${k}`);
    if (btn) {
      btn.className =
        k === sub
          ? 'px-3 py-1.5 rounded-lg text-[11px] font-semibold bg-[var(--primary)] text-[var(--primary-foreground)]'
          : 'px-3 py-1.5 rounded-lg text-[11px] font-medium bg-[var(--content)] text-[var(--muted-foreground)] border border-[var(--card-border)]';
    }
  }
  if (sub === 'VEHICLE') void loadVehicleLogs();
  if (sub === 'TRIP') void loadTripSettlements();
  if (sub === 'GUARD') void loadExpenseTaxGuardAndReimburse();
}

async function loadVehicleLogs(): Promise<void> {
  try {
    const res = await apiGet<any>('/api/expenses/vehicles');
    const sumEl = document.getElementById('exp-veh-summary');
    if (sumEl) {
      const cars: any[] = res.vehicleSummary || [];
      sumEl.innerHTML = cars.length
        ? cars
            .map(
              (c) => `<div class="p-3 rounded-xl bg-[var(--card)] border border-[var(--border)] space-y-1">
                <div class="flex items-center justify-between"><span class="font-semibold">${escHtml(c.vehicleNo)} · ${escHtml(c.vehicleName)}</span><span class="px-1.5 py-0.5 rounded bg-[var(--primary)]/15 text-[var(--primary)] text-[10px] font-semibold">업무 ${c.businessRatioPct}%</span></div>
                <div class="text-[11px] text-[var(--muted-foreground)]">${escHtml(c.taxRuleMode)}</div>
                <div class="flex justify-between tabular-nums text-[11px]"><span>총 ${c.totalDistanceKm}km (업무 ${c.businessDistanceKm}km)</span><span class="font-semibold">유류·통행 ${fmt(c.fuelTollKrw)}</span></div>
              </div>`
            )
            .join('')
        : `<div class="col-span-full p-3 rounded-xl bg-[var(--card)] border border-[var(--border)] text-[var(--muted-foreground)]">등록된 차량운행일지가 없습니다. 아래에서 차량 운행기록을 입력하면 업무사용비율 및 1,500만/800만 한도가 자동 계산됩니다.</div>`;
    }
    const tbody = document.getElementById('exp-veh-tbody');
    if (!tbody) return;
    const logs: any[] = res.logs || [];
    const pLbl: Record<string, string> = { BUSINESS: '업무용', COMMUTE: '출퇴근', PERSONAL: '사적사용' };
    tbody.innerHTML = logs.length
      ? logs
          .map(
            (r) => `<tr class="hover:bg-[var(--content)]/50">
              <td class="p-2.5 whitespace-nowrap"><div class="font-mono font-semibold">${escHtml(r.logNo)}</div><div class="text-[10px] text-[var(--muted-foreground)] tabular-nums">${escHtml(r.driveDate)}</div></td>
              <td class="p-2.5 whitespace-nowrap"><div class="font-medium">${escHtml(r.vehicleNo)} (${escHtml(r.vehicleName)})</div><div class="text-[10px] text-[var(--muted-foreground)]">${escHtml(r.empName)}</div></td>
              <td class="p-2.5">${escHtml(r.departure || '-')} → ${escHtml(r.destination || '-')}</td>
              <td class="p-2.5 whitespace-nowrap"><span class="px-1.5 py-0.5 rounded text-[10px] ${r.purpose === 'PERSONAL' ? 'bg-[var(--warning)]/15 text-[var(--warning)]' : 'bg-[var(--success)]/15 text-[var(--success)]'}">${pLbl[r.purpose] || r.purpose}</span></td>
              <td class="p-2.5 text-right tabular-nums whitespace-nowrap">${r.distanceKm}km (${r.businessKm}km)</td>
              <td class="p-2.5 text-right tabular-nums font-semibold whitespace-nowrap">${fmt(r.fuelTollKrw)}</td>
              <td class="p-2.5 text-right whitespace-nowrap"><div class="table-action-group"><button type="button" onclick="deleteVehicleLogRow('${escHtml(r.id)}')" class="btn-secondary h-6 px-2 rounded text-[10px] text-[var(--error)]">삭제</button></div></td>
            </tr>`
          )
          .join('')
      : `<tr><td colspan="7" class="py-5 text-center text-[var(--muted-foreground)]">운행 기록이 없습니다.</td></tr>`;
  } catch (err: any) {
    showToast(err?.message || '차량운행일지 조회 실패');
  }
}

async function submitVehicleLog(): Promise<void> {
  try {
    const res = await apiPost<any>('/api/expenses/vehicles', {
      vehicleNo: (document.getElementById('veh-no') as HTMLInputElement | null)?.value.trim() || '',
      vehicleName: (document.getElementById('veh-name') as HTMLInputElement | null)?.value.trim() || '',
      driveDate: (document.getElementById('veh-date') as HTMLInputElement | null)?.value || '',
      purpose: (document.getElementById('veh-purpose') as HTMLSelectElement | null)?.value || 'BUSINESS',
      departure: (document.getElementById('veh-dep') as HTMLInputElement | null)?.value.trim() || '',
      destination: (document.getElementById('veh-dest') as HTMLInputElement | null)?.value.trim() || '',
      distanceKm: Number((document.getElementById('veh-dist') as HTMLInputElement | null)?.value || 0),
      fuelTollKrw: Number((document.getElementById('veh-fuel') as HTMLInputElement | null)?.value || 0),
      createClaim: Boolean((document.getElementById('veh-create-claim') as HTMLInputElement | null)?.checked),
      empId: (document.getElementById('exp-emp') as HTMLSelectElement | null)?.value || '',
    });
    await loadVehicleLogs();
    if (res.claimId) await loadExpenseClaims();
    showToast(`차량운행일지 ${res.log?.logNo} 저장 완료${res.claimId ? ' · 차량유지비 결의 자동 생성' : ''}`);
  } catch (err: any) {
    showToast(err?.message || '운행일지 저장 실패');
  }
}

async function deleteVehicleLogRow(logId: string): Promise<void> {
  try {
    await apiDelete(`/api/expenses/vehicles/${encodeURIComponent(logId)}`);
    await loadVehicleLogs();
    showToast('운행일지가 삭제되었습니다.');
  } catch (err: any) {
    showToast(err?.message || '운행일지 삭제 실패');
  }
}

async function loadTripSettlements(): Promise<void> {
  try {
    const res = await apiGet<any>('/api/expenses/trips');
    const tbody = document.getElementById('exp-trp-tbody');
    if (!tbody) return;
    const trips: any[] = res.trips || [];
    const pkMap: Record<string, string> = { PERSONAL_CARD: '개인카드(환급)', CORP_CARD: '법인카드', CASH_SIMPLE: '현금·간이' };
    tbody.innerHTML = trips.length
      ? trips
          .map(
            (t) => `<tr class="hover:bg-[var(--content)]/50">
              <td class="p-2.5 whitespace-nowrap"><div class="font-mono font-semibold">${escHtml(t.tripNo)}</div><div class="text-[10px] text-[var(--muted-foreground)] tabular-nums">${escHtml(t.startDate)} ~ ${escHtml(t.endDate)} (${t.daysCount}일)</div></td>
              <td class="p-2.5"><div class="font-medium">${escHtml(t.empName)} · ${escHtml(t.title)}</div><div class="text-[10px] text-[var(--muted-foreground)]">${escHtml(t.destination)} ${t.projectCode ? `· ${escHtml(t.projectCode)}` : ''}</div></td>
              <td class="p-2.5 text-right tabular-nums whitespace-nowrap"><div class="font-semibold">${fmt(t.totalKrw)}</div><div class="text-[10px] text-[var(--muted-foreground)]">일비 ${fmt(t.perDiemTotalKrw)} · 숙박 ${fmt(t.lodgingKrw)} · 교통 ${fmt(t.transportKrw)}</div></td>
              <td class="p-2.5 whitespace-nowrap"><div>${pkMap[t.paymentKind] || t.paymentKind}</div><span class="px-1.5 py-0.5 rounded text-[10px] font-semibold ${t.state === 'APPROVED' ? 'bg-[var(--success)]/15 text-[var(--success)]' : 'bg-[var(--warning)]/15 text-[var(--warning)]'}">${escHtml(t.state)}</span></td>
              <td class="p-2.5 text-right whitespace-nowrap"><div class="table-action-group">${
                t.state === 'DRAFT'
                  ? `<button type="button" onclick="convertTripToClaimRow('${escHtml(t.id)}')" class="btn-primary h-6 px-2 rounded text-[10px]">지출결의 전환</button><button type="button" onclick="deleteTripSettlementRow('${escHtml(t.id)}')" class="btn-secondary h-6 px-2 rounded text-[10px] text-[var(--error)]">삭제</button>`
                  : `<span class="text-[10px] text-[var(--muted-foreground)]">상신완료</span>`
              }</div></td>
            </tr>`
          )
          .join('')
      : `<tr><td colspan="5" class="py-5 text-center text-[var(--muted-foreground)]">작성된 출장비 정산서가 없습니다.</td></tr>`;
  } catch (err: any) {
    showToast(err?.message || '출장비 정산서 조회 실패');
  }
}

async function submitTripSettlement(): Promise<void> {
  try {
    const res = await apiPost<any>('/api/expenses/trips', {
      title: (document.getElementById('trp-title') as HTMLInputElement | null)?.value.trim() || '',
      destination: (document.getElementById('trp-dest') as HTMLInputElement | null)?.value.trim() || '',
      startDate: (document.getElementById('trp-start') as HTMLInputElement | null)?.value || '',
      endDate: (document.getElementById('trp-end') as HTMLInputElement | null)?.value || '',
      paymentKind: (document.getElementById('trp-pkind') as HTMLSelectElement | null)?.value || 'PERSONAL_CARD',
      perDiemDailyKrw: Number((document.getElementById('trp-perdiem') as HTMLInputElement | null)?.value || 0),
      lodgingKrw: Number((document.getElementById('trp-lodging') as HTMLInputElement | null)?.value || 0),
      transportKrw: Number((document.getElementById('trp-transport') as HTMLInputElement | null)?.value || 0),
      mealMiscKrw: Number((document.getElementById('trp-meal') as HTMLInputElement | null)?.value || 0),
      projectCode: (document.getElementById('trp-project') as HTMLInputElement | null)?.value.trim().toUpperCase() || '',
      empId: (document.getElementById('exp-emp') as HTMLSelectElement | null)?.value || '',
    });
    await loadTripSettlements();
    showToast(`출장 정산서 ${res.trip?.tripNo} (${fmt(res.trip?.totalKrw || 0)}) 등록 완료`);
  } catch (err: any) {
    showToast(err?.message || '출장 정산서 등록 실패');
  }
}

async function convertTripToClaimRow(tripId: string): Promise<void> {
  try {
    const res = await apiPost<any>(`/api/expenses/trips/${encodeURIComponent(tripId)}/submit-claim`, {});
    await loadTripSettlements();
    await loadExpenseClaims();
    showToast(`출장 정산 ${res.trip?.tripNo} → 지출결의 ${res.claim?.claimNo} 상신 완료`);
  } catch (err: any) {
    showToast(err?.message || '출장 지출결의 전환 실패');
  }
}

async function deleteTripSettlementRow(tripId: string): Promise<void> {
  try {
    await apiDelete(`/api/expenses/trips/${encodeURIComponent(tripId)}`);
    await loadTripSettlements();
    showToast('출장 정산서가 삭제되었습니다.');
  } catch (err: any) {
    showToast(err?.message || '출장 정산서 삭제 실패');
  }
}

async function loadExpenseTaxGuardAndReimburse(): Promise<void> {
  const execBar = document.getElementById('exp-reimb-exec-bar');
  const canApprove = hasPerm('ledger_edit') || hasPerm('payroll_edit');
  if (execBar) execBar.classList.toggle('hidden', !canApprove);

  try {
    const [guardRes, rmbRes] = await Promise.all([
      apiGet<any>('/api/expenses/tax-guard'),
      apiGet<any>('/api/expenses/reimburse-batches'),
    ]);
    const unpaidBadge = document.getElementById('exp-reimb-unpaid-badge');
    if (unpaidBadge) unpaidBadge.textContent = `미환급 ${rmbRes.unpaidCount || 0}건 · ${fmt(rmbRes.unpaidTotalKrw || 0)}`;

    const rmbBody = document.getElementById('exp-rmb-tbody');
    if (rmbBody) {
      const batches: any[] = rmbRes.batches || [];
      rmbBody.innerHTML = batches.length
        ? batches
            .map((b) => {
              const emps = (b.empSummary || []).map((e: any) => `${escHtml(e.empName)}(${fmt(e.totalKrw)})`).join(', ');
              return `<tr class="hover:bg-[var(--content)]/50">
                <td class="p-2 font-mono">${escHtml(b.batchNo)} · ${escHtml(b.payMonth)}</td>
                <td class="p-2">${b.payoutMethod === 'PAYROLL_ADD' ? '급여합산' : '계좌이체(CMS)'} · ${escHtml(b.executedBy)}</td>
                <td class="p-2 text-right tabular-nums font-semibold">${b.totalClaims}건 · ${fmt(b.totalKrw)}</td>
                <td class="p-2 text-[11px] text-[var(--muted-foreground)]">${emps || '-'}</td>
              </tr>`;
            })
            .join('')
        : `<tr><td colspan="4" class="py-4 text-center text-[var(--muted-foreground)]">실행된 개인카드 일괄 환급 배치가 없습니다.</td></tr>`;
    }

    const gs = guardRes.summary || {};
    const gSumEl = document.getElementById('exp-guard-summary');
    if (gSumEl) {
      gSumEl.textContent = `점검 ${gs.totalScanned || 0}건 · 고위험 ${gs.highCount || 0}건 · 주의 ${gs.warnCount || 0}건`;
    }
    const gBody = document.getElementById('exp-guard-tbody');
    if (gBody) {
      const flags: any[] = guardRes.flags || [];
      gBody.innerHTML = flags.length
        ? flags
            .map(
              (f) => `<tr class="hover:bg-[var(--content)]/50">
                <td class="p-2"><span class="px-1.5 py-0.5 rounded text-[10px] font-semibold ${f.severity === 'HIGH' ? 'bg-[var(--error)]/15 text-[var(--error)]' : 'bg-[var(--warning)]/15 text-[var(--warning)]'}">${escHtml(f.severity)}</span><div class="mt-0.5 font-medium">${escHtml(f.title)}</div></td>
                <td class="p-2 font-mono">${escHtml(f.claimNo)}<div class="text-[10px] text-[var(--muted-foreground)]">${escHtml(f.claimDate)}</div></td>
                <td class="p-2"><div class="font-medium">${escHtml(f.vendor)}</div><div class="tabular-nums font-semibold">${fmt(f.totalAmt)}</div></td>
                <td class="p-2 text-[11px] text-[var(--muted-foreground)]">${escHtml(f.advice)}</td>
              </tr>`
            )
            .join('')
        : `<tr><td colspan="4" class="py-5 text-center text-[var(--success)] font-medium">탐지된 세무 리스크(주말·심야·불공제 누락·3만원 초과)가 없습니다.</td></tr>`;
    }
  } catch (err: any) {
    showToast(err?.message || '환급·세무가드 조회 실패');
  }
}

function downloadReimburseBankCsv(): void {
  if (!lastReimburseBankCsv) return;
  const blob = new Blob([lastReimburseBankCsv], { type: 'text/csv;charset=utf-8;' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = `jeolsemiein_reimburse_${new Date().toISOString().slice(0, 10)}.csv`;
  a.click();
  URL.revokeObjectURL(a.href);
}

async function executePersonalReimburseBatch(): Promise<void> {
  try {
    const res = await apiPost<any>('/api/expenses/reimburse-batches/execute', {
      payMonth: (document.getElementById('rmb-month') as HTMLInputElement | null)?.value || '',
      payoutMethod: (document.getElementById('rmb-method') as HTMLSelectElement | null)?.value || 'CMS_TRANSFER',
    });
    lastReimburseBankCsv = String(res.bankCsv || '');
    document.getElementById('btn-rmb-csv')?.classList.toggle('hidden', !lastReimburseBankCsv);
    downloadReimburseBankCsv();
    await loadExpenseTaxGuardAndReimburse();
    await loadExpenseClaims();
    showToast(`개인카드 환급 배치 ${res.batch?.batchNo} (${res.batch?.totalClaims}건 · ${fmt(res.batch?.totalKrw || 0)}) 완료`);
  } catch (err: any) {
    showToast(err?.message || '일괄 환급 실행 실패');
  }
}

async function submitExpenseClaim(): Promise<void> {
  const empId = (document.getElementById('exp-emp') as HTMLSelectElement | null)?.value || '';
  const claimDate = (document.getElementById('exp-date') as HTMLInputElement | null)?.value || '';
  const expenseCategory = (document.getElementById('exp-category') as HTMLSelectElement | null)?.value || 'CORP_CARD';
  const vendor = (document.getElementById('exp-vendor') as HTMLInputElement | null)?.value.trim() || '';
  const supplyAmt = Number((document.getElementById('exp-supply') as HTMLInputElement | null)?.value || 0);
  const vatAmt = Number((document.getElementById('exp-vat') as HTMLInputElement | null)?.value || 0);
  const accountCode = (document.getElementById('exp-acct') as HTMLSelectElement | null)?.value || '관리비';
  const projectCode = (document.getElementById('exp-project') as HTMLInputElement | null)?.value.trim().toUpperCase() || '';
  const description = (document.getElementById('exp-desc') as HTMLInputElement | null)?.value.trim() || '';
  try {
    const res = await apiPost<any>('/api/payroll/expenses', {
      empId,
      claimDate,
      expenseCategory,
      vendor,
      supplyAmt,
      vatAmt,
      accountCode,
      projectCode,
      description
    });
    await loadExpenseClaims();
    const warnMsg = res.budgetCheck?.isOver
      ? ` (주의: ${accountCode} 예산 ${res.budgetCheck.utilizationPct}% 초과!)`
      : '';
    showToast(`지출결의 ${res.claim?.claimNo || ''} 상신 완료${warnMsg}`);
    void loadUnifiedNotifications();
  } catch (err: any) {
    showToast(err?.message || '지출결의 상신 실패');
  }
}

async function decideExpenseClaim(claimId: string, decision: 'APPROVE' | 'REJECT'): Promise<void> {
  try {
    const res = await apiPost<any>(`/api/payroll/expenses/${encodeURIComponent(claimId)}/decide`, { decision });
    if (res.ledgerRow) {
      ledgerRows.unshift(res.ledgerRow);
      renderLedger();
      renderDashboard(false);
    }
    await loadExpenseClaims();
    void loadUnifiedNotifications();
    showToast(
      decision === 'APPROVE'
        ? `승인 완료 · 원장 전표(${res.ledgerRow?.id || ''}) 자동 전기`
        : '지출결의가 반려되었습니다.'
    );
  } catch (err: any) {
    showToast(err?.message || '지출결의 결재 실패');
  }
}

async function deleteExpenseClaimRow(claimId: string): Promise<void> {
  try {
    await apiDelete(`/api/payroll/expenses/${encodeURIComponent(claimId)}`);
    selectedExpenseClaimIds.delete(claimId);
    await loadExpenseClaims();
    void loadUnifiedNotifications();
    showToast('지출결의가 삭제되었습니다.');
  } catch (err: any) {
    showToast(err?.message || '지출결의 삭제 실패');
  }
}

function openExpenseClaimEditModal(claimId: string): void {
  const claim = cachedExpenseClaims.find((c) => String(c.id) === String(claimId));
  if (!claim) {
    showToast('수정할 경비 지출결의를 찾을 수 없습니다.');
    return;
  }
  if (claim.state === 'APPROVED') {
    showToast('이미 승인·원장 전기된 경비 지출결의는 수정할 수 없습니다.');
    return;
  }
  (document.getElementById('exp-edit-id') as HTMLInputElement).value = String(claim.id);
  const noEl = document.getElementById('exp-edit-claim-no');
  if (noEl) noEl.textContent = `${claim.claimNo} · ${claim.empName} (${claim.state})`;
  (document.getElementById('exp-edit-date') as HTMLInputElement).value = String(claim.claimDate || '2026-12-16').slice(0, 10);
  (document.getElementById('exp-edit-category') as HTMLSelectElement).value = String(claim.expenseCategory || 'CORP_CARD');
  (document.getElementById('exp-edit-vendor') as HTMLInputElement).value = String(claim.vendor || '');
  (document.getElementById('exp-edit-supply') as HTMLInputElement).value = String(claim.supplyAmt || 0);
  (document.getElementById('exp-edit-vat') as HTMLInputElement).value = String(claim.vatAmt || 0);
  (document.getElementById('exp-edit-acct') as HTMLSelectElement).value = String(claim.accountCode || '관리비');
  (document.getElementById('exp-edit-deduct') as HTMLSelectElement).value = String(claim.deduct || 'Y');
  (document.getElementById('exp-edit-project') as HTMLInputElement).value = String(claim.projectCode || '');
  (document.getElementById('exp-edit-desc') as HTMLInputElement).value = String(claim.description || '');
  const resChk = document.getElementById('exp-edit-resubmit') as HTMLInputElement | null;
  if (resChk) resChk.checked = claim.state === 'REJECTED' || claim.state === 'SUBMITTED';
  document.getElementById('exp-edit-claim-modal')?.classList.remove('hidden');
}

function openSelectedExpenseClaimEdit(): void {
  const ids = Array.from(selectedExpenseClaimIds);
  if (ids.length === 0) {
    showToast('수정할 경비 지출결의를 1건 체크하세요.');
    return;
  }
  if (ids.length > 1) {
    showToast('수정은 1건만 선택해서 진행할 수 있습니다.');
    return;
  }
  openExpenseClaimEditModal(ids[0]);
}

function closeExpenseClaimEditModal(): void {
  document.getElementById('exp-edit-claim-modal')?.classList.add('hidden');
}

async function saveExpenseClaimEdit(): Promise<void> {
  const claimId = (document.getElementById('exp-edit-id') as HTMLInputElement | null)?.value || '';
  if (!claimId) return;
  try {
    await apiPut<any>(`/api/payroll/expenses/${encodeURIComponent(claimId)}`, {
      claimDate: (document.getElementById('exp-edit-date') as HTMLInputElement | null)?.value || '',
      expenseCategory: (document.getElementById('exp-edit-category') as HTMLSelectElement | null)?.value || 'CORP_CARD',
      vendor: (document.getElementById('exp-edit-vendor') as HTMLInputElement | null)?.value.trim() || '',
      supplyAmt: Number((document.getElementById('exp-edit-supply') as HTMLInputElement | null)?.value || 0),
      vatAmt: Number((document.getElementById('exp-edit-vat') as HTMLInputElement | null)?.value || 0),
      accountCode: (document.getElementById('exp-edit-acct') as HTMLSelectElement | null)?.value || '관리비',
      deduct: (document.getElementById('exp-edit-deduct') as HTMLSelectElement | null)?.value || 'Y',
      projectCode: (document.getElementById('exp-edit-project') as HTMLInputElement | null)?.value.trim().toUpperCase() || '',
      description: (document.getElementById('exp-edit-desc') as HTMLInputElement | null)?.value.trim() || '',
      resubmit: Boolean((document.getElementById('exp-edit-resubmit') as HTMLInputElement | null)?.checked),
    });
    closeExpenseClaimEditModal();
    await loadExpenseClaims();
    void loadUnifiedNotifications();
    showToast('경비 지출결의가 수정되었습니다.');
  } catch (err: any) {
    showToast(err?.message || '지출결의 수정 실패');
  }
}

async function requestExpenseClaimApproval(claimId: string): Promise<void> {
  try {
    const res = await apiPost<any>('/api/payroll/expenses/bulk-action', {
      claimIds: [claimId],
      action: 'REQUEST_APPROVAL',
    });
    await loadExpenseClaims();
    void loadUnifiedNotifications();
    showToast(res.processedCount > 0 ? '승인 요청(재상신)이 완료되었습니다.' : res.skipped?.[0]?.reason || '승인 요청 대상이 아닙니다.');
  } catch (err: any) {
    showToast(err?.message || '승인 요청 실패');
  }
}

async function bulkExpenseAction(action: 'REQUEST_APPROVAL' | 'APPROVE' | 'REJECT' | 'DELETE'): Promise<void> {
  const claimIds = Array.from(selectedExpenseClaimIds);
  if (claimIds.length === 0) {
    showToast('처리할 경비 지출결의를 체크박스로 선택하세요.');
    return;
  }
  let rejectReason = '';
  if (action === 'REJECT') {
    const r = window.prompt(`선택한 ${claimIds.length}건을 반려합니다. 반려 사유(선택):`, '');
    if (r === null) return;
    rejectReason = r.trim();
  } else if (action === 'DELETE') {
    if (!window.confirm(`선택한 ${claimIds.length}건의 미승인 경비 지출결의를 삭제하시겠습니까?`)) return;
  }
  try {
    const res = await apiPost<any>('/api/payroll/expenses/bulk-action', {
      claimIds,
      action,
      rejectReason,
    });
    if (action === 'DELETE' && Array.isArray(res.processedIds)) {
      res.processedIds.forEach((id: string) => selectedExpenseClaimIds.delete(String(id)));
    } else if (action === 'APPROVE' && (res.postedTxIds || []).length > 0) {
      const boot = await apiGet<any>('/api/bootstrap');
      if (Array.isArray(boot.ledgerRows)) {
        ledgerRows = boot.ledgerRows;
        renderLedger();
      }
      renderDashboard(false);
    }
    await loadExpenseClaims();
    void loadUnifiedNotifications();
    const labelMap: Record<string, string> = {
      REQUEST_APPROVAL: '승인 요청',
      APPROVE: '일괄 승인·원장 전기',
      REJECT: '일괄 반려',
      DELETE: '일괄 삭제',
    };
    const skipTxt = res.skippedCount > 0 ? ` (제외 ${res.skippedCount}건)` : '';
    showToast(`${labelMap[action] || action} ${res.processedCount || 0}건 완료${skipTxt}`);
  } catch (err: any) {
    showToast(err?.message || '경비 일괄 처리 실패');
  }
}

async function loadBudgetBva(): Promise<void> {
  const yr = Number((document.getElementById('bva-year-sel') as HTMLSelectElement | null)?.value || 2026);
  try {
    const res = await apiGet<any>(`/api/erp/budgets?year=${yr}`);
    const kpiEl = document.getElementById('mdm-budget-kpis');
    if (kpiEl) {
      const k = res.kpis || {};
      kpiEl.innerHTML = `
        <div class="p-3.5 rounded-xl bg-[var(--card)] border border-[var(--border)]"><div class="text-[var(--muted-foreground)]">${yr}년 총 편성 예산</div><div class="text-xl font-semibold tabular-nums mt-1">${fmt(k.totalBudgetKrw || 0)}</div></div>
        <div class="p-3.5 rounded-xl bg-[var(--card)] border border-[var(--border)]"><div class="text-[var(--muted-foreground)]">누적 집행 실적</div><div class="text-xl font-semibold tabular-nums mt-1 text-[var(--primary)]">${fmt(k.totalActualKrw || 0)}</div></div>
        <div class="p-3.5 rounded-xl bg-[var(--card)] border border-[var(--border)]"><div class="text-[var(--muted-foreground)]">집행률 (BVA)</div><div class="text-xl font-semibold tabular-nums mt-1">${k.overallPct || 0}%</div></div>
        <div class="p-3.5 rounded-xl bg-[var(--card)] border border-[var(--border)]"><div class="text-[var(--muted-foreground)]">주의 · 초과 항목</div><div class="text-xl font-semibold tabular-nums mt-1 ${k.overCount > 0 ? 'text-[var(--error)]' : 'text-[var(--success)]'}">${k.overCount || 0}초과 / ${k.warnCount || 0}주의</div></div>
      `;
    }
    const tbody = document.getElementById('mdm-budget-tbody');
    if (!tbody) return;
    const canEdit = hasPerm('ledger_edit') || hasPerm('mdm_edit');
    const rows: any[] = res.budgets || [];
    tbody.innerHTML =
      rows.length === 0
        ? `<tr><td colspan="8" class="py-6 text-center text-[var(--muted-foreground)]">편성된 예산이 없습니다.</td></tr>`
        : rows
            .map((b) => {
              const colorVar = b.status === 'OVER' ? 'var(--error)' : b.status === 'WARN' ? 'var(--warning)' : 'var(--success)';
              const pctW = Math.min(100, Math.max(0, Number(b.utilizationPct || 0)));
              return `<tr class="hover:bg-[var(--content)]/50">
                <td class="p-2.5 font-medium">${escHtml(b.dept)}</td>
                <td class="p-2.5">${escHtml(b.accountCode)}</td>
                <td class="p-2.5 text-right tabular-nums">${fmt(b.annualBudgetKrw)}</td>
                <td class="p-2.5 text-right tabular-nums font-medium">${fmt(b.actualKrw)}</td>
                <td class="p-2.5 text-right tabular-nums ${b.remainingKrw < 0 ? 'text-[var(--error)] font-semibold' : ''}">${fmt(b.remainingKrw)}</td>
                <td class="p-2.5">
                  <div class="flex items-center gap-2">
                    <div class="flex-1 h-2 rounded-full bg-[var(--content)] overflow-hidden"><div class="h-full rounded-full" style="width:${pctW}%; background:${colorVar}"></div></div>
                    <span class="tabular-nums text-[11px] font-semibold w-12 text-right">${b.utilizationPct}%</span>
                  </div>
                </td>
                <td class="p-2.5"><span class="px-1.5 py-0.5 rounded text-[10px] font-semibold" style="color:${colorVar}; background:var(--content)">${b.status === 'OVER' ? '초과' : b.status === 'WARN' ? '주의' : '안정'}</span></td>
                <td class="p-2.5 text-right">${canEdit ? `<button type="button" onclick="deleteBudgetRow('${escHtml(b.id)}')" class="btn-secondary h-6 px-2 rounded text-[10px] text-[var(--error)]">삭제</button>` : '-'}</td>
              </tr>`;
            })
            .join('');
  } catch (err: any) {
    showToast(err?.message || '예산 현황 조회 실패');
  }
}

async function saveBudgetRow(): Promise<void> {
  const budgetYear = Number((document.getElementById('bva-year-sel') as HTMLSelectElement | null)?.value || 2026);
  const dept = (document.getElementById('bva-dept') as HTMLInputElement | null)?.value.trim() || '전사공통';
  const accountCode = (document.getElementById('bva-acct') as HTMLSelectElement | null)?.value || '관리비';
  const annualBudgetKrw = Number((document.getElementById('bva-amt') as HTMLInputElement | null)?.value || 0);
  const warnThresholdPct = Number((document.getElementById('bva-warn') as HTMLInputElement | null)?.value || 85);
  try {
    await apiPost('/api/erp/budgets', { budgetYear, dept, accountCode, annualBudgetKrw, warnThresholdPct });
    await loadBudgetBva();
    void loadUnifiedNotifications();
    showToast(`${dept} · ${accountCode} 예산이 저장되었습니다.`);
  } catch (err: any) {
    showToast(err?.message || '예산 저장 실패');
  }
}

async function deleteBudgetRow(budgetId: string): Promise<void> {
  try {
    await apiDelete(`/api/erp/budgets/${encodeURIComponent(budgetId)}`);
    await loadBudgetBva();
    showToast('예산 항목이 삭제되었습니다.');
  } catch (err: any) {
    showToast(err?.message || '예산 삭제 실패');
  }
}

async function loadProjectsPnl(): Promise<void> {
  try {
    const res = await apiGet<any>('/api/erp/projects');
    const kpiEl = document.getElementById('mdm-project-kpis');
    if (kpiEl) {
      const k = res.kpis || {};
      kpiEl.innerHTML = `
        <div class="p-3.5 rounded-xl bg-[var(--card)] border border-[var(--border)]"><div class="text-[var(--muted-foreground)]">진행 프로젝트</div><div class="text-xl font-semibold tabular-nums mt-1">${k.projectCount || 0}건</div></div>
        <div class="p-3.5 rounded-xl bg-[var(--card)] border border-[var(--border)]"><div class="text-[var(--muted-foreground)]">누적 프로젝트 매출</div><div class="text-xl font-semibold tabular-nums mt-1">${fmt(k.totalRevenueKrw || 0)}</div></div>
        <div class="p-3.5 rounded-xl bg-[var(--card)] border border-[var(--border)]"><div class="text-[var(--muted-foreground)]">총 투입원가·경비</div><div class="text-xl font-semibold tabular-nums mt-1">${fmt(k.totalCostKrw || 0)}</div></div>
        <div class="p-3.5 rounded-xl bg-[var(--card)] border border-[var(--border)]"><div class="text-[var(--muted-foreground)]">평균 프로젝트 순마진</div><div class="text-xl font-semibold tabular-nums mt-1 text-[var(--primary)]">${k.avgMarginPct || 0}%</div></div>
      `;
    }
    const tbody = document.getElementById('mdm-project-tbody');
    if (!tbody) return;
    const canEdit = hasPerm('sales_edit') || hasPerm('mdm_edit') || hasPerm('ledger_edit');
    const prjs: any[] = res.projects || [];
    tbody.innerHTML =
      prjs.length === 0
        ? `<tr><td colspan="8" class="py-6 text-center text-[var(--muted-foreground)]">등록된 프로젝트가 없습니다.</td></tr>`
        : prjs
            .map((p) => {
              const stCls =
                p.status === 'LOSS'
                  ? 'bg-[var(--error)]/15 text-[var(--error)]'
                  : p.status === 'LOW_MARGIN'
                    ? 'bg-[var(--warning)]/15 text-[var(--warning)]'
                    : 'bg-[var(--success)]/15 text-[var(--success)]';
              return `<tr class="hover:bg-[var(--content)]/50">
                <td class="p-2.5"><div class="font-mono font-semibold">${escHtml(p.projectCode)}</div><div class="font-medium">${escHtml(p.name)}</div></td>
                <td class="p-2.5"><div>${escHtml(p.projectType)}</div><div class="text-[10px] font-mono text-[var(--muted-foreground)]">${escHtml(p.linkedSoNo || '-')}</div></td>
                <td class="p-2.5 text-right tabular-nums">${fmt(p.revenueKrw)}</td>
                <td class="p-2.5 text-right tabular-nums">${fmt(p.woCostKrw)}</td>
                <td class="p-2.5 text-right tabular-nums">${fmt(p.directExpKrw)}</td>
                <td class="p-2.5 text-right tabular-nums font-semibold ${p.grossProfitKrw < 0 ? 'text-[var(--error)]' : 'text-[var(--primary)]'}">${fmt(p.grossProfitKrw)} (${p.marginPct}%)</td>
                <td class="p-2.5"><span class="px-1.5 py-0.5 rounded text-[10px] font-semibold ${stCls}">${escHtml(p.status)}</span></td>
                <td class="p-2.5 text-right">${canEdit ? `<button type="button" onclick="deleteProjectRow('${escHtml(p.id)}')" class="btn-secondary h-6 px-2 rounded text-[10px] text-[var(--error)]">삭제</button>` : '-'}</td>
              </tr>`;
            })
            .join('');
  } catch (err: any) {
    showToast(err?.message || '프로젝트 손익 조회 실패');
  }
}

async function saveProjectRow(): Promise<void> {
  const projectCode = (document.getElementById('prj-code') as HTMLInputElement | null)?.value.trim().toUpperCase() || '';
  const name = (document.getElementById('prj-name') as HTMLInputElement | null)?.value.trim() || '';
  const projectType = (document.getElementById('prj-type') as HTMLSelectElement | null)?.value || 'CUSTOMER_ORDER';
  const linkedSoNo = (document.getElementById('prj-so') as HTMLInputElement | null)?.value.trim().toUpperCase() || '';
  const budgetCostKrw = Number((document.getElementById('prj-budget') as HTMLInputElement | null)?.value || 0);
  try {
    const res = await apiPost<any>('/api/erp/projects', { projectCode, name, projectType, linkedSoNo, budgetCostKrw });
    await loadProjectsPnl();
    showToast(`프로젝트 ${res.project?.projectCode || ''} 저장 완료`);
  } catch (err: any) {
    showToast(err?.message || '프로젝트 저장 실패');
  }
}

async function deleteProjectRow(projectId: string): Promise<void> {
  try {
    await apiDelete(`/api/erp/projects/${encodeURIComponent(projectId)}`);
    await loadProjectsPnl();
    showToast('프로젝트가 삭제되었습니다.');
  } catch (err: any) {
    showToast(err?.message || '프로젝트 삭제 실패');
  }
}

function _selectedClosingYm(): string {
  const el = document.getElementById('closing-period-ym') as HTMLInputElement | null;
  return el?.value?.trim() || '2026-12';
}

async function loadClosingCockpit(): Promise<void> {
  const ym = _selectedClosingYm();
  try {
    const res = await apiGet<any>(`/api/finance/closing-cockpit?periodYm=${encodeURIComponent(ym)}`);
    const bar = document.getElementById('closing-progress-bar');
    const lbl = document.getElementById('closing-progress-label');
    const lockTxt = document.getElementById('closing-lock-status-text');
    const lockBtn = document.getElementById('btn-closing-lock') as HTMLButtonElement | null;
    if (bar) bar.style.width = `${Math.min(100, Number(res.readinessPct || 0))}%`;
    if (lbl) lbl.textContent = `${res.doneCount || 0} / ${res.totalSteps || 10} (${res.readinessPct || 0}%)`;
    if (lockTxt) {
      lockTxt.textContent = res.isLocked
        ? `${res.periodYm} 회계·재고 기간 마감 잠금됨 (${res.lockNote || '소급 수정 차단'})`
        : `${res.periodYm} 마감 점검 진행 중 — 미완료 항목을 조치한 뒤 잠금할 수 있습니다.`;
    }
    if (lockBtn) {
      lockBtn.disabled = Boolean(res.isLocked);
      lockBtn.textContent = res.isLocked ? '마감 잠금 완료' : '당월 마감 잠금';
    }
    const tbody = document.getElementById('closing-steps-tbody');
    if (tbody) {
      tbody.innerHTML = (res.steps || [])
        .map((s: any) => {
          const isDone = s.status === 'DONE';
          const isInfo = s.status === 'INFO';
          const badgeStyle = isDone
            ? 'background:color-mix(in srgb,var(--primary) 16%,transparent);color:var(--primary)'
            : isInfo
              ? 'background:var(--content);color:var(--muted-foreground)'
              : 'background:color-mix(in srgb,var(--warning) 18%,transparent);color:var(--warning)';
          const badgeText = isDone ? '완료' : isInfo ? '참고' : `확인 (${s.pendingCount || 0})`;
          return `<tr class="hover:bg-[var(--content)]/60">
            <td class="p-2.5 font-mono font-semibold">${s.stepNo}단계</td>
            <td class="p-2.5 font-medium">${escHtml(s.title)}</td>
            <td class="p-2.5"><span class="px-2 py-0.5 rounded text-[11px] font-semibold whitespace-nowrap" style="${badgeStyle}">${escHtml(badgeText)}</span></td>
            <td class="p-2.5 text-[var(--muted-foreground)]">${escHtml(s.detail)}</td>
            <td class="p-2.5 text-right"><button type="button" onclick="jumpToClosingStep('${escHtml(s.actionTab)}','${escHtml(s.actionSubTab || '')}')" class="btn-secondary h-7 px-2.5 rounded text-[11px] font-medium whitespace-nowrap">바로 이동</button></td>
          </tr>`;
        })
        .join('');
    }
  } catch (err: any) {
    showToast(err?.message || '결산 콕핏 조회 실패');
  }
}

function jumpToClosingStep(tab: string, subTab: string): void {
  if (!tab) return;
  if (tab === 'payroll' && (subTab === 'EXPENSE' || subTab.startsWith('EXPENSE_'))) {
    switchTab('expenses');
    setExpenseSubTab(subTab.startsWith('EXPENSE_') ? (subTab.replace('EXPENSE_', '') as any) : 'MAIN');
    return;
  }
  switchTab(tab);
  if (tab === 'mdm' && subTab) {
    setMdmSubTab(subTab as any);
  } else if (tab === 'payroll' && subTab) {
    setPayrollSubTab(subTab as any);
  } else if (tab === 'expenses') {
    setExpenseSubTab((subTab as any) || 'MAIN');
  } else if (tab === 'purchasing' && subTab) {
    setPurchSubTab(subTab as any);
  } else if (tab === 'inventory' && subTab) {
    setInvSubTab(subTab as any);
  }
}

async function lockClosingPeriodNow(): Promise<void> {
  const ym = _selectedClosingYm();
  try {
    await apiPost('/api/mdm/period-locks', {
      periodYm: ym,
      locked: true,
      note: `${ym} 결산 마감 콕핏 원클릭 잠금`,
    });
    showToast(`${ym} 기간 마감 잠금이 완료되었습니다.`);
    await Promise.all([loadClosingCockpit(), loadMdmSummary()]);
  } catch (err: any) {
    showToast(err?.message || '마감 잠금 실패');
  }
}

function _readFxRatesOverride(): Record<string, number> | undefined {
  const usd = Number((document.getElementById('fx-rate-usd') as HTMLInputElement | null)?.value || 0);
  const eur = Number((document.getElementById('fx-rate-eur') as HTMLInputElement | null)?.value || 0);
  const out: Record<string, number> = {};
  if (usd > 0) out.USD = usd;
  if (eur > 0) out.EUR = eur;
  return Object.keys(out).length ? out : undefined;
}

function _renderFxRevaluation(res: any): void {
  const usdInput = document.getElementById('fx-rate-usd') as HTMLInputElement | null;
  const eurInput = document.getElementById('fx-rate-eur') as HTMLInputElement | null;
  if (usdInput && res.ratesUsed?.USD && !usdInput.dataset.edited) usdInput.value = String(res.ratesUsed.USD);
  if (eurInput && res.ratesUsed?.EUR && !eurInput.dataset.edited) eurInput.value = String(res.ratesUsed.EUR);
  const postBtn = document.getElementById('btn-fx-post') as HTMLButtonElement | null;
  if (postBtn) {
    const posted = Boolean(res.alreadyPostedTxId);
    postBtn.disabled = posted;
    postBtn.textContent = posted ? `전기 완료 (${res.alreadyPostedTxId})` : '외화평가 전표 원장 반영';
  }
  const kpiEl = document.getElementById('fx-reval-kpis');
  if (kpiEl) {
    const net = Number(res.netFxDiffKrw || 0);
    const netColor = net >= 0 ? 'var(--primary)' : 'var(--danger)';
    kpiEl.innerHTML = `
      <div class="p-3 rounded-lg bg-[var(--content)] border border-[var(--border)]"><div class="text-[11px] text-[var(--muted-foreground)]">미결 외화 채권·채무</div><div class="text-base font-semibold tabular-nums mt-0.5">${res.openDocCount || 0}건</div></div>
      <div class="p-3 rounded-lg bg-[var(--content)] border border-[var(--border)]"><div class="text-[11px] text-[var(--muted-foreground)]">외화환산이익 합계</div><div class="text-base font-semibold tabular-nums mt-0.5 text-[var(--primary)]">+${fmt(res.totalGainKrw || 0)}원</div></div>
      <div class="p-3 rounded-lg bg-[var(--content)] border border-[var(--border)]"><div class="text-[11px] text-[var(--muted-foreground)]">외화환산손실 합계</div><div class="text-base font-semibold tabular-nums mt-0.5 text-[var(--danger)]">-${fmt(res.totalLossKrw || 0)}원</div></div>
      <div class="p-3 rounded-lg bg-[var(--content)] border border-[var(--border)]"><div class="text-[11px] text-[var(--muted-foreground)]">순 외화평가손익</div><div class="text-base font-semibold tabular-nums mt-0.5" style="color:${netColor}">${net >= 0 ? '+' : ''}${fmt(net)}원</div></div>`;
  }
  const tbody = document.getElementById('fx-reval-tbody');
  if (tbody) {
    const rows = res.items || [];
    tbody.innerHTML = rows.length
      ? rows
          .map((x: any) => {
            const diff = Number(x.fxDiffKrw || 0);
            const c = diff >= 0 ? 'var(--primary)' : 'var(--danger)';
            return `<tr class="hover:bg-[var(--content)]/60">
              <td class="p-2.5 whitespace-nowrap font-medium">${escHtml(x.categoryLabel)}</td>
              <td class="p-2.5"><span class="font-mono font-semibold">${escHtml(x.docNo)}</span> · ${escHtml(x.partnerName)}</td>
              <td class="p-2.5 text-right tabular-nums">${Number(x.foreignOpenAmt || 0).toLocaleString()} ${escHtml(x.currency)}</td>
              <td class="p-2.5 text-right tabular-nums">${x.bookRate} → ${x.closingRate}</td>
              <td class="p-2.5 text-right tabular-nums">${fmt(x.bookKrw)}원</td>
              <td class="p-2.5 text-right tabular-nums">${fmt(x.revaluedKrw)}원</td>
              <td class="p-2.5 text-right tabular-nums font-semibold" style="color:${c}">${diff >= 0 ? '+' : ''}${fmt(diff)}원 (${escHtml(x.effectLabel)})</td>
            </tr>`;
          })
          .join('')
      : `<tr><td colspan="7" class="p-4 text-center text-[var(--muted-foreground)]">미결 외화 채권/채무 내역이 없습니다.</td></tr>`;
  }
}

async function loadFxRevaluation(useCustomRates = false): Promise<void> {
  const ym = _selectedClosingYm();
  try {
    if (useCustomRates) {
      const base = await apiGet<any>(`/api/finance/fx-revaluation?periodYm=${encodeURIComponent(ym)}`);
      const rates = _readFxRatesOverride() || base.ratesUsed || {};
      const items = (base.items || []).map((item: any) => {
        const cr = Number(rates[item.currency] || item.closingRate || item.bookRate || 1);
        const revalued = Math.round(Number(item.foreignOpenAmt || 0) * cr);
        const book = Number(item.bookKrw || 0);
        const fxDiff = item.category === 'AP' ? book - revalued : revalued - book;
        return {
          ...item,
          closingRate: cr,
          revaluedKrw: revalued,
          fxDiffKrw: fxDiff,
          effectLabel: fxDiff > 0 ? '외화환산이익' : fxDiff < 0 ? '외화환산손실' : '변동없음',
        };
      });
      const totalGainKrw = items.filter((x: any) => x.fxDiffKrw > 0).reduce((s: number, x: any) => s + x.fxDiffKrw, 0);
      const totalLossKrw = items.filter((x: any) => x.fxDiffKrw < 0).reduce((s: number, x: any) => s + Math.abs(x.fxDiffKrw), 0);
      const netFxDiffKrw = items.reduce((s: number, x: any) => s + x.fxDiffKrw, 0);
      _renderFxRevaluation({ ...base, items, totalGainKrw, totalLossKrw, netFxDiffKrw });
    } else {
      const res = await apiGet<any>(`/api/finance/fx-revaluation?periodYm=${encodeURIComponent(ym)}`);
      _renderFxRevaluation(res);
    }
  } catch (err: any) {
    showToast(err?.message || '외화 환산평가 조회 실패');
  }
}

async function postFxRevaluationNow(): Promise<void> {
  const ym = _selectedClosingYm();
  try {
    const res = await apiPost<any>('/api/finance/fx-revaluation/post', {
      periodYm: ym,
      closingRates: _readFxRatesOverride(),
    });
    showToast(`${res.accountCode} 전표(${res.txId})가 원장에 반영되었습니다.`);
    // 새 전표를 대시보드·재무제표 계산에도 바로 반영한다
    await Promise.all([loadFxRevaluation(), loadClosingCockpit(), loadAuthenticatedAppDataRefreshLedger()]);
  } catch (err: any) {
    showToast(err?.message || '외화평가 전표 반영 실패');
  }
}

async function previewDocDispatchNow(): Promise<void> {
  const docType = (document.getElementById('dispatch-doc-type') as HTMLSelectElement | null)?.value || 'SO';
  const docNo = (document.getElementById('dispatch-doc-no') as HTMLInputElement | null)?.value.trim() || '';
  try {
    const res = await apiPost<any>('/api/erp/doc-dispatch/preview', { docType, docNo });
    const emailEl = document.getElementById('dispatch-email') as HTMLInputElement | null;
    const subjEl = document.getElementById('dispatch-subject') as HTMLInputElement | null;
    const bodyEl = document.getElementById('dispatch-body') as HTMLTextAreaElement | null;
    if (emailEl && res.recipientEmail) emailEl.value = res.recipientEmail;
    if (subjEl) subjEl.value = res.subject || '';
    if (bodyEl) bodyEl.value = res.bodyPreview || '';
    showToast(`${res.docTypeLabel} (${res.docNo}) 발송 본문을 생성했습니다.`);
  } catch (err: any) {
    showToast(err?.message || '문서 미리보기 실패');
  }
}

async function copyDocDispatchBody(): Promise<void> {
  const subj = (document.getElementById('dispatch-subject') as HTMLInputElement | null)?.value || '';
  const body = (document.getElementById('dispatch-body') as HTMLTextAreaElement | null)?.value || '';
  const full = subj ? `[제목] ${subj}\n\n${body}` : body;
  if (!full.trim()) {
    showToast('복사할 발송 내용이 없습니다. 먼저 미리보기를 실행하세요.');
    return;
  }
  try {
    await navigator.clipboard.writeText(full);
    showToast('발송 제목·본문을 클립보드에 복사했습니다.');
  } catch {
    showToast('클립보드 복사를 사용할 수 없는 환경입니다.');
  }
}

async function submitDocDispatchNow(): Promise<void> {
  const docType = (document.getElementById('dispatch-doc-type') as HTMLSelectElement | null)?.value || 'SO';
  const docNo = (document.getElementById('dispatch-doc-no') as HTMLInputElement | null)?.value.trim() || '';
  const recipientEmail = (document.getElementById('dispatch-email') as HTMLInputElement | null)?.value.trim() || '';
  const channel = (document.getElementById('dispatch-channel') as HTMLSelectElement | null)?.value || 'AUTO';
  const subject = (document.getElementById('dispatch-subject') as HTMLInputElement | null)?.value.trim() || '';
  const bodyPreview = (document.getElementById('dispatch-body') as HTMLTextAreaElement | null)?.value.trim() || '';
  try {
    const res = await apiPost<any>('/api/erp/doc-dispatch', {
      docType,
      docNo,
      recipientEmail,
      channel,
      subject,
      bodyPreview,
    });
    const it = res.item || {};
    showToast(`${it.dispatchNo || ''} (${it.status || ''}) 처리 완료`);
    await loadDocDispatches();
  } catch (err: any) {
    showToast(err?.message || '문서 발송·기록 실패');
  }
}

async function loadDocDispatches(): Promise<void> {
  try {
    const res = await apiGet<any>('/api/erp/doc-dispatch');
    const smtpEl = document.getElementById('dispatch-smtp-badge');
    if (smtpEl) {
      smtpEl.textContent = res.smtpConfigured
        ? 'SMTP 메일 서버 연결됨 — 수신 이메일 입력 시 자동 발송 및 이력이 기록됩니다.'
        : '중소기업 무설정(Zero-Config) 모드 — SMTP 없이도 한국어 안내문 생성·복사 및 발송 이력을 즉시 기록합니다.';
    }
    const tbody = document.getElementById('dispatch-logs-tbody');
    if (tbody) {
      const items = res.items || [];
      tbody.innerHTML = items.length
        ? items
            .map((it: any) => {
              const st = it.status || 'RECORDED_MANUAL';
              const stColor =
                st === 'SENT' ? 'var(--primary)' : st === 'FAILED' ? 'var(--danger)' : 'var(--warning)';
              return `<tr class="hover:bg-[var(--content)]/60">
                <td class="p-2.5 font-mono font-semibold whitespace-nowrap">${escHtml(it.dispatchNo)}</td>
                <td class="p-2.5 whitespace-nowrap">${escHtml(it.docTypeLabel)} · <span class="font-mono">${escHtml(it.docNo)}</span></td>
                <td class="p-2.5">${escHtml(it.partnerName || '-')} <span class="text-[11px] text-[var(--muted-foreground)]">${escHtml(it.recipientEmail || '')}</span></td>
                <td class="p-2.5 whitespace-nowrap"><span class="font-semibold" style="color:${stColor}">${escHtml(st)}</span> · <span class="text-[11px] text-[var(--muted-foreground)]">${escHtml(it.channel)}</span></td>
                <td class="p-2.5 text-[var(--muted-foreground)] whitespace-nowrap">${escHtml(it.sentBy || '-')} · ${escHtml(String(it.sentAt || '').slice(0, 16).replace('T', ' '))}</td>
              </tr>`;
            })
            .join('')
        : `<tr><td colspan="5" class="p-4 text-center text-[var(--muted-foreground)]">아직 발송 기록이 없습니다.</td></tr>`;
    }
  } catch (err: any) {
    showToast(err?.message || '발송 이력 조회 실패');
  }
}

function openWhatIfModal(): void {
  const modal = document.getElementById('whatif-modal');
  if (!modal) return;
  modal.classList.remove('hidden');
  modal.classList.add('flex');
  void runWhatIfSimNow();
  void loadAiAnomaliesModal();
}

function closeWhatIfModal(): void {
  const modal = document.getElementById('whatif-modal');
  if (!modal) return;
  modal.classList.add('hidden');
  modal.classList.remove('flex');
}

async function runWhatIfSimNow(): Promise<void> {
  const salesDeltaPct = Number((document.getElementById('wi-sales-pct') as HTMLInputElement | null)?.value || 0);
  const costDeltaPct = Number((document.getElementById('wi-cost-pct') as HTMLInputElement | null)?.value || 0);
  const extraHeadcount = Number((document.getElementById('wi-headcount') as HTMLInputElement | null)?.value || 0);
  const salaryMan = Number((document.getElementById('wi-salary-man') as HTMLInputElement | null)?.value || 0);
  const fxShockPct = Number((document.getElementById('wi-fx-pct') as HTMLInputElement | null)?.value || 0);
  const capexMan = Number((document.getElementById('wi-capex-man') as HTMLInputElement | null)?.value || 0);
  try {
    const res = await apiPost<any>('/api/ai/what-if', {
      year: Number(dashYear) || new Date().getFullYear(),
      salesDeltaPct,
      costDeltaPct,
      extraHeadcount,
      avgMonthlySalaryKrw: Math.round(salaryMan * 10000),
      fxShockPct,
      capexKrw: Math.round(capexMan * 10000),
    });
    const b = res.baseline || {};
    const s = res.simulated || {};
    const d = res.delta || {};
    const kpiEl = document.getElementById('wi-kpis');
    if (kpiEl) {
      const card = (label: string, baseVal: number, simVal: number, diffVal: number) => {
        const c = diffVal >= 0 ? 'var(--primary)' : 'var(--danger)';
        return `<div class="p-3 rounded-lg bg-[var(--card)] border border-[var(--border)]">
          <div class="text-[11px] text-[var(--muted-foreground)]">${escHtml(label)}</div>
          <div class="text-sm font-semibold tabular-nums mt-0.5">${fmt(simVal)}원</div>
          <div class="text-[11px] tabular-nums mt-0.5" style="color:${c}">기준 ${fmt(baseVal)}원 (${diffVal >= 0 ? '+' : ''}${fmt(diffVal)}원)</div>
        </div>`;
      };
      kpiEl.innerHTML =
        card('예상 매출액', Number(b.salesKrw || 0), Number(s.salesKrw || 0), Number(d.salesKrw || 0)) +
        card('예상 영업이익', Number(b.opProfitKrw || 0), Number(s.opProfitKrw || 0), Number(d.opProfitKrw || 0)) +
        card(`예상 ${res.taxLabel || '법인세'}`, Number(b.taxKrw || 0), Number(s.taxKrw || 0), Number(d.taxKrw || 0)) +
        card('예상 세후순이익', Number(b.netProfitKrw || 0), Number(s.netProfitKrw || 0), Number(d.netProfitKrw || 0));
    }
    const hlEl = document.getElementById('wi-highlights');
    if (hlEl) {
      hlEl.innerHTML = (res.highlights || []).map((h: string) => `<li>${escHtml(h)}</li>`).join('');
    }
  } catch (err: any) {
    showToast(err?.message || 'What-If 시뮬레이션 실패');
  }
}

async function loadAiAnomaliesModal(): Promise<void> {
  try {
    const ymNow = new Date();
    const anomYm = String(dashYear) === String(ymNow.getFullYear()) ? `${ymNow.getFullYear()}-${String(ymNow.getMonth() + 1).padStart(2, '0')}` : `${dashYear}-12`;
    const res = await apiGet<any>(`/api/ai/anomalies?periodYm=${anomYm}`);
    const sumEl = document.getElementById('wi-anom-summary');
    if (sumEl) {
      sumEl.textContent = `총 ${res.totalCount || 0}건 (위험 ${res.highCount || 0} · 주의 ${res.mediumCount || 0} · 참고 ${res.lowCount || 0})`;
    }
    const listEl = document.getElementById('wi-anomalies-list');
    if (listEl) {
      const items = res.anomalies || [];
      listEl.innerHTML = items.length
        ? items
            .map((a: any) => {
              const sevColor =
                a.severity === 'HIGH' ? 'var(--danger)' : a.severity === 'MEDIUM' ? 'var(--warning)' : 'var(--muted-foreground)';
              return `<div class="p-3 rounded-xl bg-[var(--content)] border border-[var(--border)] flex flex-wrap items-center justify-between gap-2">
                <div class="min-w-0 flex-1 space-y-0.5">
                  <div class="flex items-center gap-1.5">
                    <span class="px-1.5 py-0.5 rounded text-[10px] font-bold" style="background:color-mix(in srgb,${sevColor} 16%,transparent);color:${sevColor}">${escHtml(a.severity)}</span>
                    <span class="text-[11px] font-medium text-[var(--muted-foreground)]">${escHtml(a.domainLabel)}</span>
                    <span class="font-semibold">${escHtml(a.title)}</span>
                  </div>
                  <div class="text-[11px] text-[var(--muted-foreground)]">${escHtml(a.detail)}</div>
                </div>
                <button type="button" onclick="jumpFromAnomaly('${escHtml(a.actionTab)}','${escHtml(a.actionSubTab || '')}')" class="btn-secondary h-7 px-2.5 rounded text-[11px] font-medium shrink-0">바로 이동</button>
              </div>`;
            })
            .join('')
        : `<div class="p-4 rounded-xl bg-[var(--content)] border border-[var(--border)] text-center text-[var(--muted-foreground)]">허용된 전사 도메인에서 이상 징후가 감지되지 않았습니다.</div>`;
    }
  } catch (err: any) {
    showToast(err?.message || '이상 탐지 조회 실패');
  }
}

function quickDispatchDoc(docType: string, docNo: string): void {
  switchTab('mdm');
  setMdmSubTab('CLOSING');
  const typeEl = document.getElementById('dispatch-doc-type') as HTMLSelectElement | null;
  const noEl = document.getElementById('dispatch-doc-no') as HTMLInputElement | null;
  if (typeEl) typeEl.value = docType;
  if (noEl) noEl.value = docNo;
  void previewDocDispatchNow();
  document.getElementById('dispatch-doc-no')?.scrollIntoView({ behavior: 'smooth', block: 'center' });
}

function jumpFromAnomaly(tab: string, subTab: string): void {
  closeWhatIfModal();
  jumpToClosingStep(tab, subTab);
}

async function loadMdmSummary(): Promise<void> {
  if (!hasPerm('mdm_view')) return;
  try {
    mdmData = await apiGet<any>('/api/mdm/summary');
    renderMdmSummary();
    void loadPickerCatalog();
  } catch (err: any) {
    showToast(err?.message || '기준정보 조회 실패');
  }
}

function renderMdmSummary(): void {
  const canEdit = hasPerm('mdm_edit');
  const iBody = document.getElementById('mdm-items-tbody');
  if (iBody) {
    iBody.innerHTML = (mdmData.items || [])
      .map(
        (it: any) => `<tr class="hover:bg-[var(--content)]/60">
          <td class="py-2 px-3 font-mono font-semibold whitespace-nowrap">${escHtml(it.itemCode)}</td>
          <td class="py-2 px-3"><div class="font-medium">${escHtml(it.name)}</div><div class="text-[11px] text-[var(--muted-foreground)]">${escHtml(it.spec || '-')}</div></td>
          <td class="py-2 px-3 whitespace-nowrap">${escHtml(it.itemType)} · ${escHtml(it.revLabel)}</td>
          <td class="py-2 px-3 text-right tabular-nums whitespace-nowrap">${fmt(it.standardCost)} (${escHtml(it.uom)})</td>
          <td class="py-2 px-3 text-right tabular-nums whitespace-nowrap">${it.safetyStock} / ${it.leadTimeDays}일</td>
          <td class="py-2 px-3 font-mono text-[11px] text-[var(--muted-foreground)]">${escHtml(it.techmentorPartId || '-')}</td>
          <td class="py-2 px-3 text-right">${canEdit ? `<button type="button" onclick="deleteMdmItem(${it.id})" class="btn-secondary h-7 px-2 rounded text-[var(--error)]">삭제</button>` : '-'}</td>
        </tr>`
      )
      .join('');
  }
  const pBody = document.getElementById('mdm-partners-tbody');
  if (pBody) {
    pBody.innerHTML = (mdmData.partners || [])
      .map(
        (p: any) => `<tr class="hover:bg-[var(--content)]/60">
          <td class="py-2 px-3 font-mono font-semibold whitespace-nowrap">${escHtml(p.partnerCode)}</td>
          <td class="py-2 px-3"><div class="font-medium">${escHtml(p.name)}</div><div class="text-[11px] text-[var(--muted-foreground)] tabular-nums">${escHtml(p.bizNo || '-')}</div></td>
          <td class="py-2 px-3 whitespace-nowrap">${escHtml(p.partnerType)}</td>
          <td class="py-2 px-3 whitespace-nowrap">${escHtml(p.contactName || '-')} · ${escHtml(p.paymentTerms)} (${escHtml(p.currency)})</td>
          <td class="py-2 px-3 text-right tabular-nums whitespace-nowrap">${fmt(p.creditLimit)}</td>
          <td class="py-2 px-3 text-right">${canEdit ? `<button type="button" onclick="deleteMdmPartner(${p.id})" class="btn-secondary h-7 px-2 rounded text-[var(--error)]">삭제</button>` : '-'}</td>
        </tr>`
      )
      .join('');
  }
  const curWrap = document.getElementById('mdm-currencies-list');
  if (curWrap) {
    curWrap.innerHTML = (mdmData.currencies || [])
      .map((c: any) => `<div class="px-3 py-2 flex items-center justify-between"><span class="font-mono font-semibold">${escHtml(c.currency)}</span><span class="tabular-nums font-medium">${Number(c.krwRate).toLocaleString('ko-KR')}원 <span class="text-[var(--muted-foreground)] font-normal">(${escHtml(c.effectiveDate)})</span></span></div>`)
      .join('');
  }
  const lockWrap = document.getElementById('mdm-locks-list');
  if (lockWrap) {
    const locks = mdmData.periodLocks || [];
    lockWrap.innerHTML =
      locks.length === 0
        ? `<div class="px-3 py-4 text-center text-[var(--muted-foreground)]">잠금 처리된 마감 연월이 없습니다.</div>`
        : locks
            .map(
              (l: any) => `<div class="px-3 py-2 flex items-center justify-between gap-2">
                <div><span class="font-mono font-semibold">${escHtml(l.periodYm)}</span> <span class="px-1.5 py-0.5 rounded ${l.locked ? 'bg-[var(--error)]/15 text-[var(--error)]' : 'bg-[var(--success)]/15 text-[var(--success)]'} text-[11px] font-medium">${l.locked ? '잠금됨' : '해제됨'}</span><div class="text-[11px] text-[var(--muted-foreground)]">${escHtml(l.note || '-')} · ${escHtml(l.lockedBy)}</div></div>
                ${isCurrentUserAdmin ? `<button type="button" onclick="togglePeriodLock(${!l.locked}, '${escHtml(l.periodYm)}')" class="btn-secondary h-7 px-2.5 rounded">${l.locked ? '잠금 해제' : '다시 잠금'}</button>` : ''}
              </div>`
            )
            .join('');
  }
}

async function saveMdmItem(): Promise<void> {
  const itemCode = ((document.getElementById('mdm-item-code') as HTMLInputElement)?.value || '').trim();
  const name = ((document.getElementById('mdm-item-name') as HTMLInputElement)?.value || '').trim();
  const itemType = (document.getElementById('mdm-item-type') as HTMLSelectElement)?.value || 'RAW';
  const uom = ((document.getElementById('mdm-item-uom') as HTMLInputElement)?.value || 'EA').trim();
  const standardCost = Number((document.getElementById('mdm-item-cost') as HTMLInputElement)?.value || 0);
  const techmentorPartId = ((document.getElementById('mdm-item-tmid') as HTMLInputElement)?.value || '').trim();
  if (!itemCode || !name) {
    showToast('품목코드와 품명을 입력하세요');
    return;
  }
  try {
    await apiPost('/api/mdm/items', { itemCode, name, itemType, uom, standardCost, techmentorPartId });
    (document.getElementById('mdm-item-code') as HTMLInputElement).value = '';
    (document.getElementById('mdm-item-name') as HTMLInputElement).value = '';
    await loadMdmSummary();
    showToast(`${itemCode} 품목이 등록되었습니다`);
  } catch (err: any) {
    showToast(err?.message || '품목 등록 실패');
  }
}

async function deleteMdmItem(id: number): Promise<void> {
  try {
    await apiDelete(`/api/mdm/items/${id}`);
    await loadMdmSummary();
    showToast('품목이 삭제되었습니다');
  } catch (err: any) {
    showToast(err?.message || '품목 삭제 실패');
  }
}

async function saveMdmPartner(): Promise<void> {
  const partnerCode = ((document.getElementById('mdm-partner-code') as HTMLInputElement)?.value || '').trim();
  const name = ((document.getElementById('mdm-partner-name') as HTMLInputElement)?.value || '').trim();
  const partnerType = (document.getElementById('mdm-partner-type') as HTMLSelectElement)?.value || 'BOTH';
  const bizNo = ((document.getElementById('mdm-partner-bizno') as HTMLInputElement)?.value || '').trim();
  const paymentTerms = ((document.getElementById('mdm-partner-terms') as HTMLInputElement)?.value || 'NET30').trim();
  const creditLimit = Number((document.getElementById('mdm-partner-credit') as HTMLInputElement)?.value || 0);
  if (!partnerCode || !name) {
    showToast('거래처코드와 거래처명을 입력하세요');
    return;
  }
  try {
    await apiPost('/api/mdm/partners', { partnerCode, name, partnerType, bizNo, paymentTerms, creditLimit });
    (document.getElementById('mdm-partner-code') as HTMLInputElement).value = '';
    (document.getElementById('mdm-partner-name') as HTMLInputElement).value = '';
    await loadMdmSummary();
    showToast(`${name} 거래처가 등록되었습니다`);
  } catch (err: any) {
    showToast(err?.message || '거래처 등록 실패');
  }
}

async function deleteMdmPartner(id: number): Promise<void> {
  try {
    await apiDelete(`/api/mdm/partners/${id}`);
    await loadMdmSummary();
    showToast('거래처가 삭제되었습니다');
  } catch (err: any) {
    showToast(err?.message || '거래처 삭제 실패');
  }
}

async function saveMdmCurrency(): Promise<void> {
  const currency = ((document.getElementById('mdm-cur-code') as HTMLInputElement)?.value || '').trim();
  const krwRate = Number((document.getElementById('mdm-cur-rate') as HTMLInputElement)?.value || 0);
  try {
    await apiPut('/api/mdm/currencies', { currency, krwRate });
    await loadMdmSummary();
    showToast(`${currency.toUpperCase()} 환율이 저장되었습니다`);
  } catch (err: any) {
    showToast(err?.message || '환율 저장 실패');
  }
}

async function togglePeriodLock(locked: boolean, overrideYm?: string): Promise<void> {
  const ym = overrideYm || (document.getElementById('mdm-lock-ym') as HTMLInputElement)?.value || '';
  const note = ((document.getElementById('mdm-lock-note') as HTMLInputElement)?.value || '').trim();
  try {
    await apiPost('/api/mdm/period-locks', { periodYm: ym, locked, note });
    await loadMdmSummary();
    showToast(`${ym} 기간이 ${locked ? '회계 마감 잠금' : '잠금 해제'}되었습니다`);
  } catch (err: any) {
    showToast(err?.message || '기간 잠금 처리 실패');
  }
}

// ---------- TechMentor PLM Bridge 컨트롤러 (관리자 전용) ----------
async function loadPlmBridgeStatus(): Promise<void> {
  if (!isCurrentUserAdmin) return;
  try {
    const res = await apiGet<any>('/api/plm/status');
    const b = res.binding || {};
    (document.getElementById('plm-base-url') as HTMLInputElement).value = b.baseUrl || 'http://localhost:8001';
    (document.getElementById('plm-tenant-id') as HTMLInputElement).value = b.ownerTenantId || '';
    (document.getElementById('plm-field-id') as HTMLInputElement).value = b.technicalFieldId || '';
    (document.getElementById('plm-collection-id') as HTMLInputElement).value = b.collectionId || '';
    (document.getElementById('plm-scope-key') as HTMLInputElement).value = b.packageScopeKey || 'core:';
    (document.getElementById('plm-enabled') as HTMLSelectElement).value = b.enabled ? 'true' : 'false';
    const secEl = document.getElementById('plm-shared-secret') as HTMLInputElement | null;
    if (secEl) {
      secEl.value = '';
      secEl.placeholder = b.hasSharedSecret ? `저장됨 (${b.maskedSharedSecret}) — 변경 시에만 입력` : 'HMAC 서명 비밀키 입력';
    }
    const badge = document.getElementById('plm-binding-badge');
    if (badge) {
      badge.textContent = b.enabled ? '양방향 연계 활성' : '대기 (수동 테스트 가능)';
      badge.className = b.enabled
        ? 'px-2 py-0.5 rounded bg-[var(--success)]/15 text-[var(--success)] font-medium'
        : 'px-2 py-0.5 rounded bg-[var(--content)] border border-[var(--border)] text-[var(--muted-foreground)] font-medium';
    }

    const idWrap = document.getElementById('plm-identity-list');
    if (idWrap) {
      idWrap.innerHTML = (res.identityMaps || [])
        .map(
          (m: any) => `<div class="p-2.5 flex flex-wrap items-center justify-between gap-2">
            <div class="min-w-0"><div class="font-medium truncate">${escHtml(m.erpName)} <span class="text-[var(--muted-foreground)]">(${escHtml(m.erpEmail)})</span></div></div>
            <div class="flex items-center gap-1.5">
              <input id="plm-map-uuid-${m.erpUserId}" type="text" value="${escHtml(m.techmentorActorId)}" placeholder="TechMentor Actor UUID" class="w-44 px-2 py-1 rounded bg-[var(--content)] border border-[var(--border)] text-[11px] font-mono" />
              <button type="button" onclick="saveUserIdentityMap(${m.erpUserId}, '${escHtml(m.erpEmail)}')" class="btn-secondary h-7 px-2 rounded text-[11px]">저장</button>
            </div>
          </div>`
        )
        .join('');
    }
    const obWrap = document.getElementById('plm-outbox-list');
    if (obWrap) {
      const obs: any[] = res.outbox || [];
      obWrap.innerHTML =
        obs.length === 0
          ? `<div class="p-4 text-center text-[var(--muted-foreground)]">동기화 Outbox 이벤트가 아직 없습니다.</div>`
          : obs
              .map(
                (ev) => `<div class="p-2.5 flex items-center justify-between gap-2">
                  <div class="min-w-0"><div class="font-medium truncate">[${escHtml(ev.direction)}] ${escHtml(ev.eventType)}</div><div class="text-[11px] text-[var(--muted-foreground)] truncate">${escHtml(ev.state)} · 시도 ${ev.attempts}회 ${ev.lastError ? `(${escHtml(ev.lastError)})` : ''}</div></div>
                  ${ev.direction === 'OUTBOUND' ? `<button type="button" onclick="retryPlmOutbox('${escHtml(ev.id)}')" class="btn-secondary h-7 px-2 rounded text-[11px] shrink-0">재전송</button>` : ''}
                </div>`
              )
              .join('');
    }
  } catch {}
}

async function savePlmBinding(): Promise<void> {
  try {
    await apiPut('/api/plm/binding', {
      baseUrl: (document.getElementById('plm-base-url') as HTMLInputElement).value.trim(),
      ownerTenantId: (document.getElementById('plm-tenant-id') as HTMLInputElement).value.trim(),
      technicalFieldId: (document.getElementById('plm-field-id') as HTMLInputElement).value.trim(),
      collectionId: (document.getElementById('plm-collection-id') as HTMLInputElement).value.trim(),
      packageScopeKey: (document.getElementById('plm-scope-key') as HTMLInputElement).value.trim(),
      sharedSecret: (document.getElementById('plm-shared-secret') as HTMLInputElement).value.trim(),
      enabled: (document.getElementById('plm-enabled') as HTMLSelectElement).value === 'true'
    });
    await loadPlmBridgeStatus();
    showToast('TechMentor PLM 연계 설정이 저장되었습니다');
  } catch (err: any) {
    showToast(err?.message || '연계 설정 저장 실패');
  }
}

async function testPlmConnection(): Promise<void> {
  try {
    const res = await apiPost<any>('/api/plm/test-connection', {});
    showToast(res.message || '연결 테스트 완료');
  } catch (err: any) {
    showToast(err?.message || '연결 테스트 실패');
  }
}

async function simulatePlmEcoHandoff(): Promise<void> {
  try {
    const res = await apiPost<any>('/api/plm/handoff', {
      external_case_id: `TM-ECO-${Date.now().toString().slice(-6)}`,
      blueprint_code: 'ENG-02',
      title: '[TechMentor ECO 연동] 스마트 제어기 BOM Rev.C 변경 영향평가',
      body: 'TechMentor Flexible BOM 변경 요청에 따라 절세미인 ERP 자재·생산·구매·원가 병렬 검토를 시작합니다.',
      facts: { itemCode: 'PRD-CTRL-01', disposition: 'USE_UP', estimatedUnitCostDelta: -2100 },
      completed_nodes: ['review_1']
    });
    await loadPlmBridgeStatus();
    await loadWorkflowRadar();
    showToast(`ECO 핸드오프 수신 완료 (${res.case.caseNo})`);
  } catch (err: any) {
    showToast(err?.message || 'ECO 핸드오프 실패');
  }
}

async function saveUserIdentityMap(erpUserId: number, email: string): Promise<void> {
  const uuidVal = ((document.getElementById(`plm-map-uuid-${erpUserId}`) as HTMLInputElement | null)?.value || '').trim();
  try {
    await apiPut('/api/plm/identity-map', { erpUserId, techmentorActorId: uuidVal, techmentorEmail: email, verified: Boolean(uuidVal) });
    showToast('사용자 TechMentor UUID 매핑이 저장되었습니다');
  } catch (err: any) {
    showToast(err?.message || '매핑 저장 실패');
  }
}

async function retryPlmOutbox(outboxId: string): Promise<void> {
  try {
    const res = await apiPost<any>(`/api/plm/outbox/${encodeURIComponent(outboxId)}/retry`, {});
    await loadPlmBridgeStatus();
    showToast(`Outbox 재전송 상태: ${res.event?.state || '완료'}`);
  } catch (err: any) {
    showToast(err?.message || 'Outbox 재전송 실패');
  }
}

// ==================== 14. 초기화 & 부트스트랩 ====================
async function loadAuthenticatedApp(): Promise<void> {
  const boot = await apiGet<any>('/api/bootstrap');
  if (Array.isArray(boot.permissionCatalog) && boot.permissionCatalog.length > 0) {
    PERMISSION_CATALOG = boot.permissionCatalog;
  }
  if (Array.isArray(boot.defaultUserPermissions) && boot.defaultUserPermissions.length > 0) {
    DEFAULT_USER_PERMISSIONS = boot.defaultUserPermissions;
  }
  if (Array.isArray(boot.jobRoles) && boot.jobRoles.length > 0) {
    applyJobRolesCatalog(boot.jobRoles);
  }
  currentUser = boot.user;
  syncCurrentUserAccess(currentUser);
  Object.assign(companyProfile, boot.companyProfile || {});
  ledgerRows = boot.ledgerRows || [];
  employeesSample = boot.employees || [];
  if (boot.payrollBonusSchedule) {
    payrollBonusSchedule = boot.payrollBonusSchedule;
  }
  grants = boot.grants || [];
  grantSyncMeta = boot.grantSyncMeta || null;
  activeRates = boot.activeRates || [];
  draftRates = boot.draftRates || [];

  const srv = boot.serverInfo || {};
  const dbBadge = document.getElementById('server-db-badge');
  if (dbBadge) {
    dbBadge.textContent = srv.dbConnected ? 'DB 연결됨' : 'DB 끊김';
    dbBadge.className = srv.dbConnected
      ? 'px-2 py-0.5 rounded-md bg-emerald-500/15 border border-emerald-500/30 text-emerald-400 font-medium'
      : 'px-2 py-0.5 rounded-md bg-rose-500/15 border border-rose-500/30 text-rose-400 font-medium';
  }
  const lanEl = document.getElementById('server-lan-url');
  if (lanEl) lanEl.textContent = window.location.origin;
  const cntEl = document.getElementById('server-users-count');
  if (cntEl) cntEl.textContent = `${boot.usersCount || 1}명`;
  const gEl = document.getElementById('server-google-status');
  if (gEl) gEl.textContent = srv.googleOAuthEnabled ? 'Google OAuth 활성화됨' : 'Google 계정 선택 로그인 사용';
  const bizInfoEl = document.getElementById('cfg-bizinfo-key') as HTMLInputElement | null;
  if (bizInfoEl && srv.maskedKeys?.bizinfo) bizInfoEl.placeholder = `등록됨 (${srv.maskedKeys.bizinfo}) — 변경 시에만 입력`;

  loadUserSelectedGauges();
  syncCompanyInputs();
  renderNavigation();
  hydrateIcons();
  renderAuthState();
  renderCompanyBrand();
  if (boot.aiSettings) {
    applyServerAiSettings(boot.aiSettings);
  } else {
    syncAiUiFromConfig();
  }
  syncYearOptions('2026');
  setDashPeriodType('YEAR');
  setDartScope('SEPARATE');
  setDartTab('SUMMARY');
  applyAccessControlUi();
  // 새로고침·뒤로가기로 다시 들어오면 주소의 #탭을 그대로 연다
  const hashTab = (window.location.hash || '').replace('#', '');
  const startTab =
    hashTab && TABS.some((t) => t.id === hashTab) && canAccessTab(hashTab)
      ? hashTab
      : canAccessTab('dashboard')
        ? 'dashboard'
        : TABS.find((t) => canAccessTab(t.id))?.id || 'settings';
  const bootState: any = window.history.state || {};
  if (bootState.jsm && bootState.layer) window.history.replaceState({ jsm: 1, tab: startTab }, '', window.location.href);
  navFromHistory = !!bootState.jsm;
  try {
    switchTab(startTab);
  } finally {
    navFromHistory = false;
  }
  if (!bootState.jsm) recordTabHistory(startTab);
  setLedgerFilter('ALL');
  setPayrollSubTab('PAYROLL');
  setPayrollMonth(12);
  renderGrants();
  renderDashboard();
  renderTaxRates();
  setWorkflowSubTab('RADAR');
  setMdmSubTab('ITEMS');
  setEngSubTab('BOM');
  setPurchSubTab('PO');
  setInvSubTab('SUMMARY');
  void loadPickerCatalog();
  void loadErpDataAlerts();
  loadReadNotifIds();
  void loadUnifiedNotifications();
  activeAiSessionId = '';
  aiMessages = [{ ...AI_WELCOME_MESSAGE }];
  renderJeolseAiMessages();
  void loadAiSessions('');
  setSalesSubTab('SO');
  setProdSubTab('WO');
  setQcSubTab('NCR');
  setAsSubTab('RMA');
  loadManagedUsers();
  if (hasPerm('workflow_use')) loadWorkflowRadar();
  if (hasPerm('mdm_view')) loadMdmSummary();
  if (hasPerm('sales_view')) loadSalesOverview();
  if (hasPerm('eng_view')) loadEngineeringOverview();
  if (hasPerm('prod_view')) loadProductionOverview();
  if (hasPerm('purch_view')) loadPurchasingOverview();
  if (hasPerm('inv_view')) loadInventoryOverview();
  if (hasPerm('qc_view')) loadQualityOverview();
  if (hasPerm('as_view')) loadAsOverview();
  if (hasPerm('dashboard')) loadDashboardErpOpsSummary();
  if (isCurrentUserAdmin) {
    loadPlmBridgeStatus();
    loadFinanceConnectorHub();
  }
}

// ==================== 17. Phase 2: Flexible BOM · TechMentor Sync · Purchasing (MM) · Inventory (WM) ====================
let engOverviewData: any = null;
let selectedBomBaselineId = '';
let purchOverviewData: any = null;
let invOverviewData: any = null;

function setEngSubTab(sub: 'BOM' | 'IMPACT' | 'ECO'): void {
  document.querySelectorAll<HTMLElement>('.eng-sub-btn').forEach((btn) => {
    const active = btn.id === `eng-sub-${sub}`;
    btn.style.background = active ? 'var(--primary)' : 'var(--content)';
    btn.style.color = active ? 'var(--primary-foreground)' : 'var(--muted-foreground)';
  });
  (['BOM', 'IMPACT', 'ECO'] as const).forEach((k) => {
    document.getElementById(`eng-view-${k}`)?.classList.toggle('hidden', k !== sub);
  });
}

async function loadEngineeringOverview(): Promise<void> {
  if (!hasPerm('eng_view')) return;
  try {
    engOverviewData = await apiGet<any>('/api/bom/overview');
    renderEngineeringOverview();
  } catch (err: any) {
    showToast(err?.message || '설계·BOM 데이터를 불러오지 못했습니다');
  }
}

function selectBomBaseline(id: string): void {
  selectedBomBaselineId = id;
  renderSelectedBomTree();
}

function renderSelectedBomTree(): void {
  if (!engOverviewData) return;
  const bundles: any[] = engOverviewData.baselines || [];
  const bundle = bundles.find((b) => b.baseline.id === selectedBomBaselineId) || bundles[0];
  if (!bundle) return;
  selectedBomBaselineId = bundle.baseline.id;

  const bl = bundle.baseline;
  const badgesEl = document.getElementById('eng-baseline-badges');
  if (badgesEl) {
    const vkColor =
      bl.viewKind === 'EBOM' ? 'var(--primary)' : bl.viewKind === 'MBOM' ? 'var(--success)' : 'var(--warning)';
    badgesEl.innerHTML = [
      `<span class="px-2 py-0.5 rounded font-semibold bg-[var(--content)] border border-[var(--border)]" style="color:${vkColor}">${escHtml(bl.viewKind)}</span>`,
      `<span class="px-2 py-0.5 rounded bg-[var(--content)] border border-[var(--border)]">${escHtml(bl.state)}</span>`,
      `<span class="px-2 py-0.5 rounded bg-[var(--content)] border border-[var(--border)]">${escHtml(bl.effectivityType)} ${
        bl.serialFromNo != null ? `SN-${bl.serialFromNo}~${bl.serialToNo ?? ''}` : escHtml(bl.effectiveFrom)
      }</span>`,
      bl.techmentorBaselineId
        ? `<span class="px-2 py-0.5 rounded bg-[var(--warning)]/15 text-[var(--warning)] font-medium">TechMentor ${escHtml(bl.techmentorBaselineId)}</span>`
        : '',
      bl.isStale
        ? `<span class="px-2 py-0.5 rounded bg-[var(--error)]/15 text-[var(--error)] font-semibold">원본 E-BOM 갱신됨 (동기화 필요)</span>`
        : ''
    ]
      .filter(Boolean)
      .join('');
  }
  const totalEl = document.getElementById('eng-bom-total-cost');
  if (totalEl) totalEl.textContent = fmt(bundle.totalStandardCost || 0);
  const hashEl = document.getElementById('eng-bom-hash-badge');
  if (hashEl) hashEl.textContent = bl.sourceHash ? `v${bl.version || 1} · SHA-256 ${String(bl.sourceHash).slice(0, 12)}` : '';

  const isEditable = hasPerm('eng_edit') && bl.state === 'DRAFT';
  const addBarEl = document.getElementById('bom-inline-add-bar');
  if (addBarEl) addBarEl.classList.toggle('hidden', !isEditable);

  const tbody = document.getElementById('eng-bom-tree-tbody');
  if (tbody) {
    const rows: any[] = bundle.tree || [];
    tbody.innerHTML =
      rows.length === 0
        ? `<tr><td colspan="6" class="py-6 text-center text-[var(--muted-foreground)]">등록된 BOM 구성 품목이 없습니다.</td></tr>`
        : rows
            .map((r) => {
              const indent = Number(r.depth || 0) * 18;
              const prefix = r.depth > 0 ? '└─ ' : '';
              const shareTag =
                r.shareDenominator > 1 || r.shareNumerator !== 1
                  ? `<span class="text-[11px] text-[var(--muted-foreground)]">(${r.shareNumerator}/${r.shareDenominator})</span>`
                  : '';
              const voBadge = r.isViewOnly
                ? `<span class="px-1.5 py-0.5 rounded bg-[var(--warning)]/15 text-[var(--warning)] text-[10px] font-medium" title="${escHtml(r.viewOnlyReason)}">뷰 전용</span>`
                : `<span class="px-1.5 py-0.5 rounded bg-[var(--content)] text-[var(--muted-foreground)] text-[10px]">설계연계</span>`;
              const editBtns = isEditable
                ? `<button type="button" onclick="editBomInlineQty('${escHtml(bl.id)}', '${escHtml(r.id)}', ${Number(r.quantity || 1)}, '${escHtml(r.childItemCode)}')" class="btn-secondary h-6 px-2 rounded text-[11px]">수량</button>
                   <button type="button" onclick="deleteBomInlineLine('${escHtml(bl.id)}', '${escHtml(r.id)}', '${escHtml(r.childItemCode)}')" class="btn-secondary h-6 px-2 rounded text-[11px] text-[var(--error)]">삭제</button>`
                : `<span class="text-[11px] text-[var(--muted-foreground)]">잠금(DRAFT복제)</span>`;
              return `<tr class="hover:bg-[var(--content)]/50">
                <td class="py-2 px-3">
                  <div style="padding-left:${indent}px" class="flex items-center gap-1.5">
                    <span class="text-[var(--muted-foreground)]">${prefix}</span>
                    <span class="font-mono font-semibold">${escHtml(r.childItemCode)}</span>
                    <span>${escHtml(r.childItemName)}</span>
                  </div>
                </td>
                <td class="py-2 px-3 whitespace-nowrap">${voBadge} <span class="text-[11px] text-[var(--muted-foreground)] ml-1">${escHtml(r.itemType)}</span></td>
                <td class="py-2 px-3 text-right tabular-nums whitespace-nowrap">${r.cumulativeQty} ${escHtml(r.unit)} ${shareTag}</td>
                <td class="py-2 px-3 text-right tabular-nums whitespace-nowrap">${fmt(r.unitCost)}</td>
                <td class="py-2 px-3 text-right tabular-nums font-medium whitespace-nowrap">${r.hasChildren ? '<span class="text-[var(--muted-foreground)]">(하위합산)</span>' : fmt(r.rollupCost)}</td>
                <td class="py-2 px-3 text-right whitespace-nowrap space-x-1">${editBtns}</td>
              </tr>`;
            })
            .join('');
  }
}

function renderEngineeringOverview(): void {
  if (!engOverviewData) return;
  const bundles: any[] = engOverviewData.baselines || [];
  const sel = document.getElementById('eng-baseline-select') as HTMLSelectElement | null;
  const leftSel = document.getElementById('eng-diff-left') as HTMLSelectElement | null;
  const rightSel = document.getElementById('eng-diff-right') as HTMLSelectElement | null;

  const optsHtml = bundles
    .map(
      (b) =>
        `<option value="${escHtml(b.baseline.id)}">[${escHtml(b.baseline.viewKind)}] ${escHtml(b.baseline.productItemCode)} · ${escHtml(b.baseline.baselineLabel)} (${escHtml(b.baseline.state)})</option>`
    )
    .join('');

  if (sel) {
    if (!selectedBomBaselineId && bundles.length > 0) {
      selectedBomBaselineId = (bundles.find((b) => b.baseline.viewKind === 'EBOM' && b.baseline.state === 'RELEASED') || bundles[0]).baseline.id;
    }
    sel.innerHTML = optsHtml;
    sel.value = selectedBomBaselineId;
  }
  if (leftSel && rightSel) {
    leftSel.innerHTML = optsHtml;
    rightSel.innerHTML = optsHtml;
    if (bundles.length >= 2) {
      leftSel.selectedIndex = 0;
      rightSel.selectedIndex = 1;
    }
  }
  renderSelectedBomTree();

  const syncWrap = document.getElementById('eng-sync-events-list');
  if (syncWrap) {
    const evs: any[] = engOverviewData.syncEvents || [];
    syncWrap.innerHTML =
      evs.length === 0
        ? `<div class="py-4 text-center text-[var(--muted-foreground)]">동기화 이력이 없습니다.</div>`
        : evs
            .map(
              (ev) => `<div class="py-2 flex items-center justify-between gap-2">
                <div><span class="font-medium">${escHtml(ev.eventType)}</span> <span class="text-[var(--muted-foreground)]">(${escHtml(ev.direction)})</span></div>
                <span class="px-1.5 py-0.5 rounded bg-[var(--content)] border border-[var(--border)] text-[10px]">${escHtml(ev.state)} · ${escHtml(ev.manifestHash)}</span>
              </div>`
            )
            .join('');
  }

  const ecoTbody = document.getElementById('eng-eco-tbody');
  if (ecoTbody) {
    const ecos: any[] = engOverviewData.ecos || [];
    const canEdit = hasPerm('eng_edit');
    ecoTbody.innerHTML =
      ecos.length === 0
        ? `<tr><td colspan="7" class="py-6 text-center text-[var(--muted-foreground)]">등록된 설계변경(ECR/ECO/ECN)이 없습니다.</td></tr>`
        : ecos
            .map((e) => {
              const stColor =
                e.state === 'RELEASED' ? 'var(--success)' : e.state === 'IN_REVIEW' ? 'var(--primary)' : 'var(--warning)';
              return `<tr class="hover:bg-[var(--content)]/50">
                <td class="py-2.5 px-3 font-mono font-semibold whitespace-nowrap">${escHtml(e.ecoNo)}</td>
                <td class="py-2.5 px-3"><div class="font-medium">${escHtml(e.title)}</div><div class="text-[11px] text-[var(--muted-foreground)]">${escHtml(e.reason)}</div></td>
                <td class="py-2.5 px-3 font-mono whitespace-nowrap">${escHtml(e.targetItemCode)}</td>
                <td class="py-2.5 px-3 whitespace-nowrap">${escHtml(e.disposition)} · ${escHtml(e.effectivityMode)} (${escHtml(e.effectivityValue)})</td>
                <td class="py-2.5 px-3 text-right tabular-nums whitespace-nowrap font-medium ${e.estCostDeltaKrw > 0 ? 'text-[var(--warning)]' : 'text-[var(--success)]'}">${e.estCostDeltaKrw >= 0 ? '+' : ''}${fmt(e.estCostDeltaKrw)}</td>
                <td class="py-2.5 px-3 whitespace-nowrap"><span class="px-2 py-0.5 rounded bg-[var(--content)] border border-[var(--border)] font-medium" style="color:${stColor}">${escHtml(e.state)}</span></td>
                <td class="py-2.5 px-3 text-right whitespace-nowrap space-x-1">
                  ${e.workflowCaseId ? `<button type="button" onclick="openEcoWorkflowGraph('${escHtml(e.workflowCaseId)}')" class="btn-secondary h-7 px-2 rounded font-medium">워크플로우 그래프</button>` : ''}
                  ${canEdit && e.state !== 'RELEASED' ? `<button type="button" onclick="releaseEcoOrder('${escHtml(e.id)}')" class="btn-primary h-7 px-2 rounded font-medium">릴리즈</button>` : ''}
                </td>
              </tr>`;
            })
            .join('');
  }
}

async function deriveSelectedBomView(): Promise<void> {
  if (!selectedBomBaselineId) return;
  const viewKind = (document.getElementById('eng-derive-kind') as HTMLSelectElement).value;
  const variantKey = (document.getElementById('eng-derive-variant') as HTMLInputElement).value.trim() || `${viewKind}-STD`;
  const baselineLabel = (document.getElementById('eng-derive-label') as HTMLInputElement).value.trim();
  const voCode = (document.getElementById('eng-derive-vo-item') as HTMLInputElement).value.trim().toUpperCase();
  const viewOnlyItems = voCode ? [{ childItemCode: voCode, quantity: 1 }] : [];
  try {
    const res = await apiPost<any>(`/api/bom/baselines/${encodeURIComponent(selectedBomBaselineId)}/derive`, {
      viewKind,
      variantKey,
      baselineLabel,
      viewOnlyItems
    });
    selectedBomBaselineId = res.bundle.baseline.id;
    await loadEngineeringOverview();
    showToast(`${viewKind} 뷰가 파생되었습니다`);
  } catch (err: any) {
    showToast(err?.message || 'BOM 뷰 파생에 실패했습니다');
  }
}

async function pushSelectedBomToTechMentor(): Promise<void> {
  if (!selectedBomBaselineId) return;
  try {
    const res = await apiPost<any>('/api/plm/bom-sync', {
      direction: 'OUTBOUND',
      baselineId: selectedBomBaselineId
    });
    await loadEngineeringOverview();
    showToast(`TechMentor Flexible BOM Outbox 적재 완료 (Hash ${String(res.sourceHash || '').slice(0, 8)})`);
  } catch (err: any) {
    showToast(err?.message || 'TechMentor 동기화에 실패했습니다');
  }
}

async function runBomDiffView(): Promise<void> {
  const leftId = (document.getElementById('eng-diff-left') as HTMLSelectElement).value;
  const rightId = (document.getElementById('eng-diff-right') as HTMLSelectElement).value;
  const box = document.getElementById('eng-diff-result')!;
  if (!leftId || !rightId) return;
  try {
    const res = await apiGet<any>(`/api/bom/diff?leftId=${encodeURIComponent(leftId)}&rightId=${encodeURIComponent(rightId)}`);
    const diffs: any[] = res.diffs || [];
    box.innerHTML = `
      <div class="p-2.5 rounded-lg bg-[var(--content)] border border-[var(--card-border)] flex justify-between items-center mb-2">
        <span>표준원가 변동 (${escHtml(res.left.baselineLabel)} → ${escHtml(res.right.baselineLabel)})</span>
        <span class="font-semibold tabular-nums ${res.costDeltaKrw > 0 ? 'text-[var(--warning)]' : 'text-[var(--success)]'}">${res.costDeltaKrw >= 0 ? '+' : ''}${fmt(res.costDeltaKrw)}</span>
      </div>
      ${
        diffs.length === 0
          ? `<div class="py-3 text-center">두 베이스라인의 구성 및 원가가 동일합니다.</div>`
          : `<div class="divide-y divide-[var(--card-border)] border border-[var(--card-border)] rounded-lg">${diffs
              .map(
                (d) => `<div class="px-3 py-2 flex items-center justify-between gap-2">
                  <div><span class="font-mono font-semibold">${escHtml(d.itemCode)}</span> ${escHtml(d.itemName)} <span class="px-1.5 py-0.5 rounded bg-[var(--content)] text-[10px]">${escHtml(d.changeType)}</span></div>
                  <div class="tabular-nums">${d.leftQty} → ${d.rightQty} (<span class="font-medium">${d.costDelta >= 0 ? '+' : ''}${fmt(d.costDelta)}</span>)</div>
                </div>`
              )
              .join('')}</div>`
      }`;
  } catch (err: any) {
    box.innerHTML = `<div class="text-[var(--error)]">${escHtml(err?.message || '비교 실패')}</div>`;
  }
}

async function runBomImpactAnalysis(): Promise<void> {
  const targetItemCode = (document.getElementById('eng-impact-item') as HTMLInputElement).value.trim().toUpperCase();
  const box = document.getElementById('eng-impact-result')!;
  if (!targetItemCode) return;
  try {
    const res = await apiPost<any>('/api/bom/impact', { targetItemCode });
    const rows: any[] = res.rows || [];
    box.innerHTML = `
      <div class="grid grid-cols-3 gap-2 mb-2">
        <div class="p-2 rounded bg-[var(--content)]"><div class="text-[11px] text-[var(--muted-foreground)]">영향 항목</div><div class="font-semibold tabular-nums">${res.impactCount}건</div></div>
        <div class="p-2 rounded bg-[var(--content)]"><div class="text-[11px] text-[var(--muted-foreground)]">재고 노출액</div><div class="font-semibold tabular-nums">${fmt(res.stockExposureKrw)}</div></div>
        <div class="p-2 rounded bg-[var(--content)]"><div class="text-[11px] text-[var(--muted-foreground)]">미입고 PO</div><div class="font-semibold tabular-nums">${fmt(res.openPoExposureKrw)}</div></div>
      </div>
      <div class="divide-y divide-[var(--card-border)] border border-[var(--card-border)] rounded-lg max-h-60 overflow-y-auto">
        ${
          rows.length === 0
            ? `<div class="p-3 text-center">연관된 BOM·재고·발주가 없습니다.</div>`
            : rows
                .map(
                  (r) => `<div class="px-3 py-2 flex items-center justify-between gap-2">
                    <div><span class="px-1.5 py-0.5 rounded bg-[var(--content)] font-mono text-[10px]">${escHtml(r.itemKind)}</span> <span class="font-medium">${escHtml(r.refCode)}</span> · ${escHtml(r.title)}<div class="text-[11px] text-[var(--muted-foreground)]">${escHtml(r.note)}</div></div>
                    <span class="px-1.5 py-0.5 rounded bg-[var(--primary)]/12 text-[var(--primary)] font-medium shrink-0">${escHtml(r.action)}</span>
                  </div>`
                )
                .join('')
        }
      </div>`;
  } catch (err: any) {
    box.innerHTML = `<div class="text-[var(--error)]">${escHtml(err?.message || '영향도 분석 실패')}</div>`;
  }
}

async function createEcoOrder(): Promise<void> {
  const changeKind = (document.getElementById('eng-eco-kind') as HTMLSelectElement).value;
  const title = (document.getElementById('eng-eco-title') as HTMLInputElement).value.trim();
  const targetItemCode = (document.getElementById('eng-eco-item') as HTMLInputElement).value.trim().toUpperCase();
  const disposition = (document.getElementById('eng-eco-disp') as HTMLSelectElement).value;
  const effectivityMode = (document.getElementById('eng-eco-eff-mode') as HTMLSelectElement).value;
  const effectivityValue = (document.getElementById('eng-eco-eff-val') as HTMLInputElement).value.trim();
  if (!title || !targetItemCode) {
    showToast('설계변경 제목과 대상 품목코드를 입력하세요');
    return;
  }
  try {
    const res = await apiPost<any>('/api/bom/ecos', {
      changeKind,
      title,
      targetItemCode,
      disposition,
      effectivityMode,
      effectivityValue
    });
    (document.getElementById('eng-eco-title') as HTMLInputElement).value = '';
    await loadEngineeringOverview();
    if (hasPerm('workflow_use')) await loadWorkflowRadar();
    showToast(`${res.eco.ecoNo} 기안 완료 (결재 워크플로우 자동 생성)`);
  } catch (err: any) {
    showToast(err?.message || 'ECO 기안에 실패했습니다');
  }
}

async function releaseEcoOrder(ecoId: string): Promise<void> {
  try {
    const res = await apiPost<any>(`/api/bom/ecos/${encodeURIComponent(ecoId)}/release`, {});
    await loadEngineeringOverview();
    showToast(`${res.eco.ecoNo} 릴리즈 및 TechMentor Outbox 큐 등록 완료`);
  } catch (err: any) {
    showToast(err?.message || 'ECO 릴리즈 실패');
  }
}

function openEcoWorkflowGraph(caseId: string): void {
  switchTab('workflow');
  setWorkflowSubTab('GRAPH');
  selectedWorkflowCaseId = caseId;
  openWorkflowCaseGraph(caseId);
}

// ==================== 구매 · 발주 · 3-Way Matching ====================
function setPurchSubTab(sub: 'PO' | 'PR' | 'AP' | 'VENDOR'): void {
  document.querySelectorAll<HTMLElement>('.purch-sub-btn').forEach((btn) => {
    const active = btn.id === `purch-sub-${sub}`;
    btn.style.background = active ? 'var(--primary)' : 'var(--content)';
    btn.style.color = active ? 'var(--primary-foreground)' : 'var(--muted-foreground)';
  });
  (['PO', 'PR', 'AP', 'VENDOR'] as const).forEach((k) => {
    document.getElementById(`purch-view-${k}`)?.classList.toggle('hidden', k !== sub);
  });
  if (sub === 'AP') void loadApOverview();
  else if (sub === 'VENDOR') void loadVendorScorecard();
}

async function loadPurchasingOverview(): Promise<void> {
  if (!hasPerm('purch_view')) return;
  try {
    purchOverviewData = await apiGet<any>('/api/purchasing/overview');
    renderPurchasingOverview();
  } catch (err: any) {
    showToast(err?.message || '구매 데이터를 불러오지 못했습니다');
  }
}

function renderPurchasingOverview(): void {
  if (!purchOverviewData) return;
  const k = purchOverviewData.kpis || {};
  document.getElementById('purch-kpi-pr')!.textContent = `${k.openPrCount || 0}건`;
  document.getElementById('purch-kpi-openpo')!.textContent = fmt(k.openPoAmountKrw || 0);
  document.getElementById('purch-kpi-pending')!.textContent = `${k.pendingMatchCount || 0}건`;
  document.getElementById('purch-kpi-matched')!.textContent = fmt(k.matchedAmountKrw || 0);

  const canEdit = hasPerm('purch_edit');
  const poFilter = getTableFilter('purch_po');
  mountErpToolbar(
    'purch-po-toolbar',
    'purch_po',
    poFilter,
    ['ISSUED', 'PARTIAL_RECEIVED', 'RECEIVED', 'MATCHED', 'CANCELLED'],
    '발주번호·공급사·품목 검색...'
  );
  const poTbody = document.getElementById('purch-po-tbody');
  if (poTbody) {
    const pos: any[] = filterAndSortRows(
      purchOverviewData.pos || [],
      poFilter,
      (po) => `${po.poNo} ${po.partnerName} ${po.partnerCode} ${(po.lines || []).map((l: any) => l.itemCode).join(' ')}`,
      (po) => po.state,
      (po) => `${po.orderDate || ''}_${po.poNo || ''}`
    );
    poTbody.innerHTML =
      pos.length === 0
        ? `<tr><td colspan="6" class="py-6 text-center text-[var(--muted-foreground)]">표시할 발주서(PO)가 없습니다.</td></tr>`
        : pos
            .map((po) => {
              const lineSummary = (po.lines || [])
                .map((ln: any) => `${escHtml(ln.itemCode)} (${ln.qtyReceived}/${ln.qtyOrdered} ${escHtml(ln.uom)})`)
                .join(', ');
              const hasHold = (po.lines || []).some((ln: any) => ln.matchState === 'VARIANCE_HOLD');
              const stateBadge =
                po.state === 'CANCELLED'
                  ? `<span class="px-2 py-0.5 rounded bg-[var(--muted)] text-[var(--muted-foreground)] font-medium">취소됨</span>`
                  : po.state === 'MATCHED'
                    ? `<span class="px-2 py-0.5 rounded bg-[var(--success)]/15 text-[var(--success)] font-medium">매입확정(${escHtml(po.linkedTxId)})</span>`
                    : hasHold
                      ? `<span class="px-2 py-0.5 rounded bg-[var(--error)]/15 text-[var(--error)] font-semibold">차이 보류 (HOLD)</span>`
                      : `<span class="px-2 py-0.5 rounded bg-[var(--primary)]/15 text-[var(--primary)] font-medium">${escHtml(po.state)}</span>`;
              const canReceive = (canEdit || hasPerm('inv_edit')) && (po.state === 'ISSUED' || po.state === 'PARTIAL_RECEIVED');
              const canMatch = canEdit && (po.state === 'PARTIAL_RECEIVED' || po.state === 'RECEIVED');
              const canCancel = canEdit && po.state === 'ISSUED' && !po.linkedTxId && !(po.lines || []).some((ln: any) => ln.qtyReceived > 0);
              return `<tr class="hover:bg-[var(--content)]/50">
                <td class="py-2.5 px-3 whitespace-nowrap"><div class="font-mono font-semibold">${escHtml(po.poNo)}</div><div class="text-[11px] text-[var(--muted-foreground)]">${escHtml(po.orderDate)} (납기 ${escHtml(po.expectedDate)})</div></td>
                <td class="py-2.5 px-3 whitespace-nowrap"><div class="font-medium">${escHtml(po.partnerName)}</div><div class="text-[11px] text-[var(--muted-foreground)]">${escHtml(po.partnerCode)} · ${escHtml(po.currency)}</div></td>
                <td class="py-2.5 px-3">${lineSummary}</td>
                <td class="py-2.5 px-3 text-right tabular-nums font-medium whitespace-nowrap">${fmt(po.totalKrw)}</td>
                <td class="py-2.5 px-3 whitespace-nowrap">${stateBadge}</td>
                <td class="py-2.5 px-3 text-right whitespace-nowrap space-x-1">
                  ${canReceive ? `<button type="button" onclick="openPoReceivePanel('${escHtml(po.id)}')" class="btn-secondary h-7 px-2 rounded font-medium">입고(GR)</button>` : ''}
                  ${canMatch ? `<button type="button" onclick="openPoMatchPanel('${escHtml(po.id)}')" class="btn-primary h-7 px-2 rounded font-medium">3-Way 매칭</button>` : ''}
                  ${po.workflowCaseId ? `<button type="button" onclick="openEcoWorkflowGraph('${escHtml(po.workflowCaseId)}')" class="btn-secondary h-7 px-2 rounded font-medium">결재</button>` : ''}
                  ${canEdit && (po.state === 'RECEIVED' || po.state === 'PARTIAL_RECEIVED' || po.state === 'MATCHED') ? `<button type="button" onclick="openErpReturnDrawer('PURCHASE_RETURN', '${escHtml(po.id)}')" class="btn-secondary h-7 px-2 rounded font-medium">반품</button>` : ''}
                  ${canEdit && po.state !== 'CANCELLED' ? `<button type="button" onclick="openEditErpDocDrawer('PO', '${escHtml(po.id)}')" class="btn-secondary h-7 px-2 rounded">수정</button><button type="button" onclick="duplicateErpDocNow('PO', '${escHtml(po.id)}')" class="btn-secondary h-7 px-2 rounded">복제</button>` : ''}
                  <button type="button" onclick="openDocumentFlowDrawer('PO', '${escHtml(po.id)}')" class="btn-secondary h-7 px-2 rounded">흐름</button>
                  <button type="button" onclick="printErpDocById('PO', '${escHtml(po.id)}')" class="btn-secondary h-7 px-2 rounded">PDF</button>
                  <button type="button" onclick="quickDispatchDoc('PO', '${escHtml(po.poNo)}')" class="btn-secondary h-7 px-2 rounded">발송</button>
                  ${canCancel ? `<button type="button" onclick="cancelErpDocument('PO', '${escHtml(po.id)}')" class="btn-secondary h-7 px-2 rounded text-[var(--error)]">취소</button><button type="button" onclick="deleteErpDocNow('PO', '${escHtml(po.id)}', '${escHtml(po.poNo)}')" class="btn-secondary h-7 px-2 rounded text-[var(--error)]">삭제</button>` : ''}
                </td>
              </tr>`;
            })
            .join('');
  }

  const prTbody = document.getElementById('purch-pr-tbody');
  if (prTbody) {
    const prs: any[] = purchOverviewData.prs || [];
    prTbody.innerHTML =
      prs.length === 0
        ? `<tr><td colspan="6" class="py-6 text-center text-[var(--muted-foreground)]">등록된 구매요청(PR)이 없습니다.</td></tr>`
        : prs
            .map(
              (pr) => `<tr class="hover:bg-[var(--content)]/50">
                <td class="py-2.5 px-3 font-mono font-semibold whitespace-nowrap">${escHtml(pr.prNo)}</td>
                <td class="py-2.5 px-3"><span class="font-mono font-medium">${escHtml(pr.itemCode)}</span> ${escHtml(pr.itemName)}</td>
                <td class="py-2.5 px-3 text-right tabular-nums whitespace-nowrap">${pr.qty}</td>
                <td class="py-2.5 px-3"><div>${escHtml(pr.requiredDate)}</div><div class="text-[11px] text-[var(--muted-foreground)]">${escHtml(pr.sourceRef)} · ${escHtml(pr.reason)}</div></td>
                <td class="py-2.5 px-3 whitespace-nowrap"><span class="px-2 py-0.5 rounded bg-[var(--content)] border border-[var(--border)]">${escHtml(pr.state)}</span></td>
                <td class="py-2.5 px-3 text-right whitespace-nowrap">
                  ${canEdit && pr.state === 'OPEN' ? `<button type="button" onclick="convertPrToPo('${escHtml(pr.id)}', '${escHtml(pr.itemCode)}', ${pr.qty})" class="btn-primary h-7 px-2.5 rounded font-medium">PO 전환</button>` : '-'}
                </td>
              </tr>`
            )
            .join('');
  }
}

async function createNewPurchaseRequest(): Promise<void> {
  const itemCode = (document.getElementById('purch-pr-item') as HTMLInputElement).value.trim().toUpperCase();
  const qty = Number((document.getElementById('purch-pr-qty') as HTMLInputElement).value || 0);
  const requiredDate = (document.getElementById('purch-pr-date') as HTMLInputElement).value;
  const reason = (document.getElementById('purch-pr-reason') as HTMLInputElement).value.trim();
  try {
    const res = await apiPost<any>('/api/purchasing/prs', { itemCode, qty, requiredDate, reason });
    await loadPurchasingOverview();
    showToast(`${res.pr.prNo} 구매요청이 등록되었습니다`);
  } catch (err: any) {
    showToast(err?.message || 'PR 등록 실패');
  }
}

async function createNewPurchaseOrder(): Promise<void> {
  const partnerCode = (document.getElementById('purch-po-partner') as HTMLSelectElement).value;
  const itemCode = (document.getElementById('purch-po-item') as HTMLInputElement).value.trim().toUpperCase();
  const qtyOrdered = Number((document.getElementById('purch-po-qty') as HTMLInputElement).value || 0);
  const unitPrice = Number((document.getElementById('purch-po-price') as HTMLInputElement).value || 0);
  const currency = (document.getElementById('purch-po-currency') as HTMLSelectElement).value;
  const expectedDate = (document.getElementById('purch-po-expected') as HTMLInputElement).value;
  try {
    const res = await apiPost<any>('/api/purchasing/pos', {
      partnerCode,
      currency,
      expectedDate,
      lines: [{ itemCode, qtyOrdered, unitPrice }]
    });
    await loadPurchasingOverview();
    if (hasPerm('workflow_use')) await loadWorkflowRadar();
    showToast(`${res.po.poNo} 발주서가 발행되었습니다`);
  } catch (err: any) {
    showToast(err?.message || '발주서 발행 실패');
  }
}

async function convertPrToPo(prId: string, itemCode: string, qty: number): Promise<void> {
  try {
    const res = await apiPost<any>('/api/purchasing/pos', {
      partnerCode: 'SUP-001',
      currency: 'KRW',
      lines: [{ prId, itemCode, qtyOrdered: qty }]
    });
    await loadPurchasingOverview();
    setPurchSubTab('PO');
    showToast(`${res.po.poNo} 로 발주 전환되었습니다`);
  } catch (err: any) {
    showToast(err?.message || 'PO 전환 실패');
  }
}

function closePurchActionPanel(): void {
  document.getElementById('purch-action-panel')?.classList.add('hidden');
}

function openPoReceivePanel(poId: string): void {
  const po = (purchOverviewData?.pos || []).find((p: any) => p.id === poId);
  const panel = document.getElementById('purch-action-panel');
  if (!po || !panel) return;
  panel.classList.remove('hidden');
  panel.innerHTML = `
    <div class="flex items-center justify-between">
      <div class="font-semibold text-sm">[${escHtml(po.poNo)}] 자재 입고(Goods Receipt) 처리</div>
      <button type="button" onclick="closePurchActionPanel()" class="btn-icon w-7 h-7">✕</button>
    </div>
    <div class="grid grid-cols-1 sm:grid-cols-4 gap-2.5 items-end">
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">입고일자</span><input id="gr-date" type="date" value="2026-12-15" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]" /></label>
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">입고 창고</span>
        <select id="gr-wh" class="w-full px-2 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]">
          <option value="WH-RAW">WH-RAW (원자재)</option><option value="WH-SEMI">WH-SEMI (반제품)</option><option value="WH-FG">WH-FG (완제품)</option>
        </select>
      </label>
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">Lot 접두어</span><input id="gr-lot" type="text" value="${escHtml(po.poNo)}" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]" /></label>
      <button type="button" onclick="submitPoReceive('${escHtml(po.id)}')" class="btn-primary h-8 px-3 rounded-lg font-medium">전량 입고 확정</button>
    </div>`;
}

async function submitPoReceive(poId: string): Promise<void> {
  const receiptDate = (document.getElementById('gr-date') as HTMLInputElement).value;
  const warehouseCode = (document.getElementById('gr-wh') as HTMLSelectElement).value;
  const lotPrefix = (document.getElementById('gr-lot') as HTMLInputElement).value.trim();
  try {
    const res = await apiPost<any>(`/api/purchasing/pos/${encodeURIComponent(poId)}/receive`, {
      receiptDate,
      warehouseCode,
      lotPrefix
    });
    closePurchActionPanel();
    await loadPurchasingOverview();
    if (hasPerm('inv_view')) await loadInventoryOverview();
    showToast(`${res.po.poNo} 입고 및 재고 Lot 반영 완료`);
  } catch (err: any) {
    showToast(err?.message || '입고 처리 실패');
  }
}

function openPoMatchPanel(poId: string): void {
  const po = (purchOverviewData?.pos || []).find((p: any) => p.id === poId);
  const panel = document.getElementById('purch-action-panel');
  if (!po || !panel) return;
  const expectedSupply = Math.round(
    (po.lines || []).reduce((acc: number, ln: any) => acc + Number(ln.qtyReceived || 0) * Number(ln.unitPrice || 0) * Number(po.exchangeRate || 1), 0)
  );
  const expectedVat = Math.round(expectedSupply * 0.1);
  panel.classList.remove('hidden');
  panel.innerHTML = `
    <div class="flex items-center justify-between">
      <div class="font-semibold text-sm">[${escHtml(po.poNo)}] 3-Way Matching (발주 ↔ 입고 ↔ 세금계산서) · 원장 1회 반영</div>
      <button type="button" onclick="closePurchActionPanel()" class="btn-icon w-7 h-7">✕</button>
    </div>
    <div class="grid grid-cols-2 sm:grid-cols-5 gap-2.5 items-end">
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">계산서 일자</span><input id="m3-date" type="date" value="2026-12-15" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]" /></label>
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">공급가액 (KRW)</span><input id="m3-supply" type="number" value="${expectedSupply}" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)] tabular-nums text-right" /></label>
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">세액 (KRW)</span><input id="m3-vat" type="number" value="${expectedVat}" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)] tabular-nums text-right" /></label>
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">계산서 승인번호</span><input id="m3-invno" type="text" placeholder="선택 입력" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]" /></label>
      <button type="button" onclick="submitPoMatch('${escHtml(po.id)}')" class="btn-primary h-8 px-3 rounded-lg font-medium">3-Way 매칭 실행</button>
    </div>`;
}

async function submitPoMatch(poId: string): Promise<void> {
  const invoiceDate = (document.getElementById('m3-date') as HTMLInputElement).value;
  const invoiceSupplyAmt = Number((document.getElementById('m3-supply') as HTMLInputElement).value || 0);
  const invoiceVatAmt = Number((document.getElementById('m3-vat') as HTMLInputElement).value || 0);
  const invoiceNo = (document.getElementById('m3-invno') as HTMLInputElement).value.trim();
  try {
    const res = await apiPost<any>(`/api/purchasing/pos/${encodeURIComponent(poId)}/match-invoice`, {
      invoiceDate,
      invoiceSupplyAmt,
      invoiceVatAmt,
      invoiceNo,
      tolerancePct: 2.0
    });
    closePurchActionPanel();
    await loadPurchasingOverview();
    if (res.varianceHold) {
      showToast(`허용 오차 초과로 지급 보류(VARIANCE_HOLD): 차이 ${fmt(res.varianceAmt || 0)}`);
    } else {
      await loadAuthenticatedAppDataRefreshLedger();
      showToast(
        res.deduplicated
          ? `기존 원장 전표(${res.ledgerTxId})와 중복 제거 연결 완료`
          : `매입 확정 완료 — 전표 ${res.ledgerTxId} 원장 반영`
      );
    }
  } catch (err: any) {
    showToast(err?.message || '3-Way 매칭 실패');
  }
}

async function loadAuthenticatedAppDataRefreshLedger(): Promise<void> {
  try {
    const boot = await apiGet<any>('/api/bootstrap');
    if (Array.isArray(boot.ledgerRows)) {
      ledgerRows = boot.ledgerRows;
      renderLedger();
      renderDashboard();
    }
  } catch {
    // Non-critical refresh
  }
}

// ==================== 자재 · 재고 · DDMRP ====================
function setInvSubTab(sub: 'SUMMARY' | 'LOTS' | 'TXNS' | 'COUNT' | 'LEDGER' | 'AGING' | 'TRANSFER_WMS'): void {
  document.querySelectorAll<HTMLElement>('.inv-sub-btn').forEach((btn) => {
    const active = btn.id === `inv-sub-${sub}`;
    btn.style.background = active ? 'var(--primary)' : 'var(--content)';
    btn.style.color = active ? 'var(--primary-foreground)' : 'var(--muted-foreground)';
  });
  (['SUMMARY', 'LOTS', 'TXNS', 'COUNT', 'LEDGER', 'AGING', 'TRANSFER_WMS'] as const).forEach((k) => {
    document.getElementById(`inv-view-${k}`)?.classList.toggle('hidden', k !== sub);
  });
  if (sub === 'COUNT') void loadStockCounts();
  else if (sub === 'LEDGER') void loadMonthlyStockLedger();
  else if (sub === 'AGING') void loadInventoryAging();
  else if (sub === 'TRANSFER_WMS') void loadWmsTransferPanel();
}

async function loadInventoryOverview(): Promise<void> {
  if (!hasPerm('inv_view')) return;
  try {
    invOverviewData = await apiGet<any>('/api/inventory/overview');
    renderInventoryOverview();
  } catch (err: any) {
    showToast(err?.message || '재고 데이터를 불러오지 못했습니다');
  }
}

function renderInventoryOverview(): void {
  if (!invOverviewData) return;
  const k = invOverviewData.kpis || {};
  document.getElementById('inv-kpi-val')!.textContent = fmt(k.totalValuationKrw || 0);
  document.getElementById('inv-kpi-red')!.textContent = `${k.redAlertCount || 0}품목`;
  document.getElementById('inv-kpi-lots')!.textContent = `${k.lotCount || 0}개`;
  document.getElementById('inv-kpi-txns')!.textContent = `${k.txnCount || 0}건`;

  const invFilter = getTableFilter('inv_sum');
  mountErpToolbar(
    'inv-sum-toolbar',
    'inv_sum',
    invFilter,
    ['RED', 'YELLOW', 'GREEN'],
    '품목코드·품명 검색...'
  );
  const sumTbody = document.getElementById('inv-summary-tbody');
  if (sumTbody) {
    const rows: any[] = filterAndSortRows(
      invOverviewData.itemSummary || [],
      invFilter,
      (r) => `${r.itemCode} ${r.itemName} ${r.ddmrpStatus}`,
      (r) => r.ddmrpStatus,
      (r) => Number(r.valuationKrw || 0)
    );
    sumTbody.innerHTML = rows
      .map((r) => {
        const badge =
          r.ddmrpStatus === 'RED'
            ? `<span class="px-2 py-0.5 rounded bg-[var(--error)]/15 text-[var(--error)] font-semibold">RED 부족</span>`
            : r.ddmrpStatus === 'YELLOW'
              ? `<span class="px-2 py-0.5 rounded bg-[var(--warning)]/15 text-[var(--warning)] font-semibold">YELLOW 주의</span>`
              : `<span class="px-2 py-0.5 rounded bg-[var(--success)]/15 text-[var(--success)] font-medium">GREEN 정상</span>`;
        return `<tr class="hover:bg-[var(--content)]/50">
          <td class="py-2.5 px-3"><span class="font-mono font-semibold">${escHtml(r.itemCode)}</span> <span class="ml-1">${escHtml(r.itemName)}</span></td>
          <td class="py-2.5 px-3 text-right tabular-nums">${r.qtyOnHand} / <span class="text-[var(--muted-foreground)]">${r.qtyReserved}</span></td>
          <td class="py-2.5 px-3 text-right tabular-nums font-semibold">${r.availableQty} ${escHtml(r.uom)}</td>
          <td class="py-2.5 px-3 text-right tabular-nums text-[var(--muted-foreground)]">${r.safetyStock} / ${r.leadTimeDays}일</td>
          <td class="py-2.5 px-3 text-right tabular-nums">${fmt(r.avgUnitCost)}</td>
          <td class="py-2.5 px-3 text-right tabular-nums font-medium">${fmt(r.valuationKrw)}</td>
          <td class="py-2.5 px-3 whitespace-nowrap">${badge} ${r.hasOpenPr ? '<span class="text-[10px] text-[var(--muted-foreground)] ml-1">(PR진행)</span>' : ''}</td>
        </tr>`;
      })
      .join('');
  }

  const lotsTbody = document.getElementById('inv-lots-tbody');
  if (lotsTbody) {
    const lots: any[] = invOverviewData.lots || [];
    lotsTbody.innerHTML = lots
      .map(
        (l) => `<tr class="hover:bg-[var(--content)]/50">
          <td class="py-2.5 px-3 font-mono font-semibold whitespace-nowrap">${escHtml(l.lotNo)}</td>
          <td class="py-2.5 px-3 whitespace-nowrap">${escHtml(l.warehouseCode)} <span class="text-[var(--muted-foreground)]">(${escHtml(l.locationBin)})</span></td>
          <td class="py-2.5 px-3"><span class="font-mono">${escHtml(l.itemCode)}</span> ${escHtml(l.itemName)}</td>
          <td class="py-2.5 px-3 text-right tabular-nums font-semibold">${l.qtyOnHand}</td>
          <td class="py-2.5 px-3 text-right tabular-nums">${fmt(l.unitCost)}</td>
          <td class="py-2.5 px-3 text-right tabular-nums font-medium">${fmt(l.valuationKrw)}</td>
          <td class="py-2.5 px-3 text-[var(--muted-foreground)] whitespace-nowrap">${escHtml(l.receivedDate)}</td>
          <td class="py-2.5 px-3 text-right whitespace-nowrap"><button type="button" onclick="printInventoryLotQr('${escHtml(l.lotNo)}')" class="btn-secondary h-7 px-2 rounded text-[11px]">QR라벨</button></td>
        </tr>`
      )
      .join('');
  }

  const txnTbody = document.getElementById('inv-txns-tbody');
  if (txnTbody) {
    const txns: any[] = invOverviewData.recentTxns || [];
    txnTbody.innerHTML = txns
      .map(
        (t) => `<tr class="hover:bg-[var(--content)]/50">
          <td class="py-2.5 px-3 whitespace-nowrap"><span class="font-mono font-medium">${escHtml(t.txnNo)}</span><div class="text-[11px] text-[var(--muted-foreground)]">${escHtml(t.txnDate)}</div></td>
          <td class="py-2.5 px-3 whitespace-nowrap"><span class="px-2 py-0.5 rounded bg-[var(--content)] border border-[var(--border)] font-medium">${escHtml(t.txnType)}</span></td>
          <td class="py-2.5 px-3 whitespace-nowrap"><span class="font-mono">${escHtml(t.itemCode)}</span> · ${escHtml(t.lotNo)}</td>
          <td class="py-2.5 px-3 whitespace-nowrap">${escHtml(t.warehouseCode)}${t.toWarehouseCode ? ` → ${escHtml(t.toWarehouseCode)}` : ''}</td>
          <td class="py-2.5 px-3 text-right tabular-nums font-semibold">${t.qty}</td>
          <td class="py-2.5 px-3 text-right tabular-nums">${fmt(t.totalCost)}</td>
          <td class="py-2.5 px-3">${escHtml(t.refDocType)} ${escHtml(t.refDocId)} ${t.linkedTxId ? `<span class="text-[var(--success)]">(${escHtml(t.linkedTxId)})</span>` : ''} <span class="text-[var(--muted-foreground)]">${escHtml(t.note)}</span></td>
        </tr>`
      )
      .join('');
  }
}

async function generateAutoPrsFromInventory(): Promise<void> {
  try {
    const res = await apiPost<any>('/api/inventory/auto-pr', {});
    await loadInventoryOverview();
    if (hasPerm('purch_view')) await loadPurchasingOverview();
    showToast(res.createdCount > 0 ? `안전재고 미달 ${res.createdCount}품목 구매요청(PR) 자동 생성 완료` : '추가 PR 생성이 필요한 적색 경보 품목이 없습니다');
  } catch (err: any) {
    showToast(err?.message || '자동 PR 생성 실패');
  }
}

async function searchInventoryLotTrace(): Promise<void> {
  const lotNo = (document.getElementById('inv-trace-input') as HTMLInputElement).value.trim();
  const box = document.getElementById('inv-trace-result')!;
  if (!lotNo) return;
  try {
    const res = await apiGet<any>(`/api/inventory/trace/${encodeURIComponent(lotNo)}`);
    const hist: any[] = res.history || [];
    box.innerHTML =
      hist.length === 0
        ? `해당 Lot(${escHtml(lotNo)})의 수불 이력이 없습니다.`
        : `<div class="mt-2 divide-y divide-[var(--card-border)] border border-[var(--card-border)] rounded-lg">${hist
            .map(
              (h) => `<div class="px-3 py-1.5 flex justify-between gap-2"><span>${escHtml(h.txnDate)} · <strong>${escHtml(h.txnType)}</strong> · ${escHtml(h.warehouseCode)}${h.toWarehouseCode ? `→${escHtml(h.toWarehouseCode)}` : ''} (${h.qty})</span><span class="text-[var(--muted-foreground)]">${escHtml(h.refDocType)} ${escHtml(h.refDocId)} · ${escHtml(h.note)}</span></div>`
            )
            .join('')}</div>`;
  } catch (err: any) {
    box.innerHTML = `<span class="text-[var(--error)]">${escHtml(err?.message || '추적 실패')}</span>`;
  }
}

async function submitInventoryTxn(): Promise<void> {
  const txnType = (document.getElementById('inv-txn-type') as HTMLSelectElement).value;
  const txnDate = (document.getElementById('inv-txn-date') as HTMLInputElement).value;
  const itemCode = (document.getElementById('inv-txn-item') as HTMLInputElement).value.trim().toUpperCase();
  const warehouseCode = (document.getElementById('inv-txn-wh') as HTMLSelectElement).value;
  const toWarehouseCode = (document.getElementById('inv-txn-towh') as HTMLSelectElement).value;
  const lotNo = (document.getElementById('inv-txn-lot') as HTMLInputElement).value.trim();
  const qty = Number((document.getElementById('inv-txn-qty') as HTMLInputElement).value || 0);
  const postScrapToLedger = (document.getElementById('inv-txn-scrap-ledger') as HTMLInputElement).checked;
  try {
    const res = await apiPost<any>('/api/inventory/txns', {
      txnType,
      txnDate,
      itemCode,
      warehouseCode,
      toWarehouseCode,
      lotNo,
      qty,
      postScrapToLedger
    });
    await loadInventoryOverview();
    if (res.txn?.linkedTxId) await loadAuthenticatedAppDataRefreshLedger();
    showToast(`${res.txn.txnNo} 수불 처리 완료${res.txn.linkedTxId ? ` (원장 ${res.txn.linkedTxId})` : ''}`);
  } catch (err: any) {
    showToast(err?.message || '재고 수불 처리 실패');
  }
}

// ==================== 18. Phase 3: 영업(SD) · 생산/MES(PP) ====================
let salesOverviewData: any = null;
let prodOverviewData: any = null;
let prodMrpData: any = null;

function setSalesSubTab(sub: 'SO' | 'QUOTE' | 'AR' | 'PRICES'): void {
  document.querySelectorAll<HTMLElement>('.sal-sub-btn').forEach((btn) => {
    const active = btn.id === `sal-sub-${sub}`;
    btn.style.background = active ? 'var(--primary)' : 'var(--content)';
    btn.style.color = active ? 'var(--primary-foreground)' : 'var(--muted-foreground)';
  });
  (['SO', 'QUOTE', 'AR', 'PRICES'] as const).forEach((k) => {
    document.getElementById(`sal-view-${k}`)?.classList.toggle('hidden', k !== sub);
  });
  if (sub === 'PRICES') void loadCustomerPriceList();
}

async function loadSalesOverview(): Promise<void> {
  if (!hasPerm('sales_view')) return;
  try {
    salesOverviewData = await apiGet<any>('/api/sales/overview');
    renderSalesOverview();
    void loadErpReturns();
    void loadCustomerPriceList();
  } catch (err: any) {
    showToast(err?.message || '영업·수주 데이터를 불러오지 못했습니다');
  }
}

function renderSalesOverview(): void {
  if (!salesOverviewData) return;
  const k = salesOverviewData.kpis || {};
  document.getElementById('sal-kpi-quotes')!.textContent = `${k.openQuoteCount || 0}건`;
  document.getElementById('sal-kpi-backlog')!.textContent = fmt(k.openOrderBacklogKrw || 0);
  document.getElementById('sal-kpi-ar')!.textContent = fmt(k.arOutstandingKrw || 0);
  document.getElementById('sal-kpi-margin')!.textContent = `${k.avgMarginPct || 0}%`;

  const canEdit = hasPerm('sales_edit');
  const soFilter = getTableFilter('sales_so');
  mountErpToolbar(
    'sal-so-toolbar',
    'sales_so',
    soFilter,
    ['HOLD_CREDIT', 'CONFIRMED', 'PARTIAL_SHIPPED', 'SHIPPED', 'BILLED', 'CLOSED', 'CANCELLED'],
    '수주번호·고객사·품목 검색...'
  );
  const soTbody = document.getElementById('sal-so-tbody');
  const orders: any[] = filterAndSortRows(
    salesOverviewData.orders || [],
    soFilter,
    (so) => `${so.soNo} ${so.partnerName} ${so.partnerCode} ${(so.lines || []).map((l: any) => l.itemCode).join(' ')}`,
    (so) => so.state,
    (so) => `${so.orderDate || ''}_${so.soNo || ''}`
  );
  if (soTbody) {
    soTbody.innerHTML =
      orders.length === 0
        ? `<tr><td colspan="6" class="py-6 text-center text-[var(--muted-foreground)]">표시할 수주서(SO)가 없습니다.</td></tr>`
        : orders
            .map((so) => {
              const lineStr = (so.lines || [])
                .map((ln: any) => `${escHtml(ln.itemCode)} (${ln.qtyShipped}/${ln.qtyOrdered} ${escHtml(ln.uom)})`)
                .join(', ');
              const stBadge =
                so.state === 'CANCELLED'
                  ? `<span class="px-2 py-0.5 rounded bg-[var(--muted)] text-[var(--muted-foreground)] font-medium">취소됨</span>`
                  : so.state === 'HOLD_CREDIT'
                    ? `<span class="px-2 py-0.5 rounded bg-[var(--error)]/15 text-[var(--error)] font-semibold">여신보류</span>`
                    : so.state === 'CLOSED'
                      ? `<span class="px-2 py-0.5 rounded bg-[var(--success)]/15 text-[var(--success)] font-medium">수금완료</span>`
                      : so.linkedTxId
                        ? `<span class="px-2 py-0.5 rounded bg-[var(--success)]/15 text-[var(--success)] font-medium">${escHtml(so.state)} (${escHtml(so.linkedTxId)})</span>`
                        : `<span class="px-2 py-0.5 rounded bg-[var(--primary)]/15 text-[var(--primary)] font-medium">${escHtml(so.state)}</span>`;
              const canShip = (canEdit || hasPerm('inv_edit')) && (so.state === 'CONFIRMED' || so.state === 'PARTIAL_SHIPPED');
              const canBill = canEdit && (so.state === 'PARTIAL_SHIPPED' || so.state === 'SHIPPED') && !so.linkedTxId;
              const canPay = canEdit && so.arBalanceKrw > 0 && so.state !== 'HOLD_CREDIT' && so.state !== 'CANCELLED';
              const canCancel = canEdit && (so.state === 'HOLD_CREDIT' || so.state === 'CONFIRMED') && !so.linkedTxId && Number(so.paidKrw || 0) <= 0 && !(so.lines || []).some((l: any) => l.qtyShipped > 0);
              return `<tr class="hover:bg-[var(--content)]/50">
                <td class="py-2.5 px-3 whitespace-nowrap"><div class="font-mono font-semibold">${escHtml(so.soNo)}</div><div class="text-[11px] text-[var(--muted-foreground)]">${escHtml(so.orderDate)} (납기 ${escHtml(so.dueDate)})</div></td>
                <td class="py-2.5 px-3 whitespace-nowrap"><div class="font-medium">${escHtml(so.partnerName)}</div><div class="text-[11px] text-[var(--muted-foreground)]">${escHtml(so.partnerCode)} · ${escHtml(so.currency)}</div></td>
                <td class="py-2.5 px-3">${lineStr}</td>
                <td class="py-2.5 px-3 text-right tabular-nums font-medium whitespace-nowrap">${fmt(so.totalKrw)}</td>
                <td class="py-2.5 px-3 whitespace-nowrap">${stBadge}</td>
                <td class="py-2.5 px-3 text-right whitespace-nowrap space-x-1">
                  ${canEdit && so.state === 'HOLD_CREDIT' ? `<button type="button" onclick="approveSalesCredit('${escHtml(so.id)}')" class="btn-primary h-7 px-2 rounded font-medium">여신승인</button>` : ''}
                  ${canShip ? `<button type="button" onclick="openSalesShipPanel('${escHtml(so.id)}')" class="btn-secondary h-7 px-2 rounded font-medium">출하</button>` : ''}
                  ${canBill ? `<button type="button" onclick="openSalesBillPanel('${escHtml(so.id)}')" class="btn-primary h-7 px-2 rounded font-medium">매출확정</button>` : ''}
                  ${canPay ? `<button type="button" onclick="openSalesPayPanel('${escHtml(so.id)}')" class="btn-secondary h-7 px-2 rounded font-medium">수금</button>` : ''}
                  ${so.workflowCaseId ? `<button type="button" onclick="openEcoWorkflowGraph('${escHtml(so.workflowCaseId)}')" class="btn-secondary h-7 px-2 rounded font-medium">결재</button>` : ''}
                  ${canEdit && ['PARTIAL_SHIPPED', 'SHIPPED', 'BILLED', 'CLOSED'].includes(so.state) ? `<button type="button" onclick="openErpReturnDrawer('SALES_RETURN', '${escHtml(so.id)}')" class="btn-secondary h-7 px-2 rounded font-medium">반품</button>` : ''}
                  ${canEdit && so.state !== 'CANCELLED' ? `<button type="button" onclick="openEditErpDocDrawer('SO', '${escHtml(so.id)}')" class="btn-secondary h-7 px-2 rounded">수정</button><button type="button" onclick="duplicateErpDocNow('SO', '${escHtml(so.id)}')" class="btn-secondary h-7 px-2 rounded">복제</button>` : ''}
                  <button type="button" onclick="openDocumentFlowDrawer('SO', '${escHtml(so.id)}')" class="btn-secondary h-7 px-2 rounded">흐름</button>
                  <button type="button" onclick="printErpDocById('SO', '${escHtml(so.id)}')" class="btn-secondary h-7 px-2 rounded">PDF</button>
                  <button type="button" onclick="quickDispatchDoc('SO', '${escHtml(so.soNo)}')" class="btn-secondary h-7 px-2 rounded">발송</button>
                  ${so.state !== 'CANCELLED' ? `<button type="button" onclick="printExportDocById('CI', '${escHtml(so.id)}')" class="btn-secondary h-7 px-2 rounded">CI</button><button type="button" onclick="printExportDocById('PL', '${escHtml(so.id)}')" class="btn-secondary h-7 px-2 rounded">PL</button>` : ''}
                  ${canCancel ? `<button type="button" onclick="cancelErpDocument('SO', '${escHtml(so.id)}')" class="btn-secondary h-7 px-2 rounded text-[var(--error)]">취소</button><button type="button" onclick="deleteErpDocNow('SO', '${escHtml(so.id)}', '${escHtml(so.soNo)}')" class="btn-secondary h-7 px-2 rounded text-[var(--error)]">삭제</button>` : ''}
                </td>
              </tr>`;
            })
            .join('');
  }

  const qtFilter = getTableFilter('sales_qt');
  mountErpToolbar(
    'sal-qt-toolbar',
    'sales_qt',
    qtFilter,
    ['OPEN', 'CONVERTED', 'CANCELLED'],
    '견적번호·고객사 검색...'
  );
  const qtTbody = document.getElementById('sal-qt-tbody');
  const quotes: any[] = filterAndSortRows(
    salesOverviewData.quotes || [],
    qtFilter,
    (q) => `${q.quoteNo} ${q.partnerName} ${q.partnerCode}`,
    (q) => q.state,
    (q) => `${q.quoteDate || ''}_${q.quoteNo || ''}`
  );
  if (qtTbody) {
    qtTbody.innerHTML = quotes
      .map(
        (q) => `<tr class="hover:bg-[var(--content)]/50">
          <td class="py-2.5 px-3 font-mono font-semibold whitespace-nowrap">${escHtml(q.quoteNo)}</td>
          <td class="py-2.5 px-3 whitespace-nowrap">${escHtml(q.partnerName)}</td>
          <td class="py-2.5 px-3 text-right tabular-nums whitespace-nowrap">${fmt(q.totalKrw)}</td>
          <td class="py-2.5 px-3 text-right tabular-nums font-medium ${q.marginPct < 15 ? 'text-[var(--error)]' : 'text-[var(--success)]'}">${q.marginPct}%</td>
          <td class="py-2.5 px-3 whitespace-nowrap"><span class="px-2 py-0.5 rounded bg-[var(--content)] border border-[var(--border)]">${escHtml(q.state)}</span></td>
          <td class="py-2.5 px-3 text-right whitespace-nowrap space-x-1">
            ${canEdit && q.state === 'OPEN' ? `<button type="button" onclick="convertQuoteToSo('${escHtml(q.id)}')" class="btn-primary h-7 px-2 rounded font-medium">SO 전환</button><button type="button" onclick="openEditErpDocDrawer('QUOTE', '${escHtml(q.id)}')" class="btn-secondary h-7 px-2 rounded">수정</button>` : ''}
            ${q.workflowCaseId ? `<button type="button" onclick="openEcoWorkflowGraph('${escHtml(q.workflowCaseId)}')" class="btn-secondary h-7 px-2 rounded font-medium">결재</button>` : ''}
            <button type="button" onclick="openDocumentFlowDrawer('QUOTE', '${escHtml(q.id)}')" class="btn-secondary h-7 px-2 rounded">흐름</button>
            <button type="button" onclick="printErpDocById('QUOTE', '${escHtml(q.id)}')" class="btn-secondary h-7 px-2 rounded">PDF</button>
            <button type="button" onclick="quickDispatchDoc('QUOTE', '${escHtml(q.quoteNo)}')" class="btn-secondary h-7 px-2 rounded">발송</button>
            ${canEdit && q.state === 'OPEN' ? `<button type="button" onclick="cancelErpDocument('QUOTE', '${escHtml(q.id)}')" class="btn-secondary h-7 px-2 rounded text-[var(--error)]">취소</button><button type="button" onclick="deleteErpDocNow('QUOTE', '${escHtml(q.id)}', '${escHtml(q.quoteNo)}')" class="btn-secondary h-7 px-2 rounded text-[var(--error)]">삭제</button>` : ''}
          </td>
        </tr>`
      )
      .join('');
  }

  const atpBox = document.getElementById('sal-atp-list');
  if (atpBox) {
    const atpRows: any[] = salesOverviewData.atp || [];
    atpBox.innerHTML = atpRows
      .map(
        (a) => `<div class="py-2 flex items-center justify-between gap-2">
          <div><div class="font-mono font-semibold">${escHtml(a.itemCode)}</div><div class="text-[11px] text-[var(--muted-foreground)]">가용 ${a.availableStock} · 수주 ${a.openOrderDemand}</div></div>
          <span class="font-semibold tabular-nums ${a.netAtp < 0 ? 'text-[var(--error)]' : 'text-[var(--success)]'}">ATP ${a.netAtp}</span>
        </div>`
      )
      .join('');
  }

  const aging = salesOverviewData.arAging || {};
  document.getElementById('sal-ar-0-30')!.textContent = fmt(aging.bucket0_30 || 0);
  document.getElementById('sal-ar-31-60')!.textContent = fmt(aging.bucket31_60 || 0);
  document.getElementById('sal-ar-61')!.textContent = fmt(aging.bucket61Plus || 0);

  const arTbody = document.getElementById('sal-ar-tbody');
  if (arTbody) {
    const arRows = orders.filter((o) => o.state === 'SHIPPED' || o.state === 'BILLED' || o.state === 'CLOSED');
    arTbody.innerHTML =
      arRows.length === 0
        ? `<tr><td colspan="6" class="py-6 text-center text-[var(--muted-foreground)]">매출채권 내역이 없습니다.</td></tr>`
        : arRows
            .map(
              (o) => `<tr class="hover:bg-[var(--content)]/50">
                <td class="py-2.5 px-3 whitespace-nowrap"><span class="font-mono font-semibold">${escHtml(o.soNo)}</span> <span class="text-[11px] text-[var(--muted-foreground)]">${escHtml(o.billedDate || o.orderDate)}</span></td>
                <td class="py-2.5 px-3">${escHtml(o.partnerName)}</td>
                <td class="py-2.5 px-3 text-right tabular-nums">${fmt(o.totalKrw)}</td>
                <td class="py-2.5 px-3 text-right tabular-nums text-[var(--success)]">${fmt(o.paidKrw)}</td>
                <td class="py-2.5 px-3 text-right tabular-nums font-semibold ${o.arBalanceKrw > 0 ? 'text-[var(--warning)]' : 'text-[var(--muted-foreground)]'}">${fmt(o.arBalanceKrw)}</td>
                <td class="py-2.5 px-3 text-right">${canEdit && o.arBalanceKrw > 0 ? `<button type="button" onclick="setSalesSubTab('SO'); openSalesPayPanel('${escHtml(o.id)}')" class="btn-secondary h-7 px-2 rounded font-medium">수금등록</button>` : '완납'}</td>
              </tr>`
            )
            .join('');
  }
}

async function createNewSalesQuote(): Promise<void> {
  const partnerCode = (document.getElementById('sal-qt-partner') as HTMLSelectElement).value;
  const itemCode = (document.getElementById('sal-qt-item') as HTMLInputElement).value.trim().toUpperCase();
  const qty = Number((document.getElementById('sal-qt-qty') as HTMLInputElement).value || 0);
  const unitPrice = Number((document.getElementById('sal-qt-price') as HTMLInputElement).value || 0);
  const validUntil = (document.getElementById('sal-qt-valid') as HTMLInputElement).value;
  try {
    const res = await apiPost<any>('/api/sales/quotes', {
      partnerCode,
      validUntil,
      lines: [{ itemCode, qty, unitPrice }]
    });
    await loadSalesOverview();
    if (res.quote?.workflowCaseId && hasPerm('workflow_use')) await loadWorkflowRadar();
    showToast(`${res.quote.quoteNo} 견적 발행 완료 (마진 ${res.quote.marginPct}%)`);
  } catch (err: any) {
    showToast(err?.message || '견적 발행 실패');
  }
}

async function createNewSalesOrder(): Promise<void> {
  const partnerCode = (document.getElementById('sal-so-partner') as HTMLSelectElement).value;
  const itemCode = (document.getElementById('sal-so-item') as HTMLInputElement).value.trim().toUpperCase();
  const qtyOrdered = Number((document.getElementById('sal-so-qty') as HTMLInputElement).value || 0);
  const unitPrice = Number((document.getElementById('sal-so-price') as HTMLInputElement).value || 0);
  const currency = (document.getElementById('sal-so-currency') as HTMLSelectElement).value;
  const dueDate = (document.getElementById('sal-so-due') as HTMLInputElement).value;
  try {
    const res = await apiPost<any>('/api/sales/orders', {
      partnerCode,
      currency,
      dueDate,
      lines: [{ itemCode, qtyOrdered, unitPrice }]
    });
    await loadSalesOverview();
    if (res.so?.workflowCaseId && hasPerm('workflow_use')) await loadWorkflowRadar();
    showToast(
      res.so.state === 'HOLD_CREDIT'
        ? `${res.so.soNo} 여신한도 초과 보류 — SAL-01 결재 기안됨`
        : `${res.so.soNo} 수주 확정 완료`
    );
  } catch (err: any) {
    showToast(err?.message || '수주 등록 실패');
  }
}

async function convertQuoteToSo(quoteId: string): Promise<void> {
  try {
    const res = await apiPost<any>('/api/sales/orders', { quoteId });
    await loadSalesOverview();
    setSalesSubTab('SO');
    showToast(`${res.so.soNo} 수주로 전환되었습니다`);
  } catch (err: any) {
    showToast(err?.message || '수주 전환 실패');
  }
}

async function approveSalesCredit(soId: string): Promise<void> {
  try {
    const res = await apiPost<any>(`/api/sales/orders/${encodeURIComponent(soId)}/approve-credit`, {});
    await loadSalesOverview();
    showToast(`${res.so.soNo} 여신 보류 해제 완료`);
  } catch (err: any) {
    showToast(err?.message || '여신 승인 실패');
  }
}

function closeSalesActionPanel(): void {
  document.getElementById('sales-action-panel')?.classList.add('hidden');
}

function openSalesShipPanel(soId: string): void {
  const so = (salesOverviewData?.orders || []).find((o: any) => o.id === soId);
  const panel = document.getElementById('sales-action-panel');
  if (!so || !panel) return;
  panel.classList.remove('hidden');
  panel.innerHTML = `
    <div class="flex items-center justify-between"><div class="font-semibold text-sm">[${escHtml(so.soNo)}] 고객 출하(Shipment) · 재고 차감</div><button type="button" onclick="closeSalesActionPanel()" class="btn-icon w-7 h-7">✕</button></div>
    <div class="grid grid-cols-1 sm:grid-cols-3 gap-2.5 items-end">
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">출하일자</span><input id="sal-ship-date" type="date" value="2026-12-15" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]" /></label>
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">출하 창고</span><select id="sal-ship-wh" class="w-full px-2 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]"><option value="WH-FG">WH-FG (완제품)</option><option value="WH-AS">WH-AS (AS)</option></select></label>
      <button type="button" onclick="submitSalesShip('${escHtml(so.id)}')" class="btn-primary h-8 px-3 rounded-lg font-medium">전량 출하 확정</button>
    </div>`;
}

async function submitSalesShip(soId: string): Promise<void> {
  const shipDate = (document.getElementById('sal-ship-date') as HTMLInputElement).value;
  const warehouseCode = (document.getElementById('sal-ship-wh') as HTMLSelectElement).value;
  try {
    const res = await apiPost<any>(`/api/sales/orders/${encodeURIComponent(soId)}/ship`, { shipDate, warehouseCode });
    closeSalesActionPanel();
    await loadSalesOverview();
    if (hasPerm('inv_view')) await loadInventoryOverview();
    showToast(`${res.so.soNo} 출하 및 재고 차감 완료`);
  } catch (err: any) {
    showToast(err?.message || '출하 실패');
  }
}

function openSalesBillPanel(soId: string): void {
  const so = (salesOverviewData?.orders || []).find((o: any) => o.id === soId);
  const panel = document.getElementById('sales-action-panel');
  if (!so || !panel) return;
  panel.classList.remove('hidden');
  panel.innerHTML = `
    <div class="flex items-center justify-between"><div class="font-semibold text-sm">[${escHtml(so.soNo)}] 매출 확정 · 세금계산서 원장 1회 반영</div><button type="button" onclick="closeSalesActionPanel()" class="btn-icon w-7 h-7">✕</button></div>
    <div class="grid grid-cols-1 sm:grid-cols-3 gap-2.5 items-end">
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">계산서 발행일</span><input id="sal-bill-date" type="date" value="2026-12-15" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]" /></label>
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">승인번호 (선택)</span><input id="sal-bill-inv" type="text" placeholder="세금계산서 번호" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]" /></label>
      <button type="button" onclick="submitSalesBill('${escHtml(so.id)}')" class="btn-primary h-8 px-3 rounded-lg font-medium">매출확정 (원장반영)</button>
    </div>`;
}

async function submitSalesBill(soId: string): Promise<void> {
  const billDate = (document.getElementById('sal-bill-date') as HTMLInputElement).value;
  const invoiceNo = (document.getElementById('sal-bill-inv') as HTMLInputElement).value.trim();
  try {
    const res = await apiPost<any>(`/api/sales/orders/${encodeURIComponent(soId)}/bill`, { billDate, invoiceNo });
    closeSalesActionPanel();
    await loadSalesOverview();
    await loadAuthenticatedAppDataRefreshLedger();
    showToast(res.deduplicated ? `기존 원장 매출 전표(${res.ledgerTxId})와 중복 제거 연결` : `매출확정 완료 (${res.ledgerTxId})`);
  } catch (err: any) {
    showToast(err?.message || '매출 확정 실패');
  }
}

function openSalesPayPanel(soId: string): void {
  const so = (salesOverviewData?.orders || []).find((o: any) => o.id === soId);
  const panel = document.getElementById('sales-action-panel');
  if (!so || !panel) return;
  panel.classList.remove('hidden');
  panel.innerHTML = `
    <div class="flex items-center justify-between"><div class="font-semibold text-sm">[${escHtml(so.soNo)}] 매출채권 수금 등록 (잔액 ${fmt(so.arBalanceKrw)})</div><button type="button" onclick="closeSalesActionPanel()" class="btn-icon w-7 h-7">✕</button></div>
    <div class="grid grid-cols-2 sm:grid-cols-4 gap-2.5 items-end">
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">수금일자</span><input id="sal-pay-date" type="date" value="2026-12-15" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]" /></label>
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">수금액(KRW)</span><input id="sal-pay-amt" type="number" value="${so.arBalanceKrw}" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)] tabular-nums text-right" /></label>
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">입금수단</span><select id="sal-pay-method" class="w-full px-2 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]"><option value="BANK_TRANSFER">계좌이체</option><option value="NOTE">어음·전자채권</option></select></label>
      <button type="button" onclick="submitSalesPay('${escHtml(so.id)}')" class="btn-primary h-8 px-3 rounded-lg font-medium">수금 저장</button>
    </div>`;
}

async function submitSalesPay(soId: string): Promise<void> {
  const payDate = (document.getElementById('sal-pay-date') as HTMLInputElement).value;
  const amountKrw = Number((document.getElementById('sal-pay-amt') as HTMLInputElement).value || 0);
  const method = (document.getElementById('sal-pay-method') as HTMLSelectElement).value;
  try {
    const res = await apiPost<any>(`/api/sales/orders/${encodeURIComponent(soId)}/payments`, { payDate, amountKrw, method });
    closeSalesActionPanel();
    await loadSalesOverview();
    showToast(`${res.so.soNo} 수금 등록 완료 (잔액 ${fmt(res.so.arBalanceKrw)})`);
  } catch (err: any) {
    showToast(err?.message || '수금 등록 실패');
  }
}

// ==================== 생산 · MRP · 작업지시 · MES (PP) ====================
function setProdSubTab(sub: 'WO' | 'MRP' | 'ROUTING' | 'GANTT' | 'SUB' | 'POP'): void {
  document.querySelectorAll<HTMLElement>('.prd-sub-btn').forEach((btn) => {
    const active = btn.id === `prd-sub-${sub}`;
    btn.style.background = active ? 'var(--primary)' : 'var(--content)';
    btn.style.color = active ? 'var(--primary-foreground)' : 'var(--muted-foreground)';
  });
  (['WO', 'MRP', 'ROUTING', 'GANTT', 'SUB', 'POP'] as const).forEach((k) => {
    document.getElementById(`prd-view-${k}`)?.classList.toggle('hidden', k !== sub);
  });
  if (sub === 'MRP') loadMrpExplosion();
  else if (sub === 'GANTT') void loadProductionCrp();
  else if (sub === 'SUB') void loadSubcontracts();
  else if (sub === 'POP') {
    const inp = document.getElementById('pop-scan-input') as HTMLInputElement | null;
    if (inp && !inp.value.trim() && prodOverviewData?.workOrders?.[0]?.woNo) {
      inp.value = prodOverviewData.workOrders[0].woNo;
      void scanPopWorkOrder();
    }
  }
}

async function loadProductionOverview(): Promise<void> {
  if (!hasPerm('prod_view')) return;
  try {
    prodOverviewData = await apiGet<any>('/api/production/overview');
    renderProductionOverview();
  } catch (err: any) {
    showToast(err?.message || '생산·MES 데이터를 불러오지 못했습니다');
  }
}

function renderProductionOverview(): void {
  if (!prodOverviewData) return;
  const k = prodOverviewData.kpis || {};
  document.getElementById('prd-kpi-active')!.textContent = `${k.activeWoCount || 0}건`;
  document.getElementById('prd-kpi-qty')!.textContent = `${k.plannedQtyTotal || 0} / ${k.goodQtyTotal || 0}`;
  document.getElementById('prd-kpi-yield')!.textContent = `${k.yieldPct || 100}%`;
  const varEl = document.getElementById('prd-kpi-var')!;
  const vKrw = Number(k.costVarianceKrw || 0);
  varEl.textContent = `${vKrw >= 0 ? '+' : ''}${fmt(vKrw)}`;
  varEl.className = `text-2xl font-semibold tabular-nums mt-1 ${vKrw > 0 ? 'text-[var(--warning)]' : 'text-[var(--success)]'}`;

  const canEdit = hasPerm('prod_edit');
  const woFilter = getTableFilter('prod_wo');
  mountErpToolbar(
    'prd-wo-toolbar',
    'prod_wo',
    woFilter,
    ['PLANNED', 'IN_PROGRESS', 'COMPLETED', 'CANCELLED'],
    '작업지시번호·품목·수주 검색...'
  );
  const woTbody = document.getElementById('prd-wo-tbody');
  const wos: any[] = filterAndSortRows(
    prodOverviewData.workOrders || [],
    woFilter,
    (wo) => `${wo.woNo} ${wo.productItemCode} ${wo.productName} ${wo.soNo || ''}`,
    (wo) => wo.state,
    (wo) => `${wo.startDate || ''}_${wo.woNo || ''}`
  );
  if (woTbody) {
    woTbody.innerHTML = wos
      .map((wo) => {
        const closed = wo.state === 'COMPLETED' || wo.state === 'CANCELLED';
        const canIssue = (canEdit || hasPerm('inv_edit')) && !wo.materialsIssued && !closed;
        const canAct = canEdit && !closed;
        const canCancel = canEdit && !wo.materialsIssued && !closed;
        const stColor = wo.state === 'COMPLETED' ? 'var(--success)' : wo.state === 'CANCELLED' ? 'var(--muted-foreground)' : wo.state === 'IN_PROGRESS' ? 'var(--primary)' : 'var(--warning)';
        return `<tr class="hover:bg-[var(--content)]/50">
          <td class="py-2.5 px-3 whitespace-nowrap"><div class="font-mono font-semibold">${escHtml(wo.woNo)}</div><div class="text-[11px] text-[var(--muted-foreground)]">${escHtml(wo.startDate)} ~ ${escHtml(wo.dueDate)}</div></td>
          <td class="py-2.5 px-3"><span class="font-mono font-medium">${escHtml(wo.productItemCode)}</span> ${escHtml(wo.productName)}${wo.soNo ? `<div class="text-[11px] text-[var(--muted-foreground)]">수주 ${escHtml(wo.soNo)}</div>` : ''}</td>
          <td class="py-2.5 px-3 text-right tabular-nums whitespace-nowrap">${wo.qtyPlanned} / <span class="text-[var(--success)]">${wo.qtyGood}</span> / <span class="text-[var(--error)]">${wo.qtyScrap}</span></td>
          <td class="py-2.5 px-3 text-right tabular-nums whitespace-nowrap"><div>표준 ${fmt(wo.stdTotalCost)}</div><div class="text-[11px] ${wo.costVarianceKrw > 0 ? 'text-[var(--warning)]' : 'text-[var(--success)]'}">실제 ${fmt(wo.actualTotalCost)} (${wo.costVarianceKrw >= 0 ? '+' : ''}${fmt(wo.costVarianceKrw)})</div></td>
          <td class="py-2.5 px-3 whitespace-nowrap"><span class="px-2 py-0.5 rounded bg-[var(--content)] border border-[var(--border)] font-medium" style="color:${stColor}">${escHtml(wo.state)}</span> <span class="text-[11px] text-[var(--muted-foreground)]">${wo.materialsIssued ? '자재불출완료' : '미불출'}</span>${wo.isBomStale ? `<div class="text-[10px] font-semibold text-[var(--warning)] mt-0.5">BOM 갱신됨(v${wo.bomVersion || 1})</div>` : ''}</td>
          <td class="py-2.5 px-3 text-right whitespace-nowrap space-x-1">
            ${canIssue ? `<button type="button" onclick="issueWorkOrderMaterials('${escHtml(wo.id)}')" class="btn-secondary h-7 px-2 rounded font-medium">자재불출</button>` : ''}
            ${canAct ? `<button type="button" onclick="openWoMesPanel('${escHtml(wo.id)}')" class="btn-secondary h-7 px-2 rounded font-medium">MES실적</button>` : ''}
            ${canAct ? `<button type="button" onclick="openWoCompletePanel('${escHtml(wo.id)}')" class="btn-primary h-7 px-2 rounded font-medium">완료입고</button><button type="button" onclick="openEditErpDocDrawer('WO', '${escHtml(wo.id)}')" class="btn-secondary h-7 px-2 rounded">수정</button>` : ''}
            <button type="button" onclick="openDocumentFlowDrawer('WO', '${escHtml(wo.id)}')" class="btn-secondary h-7 px-2 rounded">흐름</button>
            <button type="button" onclick="printErpDocById('WO', '${escHtml(wo.id)}')" class="btn-secondary h-7 px-2 rounded">PDF</button>
            ${canCancel ? `<button type="button" onclick="cancelErpDocument('WO', '${escHtml(wo.id)}')" class="btn-secondary h-7 px-2 rounded text-[var(--error)]">취소</button><button type="button" onclick="deleteErpDocNow('WO', '${escHtml(wo.id)}', '${escHtml(wo.woNo)}')" class="btn-secondary h-7 px-2 rounded text-[var(--error)]">삭제</button>` : ''}
          </td>
        </tr>`;
      })
      .join('');
  }

  const wcTbody = document.getElementById('prd-wc-tbody');
  if (wcTbody) {
    wcTbody.innerHTML = (prodOverviewData.workCenters || [])
      .map(
        (w: any) => `<tr class="hover:bg-[var(--content)]/50"><td class="py-2 px-3 font-mono font-semibold">${escHtml(w.code)}</td><td class="py-2 px-3">${escHtml(w.name)}</td><td class="py-2 px-3 text-right tabular-nums">${fmt(w.hourlyRateKrw)}/h</td><td class="py-2 px-3 text-right tabular-nums">${w.dailyCapacityHrs}h</td></tr>`
      )
      .join('');
  }
  const rtTbody = document.getElementById('prd-rt-tbody');
  if (rtTbody) {
    rtTbody.innerHTML = (prodOverviewData.routings || [])
      .map(
        (r: any) => `<tr class="hover:bg-[var(--content)]/50"><td class="py-2 px-3 font-mono">${escHtml(r.productItemCode)}</td><td class="py-2 px-3">${r.stepNo}. ${escHtml(r.opName)}</td><td class="py-2 px-3 font-mono">${escHtml(r.workCenterCode)}</td><td class="py-2 px-3 text-right tabular-nums">${r.setupMins}m + ${r.runMinsPerUnit}m/ea</td></tr>`
      )
      .join('');
  }
}

async function loadMrpExplosion(): Promise<void> {
  if (!hasPerm('prod_view')) return;
  try {
    prodMrpData = await apiGet<any>('/api/production/mrp');
    const pTbody = document.getElementById('prd-mrp-prod-tbody');
    if (pTbody) {
      pTbody.innerHTML = (prodMrpData.productPlans || [])
        .map(
          (p: any) => `<tr><td class="py-2 px-3 font-mono font-semibold">${escHtml(p.productItemCode)}</td><td class="py-2 px-3 text-right tabular-nums">${p.openOrderDemand}</td><td class="py-2 px-3 text-right tabular-nums">${p.fgAvailable + p.wipPlanned}</td><td class="py-2 px-3 text-right tabular-nums font-semibold text-[var(--primary)]">${p.netProductionReq}</td></tr>`
        )
        .join('');
    }
    const mTbody = document.getElementById('prd-mrp-mat-tbody');
    if (mTbody) {
      mTbody.innerHTML = (prodMrpData.materialRequirements || [])
        .map(
          (m: any) => `<tr><td class="py-2 px-3"><span class="font-mono font-semibold">${escHtml(m.itemCode)}</span> ${escHtml(m.itemName)}</td><td class="py-2 px-3 text-right tabular-nums">${m.grossReq}</td><td class="py-2 px-3 text-right tabular-nums">${m.onHandAvail + m.openPoQty}</td><td class="py-2 px-3 text-right tabular-nums font-semibold ${m.netShortage > 0 ? 'text-[var(--error)]' : 'text-[var(--success)]'}">${m.netShortage}</td><td class="py-2 px-3">${m.action === 'ORDER_PR' ? `<span class="px-1.5 py-0.5 rounded bg-[var(--error)]/15 text-[var(--error)] font-medium">PR필요</span>` : `<span class="px-1.5 py-0.5 rounded bg-[var(--success)]/15 text-[var(--success)]">충분</span>`}</td></tr>`
        )
        .join('');
    }
  } catch (err: any) {
    showToast(err?.message || 'MRP 전개 실패');
  }
}

async function createPrsFromMrp(): Promise<void> {
  try {
    const res = await apiPost<any>('/api/production/mrp/create-prs', {});
    await loadMrpExplosion();
    if (hasPerm('purch_view')) await loadPurchasingOverview();
    showToast(res.createdCount > 0 ? `MRP 부족자재 ${res.createdCount}품목 구매요청(PR) 생성 완료` : '추가 발주 필요한 MRP 부족 품목이 없습니다');
  } catch (err: any) {
    showToast(err?.message || 'MRP PR 생성 실패');
  }
}

async function createNewWorkOrder(): Promise<void> {
  const productItemCode = (document.getElementById('prd-wo-item') as HTMLInputElement).value.trim().toUpperCase();
  const qtyPlanned = Number((document.getElementById('prd-wo-qty') as HTMLInputElement).value || 0);
  const dueDate = (document.getElementById('prd-wo-due') as HTMLInputElement).value;
  const note = (document.getElementById('prd-wo-note') as HTMLInputElement).value.trim();
  try {
    const res = await apiPost<any>('/api/production/work-orders', { productItemCode, qtyPlanned, dueDate, note });
    await loadProductionOverview();
    showToast(`${res.wo.woNo} 작업지시가 발행되었습니다`);
  } catch (err: any) {
    showToast(err?.message || '작업지시 발행 실패');
  }
}

async function issueWorkOrderMaterials(woId: string): Promise<void> {
  try {
    const res = await apiPost<any>(`/api/production/work-orders/${encodeURIComponent(woId)}/issue-materials`, { issueDate: '2026-12-15' });
    await loadProductionOverview();
    if (hasPerm('inv_view')) await loadInventoryOverview();
    showToast(`${res.wo.woNo} BOM 소요 자재 불출 완료 (실자재비 ${fmt(res.wo.actualMaterialCost)})`);
  } catch (err: any) {
    showToast(err?.message || '자재 불출 실패');
  }
}

function closeProdActionPanel(): void {
  document.getElementById('prod-action-panel')?.classList.add('hidden');
}

function openWoMesPanel(woId: string): void {
  const wo = (prodOverviewData?.workOrders || []).find((w: any) => w.id === woId);
  const panel = document.getElementById('prod-action-panel');
  if (!wo || !panel) return;
  panel.classList.remove('hidden');
  panel.innerHTML = `
    <div class="flex items-center justify-between"><div class="font-semibold text-sm">[${escHtml(wo.woNo)}] 공정 실적(MES) 보고</div><button type="button" onclick="closeProdActionPanel()" class="btn-icon w-7 h-7">✕</button></div>
    <div class="grid grid-cols-2 sm:grid-cols-6 gap-2.5 items-end">
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">작업장</span><select id="mes-wc" class="w-full px-2 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]"><option value="WC-SMT">WC-SMT</option><option value="WC-ASM">WC-ASM</option><option value="WC-TST">WC-TST</option><option value="WC-PKG">WC-PKG</option></select></label>
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">양품 수량</span><input id="mes-good" type="number" min="0" value="${wo.qtyPlanned}" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)] tabular-nums text-right" /></label>
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">불량 수량</span><input id="mes-scrap" type="number" min="0" value="0" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)] tabular-nums text-right" /></label>
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">작업시간(h)</span><input id="mes-hrs" type="number" step="0.5" min="0" value="4" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)] tabular-nums text-right" /></label>
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">불량 사유</span><input id="mes-reason" type="text" placeholder="불량 시 입력" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]" /></label>
      <button type="button" onclick="submitWoMesReport('${escHtml(wo.id)}')" class="btn-primary h-8 px-3 rounded-lg font-medium">실적 등록</button>
    </div>`;
}

async function submitWoMesReport(woId: string): Promise<void> {
  const workCenterCode = (document.getElementById('mes-wc') as HTMLSelectElement).value;
  const qtyGood = Number((document.getElementById('mes-good') as HTMLInputElement).value || 0);
  const qtyScrap = Number((document.getElementById('mes-scrap') as HTMLInputElement).value || 0);
  const runHours = Number((document.getElementById('mes-hrs') as HTMLInputElement).value || 0);
  const defectReason = (document.getElementById('mes-reason') as HTMLInputElement).value.trim();
  try {
    const res = await apiPost<any>(`/api/production/work-orders/${encodeURIComponent(woId)}/mes-report`, {
      workCenterCode,
      qtyGood,
      qtyScrap,
      runHours,
      defectReason
    });
    closeProdActionPanel();
    await loadProductionOverview();
    if (qtyScrap > 0 && hasPerm('inv_view')) await loadInventoryOverview();
    showToast(`${res.wo.woNo} MES 공정 실적 반영 완료`);
  } catch (err: any) {
    showToast(err?.message || 'MES 보고 실패');
  }
}

function openWoCompletePanel(woId: string): void {
  const wo = (prodOverviewData?.workOrders || []).find((w: any) => w.id === woId);
  const panel = document.getElementById('prod-action-panel');
  if (!wo || !panel) return;
  panel.classList.remove('hidden');
  panel.innerHTML = `
    <div class="flex items-center justify-between"><div class="font-semibold text-sm">[${escHtml(wo.woNo)}] 생산 완료 · 완제품 창고 입고</div><button type="button" onclick="closeProdActionPanel()" class="btn-icon w-7 h-7">✕</button></div>
    <div class="grid grid-cols-1 sm:grid-cols-4 gap-2.5 items-end">
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">완료일자</span><input id="wo-comp-date" type="date" value="2026-12-15" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]" /></label>
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">완료 양품수량</span><input id="wo-comp-qty" type="number" min="1" value="${wo.qtyPlanned}" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)] tabular-nums text-right" /></label>
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">입고 창고</span><select id="wo-comp-wh" class="w-full px-2 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]"><option value="WH-FG">WH-FG (완제품)</option><option value="WH-SEMI">WH-SEMI (반제품)</option></select></label>
      <button type="button" onclick="submitWoComplete('${escHtml(wo.id)}')" class="btn-primary h-8 px-3 rounded-lg font-medium">생산 완료 입고</button>
    </div>`;
}

async function submitWoComplete(woId: string): Promise<void> {
  const completeDate = (document.getElementById('wo-comp-date') as HTMLInputElement).value;
  const qtyGood = Number((document.getElementById('wo-comp-qty') as HTMLInputElement).value || 0);
  const warehouseCode = (document.getElementById('wo-comp-wh') as HTMLSelectElement).value;
  try {
    const res = await apiPost<any>(`/api/production/work-orders/${encodeURIComponent(woId)}/complete`, {
      completeDate,
      qtyGood,
      warehouseCode
    });
    closeProdActionPanel();
    await loadProductionOverview();
    if (hasPerm('inv_view')) await loadInventoryOverview();
    if (hasPerm('sales_view')) await loadSalesOverview();
    showToast(`${res.wo.woNo} 완제품 ${qtyGood}개 입고 완료`);
  } catch (err: any) {
    showToast(err?.message || '완료 입고 실패');
  }
}

// ==================== 19. Phase 4: 품질(QM) · AS 서비스(CS) ====================
let qcOverviewData: any = null;
let asOverviewData: any = null;

function setQcSubTab(sub: 'NCR' | 'INSP' | 'GAUGE' | 'SPC'): void {
  document.querySelectorAll<HTMLElement>('.qc-sub-btn').forEach((btn) => {
    const active = btn.id === `qc-sub-${sub}`;
    btn.style.background = active ? 'var(--primary)' : 'var(--content)';
    btn.style.color = active ? 'var(--primary-foreground)' : 'var(--muted-foreground)';
  });
  (['NCR', 'INSP', 'GAUGE', 'SPC'] as const).forEach((k) => {
    document.getElementById(`qc-view-${k}`)?.classList.toggle('hidden', k !== sub);
  });
  if (sub === 'SPC') void loadQualityAnalytics();
}

async function loadQualityOverview(): Promise<void> {
  if (!hasPerm('qc_view')) return;
  try {
    qcOverviewData = await apiGet<any>('/api/quality/overview');
    renderQualityOverview();
  } catch (err: any) {
    showToast(err?.message || '품질 데이터를 불러오지 못했습니다');
  }
}

function renderQualityOverview(): void {
  if (!qcOverviewData) return;
  const k = qcOverviewData.kpis || {};
  document.getElementById('qc-kpi-pass')!.textContent = `${k.inspectionPassRatePct ?? 100}%`;
  document.getElementById('qc-kpi-ncr')!.textContent = `${k.openNcrCount || 0}건`;
  document.getElementById('qc-kpi-capa')!.textContent = `${k.openCapaCount || 0}건`;
  document.getElementById('qc-kpi-gauge')!.textContent = `${k.overdueGaugeCount || 0}대`;

  const canEdit = hasPerm('qc_edit');
  const ncrFilter = getTableFilter('qc_ncr');
  mountErpToolbar(
    'qc-ncr-toolbar',
    'qc_ncr',
    ncrFilter,
    ['OPEN', 'DISPOSED', 'CLOSED'],
    'NCR 번호·품목·불량내용 검색...'
  );
  const ncrTbody = document.getElementById('qc-ncr-tbody');
  if (ncrTbody) {
    const ncrRows = filterAndSortRows(
      qcOverviewData.ncrs || [],
      ncrFilter,
      (n: any) => `${n.ncrNo} ${n.itemCode} ${n.itemName} ${n.defectDesc} ${n.lotNo}`,
      (n: any) => n.state,
      (n: any) => n.ncrNo || ''
    );
    ncrTbody.innerHTML = ncrRows
      .map(
        (n: any) => `<tr class="hover:bg-[var(--content)]/50">
          <td class="py-2.5 px-3 whitespace-nowrap"><div class="font-mono font-semibold">${escHtml(n.ncrNo)}</div><div class="text-[11px] text-[var(--muted-foreground)]">${escHtml(n.sourceType)} ${escHtml(n.sourceRef)}</div></td>
          <td class="py-2.5 px-3"><span class="font-mono font-medium">${escHtml(n.itemCode)}</span> ${escHtml(n.itemName)}<div class="text-[11px] text-[var(--muted-foreground)]">${escHtml(n.lotNo || '-')} · ${n.defectQty}개</div></td>
          <td class="py-2.5 px-3"><span class="px-1.5 py-0.5 rounded bg-[var(--error)]/15 text-[var(--error)] text-[10px] font-semibold mr-1">${escHtml(n.severity)}</span>${escHtml(n.defectDesc)}</td>
          <td class="py-2.5 px-3 whitespace-nowrap"><span class="px-2 py-0.5 rounded bg-[var(--content)] border border-[var(--border)]">${escHtml(n.disposition)} · ${escHtml(n.state)}</span></td>
          <td class="py-2.5 px-3 text-right whitespace-nowrap space-x-1">
            ${canEdit && n.state === 'OPEN' ? `<button type="button" onclick="disposeNcrOrder('${escHtml(n.id)}', 'REWORK')" class="btn-secondary h-7 px-2 rounded font-medium">재작업</button>` : ''}
            ${canEdit && !n.capaId ? `<button type="button" onclick="createCapaFromNcr('${escHtml(n.id)}')" class="btn-secondary h-7 px-2 rounded font-medium">CAPA</button>` : ''}
            ${(canEdit || hasPerm('eng_edit')) && !n.ecrId ? `<button type="button" onclick="escalateNcrToEcr('${escHtml(n.id)}')" class="btn-primary h-7 px-2 rounded font-medium">ECR승격</button>` : ''}
            ${n.workflowCaseId ? `<button type="button" onclick="openEcoWorkflowGraph('${escHtml(n.workflowCaseId)}')" class="btn-secondary h-7 px-2 rounded font-medium">결재</button>` : ''}
            <button type="button" onclick="openDocumentFlowDrawer('NCR', '${escHtml(n.id)}')" class="btn-secondary h-7 px-2 rounded">흐름</button>
          </td>
        </tr>`
      )
      .join('');
  }

  const capaTbody = document.getElementById('qc-capa-tbody');
  if (capaTbody) {
    capaTbody.innerHTML = (qcOverviewData.capas || [])
      .map(
        (c: any) => `<tr class="hover:bg-[var(--content)]/50">
          <td class="py-2.5 px-3 font-mono font-semibold whitespace-nowrap">${escHtml(c.capaNo)}</td>
          <td class="py-2.5 px-3"><div class="font-medium">${escHtml(c.title)}</div><div class="text-[11px] text-[var(--muted-foreground)]">${escHtml(c.rootCauseD4 || c.correctiveD5 || '')}</div></td>
          <td class="py-2.5 px-3 whitespace-nowrap">${escHtml(c.ownerName)} · ${escHtml(c.dueDate)}</td>
          <td class="py-2.5 px-3 whitespace-nowrap"><span class="px-2 py-0.5 rounded bg-[var(--content)] border border-[var(--border)]">${escHtml(c.state)}</span></td>
          <td class="py-2.5 px-3 text-right whitespace-nowrap space-x-1">
            ${canEdit && c.state !== 'CLOSED' ? `<button type="button" onclick="closeCapaOrder('${escHtml(c.id)}')" class="btn-primary h-7 px-2 rounded font-medium">유효성종결</button>` : ''}
            ${c.workflowCaseId ? `<button type="button" onclick="openEcoWorkflowGraph('${escHtml(c.workflowCaseId)}')" class="btn-secondary h-7 px-2 rounded font-medium">결재</button>` : ''}
          </td>
        </tr>`
      )
      .join('');
  }

  const inspFilter = getTableFilter('qc_insp');
  mountErpToolbar(
    'qc-insp-toolbar',
    'qc_insp',
    inspFilter,
    ['PASS', 'FAIL'],
    '검사번호·품목·Lot 검색...'
  );
  const inspTbody = document.getElementById('qc-insp-tbody');
  if (inspTbody) {
    const inspRows = filterAndSortRows(
      qcOverviewData.inspections || [],
      inspFilter,
      (i: any) => `${i.inspNo} ${i.inspType} ${i.itemCode} ${i.lotNo} ${i.notes}`,
      (i: any) => i.result,
      (i: any) => `${i.inspDate || ''}_${i.inspNo || ''}`
    );
    inspTbody.innerHTML = inspRows
      .map(
        (i: any) => `<tr class="hover:bg-[var(--content)]/50">
          <td class="py-2.5 px-3 whitespace-nowrap"><span class="font-mono font-semibold">${escHtml(i.inspNo)}</span> <span class="text-[11px] text-[var(--muted-foreground)]">${escHtml(i.inspDate)}</span></td>
          <td class="py-2.5 px-3 whitespace-nowrap">${escHtml(i.inspType)} ${escHtml(i.refDocId)}</td>
          <td class="py-2.5 px-3"><span class="font-mono">${escHtml(i.itemCode)}</span> · ${escHtml(i.lotNo)}</td>
          <td class="py-2.5 px-3 text-right tabular-nums">${i.sampleQty} / <span class="${i.defectQty > 0 ? 'text-[var(--error)] font-semibold' : ''}">${i.defectQty}</span></td>
          <td class="py-2.5 px-3 whitespace-nowrap"><span class="px-2 py-0.5 rounded font-medium ${i.result === 'PASS' ? 'bg-[var(--success)]/15 text-[var(--success)]' : 'bg-[var(--error)]/15 text-[var(--error)]'}">${escHtml(i.result)}</span></td>
          <td class="py-2.5 px-3 flex items-center justify-between gap-2"><span>${escHtml(i.inspectorName)} · <span class="text-[var(--muted-foreground)]">${escHtml(i.notes)}</span></span><button type="button" onclick="printErpDocById('INSP', '${escHtml(i.id)}')" class="btn-secondary h-7 px-2 rounded shrink-0">PDF</button></td>
        </tr>`
      )
      .join('');
  }

  const gaugeTbody = document.getElementById('qc-gauge-tbody');
  if (gaugeTbody) {
    gaugeTbody.innerHTML = (qcOverviewData.gauges || [])
      .map((g: any) => {
        const badge =
          g.status === 'OVERDUE'
            ? `<span class="px-2 py-0.5 rounded bg-[var(--error)]/15 text-[var(--error)] font-semibold">교정만료</span>`
            : g.status === 'DUE_SOON'
              ? `<span class="px-2 py-0.5 rounded bg-[var(--warning)]/15 text-[var(--warning)] font-semibold">교정임박</span>`
              : `<span class="px-2 py-0.5 rounded bg-[var(--success)]/15 text-[var(--success)] font-medium">유효</span>`;
        return `<tr class="hover:bg-[var(--content)]/50">
          <td class="py-2.5 px-3 font-mono font-semibold whitespace-nowrap">${escHtml(g.gaugeCode)}</td>
          <td class="py-2.5 px-3">${escHtml(g.name)} <span class="text-[var(--muted-foreground)]">(${escHtml(g.location)})</span></td>
          <td class="py-2.5 px-3 tabular-nums whitespace-nowrap">${escHtml(g.lastCalibratedDate)} → <strong>${escHtml(g.nextDueDate)}</strong></td>
          <td class="py-2.5 px-3 font-mono">${escHtml(g.certNo)}</td>
          <td class="py-2.5 px-3 whitespace-nowrap">${badge}</td>
          <td class="py-2.5 px-3 text-right whitespace-nowrap">${canEdit ? `<button type="button" onclick="calibrateGaugeNow('${escHtml(g.id)}')" class="btn-secondary h-7 px-2.5 rounded font-medium">교정 완료</button>` : '-'}</td>
        </tr>`;
      })
      .join('');
  }
}

async function createNewQcInspection(): Promise<void> {
  const inspType = (document.getElementById('qc-insp-type') as HTMLSelectElement).value;
  const itemCode = (document.getElementById('qc-insp-item') as HTMLInputElement).value.trim().toUpperCase();
  const lotNo = (document.getElementById('qc-insp-lot') as HTMLInputElement).value.trim();
  const sampleQty = Number((document.getElementById('qc-insp-sample') as HTMLInputElement).value || 1);
  const defectQty = Number((document.getElementById('qc-insp-defect') as HTMLInputElement).value || 0);
  const notes = (document.getElementById('qc-insp-notes') as HTMLInputElement).value.trim();
  try {
    const res = await apiPost<any>('/api/quality/inspections', { inspType, itemCode, lotNo, sampleQty, defectQty, notes });
    await loadQualityOverview();
    if (res.inspection?.ncrNo && hasPerm('workflow_use')) await loadWorkflowRadar();
    showToast(
      res.inspection.ncrNo
        ? `${res.inspection.inspNo} 불합격 — ${res.inspection.ncrNo} 자동 발행됨`
        : `${res.inspection.inspNo} 검사 등록 (${res.inspection.result})`
    );
  } catch (err: any) {
    showToast(err?.message || '품질검사 등록 실패');
  }
}

async function disposeNcrOrder(ncrId: string, disposition: string): Promise<void> {
  try {
    const res = await apiPost<any>(`/api/quality/ncrs/${encodeURIComponent(ncrId)}/dispose`, { disposition });
    await loadQualityOverview();
    showToast(`${res.ncr.ncrNo} 처분 완료 (${res.ncr.disposition})`);
  } catch (err: any) {
    showToast(err?.message || 'NCR 처분 실패');
  }
}

async function createCapaFromNcr(ncrId: string): Promise<void> {
  try {
    const res = await apiPost<any>(`/api/quality/ncrs/${encodeURIComponent(ncrId)}/capa`, {});
    await loadQualityOverview();
    if (hasPerm('workflow_use')) await loadWorkflowRadar();
    showToast(`${res.capa.capaNo} 및 QUA-03 워크플로우 생성 완료`);
  } catch (err: any) {
    showToast(err?.message || 'CAPA 생성 실패');
  }
}

async function closeCapaOrder(capaId: string): Promise<void> {
  try {
    const res = await apiPatch<any>(`/api/quality/capas/${encodeURIComponent(capaId)}`, {
      verificationD8: '유효성 검증 및 표준 반영 완료',
      state: 'CLOSED'
    });
    await loadQualityOverview();
    showToast(`${res.capa.capaNo} 종결 완료`);
  } catch (err: any) {
    showToast(err?.message || 'CAPA 종결 실패');
  }
}

async function escalateNcrToEcr(ncrId: string): Promise<void> {
  try {
    const res = await apiPost<any>(`/api/quality/ncrs/${encodeURIComponent(ncrId)}/escalate-ecr`, {});
    await loadQualityOverview();
    if (hasPerm('eng_view')) await loadEngineeringOverview();
    if (hasPerm('workflow_use')) await loadWorkflowRadar();
    showToast(res.ecoNo ? `설계개선 ${res.ecoNo} 생성 완료` : '이미 ECR로 승격된 NCR입니다');
  } catch (err: any) {
    showToast(err?.message || 'ECR 승격 실패');
  }
}

async function calibrateGaugeNow(gaugeId: string): Promise<void> {
  try {
    const res = await apiPost<any>(`/api/quality/gauges/${encodeURIComponent(gaugeId)}/calibrate`, {
      calibratedDate: '2026-12-15',
      nextDueDate: '2027-12-15',
      certNo: 'KOLAS-2026-RENEW'
    });
    await loadQualityOverview();
    showToast(`${res.gauge.gaugeCode} 교정 갱신 완료 (~2027-12-15)`);
  } catch (err: any) {
    showToast(err?.message || '교정 갱신 실패');
  }
}

// ==================== AS 서비스 관리 (CS) ====================
function setAsSubTab(sub: 'RMA' | 'ASSETS' | 'SBOM' | 'PM'): void {
  document.querySelectorAll<HTMLElement>('.as-sub-btn').forEach((btn) => {
    const active = btn.id === `as-sub-${sub}`;
    btn.style.background = active ? 'var(--primary)' : 'var(--content)';
    btn.style.color = active ? 'var(--primary-foreground)' : 'var(--muted-foreground)';
  });
  (['RMA', 'ASSETS', 'SBOM', 'PM'] as const).forEach((k) => {
    document.getElementById(`as-view-${k}`)?.classList.toggle('hidden', k !== sub);
  });
  if (sub === 'PM') void loadAsPmSchedules();
}

async function loadAsOverview(): Promise<void> {
  if (!hasPerm('as_view')) return;
  try {
    asOverviewData = await apiGet<any>('/api/as/overview');
    renderAsOverview();
  } catch (err: any) {
    showToast(err?.message || 'AS 데이터를 불러오지 못했습니다');
  }
}

function renderAsOverview(): void {
  if (!asOverviewData) return;
  const k = asOverviewData.kpis || {};
  document.getElementById('as-kpi-assets')!.textContent = `${k.installedAssetCount || 0}대`;
  document.getElementById('as-kpi-open')!.textContent = `${k.openTicketCount || 0}건`;
  document.getElementById('as-kpi-warranty')!.textContent = `${k.warrantyTicketCount || 0}건`;
  document.getElementById('as-kpi-rev')!.textContent = fmt(k.paidRevenueKrw || 0);

  const canEdit = hasPerm('as_edit');
  const rmaFilter = getTableFilter('as_rma');
  mountErpToolbar(
    'as-rma-toolbar',
    'as_rma',
    rmaFilter,
    ['RECEIVED', 'REPAIRED', 'BILLED', 'CLOSED'],
    'RMA 번호·시리얼·고객·증상 검색...'
  );
  const tktTbody = document.getElementById('as-ticket-tbody');
  if (tktTbody) {
    const tickets = filterAndSortRows(
      asOverviewData.tickets || [],
      rmaFilter,
      (t: any) => `${t.ticketNo} ${t.serialNo} ${t.partnerName} ${t.symptom} ${t.diagnosis}`,
      (t: any) => t.state,
      (t: any) => `${t.receivedDate || ''}_${t.ticketNo || ''}`
    );
    tktTbody.innerHTML = tickets
      .map(
        (t: any) => `<tr class="hover:bg-[var(--content)]/50">
          <td class="py-2.5 px-3 whitespace-nowrap"><div class="font-mono font-semibold">${escHtml(t.ticketNo)}</div><div class="text-[11px] text-[var(--muted-foreground)]">${escHtml(t.receivedDate)}</div></td>
          <td class="py-2.5 px-3"><span class="font-mono font-medium">${escHtml(t.serialNo)}</span> · ${escHtml(t.partnerName)}</td>
          <td class="py-2.5 px-3"><div>${escHtml(t.symptom)}</div><div class="text-[11px] text-[var(--muted-foreground)]">${escHtml(t.diagnosis || '')}</div></td>
          <td class="py-2.5 px-3 whitespace-nowrap"><span class="px-2 py-0.5 rounded bg-[var(--content)] border border-[var(--border)]">${escHtml(t.warrantyType)}</span></td>
          <td class="py-2.5 px-3 text-right tabular-nums whitespace-nowrap font-medium">${fmt(t.totalChargeKrw)}</td>
          <td class="py-2.5 px-3 whitespace-nowrap"><span class="px-2 py-0.5 rounded bg-[var(--content)] border border-[var(--border)]">${escHtml(t.state)}${t.linkedTxId ? ` (${escHtml(t.linkedTxId)})` : ''}</span></td>
          <td class="py-2.5 px-3 text-right whitespace-nowrap space-x-1">
            ${(canEdit || hasPerm('inv_edit')) && t.state !== 'BILLED' && t.state !== 'CLOSED' ? `<button type="button" onclick="openAsRepairPanel('${escHtml(t.id)}')" class="btn-secondary h-7 px-2 rounded font-medium">S-BOM수리</button>` : ''}
            ${canEdit && t.warrantyType === 'PAID' && t.totalChargeKrw > 0 && !t.linkedTxId ? `<button type="button" onclick="billAsTicketNow('${escHtml(t.id)}')" class="btn-primary h-7 px-2 rounded font-medium">유상매출확정</button>` : ''}
            ${(canEdit || hasPerm('qc_edit')) && !t.ncrId ? `<button type="button" onclick="escalateAsToNcr('${escHtml(t.id)}')" class="btn-secondary h-7 px-2 rounded font-medium">NCR연계</button>` : ''}
            ${t.workflowCaseId ? `<button type="button" onclick="openEcoWorkflowGraph('${escHtml(t.workflowCaseId)}')" class="btn-secondary h-7 px-2 rounded font-medium">결재</button>` : ''}
            <button type="button" onclick="openDocumentFlowDrawer('RMA', '${escHtml(t.id)}')" class="btn-secondary h-7 px-2 rounded">흐름</button>
            <button type="button" onclick="printErpDocById('RMA', '${escHtml(t.id)}')" class="btn-secondary h-7 px-2 rounded">PDF</button>
          </td>
        </tr>`
      )
      .join('');
  }

  const astTbody = document.getElementById('as-asset-tbody');
  if (astTbody) {
    astTbody.innerHTML = (asOverviewData.assets || [])
      .map(
        (a: any) => `<tr class="hover:bg-[var(--content)]/50">
          <td class="py-2.5 px-3 font-mono font-semibold whitespace-nowrap">${escHtml(a.serialNo)}</td>
          <td class="py-2.5 px-3"><span class="font-mono">${escHtml(a.productItemCode)}</span> ${escHtml(a.productName)} <span class="text-[11px] text-[var(--muted-foreground)]">(${escHtml(a.sbomLabel)})</span></td>
          <td class="py-2.5 px-3">${escHtml(a.partnerName)} · <span class="text-[var(--muted-foreground)]">${escHtml(a.installSite)}</span></td>
          <td class="py-2.5 px-3 tabular-nums whitespace-nowrap">${escHtml(a.shippedDate)} ~ ${escHtml(a.warrantyUntil)}</td>
          <td class="py-2.5 px-3 whitespace-nowrap"><span class="px-2 py-0.5 rounded font-medium ${a.warrantyStatus === 'IN_WARRANTY' ? 'bg-[var(--success)]/15 text-[var(--success)]' : 'bg-[var(--warning)]/15 text-[var(--warning)]'}">${escHtml(a.warrantyStatus)}</span></td>
          <td class="py-2.5 px-3 text-right whitespace-nowrap"><button type="button" onclick="openSerialTimelineDrawer('${escHtml(a.serialNo)}')" class="btn-secondary h-7 px-2 rounded text-[11px]">생애주기</button></td>
        </tr>`
      )
      .join('');
  }

  const sbomTbody = document.getElementById('as-sbom-tbody');
  if (sbomTbody) {
    sbomTbody.innerHTML = (asOverviewData.sbomParts || [])
      .map(
        (s: any) => `<tr class="hover:bg-[var(--content)]/50">
          <td class="py-2.5 px-3 font-mono">${escHtml(s.productItemCode)} · ${escHtml(s.sbomLabel)}</td>
          <td class="py-2.5 px-3"><span class="font-mono font-semibold">${escHtml(s.itemCode)}</span> ${escHtml(s.itemName)}</td>
          <td class="py-2.5 px-3">${s.isServiceOnly ? `<span class="px-1.5 py-0.5 rounded bg-[var(--warning)]/15 text-[var(--warning)] text-[10px]">AS전용키트</span>` : '공통부품'}</td>
          <td class="py-2.5 px-3 text-right tabular-nums">${fmt(s.unitCost)}</td>
          <td class="py-2.5 px-3 text-right tabular-nums font-semibold">${s.whAsStock}</td>
        </tr>`
      )
      .join('');
  }
}

async function createNewAsTicket(): Promise<void> {
  const serialNo = (document.getElementById('as-tkt-serial') as HTMLInputElement).value.trim().toUpperCase();
  const warrantyType = (document.getElementById('as-tkt-wtype') as HTMLSelectElement).value;
  const symptom = (document.getElementById('as-tkt-symptom') as HTMLInputElement).value.trim();
  try {
    const res = await apiPost<any>('/api/as/tickets', { serialNo, warrantyType, symptom });
    (document.getElementById('as-tkt-symptom') as HTMLInputElement).value = '';
    await loadAsOverview();
    if (res.ticket?.workflowCaseId && hasPerm('workflow_use')) await loadWorkflowRadar();
    showToast(`${res.ticket.ticketNo} 접수 완료 (${res.ticket.warrantyType})`);
  } catch (err: any) {
    showToast(err?.message || 'AS 접수 실패');
  }
}

async function registerNewAsAsset(): Promise<void> {
  const serialNo = (document.getElementById('as-ast-serial') as HTMLInputElement).value.trim().toUpperCase();
  const productItemCode = (document.getElementById('as-ast-item') as HTMLInputElement).value.trim().toUpperCase();
  const partnerCode = (document.getElementById('as-ast-partner') as HTMLSelectElement).value;
  const warrantyUntil = (document.getElementById('as-ast-warranty') as HTMLInputElement).value;
  const installSite = (document.getElementById('as-ast-site') as HTMLInputElement).value.trim();
  try {
    const res = await apiPost<any>('/api/as/assets', { serialNo, productItemCode, partnerCode, warrantyUntil, installSite });
    await loadAsOverview();
    showToast(`${res.asset.serialNo} 시리얼 자산 등록 완료`);
  } catch (err: any) {
    showToast(err?.message || '시리얼 등록 실패');
  }
}

function closeAsActionPanel(): void {
  document.getElementById('as-action-panel')?.classList.add('hidden');
}

function openAsRepairPanel(ticketId: string): void {
  const t = (asOverviewData?.tickets || []).find((x: any) => x.id === ticketId);
  const panel = document.getElementById('as-action-panel');
  if (!t || !panel) return;
  panel.classList.remove('hidden');
  panel.innerHTML = `
    <div class="flex items-center justify-between"><div class="font-semibold text-sm">[${escHtml(t.ticketNo)}] S-BOM 서비스 부품 출고 · 수리 완료 (${escHtml(t.warrantyType)})</div><button type="button" onclick="closeAsActionPanel()" class="btn-icon w-7 h-7">✕</button></div>
    <div class="grid grid-cols-2 sm:grid-cols-6 gap-2.5 items-end">
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">수리일자</span><input id="as-rep-date" type="date" value="2026-12-15" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]" /></label>
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">교체 부품코드</span><input id="as-rep-item" type="text" value="SVC-KIT-06" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)] uppercase" /></label>
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">수량</span><input id="as-rep-qty" type="number" min="0" value="1" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)] tabular-nums text-right" /></label>
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">공임비(원)</span><input id="as-rep-labor" type="number" min="0" value="${t.warrantyType === 'PAID' ? 120000 : 0}" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)] tabular-nums text-right" /></label>
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)]">진단·조치</span><input id="as-rep-diag" type="text" value="부품 교체 및 동작 테스트 통과" class="w-full px-2.5 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]" /></label>
      <button type="button" onclick="submitAsRepair('${escHtml(t.id)}')" class="btn-primary h-8 px-3 rounded-lg font-medium">수리·출고 완료</button>
    </div>`;
}

async function submitAsRepair(ticketId: string): Promise<void> {
  const issueDate = (document.getElementById('as-rep-date') as HTMLInputElement).value;
  const itemCode = (document.getElementById('as-rep-item') as HTMLInputElement).value.trim().toUpperCase();
  const qty = Number((document.getElementById('as-rep-qty') as HTMLInputElement).value || 0);
  const laborFeeKrw = Number((document.getElementById('as-rep-labor') as HTMLInputElement).value || 0);
  const diagnosis = (document.getElementById('as-rep-diag') as HTMLInputElement).value.trim();
  try {
    const res = await apiPost<any>(`/api/as/tickets/${encodeURIComponent(ticketId)}/repair`, {
      issueDate,
      itemCode,
      qty,
      warehouseCode: 'WH-AS',
      laborFeeKrw,
      diagnosis
    });
    closeAsActionPanel();
    await loadAsOverview();
    if (hasPerm('inv_view')) await loadInventoryOverview();
    showToast(`${res.ticket.ticketNo} 수리 완료 (청구액 ${fmt(res.ticket.totalChargeKrw)})`);
  } catch (err: any) {
    showToast(err?.message || '수리 처리 실패');
  }
}

async function billAsTicketNow(ticketId: string): Promise<void> {
  try {
    const res = await apiPost<any>(`/api/as/tickets/${encodeURIComponent(ticketId)}/bill`, { billDate: '2026-12-15' });
    await loadAsOverview();
    await loadAuthenticatedAppDataRefreshLedger();
    showToast(res.deduplicated ? `기존 원장 전표(${res.ledgerTxId})와 중복 제거 연결` : `유상 AS 매출 확정 (${res.ledgerTxId})`);
  } catch (err: any) {
    showToast(err?.message || '유상 AS 매출 확정 실패');
  }
}

async function escalateAsToNcr(ticketId: string): Promise<void> {
  try {
    const res = await apiPost<any>(`/api/as/tickets/${encodeURIComponent(ticketId)}/escalate-ncr`, { severity: 'MAJOR' });
    await loadAsOverview();
    if (hasPerm('qc_view')) await loadQualityOverview();
    if (hasPerm('workflow_use')) await loadWorkflowRadar();
    showToast(res.ncrNo ? `품질 ${res.ncrNo} 자동 연계 완료` : '이미 NCR에 연계된 티켓입니다');
  } catch (err: any) {
    showToast(err?.message || 'NCR 연계 실패');
  }
}

// ==================== 20. Phase 5: 전사 ERP 통합 현황판 ====================
async function loadDashboardErpOpsSummary(): Promise<void> {
  const strip = document.getElementById('dash-erp-ops-strip');
  const grid = document.getElementById('dash-erp-ops-grid');
  if (!strip || !grid) return;
  try {
    const s = await apiGet<any>('/api/erp/ops-summary');
    const cards: string[] = [];
    const plmBadge = document.getElementById('dash-erp-plm-badge');
    if (plmBadge && s.plmSync) {
      const pendingOut = Number(s.plmSync.pendingOutboxCount || 0);
      plmBadge.textContent =
        pendingOut > 0
          ? `TechMentor Outbox 대기 ${pendingOut}건`
          : `TechMentor PLM ${s.plmSync.enabled ? '연동 활성' : '대기'}`;
      plmBadge.classList.toggle('dash-pulse-warn', pendingOut > 0);
      plmBadge.style.color = pendingOut > 0 ? 'var(--warning)' : '';
    }

    if (s.workflow) {
      const bn = Number(s.workflow.bottleneckCases || 0);
      cards.push(`<button type="button" onclick="switchTab('workflow')" class="text-left p-2.5 rounded-lg bg-[var(--content)]/60 border ${bn > 0 ? 'border-[var(--error)]/40' : 'border-[var(--card-border)]'} hover:border-[var(--primary)] transition-colors space-y-1">
        <div class="flex items-center justify-between"><span class="text-[var(--muted-foreground)]">워크플로우</span>${bn > 0 ? `<span class="dash-pulse-danger inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-[var(--error)]/15 text-[var(--error)] text-[10px] font-semibold"><span class="dash-status-dot" style="background:var(--error)"></span>병목 ${bn}</span>` : `<span class="text-[10px] text-[var(--success)]">정상</span>`}</div>
        <div class="font-semibold text-sm tabular-nums">진행 ${s.workflow.activeCases || 0}건</div>
        <div class="text-[11px] text-[var(--muted-foreground)] tabular-nums">SLA ${s.workflow.slaCompliancePct ?? 100}%</div>
      </button>`);
    }
    if (s.sales) {
      const hold = Number(s.sales.creditHoldCount || 0);
      cards.push(`<button type="button" onclick="switchTab('sales')" class="text-left p-2.5 rounded-lg bg-[var(--content)]/60 border ${hold > 0 ? 'border-[var(--error)]/40' : 'border-[var(--card-border)]'} hover:border-[var(--primary)] transition-colors space-y-1">
        <div class="flex items-center justify-between"><span class="text-[var(--muted-foreground)]">영업 · 수주</span>${hold > 0 ? `<span class="dash-pulse-danger inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-[var(--error)]/15 text-[var(--error)] text-[10px] font-semibold"><span class="dash-status-dot" style="background:var(--error)"></span>여신 ${hold}</span>` : ''}</div>
        <div class="font-semibold text-sm tabular-nums text-[var(--primary)]">${fmt(s.sales.openOrderBacklogKrw || 0)}</div>
        <div class="text-[11px] text-[var(--muted-foreground)] tabular-nums">채권 ${fmt(s.sales.arOutstandingKrw || 0)}</div>
      </button>`);
    }
    if (s.engineering) {
      cards.push(`<button type="button" onclick="switchTab('engineering')" class="text-left p-2.5 rounded-lg bg-[var(--content)]/60 border border-[var(--card-border)] hover:border-[var(--primary)] transition-colors space-y-1">
        <div class="flex items-center justify-between"><span class="text-[var(--muted-foreground)]">설계 · BOM</span><span class="text-[10px] text-[var(--muted-foreground)]">PLM</span></div>
        <div class="font-semibold text-sm tabular-nums">BOM ${s.engineering.baselineCount || 0}종</div>
        <div class="text-[11px] text-[var(--muted-foreground)] tabular-nums">진행 ECO ${s.engineering.activeEcoCount || 0}건</div>
      </button>`);
    }
    if (s.production) {
      cards.push(`<button type="button" onclick="switchTab('production')" class="text-left p-2.5 rounded-lg bg-[var(--content)]/60 border border-[var(--card-border)] hover:border-[var(--primary)] transition-colors space-y-1">
        <div class="flex items-center justify-between"><span class="text-[var(--muted-foreground)]">생산 · MES</span><span class="text-[10px] text-[var(--success)]">${s.production.yieldPct ?? 100}%</span></div>
        <div class="font-semibold text-sm tabular-nums">WO ${s.production.activeWoCount || 0}건</div>
        <div class="text-[11px] text-[var(--muted-foreground)] tabular-nums">양품 ${s.production.goodQtyTotal || 0}개</div>
      </button>`);
    }
    if (s.purchasing) {
      const pm = Number(s.purchasing.pendingMatchCount || 0);
      cards.push(`<button type="button" onclick="switchTab('purchasing')" class="text-left p-2.5 rounded-lg bg-[var(--content)]/60 border ${pm > 0 ? 'border-[var(--warning)]/40' : 'border-[var(--card-border)]'} hover:border-[var(--primary)] transition-colors space-y-1">
        <div class="flex items-center justify-between"><span class="text-[var(--muted-foreground)]">구매 · 3-Way</span>${pm > 0 ? `<span class="dash-pulse-warn inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-[var(--warning)]/15 text-[var(--warning)] text-[10px] font-semibold"><span class="dash-status-dot" style="background:var(--warning)"></span>대기 ${pm}</span>` : ''}</div>
        <div class="font-semibold text-sm tabular-nums">${fmt(s.purchasing.openPoAmountKrw || 0)}</div>
        <div class="text-[11px] text-[var(--muted-foreground)] tabular-nums">미발주 PR ${s.purchasing.openPrCount || 0}건</div>
      </button>`);
    }
    if (s.inventory) {
      const red = Number(s.inventory.redAlertCount || 0);
      cards.push(`<button type="button" onclick="switchTab('inventory')" class="text-left p-2.5 rounded-lg bg-[var(--content)]/60 border ${red > 0 ? 'border-[var(--error)]/40' : 'border-[var(--card-border)]'} hover:border-[var(--primary)] transition-colors space-y-1">
        <div class="flex items-center justify-between"><span class="text-[var(--muted-foreground)]">자재 · 재고</span>${red > 0 ? `<span class="dash-pulse-danger inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-[var(--error)]/15 text-[var(--error)] text-[10px] font-semibold"><span class="dash-status-dot" style="background:var(--error)"></span>RED ${red}</span>` : `<span class="text-[10px] text-[var(--success)]">안정</span>`}</div>
        <div class="font-semibold text-sm tabular-nums">${fmt(s.inventory.totalValuationKrw || 0)}</div>
        <div class="text-[11px] text-[var(--muted-foreground)] tabular-nums">Lot ${s.inventory.lotCount || 0}개</div>
      </button>`);
    }
    if (s.quality) {
      const ncr = Number(s.quality.openNcrCount || 0);
      const ovg = Number(s.quality.overdueGaugeCount || 0);
      cards.push(`<button type="button" onclick="switchTab('quality')" class="text-left p-2.5 rounded-lg bg-[var(--content)]/60 border ${ncr + ovg > 0 ? 'border-[var(--error)]/40' : 'border-[var(--card-border)]'} hover:border-[var(--primary)] transition-colors space-y-1">
        <div class="flex items-center justify-between"><span class="text-[var(--muted-foreground)]">품질 · QM</span>${ncr + ovg > 0 ? `<span class="dash-pulse-danger inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-[var(--error)]/15 text-[var(--error)] text-[10px] font-semibold"><span class="dash-status-dot" style="background:var(--error)"></span>NCR ${ncr}</span>` : ''}</div>
        <div class="font-semibold text-sm tabular-nums text-[var(--success)]">${s.quality.inspectionPassRatePct ?? 100}%</div>
        <div class="text-[11px] text-[var(--muted-foreground)] tabular-nums">교정만료 ${ovg}대</div>
      </button>`);
    }
    if (s.as) {
      const openAs = Number(s.as.openTicketCount || 0);
      cards.push(`<button type="button" onclick="switchTab('as')" class="text-left p-2.5 rounded-lg bg-[var(--content)]/60 border ${openAs > 0 ? 'border-[var(--warning)]/40' : 'border-[var(--card-border)]'} hover:border-[var(--primary)] transition-colors space-y-1">
        <div class="flex items-center justify-between"><span class="text-[var(--muted-foreground)]">AS · 서비스</span>${openAs > 0 ? `<span class="dash-pulse-warn inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-[var(--warning)]/15 text-[var(--warning)] text-[10px] font-semibold"><span class="dash-status-dot" style="background:var(--warning)"></span>대기 ${openAs}</span>` : `<span class="text-[10px] text-[var(--muted-foreground)]">RMA</span>`}</div>
        <div class="font-semibold text-sm tabular-nums">미결 ${openAs}건</div>
        <div class="text-[11px] text-[var(--muted-foreground)] tabular-nums">유상 ${fmt(s.as.paidRevenueKrw || 0)}</div>
      </button>`);
    }

    strip.classList.toggle('hidden', cards.length === 0);
    grid.innerHTML = cards.join('');
  } catch {
    strip.classList.add('hidden');
  }
}

// ==================== Sprint 5-2: Rapid Excel Ctrl+V Paste & Doc Templates Modals ====================
let rapidPasteKind: RapidGridKind = 'LEDGER';
let rapidPasteRows: RapidPasteRow[] = [];

function renderRapidPasteModalBody(): void {
  const body = document.getElementById('rapid-paste-body');
  if (!body) return;
  const isLedger = rapidPasteKind === 'LEDGER';
  const rowsHtml =
    rapidPasteRows.length === 0
      ? `<tr><td colspan="${isLedger ? 9 : 7}" class="py-6 text-center text-[var(--muted-foreground)]">위 입력 칸에 엑셀 범위를 붙여넣거나 [+ 행 추가] 버튼을 누르세요.</td></tr>`
      : rapidPasteRows
          .map((r, i) =>
            isLedger
              ? `<tr>
                  <td class="p-1"><input type="date" value="${escHtml(r.date)}" onchange="updateRapidCell(${i},'date',this.value)" class="w-full px-1.5 py-1 rounded bg-[var(--content)] border border-[var(--border)] text-[11px]" /></td>
                  <td class="p-1"><select onchange="updateRapidCell(${i},'type',this.value)" class="w-full px-1.5 py-1 rounded bg-[var(--content)] border border-[var(--border)] text-[11px]"><option value="비용" ${r.type === '비용' ? 'selected' : ''}>비용</option><option value="매입" ${r.type === '매입' ? 'selected' : ''}>매입</option><option value="매출" ${r.type === '매출' ? 'selected' : ''}>매출</option></select></td>
                  <td class="p-1"><input type="text" value="${escHtml(r.vendor)}" onchange="updateRapidCell(${i},'vendor',this.value)" placeholder="거래처" class="w-full px-1.5 py-1 rounded bg-[var(--content)] border border-[var(--border)] text-[11px]" /></td>
                  <td class="p-1"><input type="text" value="${escHtml(r.desc)}" onchange="updateRapidCell(${i},'desc',this.value)" placeholder="적요" class="w-full px-1.5 py-1 rounded bg-[var(--content)] border border-[var(--border)] text-[11px]" /></td>
                  <td class="p-1"><input type="number" value="${Number(r.supply || 0)}" onchange="updateRapidCell(${i},'supply',Number(this.value))" class="w-24 px-1.5 py-1 rounded bg-[var(--content)] border border-[var(--border)] text-[11px] text-right tabular-nums" /></td>
                  <td class="p-1"><input type="number" value="${Number(r.vat || 0)}" onchange="updateRapidCell(${i},'vat',Number(this.value))" class="w-20 px-1.5 py-1 rounded bg-[var(--content)] border border-[var(--border)] text-[11px] text-right tabular-nums" /></td>
                  <td class="p-1"><input type="text" value="${escHtml(r.evidence)}" onchange="updateRapidCell(${i},'evidence',this.value)" class="w-full px-1.5 py-1 rounded bg-[var(--content)] border border-[var(--border)] text-[11px]" /></td>
                  <td class="p-1"><select onchange="updateRapidCell(${i},'deduct',this.value)" class="px-1.5 py-1 rounded bg-[var(--content)] border border-[var(--border)] text-[11px]"><option value="Y" ${r.deduct === 'Y' ? 'selected' : ''}>공제</option><option value="N" ${r.deduct === 'N' ? 'selected' : ''}>불공제</option></select></td>
                  <td class="p-1 text-center"><button type="button" onclick="removeRapidPasteRow(${i})" class="text-[var(--error)] font-bold px-1.5">✕</button></td>
                </tr>`
              : `<tr>
                  <td class="p-1"><input type="text" list="${rapidPasteKind === 'SO' ? 'erp-dl-customers' : 'erp-dl-suppliers'}" value="${escHtml(r.partnerCode)}" onchange="updateRapidCell(${i},'partnerCode',this.value)" placeholder="거래처 코드/명" class="w-full px-1.5 py-1 rounded bg-[var(--content)] border border-[var(--border)] text-[11px]" /></td>
                  <td class="p-1"><input type="text" list="erp-dl-items" value="${escHtml(r.itemCode)}" onchange="updateRapidCell(${i},'itemCode',this.value)" placeholder="품목 코드/명" class="w-full px-1.5 py-1 rounded bg-[var(--content)] border border-[var(--border)] text-[11px]" /></td>
                  <td class="p-1"><input type="number" min="1" value="${Number(r.qty || 1)}" onchange="updateRapidCell(${i},'qty',Number(this.value))" class="w-16 px-1.5 py-1 rounded bg-[var(--content)] border border-[var(--border)] text-[11px] text-right tabular-nums" /></td>
                  <td class="p-1"><input type="number" min="0" value="${Number(r.unitPrice || 0)}" onchange="updateRapidCell(${i},'unitPrice',Number(this.value))" class="w-24 px-1.5 py-1 rounded bg-[var(--content)] border border-[var(--border)] text-[11px] text-right tabular-nums" /></td>
                  <td class="p-1"><input type="text" value="${escHtml(r.currency || 'KRW')}" onchange="updateRapidCell(${i},'currency',this.value.toUpperCase())" class="w-16 px-1.5 py-1 rounded bg-[var(--content)] border border-[var(--border)] text-[11px] uppercase" /></td>
                  <td class="p-1"><input type="date" value="${escHtml(r.dueDate)}" onchange="updateRapidCell(${i},'dueDate',this.value)" class="px-1.5 py-1 rounded bg-[var(--content)] border border-[var(--border)] text-[11px]" /></td>
                  <td class="p-1 text-center"><button type="button" onclick="removeRapidPasteRow(${i})" class="text-[var(--error)] font-bold px-1.5">✕</button></td>
                </tr>`
          )
          .join('');

  body.innerHTML = `<div class="space-y-3">
    <textarea id="rapid-paste-raw" rows="4" oninput="onRapidPasteInput(this.value)"
      placeholder="${
        isLedger
          ? '엑셀에서 [일자 | 거래처 | 적요 | 공급가액] 또는 [일자 | 구분 | 거래처 | 적요 | 공급가액 | 부가세 | 증빙] 행을 복사(Ctrl+C) 후 여기에 바로 붙여넣으세요(Ctrl+V).'
          : '엑셀에서 [거래처코드/명 | 품목코드/명 | 수량 | 단가 | 통화 | 납기일] 행을 복사 후 바로 붙여넣으세요(Ctrl+V).'
      }"
      class="w-full p-3 rounded-xl bg-[var(--content)] border border-[var(--border)] font-mono text-[11px] focus:outline-none focus:border-[var(--primary)]"></textarea>
    <div class="flex flex-wrap items-center justify-between gap-2">
      <div class="flex items-center gap-1.5">
        <button type="button" onclick="addRapidPasteRow()" class="btn-secondary h-7 px-2.5 rounded-lg text-[11px]">+ 빈 행 추가</button>
        <button type="button" onclick="duplicateLastRapidRow()" class="btn-secondary h-7 px-2.5 rounded-lg text-[11px]">마지막 행 복제</button>
        <span class="text-[11px] text-[var(--muted-foreground)] tabular-nums ml-1">미리보기 ${rapidPasteRows.length}행</span>
      </div>
      <button type="button" onclick="submitRapidPasteGrid()" class="btn-primary h-8 px-4 rounded-lg text-xs font-semibold">일괄 등록 (${rapidPasteRows.length}건)</button>
    </div>
    <div class="rounded-xl border border-[var(--border)] overflow-x-auto max-h-[340px]">
      <table class="w-full text-left border-collapse text-[11px]">
        <thead class="bg-[var(--content)] text-[var(--muted-foreground)] sticky top-0">
          ${
            isLedger
              ? '<tr><th class="p-2">일자</th><th class="p-2">구분</th><th class="p-2">거래처</th><th class="p-2">적요</th><th class="p-2 text-right">공급가액</th><th class="p-2 text-right">부가세</th><th class="p-2">증빙</th><th class="p-2">공제</th><th class="p-2">삭제</th></tr>'
              : '<tr><th class="p-2">거래처</th><th class="p-2">품목</th><th class="p-2 text-right">수량</th><th class="p-2 text-right">단가</th><th class="p-2">통화</th><th class="p-2">납기일</th><th class="p-2">삭제</th></tr>'
          }
        </thead>
        <tbody class="divide-y divide-[var(--card-border)]">${rowsHtml}</tbody>
      </table>
    </div>
  </div>`;
}

function openRapidPasteModal(kind: RapidGridKind): void {
  rapidPasteKind = kind;
  rapidPasteRows = [createEmptyRapidRow(kind)];
  const modal = document.getElementById('rapid-paste-modal');
  const title = document.getElementById('rapid-paste-title');
  const hint = document.getElementById('rapid-paste-hint');
  if (!modal) return;
  if (title) title.textContent = kind === 'LEDGER' ? '회계 원장 엑셀 고속 붙여넣기 (Ctrl+V)' : kind === 'SO' ? '수주서 엑셀 고속 붙여넣기' : '발주서 엑셀 고속 붙여넣기';
  if (hint) hint.textContent = '엑셀·구글시트 범위를 붙여넣으면 즉시 아래 표로 변환·편집 후 일괄 등록됩니다.';
  renderRapidPasteModalBody();
  modal.classList.remove('hidden');
  modal.classList.add('flex');
  setTimeout(() => (document.getElementById('rapid-paste-raw') as HTMLTextAreaElement | null)?.focus(), 40);
}

function closeRapidPasteModal(): void {
  const modal = document.getElementById('rapid-paste-modal');
  modal?.classList.add('hidden');
  modal?.classList.remove('flex');
}

function onRapidPasteInput(raw: string): void {
  const parsed = parseClipboardGrid(raw, rapidPasteKind);
  if (parsed.length > 0) {
    rapidPasteRows = parsed;
    renderRapidPasteModalBody();
    const rawEl = document.getElementById('rapid-paste-raw') as HTMLTextAreaElement | null;
    if (rawEl) rawEl.value = raw;
  }
}

function updateRapidCell(idx: number, key: string, value: string | number): void {
  if (!rapidPasteRows[idx]) return;
  rapidPasteRows[idx][key] = value;
}

function addRapidPasteRow(): void {
  rapidPasteRows.push(createEmptyRapidRow(rapidPasteKind));
  renderRapidPasteModalBody();
}

function duplicateLastRapidRow(): void {
  const last = rapidPasteRows[rapidPasteRows.length - 1];
  rapidPasteRows.push(last ? { ...last } : createEmptyRapidRow(rapidPasteKind));
  renderRapidPasteModalBody();
}

function removeRapidPasteRow(idx: number): void {
  rapidPasteRows.splice(idx, 1);
  renderRapidPasteModalBody();
}

async function submitRapidPasteGrid(): Promise<void> {
  if (rapidPasteRows.length === 0) return;
  try {
    if (rapidPasteKind === 'LEDGER') {
      const res = await apiPost<any>('/api/ledger/bulk-paste', { rows: rapidPasteRows });
      if (Array.isArray(res.rows)) {
        ledgerRows = [...res.rows, ...ledgerRows];
      }
      renderLedger();
      renderDashboard(false);
      showToast(`원장 ${res.createdCount || 0}건 일괄 등록 완료 · 검토 후 확정하면 손익·세금에 반영됩니다`);
    } else {
      const res = await apiPost<any>('/api/erp/orders/bulk-paste', { kind: rapidPasteKind, rows: rapidPasteRows });
      if (rapidPasteKind === 'SO') await loadSalesOverview();
      else await loadPurchasingOverview();
      showToast(`${rapidPasteKind} ${res.createdCount || 0}건 일괄 등록 완료${res.errors?.length ? ` (오류 ${res.errors.length}건)` : ''}`);
    }
    closeRapidPasteModal();
  } catch (err: any) {
    showToast(err?.message || '일괄 등록 실패');
  }
}

let activeTemplateKind: 'LEDGER' | 'SALES_ORDER' | 'PURCHASE_ORDER' = 'LEDGER';

async function loadAndRenderTemplates(): Promise<void> {
  const body = document.getElementById('doc-template-body');
  if (!body) return;
  try {
    const res = await apiGet<{ templates: any[] }>(`/api/erp/templates?kind=${encodeURIComponent(activeTemplateKind)}`);
    const templates = res.templates || [];
    body.innerHTML = `<div class="space-y-4">
      <div class="p-3 rounded-xl bg-[var(--content)] border border-[var(--border)] flex flex-wrap items-center justify-between gap-2">
        <div>
          <div class="font-semibold">현재 화면 입력값을 즐겨찾기 템플릿으로 저장</div>
          <div class="text-[11px] text-[var(--muted-foreground)]">거래처·품목·수량·단가(또는 정형 비용)를 저장해 1클릭으로 반복 등록합니다.</div>
        </div>
        <div class="flex items-center gap-1.5">
          <input id="tpl-new-name" type="text" placeholder="템플릿 이름 (예: 월정기 수주)" class="h-8 px-2.5 rounded-lg bg-[var(--card)] border border-[var(--border)] text-xs" />
          <button type="button" onclick="saveCurrentAsDocTemplate()" class="btn-primary h-8 px-3 rounded-lg text-xs font-medium shrink-0">템플릿 저장</button>
        </div>
      </div>
      ${
        templates.length === 0
          ? `<div class="p-6 text-center rounded-xl bg-[var(--content)] text-[var(--muted-foreground)]">저장된 템플릿이 없습니다.</div>`
          : `<div class="space-y-2">${templates
              .map(
                (t) => `<div class="p-3 rounded-xl bg-[var(--card)] border border-[var(--border)] flex items-center justify-between gap-3">
                  <div class="min-w-0">
                    <div class="font-semibold truncate">${escHtml(t.name)} <span class="text-[10px] font-normal text-[var(--muted-foreground)]">(${Number(t.useCount || 0)}회 사용)</span></div>
                    <div class="text-[11px] text-[var(--muted-foreground)] truncate">${escHtml(t.description || JSON.stringify(t.payload || {}).slice(0, 70))}</div>
                  </div>
                  <div class="flex items-center gap-1.5 shrink-0">
                    <button type="button" onclick="applyDocTemplateNow('${escHtml(t.id)}')" class="btn-primary h-7 px-3 rounded-lg text-[11px] font-semibold">1클릭 등록</button>
                    <button type="button" onclick="deleteDocTemplateNow('${escHtml(t.id)}')" class="btn-icon w-7 h-7 text-[var(--error)]" aria-label="삭제">✕</button>
                  </div>
                </div>`
              )
              .join('')}</div>`
      }
    </div>`;
  } catch (err: any) {
    body.innerHTML = `<div class="p-4 text-[var(--error)]">${escHtml(err?.message || '템플릿 불러오기 실패')}</div>`;
  }
}

function openDocTemplateModal(kind: 'LEDGER' | 'SALES_ORDER' | 'PURCHASE_ORDER'): void {
  activeTemplateKind = kind;
  const modal = document.getElementById('doc-template-modal');
  const title = document.getElementById('doc-template-title');
  if (!modal) return;
  if (title) {
    title.textContent =
      kind === 'LEDGER' ? '자주 쓰는 전표 템플릿' : kind === 'SALES_ORDER' ? '자주 쓰는 수주서 (SO) 템플릿' : '자주 쓰는 발주서 (PO) 템플릿';
  }
  modal.classList.remove('hidden');
  modal.classList.add('flex');
  void loadAndRenderTemplates();
}

function closeDocTemplateModal(): void {
  const modal = document.getElementById('doc-template-modal');
  modal?.classList.add('hidden');
  modal?.classList.remove('flex');
}

async function applyDocTemplateNow(templateId: string): Promise<void> {
  try {
    const res = await apiPost<any>(`/api/erp/templates/${encodeURIComponent(templateId)}/apply`, {});
    if (res.templateKind === 'LEDGER' && res.created) {
      ledgerRows.unshift(res.created);
      renderLedger();
      renderDashboard(false);
    } else if (res.templateKind === 'SALES_ORDER') {
      await loadSalesOverview();
    } else {
      await loadPurchasingOverview();
    }
    showToast(`템플릿 즉시 등록 완료 (${res.docNo})`);
    await loadAndRenderTemplates();
  } catch (err: any) {
    showToast(err?.message || '템플릿 적용 실패');
  }
}

async function saveCurrentAsDocTemplate(): Promise<void> {
  const name = ((document.getElementById('tpl-new-name') as HTMLInputElement | null)?.value || '').trim();
  if (!name) {
    showToast('저장할 템플릿 이름을 입력하세요.');
    return;
  }
  let payload: Record<string, any> = {};
  if (activeTemplateKind === 'SALES_ORDER') {
    payload = {
      partnerCode: (document.getElementById('sal-so-partner') as HTMLSelectElement | null)?.value || 'CUS-001',
      currency: (document.getElementById('sal-so-currency') as HTMLSelectElement | null)?.value || 'KRW',
      lines: [
        {
          itemCode: ((document.getElementById('sal-so-item') as HTMLInputElement | null)?.value || 'PRD-CTRL-01').toUpperCase(),
          qtyOrdered: Number((document.getElementById('sal-so-qty') as HTMLInputElement | null)?.value || 1),
          unitPrice: Number((document.getElementById('sal-so-price') as HTMLInputElement | null)?.value || 0)
        }
      ]
    };
  } else if (activeTemplateKind === 'PURCHASE_ORDER') {
    payload = {
      partnerCode: (document.getElementById('purch-po-partner') as HTMLSelectElement | null)?.value || 'SUP-001',
      currency: (document.getElementById('purch-po-currency') as HTMLSelectElement | null)?.value || 'KRW',
      lines: [
        {
          itemCode: ((document.getElementById('purch-po-item') as HTMLInputElement | null)?.value || 'RAW-MCU-03').toUpperCase(),
          qtyOrdered: Number((document.getElementById('purch-po-qty') as HTMLInputElement | null)?.value || 1),
          unitPrice: Number((document.getElementById('purch-po-price') as HTMLInputElement | null)?.value || 0)
        }
      ]
    };
  } else {
    payload = {
      type: '비용',
      evidence: '전자세금계산서',
      vendor: companyProfile.name || '정기 거래처',
      desc: name,
      supply: 100000,
      vat: 10000,
      acct: '관리비',
      deduct: 'Y'
    };
  }
  try {
    await apiPost('/api/erp/templates', { templateKind: activeTemplateKind, name, description: `${name} 빠른 입력`, payload });
    showToast(`템플릿 '${name}' 저장 완료`);
    await loadAndRenderTemplates();
  } catch (err: any) {
    showToast(err?.message || '템플릿 저장 실패');
  }
}

async function deleteDocTemplateNow(templateId: string): Promise<void> {
  try {
    await apiDelete(`/api/erp/templates/${encodeURIComponent(templateId)}`);
    await loadAndRenderTemplates();
    showToast('템플릿이 삭제되었습니다.');
  } catch (err: any) {
    showToast(err?.message || '템플릿 삭제 실패');
  }
}

document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') {
    closeEntryModal();
    closeAccountPopover();
    closeKpiDrawer();
    closeFinHubModal();
    closeConsolidationModal();
    closeHeaderPopover();
    closeHelpGuideModal();
    closeRapidPasteModal();
    closeDocTemplateModal();
    closeAiSessionMenu();
    toggleMobileDrawer(false);
    toggleJeolseAi(false);
  }
});

document.addEventListener('click', (e) => {
  const target = e.target as HTMLElement | null;
  const pop = document.getElementById('hdr-popover');
  if (pop && !pop.classList.contains('hidden')) {
    const insidePop = pop.contains(target);
    const onBtn = Boolean(target?.closest('#hdr-theme-btn, #hdr-help-btn, #hdr-bell-btn, #mobile-theme-btn, #mobile-help-btn, #mobile-bell-btn'));
    if (!insidePop && !onBtn) closeHeaderPopover();
  }
  const ctx = document.getElementById('ai-session-ctx-menu');
  if (ctx && !ctx.classList.contains('hidden') && !ctx.contains(target)) {
    closeAiSessionMenu();
  }
});

// ==================== Phase 6 UI: PLM Outbox, WMS Transfer/Barcode, Multilevel MRP/POP, Finance Hub, Consolidation ====================

async function dispatchPendingPlmOutbox(): Promise<void> {
  try {
    const res = await apiPost<any>('/api/plm/outbox/dispatch-pending', {});
    showToast(`PLM Outbox 처리: 성공 ${res.delivered || 0}건 / 실패 ${res.failed || 0}건`);
    await loadEngineeringOverview();
    if (isCurrentUserAdmin) await loadPlmBridgeStatus();
  } catch (err: any) {
    showToast(err?.message || 'PLM Outbox 전송 실패');
  }
}

async function loadWmsTransferPanel(): Promise<void> {
  if (!hasPerm('inv_view')) return;
  try {
    const [binRes, trRes] = await Promise.all([
      apiGet<any>('/api/inventory/bins'),
      apiGet<any>('/api/inventory/transfers'),
    ]);
    const binWrap = document.getElementById('wms-bins-list');
    if (binWrap) {
      const bins: any[] = binRes.bins || [];
      binWrap.innerHTML = bins.length === 0
        ? '<span class="text-[var(--muted-foreground)]">등록된 Bin이 없습니다.</span>'
        : bins
            .map(
              (b) => `<span class="px-2.5 py-1 rounded-lg bg-[var(--content)] border border-[var(--border)] font-mono text-[11px]">${escHtml(b.warehouseCode)} / <strong>${escHtml(b.binCode)}</strong> <span class="text-[var(--muted-foreground)]">(${escHtml(b.binBarcode)})</span></span>`
            )
            .join('');
    }
    const trBody = document.getElementById('wms-transfer-tbody');
    if (trBody) {
      const trs: any[] = trRes.transfers || [];
      const canEdit = hasPerm('inv_edit');
      trBody.innerHTML = trs.length === 0
        ? '<tr><td colspan="6" class="py-5 text-center text-[var(--muted-foreground)]">등록된 창고 이동 지시가 없습니다.</td></tr>'
        : trs
            .map(
              (t) => `<tr class="hover:bg-[var(--content)]/50">
                <td class="py-2 px-3 whitespace-nowrap"><div class="font-mono font-semibold">${escHtml(t.transferNo)}</div><div class="text-[11px] text-[var(--muted-foreground)]">${escHtml(t.requestDate)}</div></td>
                <td class="py-2 px-3"><span class="font-mono">${escHtml(t.itemCode)}</span> ${escHtml(t.itemName)}<div class="text-[11px] text-[var(--muted-foreground)]">Lot ${escHtml(t.lotNo)}</div></td>
                <td class="py-2 px-3 whitespace-nowrap">${escHtml(t.fromWarehouseCode)}/${escHtml(t.fromBin)} → <strong>${escHtml(t.toWarehouseCode)}/${escHtml(t.toBin)}</strong></td>
                <td class="py-2 px-3 text-right tabular-nums">${t.qty}</td>
                <td class="py-2 px-3"><span class="px-2 py-0.5 rounded bg-[var(--content)] border border-[var(--border)] font-medium">${escHtml(t.state)}</span></td>
                <td class="py-2 px-3 text-right whitespace-nowrap space-x-1">
                  ${canEdit && t.state === 'REQUESTED' ? `<button type="button" onclick="actWmsTransfer('${escHtml(t.id)}','approve')" class="btn-secondary h-7 px-2 rounded">승인</button>` : ''}
                  ${canEdit && t.state === 'APPROVED' ? `<button type="button" onclick="actWmsTransfer('${escHtml(t.id)}','ship')" class="btn-secondary h-7 px-2 rounded">출고</button>` : ''}
                  ${canEdit && (t.state === 'APPROVED' || t.state === 'IN_TRANSIT') ? `<button type="button" onclick="actWmsTransfer('${escHtml(t.id)}','receive')" class="btn-primary h-7 px-2 rounded">입고확정</button>` : ''}
                </td>
              </tr>`
            )
            .join('');
    }
  } catch (err: any) {
    showToast(err?.message || 'WMS 이동·로케이션 조회 실패');
  }
}

async function submitBarcodeScan(): Promise<void> {
  const code = (document.getElementById('wms-scan-input') as HTMLInputElement | null)?.value.trim() || '';
  const action = (document.getElementById('wms-scan-action') as HTMLSelectElement | null)?.value || 'LOOKUP';
  const qty = Number((document.getElementById('wms-scan-qty') as HTMLInputElement | null)?.value || 1);
  if (!code) {
    showToast('스캔할 바코드 또는 Lot/Bin 코드를 입력하세요');
    return;
  }
  try {
    const res = await apiPost<any>('/api/inventory/barcode-scan', { barcode: code, action, qty });
    const outEl = document.getElementById('wms-scan-result');
    if (outEl) {
      const lots: any[] = res.matchedLots || [];
      outEl.innerHTML = `<div class="p-2.5 rounded-lg bg-[var(--content)] border border-[var(--border)]">
        <div>인식: <strong>${escHtml(res.parsed?.kind || '-')}</strong> · Lot <code>${escHtml(res.parsed?.lotNo || '-')}</code> · 품목 <code>${escHtml(res.parsed?.itemCode || '-')}</code> · 창고/Bin <code>${escHtml(res.parsed?.warehouseCode || '-')}/${escHtml(res.parsed?.locationBin || '-')}</code></div>
        ${res.txn ? `<div class="mt-1 text-[var(--success)] font-medium">수불 반영 완료: ${escHtml(res.txn.txnNo)} (${escHtml(res.txn.txnType)} ${res.txn.qty})</div>` : ''}
        <div class="mt-1 text-[11px]">일치 Lot ${lots.length}건: ${lots.map((l) => `${escHtml(l.warehouseCode)}/${escHtml(l.locationBin)} (${l.qtyOnHand})`).join(', ') || '없음'}</div>
      </div>`;
    }
    if (res.txn) await loadInventoryOverview();
  } catch (err: any) {
    showToast(err?.message || '바코드 스캔 처리 실패');
  }
}

async function createWmsTransferOrder(): Promise<void> {
  try {
    const payload = {
      itemCode: (document.getElementById('wtr-item') as HTMLInputElement | null)?.value.trim().toUpperCase(),
      fromWarehouseCode: (document.getElementById('wtr-from-wh') as HTMLInputElement | null)?.value.trim().toUpperCase(),
      fromBin: (document.getElementById('wtr-from-bin') as HTMLInputElement | null)?.value.trim().toUpperCase(),
      toWarehouseCode: (document.getElementById('wtr-to-wh') as HTMLInputElement | null)?.value.trim().toUpperCase(),
      toBin: (document.getElementById('wtr-to-bin') as HTMLInputElement | null)?.value.trim().toUpperCase(),
      qty: Number((document.getElementById('wtr-qty') as HTMLInputElement | null)?.value || 0),
      requireApproval: ((document.getElementById('wtr-approval') as HTMLSelectElement | null)?.value || 'true') === 'true',
    };
    const res = await apiPost<any>('/api/inventory/transfers', payload);
    showToast(`이동 지시 ${res.transfer?.transferNo} 등록 (${res.transfer?.state})`);
    await loadWmsTransferPanel();
  } catch (err: any) {
    showToast(err?.message || '이동 지시 등록 실패');
  }
}

async function actWmsTransfer(transferId: string, act: 'approve' | 'ship' | 'receive'): Promise<void> {
  try {
    const res = await apiPost<any>(`/api/inventory/transfers/${encodeURIComponent(transferId)}/${act}`, {});
    showToast(`창고 이동 ${res.transfer?.transferNo}: ${res.transfer?.state}`);
    await loadWmsTransferPanel();
    if (act === 'receive') await loadInventoryOverview();
  } catch (err: any) {
    showToast(err?.message || '창고 이동 처리 실패');
  }
}

async function createWmsBin(): Promise<void> {
  const wh = (document.getElementById('bin-wh') as HTMLInputElement | null)?.value.trim().toUpperCase() || 'WH-RAW';
  const binCode = (document.getElementById('bin-code') as HTMLInputElement | null)?.value.trim().toUpperCase() || '';
  if (!binCode) {
    showToast('추가할 Bin 코드를 입력하세요');
    return;
  }
  try {
    await apiPost('/api/inventory/bins', {
      warehouseCode: wh,
      binCode,
      zone: (document.getElementById('bin-zone') as HTMLInputElement | null)?.value.trim().toUpperCase() || 'A',
      aisle: (document.getElementById('bin-aisle') as HTMLInputElement | null)?.value.trim() || '01',
      capacityQty: Number((document.getElementById('bin-cap') as HTMLInputElement | null)?.value || 500),
    });
    showToast(`Bin ${wh}/${binCode} 저장 완료`);
    await loadWmsTransferPanel();
  } catch (err: any) {
    showToast(err?.message || 'Bin 등록 실패');
  }
}

async function importInventoryBatchFile(inputEl: HTMLInputElement): Promise<void> {
  const file = inputEl.files?.[0];
  if (!file) return;
  try {
    const fd = new FormData();
    fd.append('file', file);
    const resp = await fetch('/api/inventory/batch-import', { method: 'POST', body: fd, credentials: 'include' });
    const data = await resp.json();
    if (!resp.ok) throw new Error(data?.detail || '재고 일괄 업로드 실패');
    showToast(`재고 일괄입력 완료: 성공 ${data.importedCount}건 / 오류 ${data.errorCount}건`);
    await loadInventoryOverview();
  } catch (err: any) {
    showToast(err?.message || '재고 일괄 업로드 실패');
  } finally {
    inputEl.value = '';
  }
}

function renderPeggingTreeRows(nodes: any[], depth = 0): string {
  return nodes
    .map((n) => {
      const pad = depth * 18;
      const prefix = depth > 0 ? '└─ ' : '';
      const actBadge =
        n.actionType === 'SUFFICIENT'
          ? '<span class="px-1.5 py-0.5 rounded bg-[var(--success)]/15 text-[var(--success)] text-[10px]">재고충분</span>'
          : `<span class="px-1.5 py-0.5 rounded bg-[var(--warning)]/15 text-[var(--warning)] text-[10px] font-semibold">${escHtml(n.actionType)}</span>`;
      const rowHtml = `<tr class="hover:bg-[var(--content)]/50">
        <td class="py-1.5 px-3"><div style="padding-left:${pad}px"><span class="text-[var(--muted-foreground)]">${prefix}</span><span class="font-mono font-semibold">${escHtml(n.itemCode)}</span> ${escHtml(n.itemName)} <span class="text-[10px] text-[var(--muted-foreground)]">(${escHtml(n.soNo || '-')})</span></div></td>
        <td class="py-1.5 px-3 text-right tabular-nums">${n.grossQty}</td>
        <td class="py-1.5 px-3 text-right tabular-nums">${n.onHandUsable + n.openSupply}</td>
        <td class="py-1.5 px-3 text-right tabular-nums font-semibold ${n.netShortage > 0 ? 'text-[var(--error)]' : ''}">${n.netShortage}</td>
        <td class="py-1.5 px-3 font-mono text-[11px]">${escHtml(n.startDate)} → ${escHtml(n.needDate)}</td>
        <td class="py-1.5 px-3">${actBadge}</td>
      </tr>`;
      return rowHtml + renderPeggingTreeRows(n.children || [], depth + 1);
    })
    .join('');
}

async function runMultilevelMrpPegging(): Promise<void> {
  const wrap = document.getElementById('prd-mrp-pegging-wrap');
  if (!wrap) return;
  try {
    const res = await apiPost<any>('/api/production/mrp/pegging', {});
    wrap.classList.remove('hidden');
    wrap.innerHTML = `<div class="flex flex-wrap items-center justify-between gap-2">
      <div><strong>다단계 MRP 페깅 결과 (${escHtml(res.runNo)})</strong> <span class="text-[var(--muted-foreground)] ml-2">수요 ${res.demandCount}건 · 계획 오더 ${res.shortageCount}건 (중간 반제품 재고 차감 반영)</span></div>
      ${res.runId && hasPerm('prod_edit') ? `<button type="button" onclick="executeMrpPlannedOrdersNow('${escHtml(res.runId)}')" class="btn-primary h-7 px-3 rounded font-medium">계획 Sub-WO · PR 일괄생성</button>` : ''}
    </div>
    <div class="overflow-x-auto rounded-lg border border-[var(--card-border)]">
      <table class="w-full text-left border-collapse">
        <thead class="bg-[var(--content)] text-[var(--muted-foreground)]">
          <tr><th class="py-1.5 px-3">페깅 계층 · 품목 (SO)</th><th class="py-1.5 px-3 text-right">총소요</th><th class="py-1.5 px-3 text-right">재고+공급</th><th class="py-1.5 px-3 text-right">순부족</th><th class="py-1.5 px-3">착수→필요</th><th class="py-1.5 px-3">조치</th></tr>
        </thead>
        <tbody class="divide-y divide-[var(--card-border)]">${renderPeggingTreeRows(res.peggingTree || [])}</tbody>
      </table>
    </div>`;
    showToast(`${res.runNo} 다단계 MRP 페깅 계산 완료`);
  } catch (err: any) {
    showToast(err?.message || '다단계 MRP 페깅 실패');
  }
}

async function executeMrpPlannedOrdersNow(runId: string): Promise<void> {
  try {
    const res = await apiPost<any>(`/api/production/mrp/runs/${encodeURIComponent(runId)}/execute`, {});
    showToast(`생성 완료: Sub-WO ${res.createdWoCount}건 / PR ${res.createdPrCount}건`);
    await loadProductionOverview();
    if (hasPerm('purch_view')) await loadPurchasingOverview();
  } catch (err: any) {
    showToast(err?.message || 'MRP 계획 오더 실행 실패');
  }
}

let activePopWoNo = '';

function renderPopTerminalState(res: any): void {
  const body = document.getElementById('pop-terminal-body');
  if (!body) return;
  const wo = res.wo || {};
  activePopWoNo = wo.woNo || activePopWoNo;
  const steps: any[] = res.steps || [];
  const canEdit = hasPerm('prod_edit');
  body.innerHTML = `<div class="p-3 rounded-lg bg-[var(--content)] border border-[var(--border)] flex flex-wrap items-center justify-between gap-2">
    <div><span class="font-mono font-bold text-sm text-[var(--primary)]">${escHtml(wo.woNo)}</span> · <strong>${escHtml(wo.productName)}</strong> (${escHtml(wo.productItemCode)})</div>
    <div class="tabular-nums">계획 <strong>${wo.qtyPlanned}</strong> / 양품 <strong class="text-[var(--success)]">${wo.qtyGood}</strong> / 불량 <strong class="text-[var(--error)]">${wo.qtyScrap}</strong> · 상태 <strong>${escHtml(wo.state)}</strong></div>
  </div>
  <div class="grid grid-cols-1 md:grid-cols-2 gap-3">
    ${steps.length === 0 ? '<div class="text-[var(--muted-foreground)]">등록된 라우팅 공정이 없습니다.</div>' : steps.map((st) => `<div class="p-3 rounded-xl border border-[var(--border)] bg-[var(--card)] space-y-2">
      <div class="flex items-center justify-between gap-2">
        <div><span class="font-mono font-bold">${st.stepNo}.</span> <strong>${escHtml(st.opName)}</strong> <span class="text-[var(--muted-foreground)]">(${escHtml(st.workCenterCode)})</span></div>
        <span class="px-2 py-0.5 rounded bg-[var(--content)] border border-[var(--border)] font-semibold">${escHtml(st.status)}</span>
      </div>
      <div class="text-[11px] text-[var(--muted-foreground)] flex justify-between"><span>양품 ${st.qtyGood} · 불량 ${st.qtyScrap} · 가동 ${st.runHours}h</span><code>${escHtml(st.barcodeToken)}</code></div>
      ${canEdit ? `<div class="flex flex-wrap gap-1.5 pt-1">
        <button type="button" onclick="runPopStepAction('START_STEP', ${st.stepNo})" class="btn-secondary h-7 px-2.5 rounded">시작</button>
        <button type="button" onclick="runPopStepAction('PAUSE_STEP', ${st.stepNo})" class="btn-secondary h-7 px-2.5 rounded">일시정지</button>
        <button type="button" onclick="runPopStepAction('REPORT_QTY', ${st.stepNo})" class="btn-secondary h-7 px-2.5 rounded">실적등록</button>
        <button type="button" onclick="runPopStepAction('COMPLETE_STEP', ${st.stepNo})" class="btn-primary h-7 px-2.5 rounded">공정완료</button>
      </div>` : ''}
    </div>`).join('')}
  </div>`;
}

async function scanPopWorkOrder(): Promise<void> {
  const code = (document.getElementById('pop-scan-input') as HTMLInputElement | null)?.value.trim() || '';
  if (!code) {
    showToast('작업지시 번호 또는 POP 바코드를 입력하세요');
    return;
  }
  try {
    const res = await apiPost<any>('/api/production/pop/action', { action: 'SCAN_WO', barcode: code });
    renderPopTerminalState(res);
  } catch (err: any) {
    showToast(err?.message || 'POP 작업지시 조회 실패');
  }
}

async function runPopStepAction(action: string, stepNo: number): Promise<void> {
  const code = activePopWoNo || (document.getElementById('pop-scan-input') as HTMLInputElement | null)?.value.trim() || '';
  const qtyGood = Number((document.getElementById('pop-qty-good') as HTMLInputElement | null)?.value || 1);
  const qtyScrap = Number((document.getElementById('pop-qty-scrap') as HTMLInputElement | null)?.value || 0);
  try {
    const res = await apiPost<any>('/api/production/pop/action', {
      action,
      woNo: code,
      stepNo,
      qtyGood: action === 'REPORT_QTY' || action === 'COMPLETE_STEP' ? qtyGood : 0,
      qtyScrap: action === 'REPORT_QTY' || action === 'COMPLETE_STEP' ? qtyScrap : 0,
      runHours: action === 'REPORT_QTY' || action === 'COMPLETE_STEP' ? 0.5 : 0,
    });
    renderPopTerminalState(res);
    showToast(`POP 공정 ${stepNo} (${action}) 처리 완료`);
    await loadProductionOverview();
  } catch (err: any) {
    showToast(err?.message || 'POP 공정 처리 실패');
  }
}

let finHubCache: any = null;

async function loadFinanceConnectorHub(): Promise<void> {
  if (!isCurrentUserAdmin && !hasPerm('ledger_view')) return;
  try {
    finHubCache = await apiGet<any>('/api/finance/connectors');
    const grid = document.getElementById('settings-fin-connectors-grid');
    if (grid && isCurrentUserAdmin) {
      const list: any[] = finHubCache.connectors || [];
      grid.innerHTML = list
        .map(
          (c) => `<div class="p-3.5 rounded-xl bg-[var(--content)] border border-[var(--border)] space-y-2">
            <div class="flex items-center justify-between gap-2">
              <div class="font-semibold">${escHtml(c.displayName)}</div>
              <span class="px-2 py-0.5 rounded text-[11px] font-medium bg-[var(--card)] border border-[var(--border)] ${c.isConfigured ? 'text-[var(--success)]' : 'text-[var(--warning)]'}">${escHtml(c.mode)} · ${c.enabled ? '활성' : '수동대기'}</span>
            </div>
            <div class="text-[11px] text-[var(--muted-foreground)]">${escHtml(c.manualFallbackGuide)}</div>
            <div class="grid grid-cols-2 gap-1.5">
              <select id="fin-mode-${escHtml(c.providerCode)}" class="px-2 py-1 rounded bg-[var(--card)] border border-[var(--border)]">
                <option value="MANUAL_ONLY" ${c.mode === 'MANUAL_ONLY' ? 'selected' : ''}>MANUAL_ONLY (수동/CSV 병행)</option>
                <option value="SANDBOX" ${c.mode === 'SANDBOX' ? 'selected' : ''}>SANDBOX (테스트 연동)</option>
                <option value="LIVE" ${c.mode === 'LIVE' ? 'selected' : ''}>LIVE (실운영 API)</option>
              </select>
              <input id="fin-client-${escHtml(c.providerCode)}" type="text" value="${escHtml(c.clientId || '')}" placeholder="Client ID / 기관코드" class="px-2 py-1 rounded bg-[var(--card)] border border-[var(--border)]" />
              <input id="fin-url-${escHtml(c.providerCode)}" type="url" value="${escHtml(c.endpointUrl || '')}" placeholder="API URL (LIVE 시)" class="px-2 py-1 rounded bg-[var(--card)] border border-[var(--border)]" />
              <input id="fin-secret-${escHtml(c.providerCode)}" type="password" placeholder="${c.hasSecret ? escHtml(c.secretMasked) : '인증키 (변경 시 입력)'}" class="px-2 py-1 rounded bg-[var(--card)] border border-[var(--border)]" />
            </div>
            <div class="flex flex-wrap items-center justify-between gap-1.5 pt-1">
              <span class="text-[11px] text-[var(--muted-foreground)]">${escHtml(c.lastSyncMessage || '')}</span>
              <div class="flex gap-1">
                <button type="button" onclick="saveFinanceConnector('${escHtml(c.providerCode)}')" class="btn-primary h-7 px-2.5 rounded">저장</button>
                <button type="button" onclick="testFinanceConnector('${escHtml(c.providerCode)}')" class="btn-secondary h-7 px-2.5 rounded">테스트</button>
                <button type="button" onclick="syncFinanceConnector('${escHtml(c.providerCode)}')" class="btn-secondary h-7 px-2.5 rounded">수집</button>
              </div>
            </div>
          </div>`
        )
        .join('');
    }
  } catch {
    // Non-admin or hidden settings
  }
}

async function saveFinanceConnector(code: string): Promise<void> {
  const mode = (document.getElementById(`fin-mode-${code}`) as HTMLSelectElement | null)?.value || 'MANUAL_ONLY';
  const clientId = (document.getElementById(`fin-client-${code}`) as HTMLInputElement | null)?.value.trim() || '';
  const endpointUrl = (document.getElementById(`fin-url-${code}`) as HTMLInputElement | null)?.value.trim() || '';
  const secret = (document.getElementById(`fin-secret-${code}`) as HTMLInputElement | null)?.value.trim() || '';
  try {
    await apiPut(`/api/finance/connectors/${encodeURIComponent(code)}`, {
      mode,
      enabled: mode !== 'MANUAL_ONLY',
      clientId,
      endpointUrl,
      ...(secret ? { secret } : {}),
    });
    showToast(`${code} 연계 설정이 암호화 저장되었습니다`);
    await loadFinanceConnectorHub();
  } catch (err: any) {
    showToast(err?.message || '연계 설정 저장 실패');
  }
}

async function testFinanceConnector(code: string): Promise<void> {
  try {
    const res = await apiPost<any>(`/api/finance/connectors/${encodeURIComponent(code)}/test`, {});
    showToast(`${code}: ${res.status} — ${res.message}`);
    await loadFinanceConnectorHub();
  } catch (err: any) {
    showToast(err?.message || '연결 테스트 실패');
  }
}

async function syncFinanceConnector(code: string): Promise<void> {
  try {
    const res = await apiPost<any>(`/api/finance/connectors/${encodeURIComponent(code)}/sync`, {});
    showToast(res.message || `수집 완료 (${res.importedCount || 0}건)`);
    await loadFinanceConnectorHub();
    if (res.importedCount > 0) await loadAuthenticatedAppDataRefreshLedger();
  } catch (err: any) {
    showToast(err?.message || '외부 거래 수집 실패');
  }
}

function closeFinHubModal(): void {
  const m = document.getElementById('fin-hub-modal');
  if (m) {
    m.classList.add('hidden');
    m.classList.remove('flex');
  }
}

async function openFinHubModal(tab: 'ETAX' | 'BATCH'): Promise<void> {
  const m = document.getElementById('fin-hub-modal');
  const body = document.getElementById('fin-hub-modal-body');
  const title = document.getElementById('fin-hub-modal-title');
  if (!m || !body || !title) return;
  title.textContent = tab === 'ETAX' ? '전자세금계산서 발행 (Popbill/홈택스 API 또는 수동 병행)' : '대금 대량 이체 배치 (펌뱅킹/CMS 또는 은행 CSV 내보내기)';
  m.classList.remove('hidden');
  m.classList.add('flex');
  try {
    finHubCache = await apiGet<any>('/api/finance/connectors');
  } catch {
    finHubCache = { etaxInvoices: [], paymentBatches: [] };
  }
  if (tab === 'ETAX') {
    const invs: any[] = finHubCache.etaxInvoices || [];
    body.innerHTML = `<div class="p-3.5 rounded-xl bg-[var(--content)] border border-[var(--border)] grid grid-cols-2 sm:grid-cols-6 gap-2 items-end">
      <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">구분</span><select id="etax-dir" class="w-full px-2 py-1.5 rounded bg-[var(--card)] border border-[var(--border)]"><option value="SALES">매출발행</option><option value="PURCHASE">매입역발행</option></select></label>
      <label class="sm:col-span-2 space-y-1"><span class="text-[var(--muted-foreground)] block">거래처명</span><input id="etax-partner" type="text" placeholder="(주)한빛솔루션" class="w-full px-2 py-1.5 rounded bg-[var(--card)] border border-[var(--border)]" /></label>
      <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">공급가액</span><input id="etax-supply" type="number" min="1" value="1000000" class="w-full px-2 py-1.5 rounded bg-[var(--card)] border border-[var(--border)] text-right tabular-nums" /></label>
      <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">적요</span><input id="etax-note" type="text" placeholder="제품 납품 정산" class="w-full px-2 py-1.5 rounded bg-[var(--card)] border border-[var(--border)]" /></label>
      <button type="button" onclick="submitEtaxInvoice()" class="btn-primary h-8 px-3 rounded font-medium">발행·원장반영</button>
    </div>
    <div class="rounded-lg border border-[var(--card-border)] overflow-x-auto">
      <table class="w-full text-left border-collapse">
        <thead class="bg-[var(--content)] text-[var(--muted-foreground)]"><tr><th class="py-2 px-3">번호·일자</th><th class="py-2 px-3">거래처</th><th class="py-2 px-3 text-right">합계(세액포함)</th><th class="py-2 px-3">전송방식·상태</th><th class="py-2 px-3 text-right">관리</th></tr></thead>
        <tbody class="divide-y divide-[var(--card-border)]">${invs.length === 0 ? '<tr><td colspan="5" class="py-4 text-center text-[var(--muted-foreground)]">발행 내역이 없습니다.</td></tr>' : invs.map((i) => `<tr>
          <td class="py-2 px-3 font-mono">${escHtml(i.invoiceNo)} <span class="text-[var(--muted-foreground)]">${escHtml(i.issueDate)}</span></td>
          <td class="py-2 px-3">${escHtml(i.partnerName)}</td>
          <td class="py-2 px-3 text-right tabular-nums">${fmt(i.totalAmt)}원</td>
          <td class="py-2 px-3">${escHtml(i.transmitMode)} · <strong>${escHtml(i.state)}</strong></td>
          <td class="py-2 px-3 text-right">${i.state !== 'CANCELLED' ? `<button type="button" onclick="cancelEtaxInvoice('${escHtml(i.id)}')" class="btn-secondary h-6 px-2 rounded text-[var(--error)]">취소</button>` : '-'}</td>
        </tr>`).join('')}</tbody>
      </table>
    </div>`;
  } else {
    const batches: any[] = finHubCache.paymentBatches || [];
    body.innerHTML = `<div class="p-3.5 rounded-xl bg-[var(--content)] border border-[var(--border)] grid grid-cols-2 sm:grid-cols-5 gap-2 items-end">
      <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">수취인/거래처</span><input id="payb-holder" type="text" placeholder="(주)반도체파트너" class="w-full px-2 py-1.5 rounded bg-[var(--card)] border border-[var(--border)]" /></label>
      <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">은행코드</span><input id="payb-bank" type="text" value="004" class="w-full px-2 py-1.5 rounded bg-[var(--card)] border border-[var(--border)]" /></label>
      <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">계좌번호</span><input id="payb-acct" type="text" placeholder="123-456-7890" class="w-full px-2 py-1.5 rounded bg-[var(--card)] border border-[var(--border)]" /></label>
      <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">이체금액</span><input id="payb-amt" type="number" min="1" value="500000" class="w-full px-2 py-1.5 rounded bg-[var(--card)] border border-[var(--border)] text-right tabular-nums" /></label>
      <button type="button" onclick="createPaymentBatchNow()" class="btn-primary h-8 px-3 rounded font-medium">이체 배치 생성</button>
    </div>
    <div class="rounded-lg border border-[var(--card-border)] overflow-x-auto">
      <table class="w-full text-left border-collapse">
        <thead class="bg-[var(--content)] text-[var(--muted-foreground)]"><tr><th class="py-2 px-3">배치번호·일자</th><th class="py-2 px-3 text-right">건수 / 합계</th><th class="py-2 px-3">채널 · 상태</th><th class="py-2 px-3 text-right">실행 / 은행CSV</th></tr></thead>
        <tbody class="divide-y divide-[var(--card-border)]">${batches.length === 0 ? '<tr><td colspan="4" class="py-4 text-center text-[var(--muted-foreground)]">생성된 이체 배치가 없습니다.</td></tr>' : batches.map((b) => `<tr>
          <td class="py-2 px-3 font-mono">${escHtml(b.batchNo)} (${escHtml(b.transferDate)})</td>
          <td class="py-2 px-3 text-right tabular-nums">${b.totalCount}건 · ${fmt(b.totalAmt)}원</td>
          <td class="py-2 px-3">${escHtml(b.channel)} · <strong>${escHtml(b.state)}</strong></td>
          <td class="py-2 px-3 text-right space-x-1"><button type="button" onclick="processPaymentBatchNow('${escHtml(b.id)}','EXPORT_CSV')" class="btn-secondary h-7 px-2 rounded">은행CSV</button><button type="button" onclick="processPaymentBatchNow('${escHtml(b.id)}','EXECUTE_CMS')" class="btn-primary h-7 px-2 rounded">CMS실행</button></td>
        </tr>`).join('')}</tbody>
      </table>
    </div>`;
  }
}

async function submitEtaxInvoice(): Promise<void> {
  try {
    const res = await apiPost<any>('/api/finance/etax-invoices', {
      direction: (document.getElementById('etax-dir') as HTMLSelectElement | null)?.value || 'SALES',
      partnerName: (document.getElementById('etax-partner') as HTMLInputElement | null)?.value.trim(),
      supplyAmt: Number((document.getElementById('etax-supply') as HTMLInputElement | null)?.value || 0),
      note: (document.getElementById('etax-note') as HTMLInputElement | null)?.value.trim(),
    });
    showToast(`전자세금계산서 ${res.invoice?.invoiceNo} 발행 (${res.invoice?.state})`);
    await openFinHubModal('ETAX');
    await loadAuthenticatedAppDataRefreshLedger();
  } catch (err: any) {
    showToast(err?.message || '전자세금계산서 발행 실패');
  }
}

async function cancelEtaxInvoice(id: string): Promise<void> {
  try {
    await apiPost(`/api/finance/etax-invoices/${encodeURIComponent(id)}/cancel`, {});
    showToast('전자세금계산서 취소 및 수정분개 반영 완료');
    await openFinHubModal('ETAX');
    await loadAuthenticatedAppDataRefreshLedger();
  } catch (err: any) {
    showToast(err?.message || '세금계산서 취소 실패');
  }
}

async function createPaymentBatchNow(): Promise<void> {
  try {
    const holderName = (document.getElementById('payb-holder') as HTMLInputElement | null)?.value.trim() || '거래처';
    const bankCode = (document.getElementById('payb-bank') as HTMLInputElement | null)?.value.trim() || '004';
    const accountNo = (document.getElementById('payb-acct') as HTMLInputElement | null)?.value.trim() || '';
    const amount = Number((document.getElementById('payb-amt') as HTMLInputElement | null)?.value || 0);
    await apiPost('/api/finance/payment-batches', { items: [{ holderName, bankCode, accountNo, amount }] });
    showToast('대량 이체 배치 생성 완료');
    await openFinHubModal('BATCH');
  } catch (err: any) {
    showToast(err?.message || '이체 배치 생성 실패');
  }
}

async function processPaymentBatchNow(batchId: string, action: 'EXPORT_CSV' | 'EXECUTE_CMS'): Promise<void> {
  try {
    const res = await apiPost<any>(`/api/finance/payment-batches/${encodeURIComponent(batchId)}/process`, { action });
    if (action === 'EXPORT_CSV' && res.csvText) {
      const blob = new Blob([res.csvText], { type: 'text/csv;charset=utf-8;' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${res.batch?.batchNo || 'payment-batch'}.csv`;
      a.click();
      URL.revokeObjectURL(url);
      showToast('은행 대량이체 CSV 저장 완료');
    } else {
      showToast(`CMS 실행 완료: ${res.batch?.state}`);
    }
    await openFinHubModal('BATCH');
  } catch (err: any) {
    showToast(err?.message || '이체 배치 처리 실패');
  }
}

function closeConsolidationModal(): void {
  const m = document.getElementById('consolidation-modal');
  if (m) {
    m.classList.add('hidden');
    m.classList.remove('flex');
  }
}

async function openConsolidationModal(): Promise<void> {
  const m = document.getElementById('consolidation-modal');
  const body = document.getElementById('consolidation-modal-body');
  if (!m || !body) return;
  m.classList.remove('hidden');
  m.classList.add('flex');
  try {
    const yr = dashYear || '2026';
    const [entRes, elimRes] = await Promise.all([
      apiGet<any>('/api/finance/entities'),
      apiGet<any>(`/api/finance/eliminations?year=${encodeURIComponent(yr)}`),
    ]);
    const entities: any[] = entRes.entities || [];
    const elims: any[] = elimRes.eliminations || [];
    body.innerHTML = `<div class="p-3.5 rounded-xl bg-[var(--content)] border border-[var(--border)] space-y-2.5">
      <div class="font-semibold">연결 실체 (모기업·종속법인) 등록 — 종속법인이 없으면 중소기업 단일 별도 결산 모드로 유지됩니다.</div>
      ${isCurrentUserAdmin ? `<div class="grid grid-cols-2 sm:grid-cols-6 gap-2 items-end">
        <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">법인코드</span><input id="con-code" type="text" placeholder="SUB-JP" class="w-full px-2 py-1.5 rounded bg-[var(--card)] border border-[var(--border)] uppercase" /></label>
        <label class="sm:col-span-2 space-y-1"><span class="text-[var(--muted-foreground)] block">법인명</span><input id="con-name" type="text" placeholder="아인엑스 자회사" class="w-full px-2 py-1.5 rounded bg-[var(--card)] border border-[var(--border)]" /></label>
        <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">지분율(%)</span><input id="con-own" type="number" min="0" max="100" value="80" class="w-full px-2 py-1.5 rounded bg-[var(--card)] border border-[var(--border)] text-right tabular-nums" /></label>
        <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">환율</span><input id="con-fx" type="number" min="0.01" step="any" value="1" class="w-full px-2 py-1.5 rounded bg-[var(--card)] border border-[var(--border)] text-right tabular-nums" /></label>
        <button type="button" onclick="saveLegalEntity()" class="btn-primary h-8 px-3 rounded font-medium">법인 저장</button>
      </div>` : ''}
      <div class="flex flex-wrap gap-2">${entities.map((e) => `<div class="px-2.5 py-1.5 rounded-lg bg-[var(--card)] border border-[var(--border)] flex items-center gap-2">
        <span class="font-mono font-semibold">${escHtml(e.entityCode)}</span> <span>${escHtml(e.name)}</span> <span class="text-[var(--muted-foreground)]">(${escHtml(e.entityRole)} · 지분 ${e.ownershipPct}%)</span>
        ${isCurrentUserAdmin && e.entityCode !== 'HQ' ? `<button type="button" onclick="deleteLegalEntity('${escHtml(e.entityCode)}')" class="text-[var(--error)]">✕</button>` : ''}
      </div>`).join('')}</div>
    </div>

    <div class="p-3.5 rounded-xl bg-[var(--content)] border border-[var(--border)] space-y-2.5">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <div class="font-semibold">내부거래 제거 분개 (${escHtml(yr)}년)</div>
        <button type="button" onclick="autoDetectEliminations()" class="btn-secondary h-7 px-2.5 rounded font-medium">원장 내부거래 자동 탐지</button>
      </div>
      <div class="grid grid-cols-2 sm:grid-cols-6 gap-2 items-end">
        <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">유형</span><select id="elm-type" class="w-full px-2 py-1.5 rounded bg-[var(--card)] border border-[var(--border)]"><option value="IC_REVENUE_COGS">내부매출·원가</option><option value="IC_AR_AP">내부채권·채무</option><option value="UNREALIZED_PROFIT">미실현손익</option><option value="INVESTMENT_EQUITY">투자·자본상계</option></select></label>
        <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">공급법인</span><input id="elm-from" type="text" value="HQ" class="w-full px-2 py-1.5 rounded bg-[var(--card)] border border-[var(--border)] uppercase" /></label>
        <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">매입법인</span><input id="elm-to" type="text" placeholder="SUB-JP" class="w-full px-2 py-1.5 rounded bg-[var(--card)] border border-[var(--border)] uppercase" /></label>
        <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">제거금액(원)</span><input id="elm-amt" type="number" min="1" value="10000000" class="w-full px-2 py-1.5 rounded bg-[var(--card)] border border-[var(--border)] text-right tabular-nums" /></label>
        <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">적요</span><input id="elm-desc" type="text" placeholder="내부거래 상계" class="w-full px-2 py-1.5 rounded bg-[var(--card)] border border-[var(--border)]" /></label>
        <button type="button" onclick="createEliminationNow()" class="btn-primary h-8 px-3 rounded font-medium">제거분개 추가</button>
      </div>
      <div class="rounded-lg border border-[var(--card-border)] overflow-x-auto bg-[var(--card)]">
        <table class="w-full text-left border-collapse">
          <thead class="bg-[var(--content)] text-[var(--muted-foreground)]"><tr><th class="py-1.5 px-3">번호</th><th class="py-1.5 px-3">유형</th><th class="py-1.5 px-3">거래법인</th><th class="py-1.5 px-3 text-right">금액</th><th class="py-1.5 px-3">내용</th><th class="py-1.5 px-3 text-right">삭제</th></tr></thead>
          <tbody class="divide-y divide-[var(--card-border)]">${elims.length === 0 ? '<tr><td colspan="6" class="py-4 text-center text-[var(--muted-foreground)]">등록된 연결 제거 분개가 없습니다.</td></tr>' : elims.map((el) => `<tr>
            <td class="py-1.5 px-3 font-mono">${escHtml(el.elimNo)}</td>
            <td class="py-1.5 px-3">${escHtml(el.elimType)}</td>
            <td class="py-1.5 px-3 font-mono">${escHtml(el.fromEntityCode)} → ${escHtml(el.toEntityCode)}</td>
            <td class="py-1.5 px-3 text-right tabular-nums">${fmt(el.amountKrw)}원</td>
            <td class="py-1.5 px-3">${escHtml(el.description)}</td>
            <td class="py-1.5 px-3 text-right"><button type="button" onclick="deleteEliminationNow('${escHtml(el.id)}')" class="text-[var(--error)]">삭제</button></td>
          </tr>`).join('')}</tbody>
        </table>
      </div>
    </div>`;
  } catch (err: any) {
    body.innerHTML = `<div class="text-[var(--error)]">${escHtml(err?.message || '연결 결산 정보를 불러오지 못했습니다')}</div>`;
  }
}

async function saveLegalEntity(): Promise<void> {
  try {
    await apiPost('/api/finance/entities', {
      entityCode: (document.getElementById('con-code') as HTMLInputElement | null)?.value.trim().toUpperCase(),
      name: (document.getElementById('con-name') as HTMLInputElement | null)?.value.trim(),
      entityRole: 'SUBSIDIARY',
      ownershipPct: Number((document.getElementById('con-own') as HTMLInputElement | null)?.value || 100),
      fxRateToKrw: Number((document.getElementById('con-fx') as HTMLInputElement | null)?.value || 1),
    });
    showToast('종속법인 등록/수정 완료');
    await openConsolidationModal();
    await refreshConsolidationBanner();
  } catch (err: any) {
    showToast(err?.message || '법인 저장 실패');
  }
}

async function deleteLegalEntity(code: string): Promise<void> {
  try {
    await apiDelete(`/api/finance/entities/${encodeURIComponent(code)}`);
    showToast(`법인 ${code} 비활성화 완료`);
    await openConsolidationModal();
    await refreshConsolidationBanner();
  } catch (err: any) {
    showToast(err?.message || '법인 삭제 실패');
  }
}

async function autoDetectEliminations(): Promise<void> {
  try {
    const res = await apiPost<any>('/api/finance/eliminations/auto-detect', { year: dashYear || '2026' });
    showToast(`내부거래 자동 탐지: ${res.createdCount || 0}건 생성`);
    await openConsolidationModal();
    await refreshConsolidationBanner();
  } catch (err: any) {
    showToast(err?.message || '내부거래 자동 탐지 실패');
  }
}

async function createEliminationNow(): Promise<void> {
  try {
    await apiPost('/api/finance/eliminations', {
      periodYm: dashYear || '2026',
      elimType: (document.getElementById('elm-type') as HTMLSelectElement | null)?.value || 'IC_REVENUE_COGS',
      fromEntityCode: (document.getElementById('elm-from') as HTMLInputElement | null)?.value.trim().toUpperCase(),
      toEntityCode: (document.getElementById('elm-to') as HTMLInputElement | null)?.value.trim().toUpperCase(),
      amountKrw: Number((document.getElementById('elm-amt') as HTMLInputElement | null)?.value || 0),
      description: (document.getElementById('elm-desc') as HTMLInputElement | null)?.value.trim(),
    });
    showToast('연결 제거 분개 등록 완료');
    await openConsolidationModal();
    await refreshConsolidationBanner();
  } catch (err: any) {
    showToast(err?.message || '제거 분개 등록 실패');
  }
}

async function deleteEliminationNow(elimId: string): Promise<void> {
  try {
    await apiDelete(`/api/finance/eliminations/${encodeURIComponent(elimId)}`);
    await openConsolidationModal();
    await refreshConsolidationBanner();
  } catch (err: any) {
    showToast(err?.message || '제거 분개 삭제 실패');
  }
}

// ==================== Sprint 7-1 & 7-2: 동적 직무 역할 · 조직도 · 인사카드 · 발령 · 증명서 ====================
function setHrSubTab(sub: 'ORG' | 'PROFILE' | 'ATTEND' | 'RETIRE' | 'TALENT'): void {
  (['ORG', 'PROFILE', 'ATTEND', 'RETIRE', 'TALENT'] as const).forEach((k) => {
    document.getElementById(`hr-sub-${k}`)?.classList.toggle('hidden', k !== sub);
    const btn = document.getElementById(`btn-hr-sub-${k}`);
    if (btn) {
      btn.className =
        k === sub
          ? 'px-3 py-1.5 rounded-lg text-[11px] font-semibold bg-[var(--primary)] text-[var(--primary-foreground)]'
          : 'px-3 py-1.5 rounded-lg text-[11px] font-medium bg-[var(--content)] text-[var(--muted-foreground)] border border-[var(--card-border)]';
    }
  });
  if (sub === 'PROFILE') {
    void loadHrAppointmentsAndDocs();
  }
  if (sub === 'ATTEND') {
    void loadHrTime52h();
  }
  if (sub === 'RETIRE') {
    void loadHrRetirement();
  }
  if (sub === 'TALENT') {
    void loadHrTalent();
  }
}

// ==================== 그래픽 조직도 (드래그 배치 · 리더 · 보고라인) ====================
let cachedHrRoles: any[] = [];
let orgChartZoom = 1;
let orgDragPayload = '';
let orgCanEdit = false;
const ORG_LEADER_ROLES = new Set(['ROLE_DIV_HEAD', 'ROLE_TEAM_LEAD', 'ROLE_PART_LEAD']);
const ORG_TOP_ROLES = new Set(['ROLE_CEO', 'ROLE_EXEC', 'ROLE_CFO']);

function orgRoleOf(emp: any): any {
  return cachedHrRoles.find((r) => r.id === emp?.roleId) || null;
}

function orgIsCeo(emp: any): boolean {
  const r = orgRoleOf(emp);
  return r?.roleCode === 'ROLE_CEO' || /대표/.test(String(emp?.employmentType || ''));
}

function orgDeptDepth(deptId: string): number {
  let depth = 0;
  let cur = cachedHrDepartments.find((d) => d.id === deptId);
  const seen = new Set<string>();
  while (cur && cur.parentId && !seen.has(cur.id)) {
    seen.add(cur.id);
    depth += 1;
    cur = cachedHrDepartments.find((d) => d.id === cur.parentId);
  }
  return depth;
}

function orgChipHtml(emp: any, isLeader: boolean): string {
  const role = orgRoleOf(emp);
  const drag = orgCanEdit ? `draggable="true" ondragstart="orgDragStart(event, 'emp', '${escHtml(emp.empId)}')"` : 'draggable="false"';
  return `<button type="button" class="org-chip" ${drag} onclick="openOrgEmpMenu(event, '${escHtml(emp.empId)}')" title="${escHtml(`${emp.name} · ${role?.name || emp.roleName || ''}${emp.jobGrade ? ' · ' + emp.jobGrade : ''}`)}">
    <span class="truncate font-medium">${isLeader ? '★ ' : ''}${escHtml(emp.name)}</span>
    <span class="shrink-0 text-[10px] text-[var(--muted-foreground)] truncate max-w-[78px]">${escHtml(role?.name || emp.roleName || '')}</span>
  </button>`;
}

function orgDeptNodeHtml(node: any, depth: number, membersByDept: Record<string, any[]>): string {
  const members = membersByDept[node.id] || [];
  const leader = members.find((m) => m.empId === node.managerEmpId) || cachedHrEmployees.find((m) => m.empId === node.managerEmpId);
  const others = members.filter((m) => m.empId !== node.managerEmpId);
  const dragAttrs = orgCanEdit
    ? `draggable="true" ondragstart="orgDragStart(event, 'dept', '${escHtml(node.id)}')" ondragend="orgDragEnd(event)"`
    : '';
  const dropAttrs = orgCanEdit ? `ondragover="orgDragOver(event)" ondragleave="orgDragLeave(event)" ondrop="orgDrop(event, 'dept', '${escHtml(node.id)}')"` : '';
  const leaderDrop = orgCanEdit ? `ondragover="orgDragOver(event)" ondragleave="orgDragLeave(event)" ondrop="orgDrop(event, 'leader', '${escHtml(node.id)}')"` : '';
  const actions = orgCanEdit
    ? `<div class="org-node-actions">
        <button type="button" onclick="orgAddDepartment('${escHtml(node.id)}')">+ 하위</button>
        <button type="button" onclick="openOrgAddMember(event, '${escHtml(node.id)}')">+ 인원</button>
        <button type="button" onclick="openOrgDeptMenu(event, '${escHtml(node.id)}')">이동·이름</button>
        <button type="button" onclick="deleteHrDepartmentRow('${escHtml(node.id)}')">삭제</button>
      </div>`
    : '';
  const kids = Array.isArray(node.children) && node.children.length ? `<ul>${node.children.map((c: any) => `<li>${orgDeptNodeHtml(c, depth + 1, membersByDept)}</li>`).join('')}</ul>` : '';
  const linkHandle = orgCanEdit
    ? `<span class="org-link-handle" draggable="true" title="연결점을 다른 부서로 끌어다 놓으면 그 부서의 하위로 연결됩니다" ondragstart="orgDragStart(event, 'dept', '${escHtml(node.id)}')" ondragend="orgDragEnd(event)"></span>`
    : '';
  return `<div class="org-node" data-org-dept="${escHtml(node.id)}" ${dragAttrs} ${dropAttrs}>${linkHandle}
      <div class="org-node-head org-depth-${Math.min(depth, 1)}" onclick="${orgCanEdit ? `editHrDepartment('${escHtml(node.id)}')` : ''}" title="${orgCanEdit ? '눌러서 아래 부서 수정 양식에 불러오기' : ''}">
        <div class="flex items-center justify-between gap-1"><span class="font-semibold truncate">${escHtml(node.name)}</span><span class="text-[10px] tabular-nums text-[var(--muted-foreground)]">${members.length}명</span></div>
        <div class="font-mono text-[9px] text-[var(--muted-foreground)] truncate">${escHtml(node.deptCode)}${node.costCenterCode ? ' · ' + escHtml(node.costCenterCode) : ''}</div>
      </div>
      <div class="org-leader" ${leaderDrop}>${
        leader
          ? orgChipHtml(leader, true)
          : `<span class="text-[10px] text-[var(--muted-foreground)]">${orgCanEdit ? '리더: 인원을 여기에 놓으세요' : '리더 미지정'}</span>`
      }</div>
      <div class="org-members">${others.length ? others.map((m) => orgChipHtml(m, false)).join('') : `<span class="text-[10px] text-[var(--muted-foreground)] px-1">구성원 없음</span>`}</div>
      ${actions}
    </div>${kids}`;
}

function renderHrOrgChart(canAdmin: boolean): void {
  const host = document.getElementById('hr-orgchart');
  if (!host) return;
  orgCanEdit = canAdmin;
  ['btn-org-add-root', 'btn-org-add-emp'].forEach((id) => document.getElementById(id)?.classList.toggle('hidden', !canAdmin));
  const hint = document.getElementById('hr-orgchart-hint');
  if (hint && !canAdmin) hint.textContent = '조직 구성은 HR 관리자만 바꿀 수 있습니다. 인원을 누르면 인사카드를 봅니다.';
  const active = cachedHrEmployees.filter((e) => String(e.status || 'ACTIVE') !== 'RESIGNED');
  const deptIds = new Set(cachedHrDepartments.map((d) => d.id));
  const membersByDept: Record<string, any[]> = {};
  active.forEach((e) => {
    if (e.deptId && deptIds.has(e.deptId)) (membersByDept[e.deptId] = membersByDept[e.deptId] || []).push(e);
  });
  const ceos = active.filter((e) => orgIsCeo(e));
  const rootDrop = canAdmin ? `ondragover="orgDragOver(event)" ondragleave="orgDragLeave(event)" ondrop="orgDrop(event, 'root', '')"` : '';
  const roots = cachedHrTree || [];
  host.innerHTML = `<div class="org-tree" id="org-tree-inner" style="transform:scale(${orgChartZoom});">
    <ul><li>
      <div class="org-node org-root" ${rootDrop}>
        <div class="org-node-head"><div class="font-semibold">대표이사</div><div class="text-[10px] opacity-90">${ceos.length ? ceos.map((c) => escHtml(c.name)).join(', ') : '미지정'}</div></div>
        <div class="px-2 py-1.5 text-[10px] text-[var(--muted-foreground)] text-center">${canAdmin ? '부서를 여기에 놓으면 최상위로 이동' : `${active.length}명 재직`}</div>
      </div>
      ${roots.length ? `<ul>${roots.map((n: any) => `<li>${orgDeptNodeHtml(n, 0, membersByDept)}</li>`).join('')}</ul>` : ''}
    </li></ul>
  </div>`;
  const tray = document.getElementById('hr-org-tray');
  if (tray) {
    const unassigned = active.filter((e) => !(e.deptId && deptIds.has(e.deptId)) && !orgIsCeo(e));
    tray.classList.toggle('hidden', !canAdmin && unassigned.length === 0);
    tray.innerHTML = `<div class="flex flex-wrap items-center justify-between gap-2 mb-2"><span class="font-semibold">미배정 인원 ${unassigned.length}명</span><span class="text-[10px] text-[var(--muted-foreground)]">${canAdmin ? '부서에서 빼려면 인원을 여기로 끌어다 놓으세요' : ''}</span></div>
      <div class="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-1.5">${unassigned.map((e) => orgChipHtml(e, false)).join('') || '<span class="text-[10px] text-[var(--muted-foreground)]">모든 인원이 부서에 배치되어 있습니다.</span>'}</div>`;
  }
  const z = document.getElementById('org-zoom-label');
  if (z) z.textContent = `${Math.round(orgChartZoom * 100)}%`;
}

function orgZoom(delta: number): void {
  orgChartZoom = delta === 0 ? 1 : Math.min(1.6, Math.max(0.5, Math.round((orgChartZoom + delta) * 10) / 10));
  const inner = document.getElementById('org-tree-inner');
  if (inner) inner.style.transform = `scale(${orgChartZoom})`;
  const z = document.getElementById('org-zoom-label');
  if (z) z.textContent = `${Math.round(orgChartZoom * 100)}%`;
}

// 끌고 있는 부서와 그 하위 부서 (여기로는 연결할 수 없다)
function orgDescendantIds(deptId: string): Set<string> {
  const out = new Set<string>([deptId]);
  let grew = true;
  while (grew) {
    grew = false;
    cachedHrDepartments.forEach((d) => {
      if (d.parentId && out.has(d.parentId) && !out.has(d.id)) {
        out.add(d.id);
        grew = true;
      }
    });
  }
  return out;
}

function orgClearDragMarks(): void {
  document.querySelectorAll('.org-drop-hover, .org-dragging, .org-invalid, .org-linking').forEach((el) =>
    el.classList.remove('org-drop-hover', 'org-dragging', 'org-invalid', 'org-linking'),
  );
  document.getElementById('org-tree-inner')?.classList.remove('org-dragging-dept');
}

function orgDragStart(ev: DragEvent, kind: string, id: string): void {
  ev.stopPropagation();
  orgDragPayload = `${kind}:${id}`;
  ev.dataTransfer?.setData('text/plain', orgDragPayload);
  if (ev.dataTransfer) ev.dataTransfer.effectAllowed = 'move';
  if (kind === 'dept') {
    const src = ev.currentTarget as HTMLElement;
    const node = src.classList.contains('org-node') ? src : (src.closest('.org-node') as HTMLElement | null);
    if (src.classList.contains('org-link-handle')) {
      src.classList.add('org-linking');
      if (node && ev.dataTransfer) ev.dataTransfer.setDragImage(node, node.offsetWidth / 2, 10);
    }
    // 끌어다 놓을 수 없는 자기 자신과 하위 부서는 흐리게 표시
    const blocked = orgDescendantIds(id);
    requestAnimationFrame(() => {
      node?.classList.add('org-dragging');
      document.getElementById('org-tree-inner')?.classList.add('org-dragging-dept');
      document.querySelectorAll<HTMLElement>('#hr-orgchart .org-node[data-org-dept]').forEach((el) => {
        if (blocked.has(el.dataset.orgDept || '') && el !== node) el.classList.add('org-invalid');
      });
    });
  }
}

function orgDragEnd(_ev: DragEvent): void {
  orgClearDragMarks();
  orgDragPayload = '';
}

function orgDropAllowed(el: HTMLElement): boolean {
  const [kind, srcId] = (orgDragPayload || ':').split(':');
  const deptTarget = el.dataset.orgDept || '';
  if (kind === 'dept') {
    if (el.classList.contains('org-root')) return true;
    if (!deptTarget) return false; // 리더 칸·미배정 칸에는 부서를 놓을 수 없다
    return !orgDescendantIds(srcId).has(deptTarget);
  }
  return kind === 'emp' || !orgDragPayload;
}

function orgDragOver(ev: DragEvent): void {
  const el = ev.currentTarget as HTMLElement;
  if (!orgDropAllowed(el)) return; // preventDefault 하지 않으면 놓을 수 없음 표시가 뜬다
  ev.preventDefault();
  ev.stopPropagation();
  if (ev.dataTransfer) ev.dataTransfer.dropEffect = 'move';
  if (!el.classList.contains('org-drop-hover')) {
    document.querySelectorAll('.org-drop-hover').forEach((x) => x !== el && x.classList.remove('org-drop-hover'));
    el.classList.add('org-drop-hover');
  }
}

function orgDragLeave(ev: DragEvent): void {
  const el = ev.currentTarget as HTMLElement;
  const to = ev.relatedTarget as Node | null;
  // 상자 안의 글자·버튼으로 옮겨 갈 때는 강조를 유지한다
  if (to && el.contains(to)) return;
  el.classList.remove('org-drop-hover');
}

async function orgDrop(ev: DragEvent, target: string, id: string): Promise<void> {
  ev.preventDefault();
  ev.stopPropagation();
  const payload = ev.dataTransfer?.getData('text/plain') || orgDragPayload;
  orgClearDragMarks();
  orgDragPayload = '';
  const [kind, srcId] = payload.split(':');
  if (!kind || !srcId) return;
  if (kind === 'emp') {
    if (target === 'dept') await orgAssign({ empId: srcId, deptId: id });
    else if (target === 'leader') await orgMakeLeader(srcId, id);
    else if (target === 'tray') await orgAssign({ empId: srcId, deptId: '' });
  } else if (kind === 'dept') {
    if (target === 'dept' && id !== srcId) await orgMoveDept(srcId, id);
    else if (target === 'root') await orgMoveDept(srcId, '');
  }
}

async function orgAfterChange(msg: string): Promise<void> {
  showToast(msg);
  closeOrgMenu();
  await loadHrOverview();
}

async function orgAssign(payload: any, msg = ''): Promise<void> {
  const emp = cachedHrEmployees.find((e) => e.empId === payload.empId);
  const dept = cachedHrDepartments.find((d) => d.id === payload.deptId);
  try {
    const res = await apiPost<any>('/api/hr/org/assign', payload);
    await orgAfterChange(
      msg ||
        `${emp?.name || payload.empId}: ${payload.deptId === '' ? '미배정으로 이동' : dept ? `'${dept.name}'(으)로 배치` : '변경 완료'}${res.reportingLinesChanged ? ` · 보고라인 ${res.reportingLinesChanged}건 갱신` : ''}`,
    );
  } catch (err: any) {
    showToast(err?.message || '조직 배치 변경 실패');
  }
}

async function orgMakeLeader(empId: string, deptId: string): Promise<void> {
  const emp = cachedHrEmployees.find((e) => e.empId === empId);
  const dept = cachedHrDepartments.find((d) => d.id === deptId);
  if (!emp || !dept) return;
  if (!window.confirm(`${emp.name}님을 '${dept.name}' 리더로 지정합니다. 소속도 이 부서로 바뀌고 구성원의 보고라인이 ${emp.name}님으로 바뀝니다.`)) return;
  const payload: any = { empId, deptId, makeLeader: true };
  const cur = orgRoleOf(emp);
  const wantCode = orgDeptDepth(deptId) === 0 ? 'ROLE_DIV_HEAD' : 'ROLE_TEAM_LEAD';
  const want = cachedHrRoles.find((r) => r.roleCode === wantCode);
  if (want && cur?.id !== want.id && !ORG_TOP_ROLES.has(cur?.roleCode) && !ORG_LEADER_ROLES.has(cur?.roleCode)) {
    if (window.confirm(`직무 역할도 '${cur?.name || '미지정'}'에서 '${want.name}'(으)로 바꿀까요? 연결된 로그인 계정의 권한도 함께 바뀝니다.`)) payload.roleId = want.id;
  }
  await orgAssign(payload, `${emp.name}님을 '${dept.name}' 리더로 지정했습니다${payload.roleId ? ` (역할 ${want?.name})` : ''}.`);
}

async function orgMoveDept(deptId: string, parentId: string): Promise<void> {
  const d = cachedHrDepartments.find((x) => x.id === deptId);
  const p = cachedHrDepartments.find((x) => x.id === parentId);
  if (!d || d.parentId === parentId) return;
  try {
    await apiPut(`/api/hr/departments/${encodeURIComponent(deptId)}`, { parentId });
    await orgAfterChange(
      `'${d.name}'을(를) ${p ? `'${p.name}'의 하위 부서로 연결` : '대표이사 직속 최상위로 이동'}했습니다. ${d.name} 리더는 ${p ? (p.managerName ? p.managerName + '님' : `'${p.name}'의 상위 리더`) : '대표이사'}에게 보고하도록 보고라인을 갱신했습니다.`,
    );
  } catch (err: any) {
    showToast(err?.message || '부서 이동 실패');
  }
}

async function orgAddDepartment(parentId: string): Promise<void> {
  const parent = cachedHrDepartments.find((d) => d.id === parentId);
  const name = window.prompt(parent ? `'${parent.name}' 아래에 만들 부서·팀 이름` : '새 최상위 부서(본부) 이름', '');
  if (!name || !name.trim()) return;
  try {
    await apiPost('/api/hr/departments', { name: name.trim(), parentId });
    await orgAfterChange(`부서 '${name.trim()}'을(를) 만들었습니다.`);
  } catch (err: any) {
    showToast(err?.message || '부서 등록 실패');
  }
}

function orgOpenNewEmployee(): void {
  openEntryModal('employee');
  showToast('등록한 직원은 미배정 인원에 나타납니다. 부서로 끌어다 놓아 배치하세요.');
}

function closeOrgMenu(): void {
  document.getElementById('org-emp-menu')?.remove();
}

function orgShowMenu(ev: Event, html: string): void {
  closeOrgMenu();
  const box = document.createElement('div');
  box.id = 'org-emp-menu';
  box.className = 'p-3 rounded-xl bg-[var(--card)] border border-[var(--border)] shadow-2xl text-xs space-y-2';
  box.innerHTML = html;
  document.body.appendChild(box);
  const anchor = (ev.currentTarget as HTMLElement | null)?.getBoundingClientRect();
  const x = Math.min(window.innerWidth - 272, Math.max(8, (anchor?.left ?? 20)));
  const y = Math.min(window.innerHeight - box.offsetHeight - 8, (anchor?.bottom ?? 40) + 6);
  box.style.left = `${x}px`;
  box.style.top = `${Math.max(8, y)}px`;
  ev.stopPropagation();
}

document.addEventListener('click', (ev) => {
  const m = document.getElementById('org-emp-menu');
  if (m && !m.contains(ev.target as Node)) m.remove();
});

function openOrgEmpMenu(ev: Event, empId: string): void {
  const emp = cachedHrEmployees.find((e) => e.empId === empId);
  if (!emp) return;
  if (!orgCanEdit) {
    openHrProfileModal(empId);
    return;
  }
  const sel = 'w-full h-8 px-2 rounded-lg bg-[var(--content)] border border-[var(--border)]';
  const isLeader = cachedHrDepartments.some((d) => d.managerEmpId === empId);
  const deptOpts = `<option value="">미배정</option>${cachedHrDepartments.map((d) => `<option value="${escHtml(d.id)}" ${d.id === emp.deptId ? 'selected' : ''}>${escHtml(d.name)}</option>`).join('')}`;
  const roleOpts = cachedHrRoles.filter((r) => r.isActive !== false).map((r) => `<option value="${escHtml(r.id)}" ${r.id === emp.roleId ? 'selected' : ''}>${escHtml(r.name)}</option>`).join('');
  orgShowMenu(
    ev,
    `<div class="flex items-center justify-between"><span class="font-semibold">${escHtml(emp.name)} <span class="text-[var(--muted-foreground)] font-normal">${escHtml(emp.empId)}</span></span><button type="button" onclick="closeOrgMenu()" aria-label="닫기">✕</button></div>
    <label class="block space-y-1"><span class="text-[var(--muted-foreground)]">소속 부서</span><div class="flex gap-1"><select id="org-menu-dept" class="${sel}">${deptOpts}</select><button type="button" onclick="orgMenuApply('${escHtml(empId)}', 'dept')" class="btn-primary h-8 px-2 rounded-lg shrink-0">이동</button></div></label>
    <label class="block space-y-1"><span class="text-[var(--muted-foreground)]">직무 역할</span><div class="flex gap-1"><select id="org-menu-role" class="${sel}">${roleOpts}</select><button type="button" onclick="orgMenuApply('${escHtml(empId)}', 'role')" class="btn-primary h-8 px-2 rounded-lg shrink-0">변경</button></div></label>
    <div class="grid grid-cols-2 gap-1.5 pt-1">
      ${emp.deptId ? (isLeader ? `<button type="button" onclick="orgMenuApply('${escHtml(empId)}', 'unlead')" class="btn-secondary h-8 rounded-lg">리더 해제</button>` : `<button type="button" onclick="orgMakeLeader('${escHtml(empId)}', '${escHtml(emp.deptId)}')" class="btn-secondary h-8 rounded-lg">이 부서 리더로</button>`) : ''}
      ${emp.deptId ? `<button type="button" onclick="orgMenuApply('${escHtml(empId)}', 'out')" class="btn-secondary h-8 rounded-lg">부서에서 제외</button>` : ''}
      <button type="button" onclick="closeOrgMenu(); openHrProfileModal('${escHtml(empId)}')" class="btn-secondary h-8 rounded-lg col-span-2">인사카드 열기</button>
    </div>`,
  );
}

async function orgMenuApply(empId: string, what: string): Promise<void> {
  const emp = cachedHrEmployees.find((e) => e.empId === empId);
  if (what === 'dept') {
    const deptId = (document.getElementById('org-menu-dept') as HTMLSelectElement | null)?.value ?? '';
    await orgAssign({ empId, deptId });
  } else if (what === 'role') {
    const roleId = (document.getElementById('org-menu-role') as HTMLSelectElement | null)?.value || '';
    const role = cachedHrRoles.find((r) => r.id === roleId);
    if (!role || role.id === emp?.roleId) return;
    if (!window.confirm(`${emp?.name}님의 직무 역할을 '${role.name}'(으)로 바꿉니다. 연결된 로그인 계정 권한도 함께 바뀝니다.`)) return;
    await orgAssign({ empId, roleId }, `${emp?.name}님의 직무 역할을 '${role.name}'(으)로 바꿨습니다.`);
  } else if (what === 'unlead') {
    await orgAssign({ empId, clearLeader: true }, `${emp?.name}님의 리더 지정을 해제했습니다.`);
  } else if (what === 'out') {
    await orgAssign({ empId, deptId: '' });
  }
}

function openOrgAddMember(ev: Event, deptId: string): void {
  const dept = cachedHrDepartments.find((d) => d.id === deptId);
  // 대표이사는 조직도 맨 위에 따로 표시하므로 부서 배치 대상에서 뺀다 (미배정 인원 수와 맞춘다)
  // 다른 부서에 배치된 인원은 빼고, 부서에서 빠져 미배정인 인원만 보여 준다 (대표이사 제외)
  const deptIdSet = new Set(cachedHrDepartments.map((d) => d.id));
  const pool = cachedHrEmployees.filter(
    (e) => String(e.status || 'ACTIVE') !== 'RESIGNED' && !(e.deptId && deptIdSet.has(e.deptId)) && !orgIsCeo(e),
  );
  const sel = 'w-full h-8 px-2 rounded-lg bg-[var(--content)] border border-[var(--border)]';
  orgShowMenu(
    ev,
    `<div class="flex items-center justify-between"><span class="font-semibold">'${escHtml(dept?.name || '')}'에 인원 추가</span><button type="button" onclick="closeOrgMenu()" aria-label="닫기">✕</button></div>
    <select id="org-add-emp" class="${sel}">${pool.map((e) => `<option value="${escHtml(e.empId)}">${escHtml(e.name)} · 미배정${e.jobGrade ? ' · ' + escHtml(e.jobGrade) : ''}</option>`).join('') || '<option value="">미배정 인원이 없습니다</option>'}</select>
    ${pool.length ? '' : '<div class="text-[10px] text-[var(--muted-foreground)]">다른 부서 인원을 옮기려면 그 인원을 이 부서로 끌어다 놓거나, 신규 등록하세요.</div>'}
    <div class="grid grid-cols-2 gap-1.5">
      <button type="button" onclick="orgAddMemberApply('${escHtml(deptId)}')" class="btn-primary h-8 rounded-lg" ${pool.length ? '' : 'disabled'}>배치</button>
      <button type="button" onclick="closeOrgMenu(); orgOpenNewEmployee()" class="btn-secondary h-8 rounded-lg">신규 등록</button>
    </div>`,
  );
}

async function orgAddMemberApply(deptId: string): Promise<void> {
  const empId = (document.getElementById('org-add-emp') as HTMLSelectElement | null)?.value || '';
  if (empId) await orgAssign({ empId, deptId });
}

function openOrgDeptMenu(ev: Event, deptId: string): void {
  const d = cachedHrDepartments.find((x) => x.id === deptId);
  if (!d) return;
  const blocked = new Set<string>([deptId]);
  let grew = true;
  while (grew) {
    grew = false;
    cachedHrDepartments.forEach((x) => {
      if (blocked.has(x.parentId) && !blocked.has(x.id)) {
        blocked.add(x.id);
        grew = true;
      }
    });
  }
  const sel = 'w-full h-8 px-2 rounded-lg bg-[var(--content)] border border-[var(--border)]';
  orgShowMenu(
    ev,
    `<div class="flex items-center justify-between"><span class="font-semibold">${escHtml(d.name)}</span><button type="button" onclick="closeOrgMenu()" aria-label="닫기">✕</button></div>
    <label class="block space-y-1"><span class="text-[var(--muted-foreground)]">이름</span><div class="flex gap-1"><input id="org-dept-name" class="${sel}" value="${escHtml(d.name)}" /><button type="button" onclick="orgDeptMenuApply('${escHtml(deptId)}', 'name')" class="btn-primary h-8 px-2 rounded-lg shrink-0">저장</button></div></label>
    <label class="block space-y-1"><span class="text-[var(--muted-foreground)]">상위 부서 (보고라인)</span><div class="flex gap-1"><select id="org-dept-parent" class="${sel}"><option value="">최상위 (대표이사 직속)</option>${cachedHrDepartments
      .filter((x) => !blocked.has(x.id))
      .map((x) => `<option value="${escHtml(x.id)}" ${x.id === d.parentId ? 'selected' : ''}>${escHtml(x.name)}</option>`)
      .join('')}</select><button type="button" onclick="orgDeptMenuApply('${escHtml(deptId)}', 'parent')" class="btn-primary h-8 px-2 rounded-lg shrink-0">이동</button></div></label>`,
  );
}

async function orgDeptMenuApply(deptId: string, what: string): Promise<void> {
  if (what === 'parent') {
    await orgMoveDept(deptId, (document.getElementById('org-dept-parent') as HTMLSelectElement | null)?.value || '');
    return;
  }
  const name = ((document.getElementById('org-dept-name') as HTMLInputElement | null)?.value || '').trim();
  if (!name) return;
  try {
    await apiPut(`/api/hr/departments/${encodeURIComponent(deptId)}`, { name });
    await orgAfterChange(`부서 이름을 '${name}'(으)로 바꿨습니다.`);
  } catch (err: any) {
    showToast(err?.message || '부서 이름 변경 실패');
  }
}

function renderHrDeptTreeHtml(nodes: any[], depth = 0, canAdmin = false): string {
  return nodes
    .map((n) => {
      const pad = depth * 14;
      const mgrBadge = n.managerName
        ? `<span class="px-1.5 py-0.5 rounded bg-[var(--primary)]/12 text-[var(--primary)] text-[10px] font-medium">리더: ${escHtml(n.managerName)}</span>`
        : `<span class="text-[10px] text-[var(--muted-foreground)]">리더 미지정</span>`;
      const adminActions = canAdmin
        ? `<div class="table-action-group">
            <button type="button" onclick="editHrDepartment('${escHtml(n.id)}')" class="btn-secondary h-6 px-2 rounded text-[10px]">수정</button>
            <button type="button" onclick="deleteHrDepartmentRow('${escHtml(n.id)}')" class="btn-secondary h-6 px-2 rounded text-[10px] text-[var(--error)]">삭제</button>
          </div>`
        : '';
      const childHtml = Array.isArray(n.children) && n.children.length > 0 ? renderHrDeptTreeHtml(n.children, depth + 1, canAdmin) : '';
      return `<div style="margin-left:${pad}px" class="p-2.5 rounded-lg bg-[var(--content)]/60 border border-[var(--card-border)] flex flex-wrap items-center justify-between gap-2">
        <div class="min-w-0">
          <div class="flex flex-wrap items-center gap-1.5">
            <span class="font-mono text-[10px] text-[var(--muted-foreground)]">${escHtml(n.deptCode)}</span>
            <span class="font-semibold">${depth > 0 ? '↳ ' : ''}${escHtml(n.name)}</span>
            <span class="px-1.5 py-0.5 rounded bg-[var(--card)] border border-[var(--card-border)] text-[10px] tabular-nums">${n.memberCount || 0}명</span>
            ${n.costCenterCode ? `<span class="px-1.5 py-0.5 rounded bg-[var(--card)] text-[10px] font-mono text-[var(--muted-foreground)]">${escHtml(n.costCenterCode)}</span>` : ''}
          </div>
          <div class="mt-0.5">${mgrBadge}</div>
        </div>
        ${adminActions}
      </div>${childHtml}`;
    })
    .join('');
}

async function loadHrOverview(): Promise<void> {
  if (!canAccessTab('hr')) return;
  try {
    const res = await apiGet<any>('/api/hr/overview');
    const canAdmin = hasPerm('hr_admin');
    if (Array.isArray(res.roles)) applyJobRolesCatalog(res.roles);
    cachedHrDepartments = res.departments || [];
    cachedHrTree = res.tree || [];
    cachedHrEmployees = res.employees || [];

    const scopeEl = document.getElementById('hr-scope-badge');
    if (scopeEl) {
      scopeEl.textContent =
        res.scopeMode === 'ADMIN_ALL'
          ? '전사 HR 관리자'
          : res.scopeMode === 'TEAM_SCOPE'
            ? '소속 팀·부서 결재 (MSS)'
            : '본인 셀프서비스 (ESS)';
    }
    document.getElementById('btn-hr-open-roles')?.classList.toggle('hidden', !canAdmin);
    document.getElementById('btn-hr-roles-manage')?.classList.toggle('hidden', !canAdmin);
    document.getElementById('hr-dept-form-card')?.classList.toggle('hidden', !canAdmin);

    const k = res.kpis || {};
    const kpiBox = document.getElementById('hr-v7-kpis');
    if (kpiBox) {
      kpiBox.innerHTML = `
        <div class="p-3 rounded-xl bg-[var(--card)] border border-[var(--border)]"><div class="text-[var(--muted-foreground)]">재직 임직원</div><div class="text-base font-semibold tabular-nums mt-0.5">${k.activeEmployees || 0}명</div></div>
        <div class="p-3 rounded-xl bg-[var(--card)] border border-[var(--border)]"><div class="text-[var(--muted-foreground)]">조직 · 부서 수</div><div class="text-base font-semibold tabular-nums mt-0.5">${k.departmentCount || 0}개</div></div>
        <div class="p-3 rounded-xl bg-[var(--card)] border border-[var(--border)]"><div class="text-[var(--muted-foreground)]">활성 직무 역할</div><div class="text-base font-semibold tabular-nums mt-0.5 text-[var(--primary)]">${k.jobRoleCount || 0}종</div></div>
        <div class="p-3 rounded-xl bg-[var(--card)] border border-[var(--border)]"><div class="text-[var(--muted-foreground)]">내 소속 · 역할</div><div class="text-sm font-semibold mt-0.5 truncate">${escHtml(res.myProfile?.deptName || '미배정')} · ${escHtml(res.myProfile?.role || '-')}</div></div>`;
    }

    const treeEl = document.getElementById('hr-dept-tree');
    if (treeEl) {
      treeEl.innerHTML = cachedHrTree.length
        ? renderHrDeptTreeHtml(cachedHrTree, 0, canAdmin)
        : `<div class="py-4 text-center text-[var(--muted-foreground)]">등록된 부서가 없습니다.</div>`;
    }

    const pSel = document.getElementById('hr-dept-parent') as HTMLSelectElement | null;
    if (pSel) {
      const prev = pSel.value;
      pSel.innerHTML = `<option value="">최상위 본부</option>` + cachedHrDepartments.map((d) => `<option value="${escHtml(d.id)}">${escHtml(d.name)} (${escHtml(d.deptCode)})</option>`).join('');
      if (prev) pSel.value = prev;
    }
    const mSel = document.getElementById('hr-dept-mgr') as HTMLSelectElement | null;
    if (mSel) {
      const prev = mSel.value;
      const mgrPool = employeesSample.length > 0 ? employeesSample : cachedHrEmployees;
      mSel.innerHTML = `<option value="">미지정</option>` + mgrPool.map((e: any) => `<option value="${escHtml(e.id || e.empId)}">${escHtml(e.name)} (${escHtml(e.id || e.empId)})</option>`).join('');
      if (prev) mSel.value = prev;
    }

    const roleBody = document.getElementById('hr-roles-tbody');
    if (roleBody) {
      const roles: any[] = res.roles || [];
      roleBody.innerHTML = roles.length
        ? roles
            .map((r) => {
              const lvlBadge = r.defaultAccessLevel === 'ADMIN'
                ? `<span class="px-1.5 py-0.5 rounded bg-[var(--primary)]/15 text-[var(--primary)] text-[10px] font-semibold">관리자 · T${r.approvalTier}</span>`
                : `<span class="px-1.5 py-0.5 rounded bg-[var(--content)] border border-[var(--card-border)] text-[10px] font-medium">사용자 · T${r.approvalTier}</span>`;
              const permPreview = r.defaultAccessLevel === 'ADMIN'
                ? '전사 전체 권한'
                : `${(r.defaultPermissions || []).length}개 메뉴·기능 프리셋`;
              const acts = canAdmin
                ? `<button type="button" onclick="openJobRolesModal('${escHtml(r.id)}')" class="btn-secondary h-6 px-2 rounded text-[10px]">편집</button>`
                : '-';
              return `<tr class="hover:bg-[var(--content)]/50">
                <td class="p-2.5 whitespace-nowrap"><div class="font-semibold">${escHtml(r.name)} ${r.isSystem ? '<span class="ml-1 px-1 py-0.2 rounded bg-[var(--content)] text-[9px] text-[var(--muted-foreground)]">기본</span>' : ''}</div><div class="font-mono text-[10px] text-[var(--muted-foreground)]">${escHtml(r.roleCode)}</div></td>
                <td class="p-2.5 whitespace-nowrap">${escHtml(r.category)}</td>
                <td class="p-2.5 whitespace-nowrap">${lvlBadge}</td>
                <td class="p-2.5 text-[11px] text-[var(--muted-foreground)]">${escHtml(permPreview)}</td>
                <td class="p-2.5 text-right tabular-nums whitespace-nowrap" title="조직도에 배치된 직원 수 / 이 역할로 로그인하는 계정 수">${r.userCount || 0}명<div class="text-[10px] text-[var(--muted-foreground)]">직원 ${r.employeeCount || 0}명</div></td>
                <td class="p-2.5 text-right whitespace-nowrap"><div class="table-action-group">${acts}</div></td>
              </tr>`;
            })
            .join('')
        : `<tr><td colspan="6" class="py-5 text-center text-[var(--muted-foreground)]">등록된 직무 역할이 없습니다.</td></tr>`;
    }
    cachedHrRoles = res.roles || [];
    renderHrOrgChart(canAdmin);

    const empBody = document.getElementById('hr-emp-summary-tbody');
    if (empBody) {
      empBody.innerHTML = cachedHrEmployees.length
        ? cachedHrEmployees
            .map(
              (e) => `<tr class="hover:bg-[var(--content)]/50">
                <td class="p-2.5 whitespace-nowrap font-medium"><span class="font-mono text-[11px] text-[var(--primary)] mr-1">${escHtml(e.empId)}</span>${escHtml(e.name)}</td>
                <td class="p-2.5 whitespace-nowrap text-[var(--muted-foreground)]">${escHtml(e.email || '-')}</td>
                <td class="p-2.5 whitespace-nowrap">${escHtml(e.deptName || '미배정')}</td>
                <td class="p-2.5 whitespace-nowrap">${escHtml(e.roleName || e.employmentType)}${e.jobGrade ? ` · ${escHtml(e.jobGrade)}` : ''}</td>
                <td class="p-2.5 whitespace-nowrap tabular-nums">${escHtml(e.hireDate || '-')}</td>
                <td class="p-2.5 whitespace-nowrap"><span class="px-1.5 py-0.5 rounded text-[10px] font-semibold ${e.status === 'ACTIVE' ? 'bg-[var(--success)]/15 text-[var(--success)]' : 'bg-[var(--content)] text-[var(--muted-foreground)]'}">${escHtml(e.status)}</span></td>
                <td class="p-2.5 text-right whitespace-nowrap"><div class="table-action-group"><button type="button" onclick="openHrProfileModal('${escHtml(e.empId)}')" class="btn-secondary h-6 px-2 rounded text-[10px]">인사카드</button><button type="button" onclick="quickIssueOwnCert('EMPLOYMENT_CERT','${escHtml(e.empId)}')" class="btn-secondary h-6 px-2 rounded text-[10px]">재직증명</button></div></td>
              </tr>`
            )
            .join('')
        : `<tr><td colspan="7" class="py-6 text-center text-[var(--muted-foreground)]">조회 범위 내 임직원 소속 정보가 없습니다.</td></tr>`;
    }

    document.getElementById('hr-appt-form-card')?.classList.toggle('hidden', !canAdmin);
    populateHrAppointmentAndDocSelectors();
    if (!document.getElementById('hr-sub-PROFILE')?.classList.contains('hidden')) {
      void loadHrAppointmentsAndDocs();
    }
  } catch (err: any) {
    showToast(err?.message || '인사·HR 현황 조회 실패');
  }
}

// ==================== Sprint 7-3: 출퇴근 펀치 · 주 52시간 · 휴가 1차 결재 ====================
let cachedHrTime: any = null;

const HR_RISK_META: Record<string, { label: string; bar: string; badge: string }> = {
  SAFE: { label: '안정', bar: 'bg-[var(--success)]', badge: 'bg-[var(--success)]/15 text-[var(--success)]' },
  CAUTION: { label: '주의', bar: 'bg-[var(--warning)]', badge: 'bg-[var(--warning)]/15 text-[var(--warning)]' },
  WARNING: { label: '경고', bar: 'bg-[var(--warning)]', badge: 'bg-[var(--warning)]/20 text-[var(--warning)] dash-pulse-warn' },
  CRITICAL: { label: '한도 임박', bar: 'bg-[var(--error)]', badge: 'bg-[var(--error)]/15 text-[var(--error)]' },
  VIOLATION: { label: '52시간 초과', bar: 'bg-[var(--error)]', badge: 'bg-[var(--error)]/25 text-[var(--error)] font-bold' },
};

const HR_LEAVE_TYPE_LABEL: Record<string, string> = {
  ANNUAL: '연차',
  HALF_AM: '오전 반차',
  HALF_PM: '오후 반차',
  SICK: '병가',
  SPECIAL: '경조·특별',
};

function localIsoDate(d: Date = new Date()): string {
  const tz = d.getTimezoneOffset() * 60000;
  return new Date(d.getTime() - tz).toISOString().slice(0, 10);
}

function fmtPunchTime(iso: string): string {
  if (!iso) return '-';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '-';
  return d.toLocaleTimeString('ko-KR', { hour: '2-digit', minute: '2-digit' });
}

function hr52hGaugeHtml(totalHours: number, risk: string): string {
  const meta = HR_RISK_META[risk] || HR_RISK_META.SAFE;
  const pct = Math.max(0, Math.min(100, (Number(totalHours || 0) / 52) * 100));
  return `<div class="flex items-center gap-2 min-w-[180px]">
    <div class="relative flex-1 h-2 rounded-full bg-[var(--content)] border border-[var(--card-border)] overflow-hidden">
      <div class="absolute inset-y-0 left-0 ${meta.bar}" style="width:${pct.toFixed(1)}%"></div>
      <div class="absolute inset-y-0 border-l border-[var(--muted-foreground)]/50" style="left:${((40 / 52) * 100).toFixed(1)}%"></div>
    </div>
    <span class="tabular-nums font-semibold whitespace-nowrap">${Number(totalHours || 0).toFixed(1)}h</span>
  </div>`;
}

function initHrTimeFilters(): void {
  const wk = document.getElementById('hr-time-week') as HTMLInputElement | null;
  if (wk && !wk.value) wk.value = localIsoDate();
  const ym = document.getElementById('hr-time-ym') as HTMLInputElement | null;
  if (ym && !ym.value) ym.value = localIsoDate().slice(0, 7);
  ['hr-tlv-start', 'hr-mp-date', 'hr-ot-date'].forEach((id) => {
    const el = document.getElementById(id) as HTMLInputElement | null;
    if (el && !el.value) el.value = localIsoDate();
  });
}

async function loadHrTime52h(): Promise<void> {
  if (!canAccessTab('hr')) return;
  initHrTimeFilters();
  const weekDate = (document.getElementById('hr-time-week') as HTMLInputElement | null)?.value || '';
  const workYm = (document.getElementById('hr-time-ym') as HTMLInputElement | null)?.value || '';
  try {
    const res = await apiGet<any>(
      `/api/hr/weekly-hours?weekDate=${encodeURIComponent(weekDate)}&workYm=${encodeURIComponent(workYm)}`
    );
    cachedHrTime = res;
    const canAdmin = hasPerm('hr_admin');
    const canTeam = hasPerm('hr_team');

    const rangeEl = document.getElementById('hr-time-range');
    if (rangeEl) rangeEl.textContent = `${res.weekStart} ~ ${res.weekEnd} · 귀속 ${res.workYm}`;
    const scopeEl = document.getElementById('hr-time-scope');
    if (scopeEl) {
      scopeEl.textContent =
        res.scopeMode === 'ADMIN_ALL' ? '전사' : res.scopeMode === 'TEAM_SCOPE' ? '소속 팀·부서' : '본인';
    }

    // 오늘 출퇴근 카드
    const tp = res.todayPunch;
    const stEl = document.getElementById('hr-punch-status');
    if (stEl) {
      const [txt, cls] = !res.myEmpId
        ? ['사번 미연결', 'bg-[var(--error)]/15 text-[var(--error)]']
        : tp?.clockOutAt
          ? ['퇴근 완료', 'bg-[var(--content)] text-[var(--muted-foreground)]']
          : tp?.clockInAt
            ? ['근무 중', 'bg-[var(--success)]/15 text-[var(--success)]']
            : ['미출근', 'bg-[var(--content)] text-[var(--muted-foreground)]'];
      stEl.textContent = txt;
      stEl.className = `px-2 py-0.5 rounded text-[10px] font-semibold ${cls}`;
    }
    const timesEl = document.getElementById('hr-punch-times');
    if (timesEl) {
      const cell = (label: string, val: string) =>
        `<div class="p-2.5 rounded-lg bg-[var(--content)]/60 border border-[var(--card-border)]"><div class="text-[10px] text-[var(--muted-foreground)]">${label}</div><div class="font-semibold">${val}</div></div>`;
      timesEl.innerHTML = cell('출근', fmtPunchTime(tp?.clockInAt || '')) + cell('퇴근', fmtPunchTime(tp?.clockOutAt || ''));
    }
    const inBtn = document.getElementById('btn-hr-clock-in') as HTMLButtonElement | null;
    const outBtn = document.getElementById('btn-hr-clock-out') as HTMLButtonElement | null;
    if (inBtn) inBtn.disabled = !res.myEmpId || !!tp?.clockInAt;
    if (outBtn) outBtn.disabled = !res.myEmpId || !tp?.clockInAt;
    const modeSel = document.getElementById('hr-punch-mode') as HTMLSelectElement | null;
    if (modeSel && tp?.workMode) modeSel.value = tp.workMode;

    const myWeek = document.getElementById('hr-my-week');
    if (myWeek) {
      const m = res.myWeeklySummary;
      myWeek.innerHTML = m
        ? `<div class="flex items-center justify-between"><span class="text-[var(--muted-foreground)]">이번 주 내 근로시간</span><span class="tabular-nums">잔여 ${m.remaining52h}h</span></div>
           ${hr52hGaugeHtml(m.weekTotalHours, m.riskLevel)}
           <div class="text-[11px] text-[var(--muted-foreground)] tabular-nums">잔여 연차 ${m.remainingLeaveDays}일 / 발생 ${m.annualQuotaDays}일</div>`
        : `<div class="text-[11px] text-[var(--muted-foreground)]">로그인 계정과 연결된 사번이 없습니다. 인사기록카드의 이메일을 확인하세요.</div>`;
    }

    const k = res.kpis || {};
    const kpiBox = document.getElementById('hr-time-kpis');
    if (kpiBox) {
      const tile = (label: string, val: string, cls = '') =>
        `<div class="p-3 rounded-xl bg-[var(--card)] border border-[var(--border)]"><div class="text-[var(--muted-foreground)]">${label}</div><div class="text-base font-semibold tabular-nums mt-0.5 ${cls}">${val}</div></div>`;
      kpiBox.innerHTML =
        tile('한도 임박 (50h 이상)', `${k.critical52hCount || 0}명`, k.critical52hCount ? 'text-[var(--error)]' : '') +
        tile('경고 (45~50h)', `${k.warning52hCount || 0}명`, k.warning52hCount ? 'text-[var(--warning)]' : '') +
        tile('결재 대기 휴가', `${k.pendingLeaveCount || 0}건`) +
        (k.totalMonthlyOvertimePayKrw === null || k.totalMonthlyOvertimePayKrw === undefined
          ? tile('연차촉진 대상', `${k.promotionTargetCount || 0}명`)
          : tile('월 연장수당 합계', fmt(k.totalMonthlyOvertimePayKrw), 'text-[var(--primary)]'));
    }

    const tBody = document.getElementById('hr-time-tbody');
    if (tBody) {
      const emps: any[] = res.employees || [];
      tBody.innerHTML = emps.length
        ? emps
            .map((e) => {
              const meta = HR_RISK_META[e.riskLevel] || HR_RISK_META.SAFE;
              const pay = e.monthlyOvertimePayKrw === null || e.monthlyOvertimePayKrw === undefined ? '-' : fmt(e.monthlyOvertimePayKrw);
              return `<tr class="hover:bg-[var(--content)]/50">
                <td class="p-2.5 whitespace-nowrap"><div class="font-medium">${escHtml(e.empName)}</div><div class="text-[10px] text-[var(--muted-foreground)]">${escHtml(e.empId)} · ${escHtml(e.deptName)}</div></td>
                <td class="p-2.5">${hr52hGaugeHtml(e.weekTotalHours, e.riskLevel)}</td>
                <td class="p-2.5 text-right tabular-nums whitespace-nowrap">${e.weekRegularHours}h / ${e.weekOvertimeHours}h${e.weekNightHours ? `<div class="text-[10px] text-[var(--muted-foreground)]">야간 ${e.weekNightHours}h</div>` : ''}${e.weekUnapprovedExtraHours ? `<div class="text-[10px] text-[var(--warning)]">미승인 ${e.weekUnapprovedExtraHours}h</div>` : ''}</td>
                <td class="p-2.5 text-right tabular-nums whitespace-nowrap">${pay}</td>
                <td class="p-2.5 text-right tabular-nums whitespace-nowrap">${e.remainingLeaveDays}일</td>
                <td class="p-2.5 whitespace-nowrap"><span class="px-1.5 py-0.5 rounded text-[10px] font-semibold ${meta.badge}">${meta.label}</span></td>
              </tr>`;
            })
            .join('')
        : `<tr><td colspan="6" class="py-6 text-center text-[var(--muted-foreground)]">조회 범위 안에 재직 임직원이 없습니다.</td></tr>`;
    }

    const lvBody = document.getElementById('hr-tlv-tbody');
    if (lvBody) {
      const leaves: any[] = res.leaves || [];
      lvBody.innerHTML = leaves.length
        ? leaves
            .map((lv) => {
              const badgeCls =
                lv.state === 'APPROVED'
                  ? 'bg-[var(--success)]/15 text-[var(--success)]'
                  : lv.state === 'REJECTED'
                    ? 'bg-[var(--error)]/15 text-[var(--error)]'
                    : 'bg-[var(--warning)]/15 text-[var(--warning)]';
              const stateLbl = lv.state === 'APPROVED' ? '승인' : lv.state === 'REJECTED' ? '반려' : '대기';
              const isOwn = !!res.myEmpId && lv.empId === res.myEmpId;
              const canDecide = lv.state === 'PENDING' && (canAdmin || (canTeam && !isOwn));
              const acts = canDecide
                ? `<button type="button" onclick="decideHrLeave('${escHtml(lv.id)}','APPROVE')" class="btn-primary h-6 px-2 rounded text-[10px]">승인</button><button type="button" onclick="decideHrLeave('${escHtml(lv.id)}','REJECT')" class="btn-secondary h-6 px-2 rounded text-[10px] text-[var(--error)]">반려</button>`
                : '-';
              return `<tr class="hover:bg-[var(--content)]/50">
                <td class="p-2.5 font-mono whitespace-nowrap">${escHtml(lv.requestNo)}</td>
                <td class="p-2.5 whitespace-nowrap font-medium">${escHtml(lv.empName)}</td>
                <td class="p-2.5 whitespace-nowrap">${escHtml(HR_LEAVE_TYPE_LABEL[lv.leaveType] || lv.leaveType)} · ${escHtml(lv.startDate)}${lv.endDate && lv.endDate !== lv.startDate ? ` ~ ${escHtml(lv.endDate)}` : ''} (${lv.days}일)</td>
                <td class="p-2.5 text-[var(--muted-foreground)]">${escHtml(lv.reason || '-')}</td>
                <td class="p-2.5 whitespace-nowrap"><span class="px-1.5 py-0.5 rounded text-[10px] font-semibold ${badgeCls}">${stateLbl}</span></td>
                <td class="p-2.5 text-right whitespace-nowrap"><div class="table-action-group">${acts}</div></td>
              </tr>`;
            })
            .join('')
        : `<tr><td colspan="6" class="py-6 text-center text-[var(--muted-foreground)]">올해 휴가 신청 이력이 없습니다.</td></tr>`;
    }

    const schEl = document.getElementById('hr-promo-schedule');
    const sch = res.promotionSchedule;
    if (schEl && sch) {
      const phaseTxt: Record<string, string> = {
        BEFORE: '1차 통보 전',
        STAGE1_WINDOW: '1차 통보 기간',
        STAGE2_WINDOW: '2차 통보 기간',
        CLOSED: '통보 기한 종료',
      };
      schEl.textContent = `1차 ${sch.stage1Start.slice(5)}~${sch.stage1End.slice(5)} · 2차 ~${sch.stage2Deadline.slice(5)} (${phaseTxt[sch.phase] || ''})`;
      schEl.style.color = sch.phase === 'STAGE1_WINDOW' || sch.phase === 'STAGE2_WINDOW' ? 'var(--warning)' : 'var(--muted-foreground)';
    }
    const promoBody = document.getElementById('hr-promo-tbody');
    if (promoBody) {
      const promos: any[] = res.promotionList || [];
      promoBody.innerHTML = promos.length
        ? promos
            .map(
              (p) => `<tr class="hover:bg-[var(--content)]/50">
                ${canAdmin ? `<td class="p-2.5"><input type="checkbox" class="hr-promo-check" value="${escHtml(p.empId)}" aria-label="${escHtml(p.empName)} 선택" /></td>` : ''}
                <td class="p-2.5 whitespace-nowrap font-medium">${escHtml(p.empName)} <span class="font-mono text-[10px] text-[var(--muted-foreground)]">${escHtml(p.empId)}</span></td>
                <td class="p-2.5 whitespace-nowrap">${escHtml(p.deptName)}</td>
                <td class="p-2.5 text-right tabular-nums whitespace-nowrap">${p.annualQuotaDays} / ${p.usedLeaveDays} / <strong>${p.remainingLeaveDays}</strong>일</td>
                <td class="p-2.5 whitespace-nowrap text-[11px]">${escHtml(p.noticeStage)}</td>
                <td class="p-2.5 text-right tabular-nums whitespace-nowrap">${p.estUnusedLeaveAllowanceKrw === undefined ? '-' : fmt(p.estUnusedLeaveAllowanceKrw)}</td>
              </tr>`
            )
            .join('')
        : `<tr><td colspan="${canAdmin ? 6 : 5}" class="py-5 text-center text-[var(--muted-foreground)]">촉진 대상자가 없습니다.</td></tr>`;
    }
    document.getElementById('hr-promo-actions')?.classList.toggle('hidden', !canAdmin);
    document.getElementById('hr-promo-check-th')?.classList.toggle('hidden', !canAdmin);

    const otBody = document.getElementById('hr-ot-tbody');
    if (otBody) {
      const reqs: any[] = res.overtimeRequests || [];
      otBody.innerHTML = reqs.length
        ? reqs
            .map((r) => {
              const badgeCls =
                r.state === 'APPROVED'
                  ? 'bg-[var(--success)]/15 text-[var(--success)]'
                  : r.state === 'REJECTED'
                    ? 'bg-[var(--error)]/15 text-[var(--error)]'
                    : 'bg-[var(--warning)]/15 text-[var(--warning)]';
              const stateLbl = r.state === 'APPROVED' ? '승인' : r.state === 'REJECTED' ? '반려' : '대기';
              const isOwn = !!res.myEmpId && r.empId === res.myEmpId;
              const canDecide = r.state === 'PENDING' && (canAdmin || (canTeam && !isOwn));
              const acts = canDecide
                ? `<button type="button" onclick="decideHrOvertime('${escHtml(r.id)}','APPROVE')" class="btn-primary h-6 px-2 rounded text-[10px]">승인</button><button type="button" onclick="decideHrOvertime('${escHtml(r.id)}','REJECT')" class="btn-secondary h-6 px-2 rounded text-[10px] text-[var(--error)]">반려</button>`
                : '-';
              return `<tr class="hover:bg-[var(--content)]/50">
                <td class="p-2.5 font-mono whitespace-nowrap">${escHtml(r.requestNo)}</td>
                <td class="p-2.5 whitespace-nowrap font-medium">${escHtml(r.empName)}</td>
                <td class="p-2.5 whitespace-nowrap tabular-nums">${escHtml(r.workDate)} · ${escHtml(r.otTypeLabel)} ${r.hours}h</td>
                <td class="p-2.5 text-[var(--muted-foreground)]">${escHtml(r.reason || '-')}</td>
                <td class="p-2.5 whitespace-nowrap"><span class="px-1.5 py-0.5 rounded text-[10px] font-semibold ${badgeCls}">${stateLbl}</span></td>
                <td class="p-2.5 text-right whitespace-nowrap"><div class="table-action-group">${acts}</div></td>
              </tr>`;
            })
            .join('')
        : `<tr><td colspan="6" class="py-6 text-center text-[var(--muted-foreground)]">올해 연장근로 신청 이력이 없습니다.</td></tr>`;
    }

    // HR 관리자 전용: 대리 휴가 신청 · 수기 보정
    document.getElementById('hr-tlv-emp-wrap')?.classList.toggle('hidden', !canAdmin);
    document.getElementById('hr-ot-emp-wrap')?.classList.toggle('hidden', !canAdmin);
    document.getElementById('hr-manual-punch-card')?.classList.toggle('hidden', !canAdmin);
    document.getElementById('btn-hr-open-payroll-attend')?.classList.toggle('hidden', !hasPerm('payroll_view'));
    if (canAdmin) {
      const empPool = employeesSample.length > 0 ? employeesSample : cachedHrEmployees;
      const opts = empPool
        .map((e: any) => `<option value="${escHtml(e.id || e.empId)}">${escHtml(e.name)} (${escHtml(e.id || e.empId)})</option>`)
        .join('');
      ['hr-tlv-emp', 'hr-ot-emp', 'hr-mp-emp'].forEach((sid) => {
        const sel = document.getElementById(sid) as HTMLSelectElement | null;
        if (!sel) return;
        const prev = sel.value;
        sel.innerHTML = (sid !== 'hr-mp-emp' ? `<option value="">본인</option>` : '') + opts;
        if (prev && Array.from(sel.options).some((o) => o.value === prev)) sel.value = prev;
      });
    }
  } catch (err: any) {
    showToast(err?.message || '출퇴근·주 52시간 현황 조회 실패');
  }
}

async function hrClockIn(): Promise<void> {
  const workMode = (document.getElementById('hr-punch-mode') as HTMLSelectElement | null)?.value || 'OFFICE';
  try {
    const res = await apiPost<any>('/api/hr/punches/clock-in', { workMode });
    showToast(`출근 체크 완료 (${fmtPunchTime(res.punch?.clockInAt || '')})`);
    await loadHrTime52h();
  } catch (err: any) {
    showToast(err?.message || '출근 체크 실패');
  }
}

async function hrClockOut(): Promise<void> {
  try {
    const res = await apiPost<any>('/api/hr/punches/clock-out', {});
    const p = res.punch || {};
    showToast(`퇴근 체크 완료 (오늘 ${Number(p.totalHours || 0).toFixed(1)}h, 연장 ${Number(p.overtimeHours || 0).toFixed(1)}h)`);
    await loadHrTime52h();
  } catch (err: any) {
    showToast(err?.message || '퇴근 체크 실패');
  }
}

async function submitHrLeave(): Promise<void> {
  const empId = hasPerm('hr_admin') ? (document.getElementById('hr-tlv-emp') as HTMLSelectElement | null)?.value || '' : '';
  const leaveType = (document.getElementById('hr-tlv-type') as HTMLSelectElement | null)?.value || 'ANNUAL';
  const days = Number((document.getElementById('hr-tlv-days') as HTMLInputElement | null)?.value || 1);
  const startDate = (document.getElementById('hr-tlv-start') as HTMLInputElement | null)?.value || '';
  const endDate = (document.getElementById('hr-tlv-end') as HTMLInputElement | null)?.value || startDate;
  const reason = (document.getElementById('hr-tlv-reason') as HTMLInputElement | null)?.value.trim() || '';
  if (!startDate) {
    showToast('휴가 시작일을 입력하세요.');
    return;
  }
  try {
    const res = await apiPost<any>('/api/hr/leaves', { empId, leaveType, days, startDate, endDate, reason });
    showToast(`휴가 상신 완료 (${res.leave?.requestNo || ''})`);
    const rEl = document.getElementById('hr-tlv-reason') as HTMLInputElement | null;
    if (rEl) rEl.value = '';
    await loadHrTime52h();
  } catch (err: any) {
    showToast(err?.message || '휴가 상신 실패');
  }
}

async function decideHrLeave(reqId: string, decision: 'APPROVE' | 'REJECT'): Promise<void> {
  try {
    await apiPost(`/api/hr/leaves/${encodeURIComponent(reqId)}/decide`, { decision });
    showToast(decision === 'APPROVE' ? '휴가를 승인했습니다. 잔여 연차에 반영됩니다.' : '휴가 신청을 반려했습니다.');
    await loadHrTime52h();
  } catch (err: any) {
    showToast(err?.message || '휴가 결재 실패');
  }
}

async function submitHrOvertime(): Promise<void> {
  const val = (id: string) => (document.getElementById(id) as HTMLInputElement | HTMLSelectElement | null)?.value || '';
  const payload = {
    empId: hasPerm('hr_admin') ? val('hr-ot-emp') : '',
    workDate: val('hr-ot-date'),
    otType: val('hr-ot-type') || 'OVERTIME',
    hours: Number(val('hr-ot-hours') || 0),
    reason: val('hr-ot-reason').trim(),
  };
  if (!payload.workDate) {
    showToast('근무일을 입력하세요.');
    return;
  }
  try {
    const res = await apiPost<any>('/api/hr/overtime-requests', payload);
    showToast(`연장근로 신청 완료 (${res.request?.requestNo || ''} · 주 예상 ${res.projectedWeekHours}h)`);
    const rEl = document.getElementById('hr-ot-reason') as HTMLInputElement | null;
    if (rEl) rEl.value = '';
    await loadHrTime52h();
  } catch (err: any) {
    showToast(err?.message || '연장근로 신청 실패');
  }
}

async function decideHrOvertime(reqId: string, decision: 'APPROVE' | 'REJECT'): Promise<void> {
  try {
    await apiPost(`/api/hr/overtime-requests/${encodeURIComponent(reqId)}/decide`, { decision });
    showToast(decision === 'APPROVE' ? '연장근로를 승인했습니다. 승인 시간까지 급여 연장수당에 반영됩니다.' : '연장근로 신청을 반려했습니다.');
    await loadHrTime52h();
  } catch (err: any) {
    showToast(err?.message || '연장근로 결재 실패');
  }
}

function toggleAllHrPromo(checked: boolean): void {
  document.querySelectorAll<HTMLInputElement>('.hr-promo-check').forEach((el) => {
    el.checked = checked;
  });
}

async function recordLeavePromotion(stage: 1 | 2): Promise<void> {
  const empIds = Array.from(document.querySelectorAll<HTMLInputElement>('.hr-promo-check:checked')).map((el) => el.value);
  if (empIds.length === 0) {
    showToast('통보를 기록할 직원을 선택하세요.');
    return;
  }
  const refYear = Number(((document.getElementById('hr-time-ym') as HTMLInputElement | null)?.value || '').slice(0, 4)) || new Date().getFullYear();
  try {
    const res = await apiPost<any>('/api/hr/leave-promotion/notices', { empIds, stage, refYear });
    const made = (res.created || []).length;
    const skipped: any[] = res.skipped || [];
    showToast(
      skipped.length
        ? `${stage}차 통보 ${made}명 기록, ${skipped.length}명 제외 (${skipped.map((s) => `${s.empId}: ${s.reason}`).join(' / ')})`
        : `${stage}차 통보 ${made}명 기록 완료`
    );
    if (res.timingWarning && made > 0) showToast(res.timingWarning);
    await loadHrTime52h();
  } catch (err: any) {
    showToast(err?.message || '연차촉진 통보 기록 실패');
  }
}

// ==================== Sprint 7-4: 퇴직금 · 임원 한도 · 4대보험 · 청년감면 가드 ====================
async function loadHrRetirement(): Promise<void> {
  if (!canAccessTab('hr')) return;
  const canAdmin = hasPerm('hr_admin');
  const dateEl = document.getElementById('hr-ret-date') as HTMLInputElement | null;
  if (dateEl && !dateEl.value) dateEl.value = localIsoDate();
  const refDate = dateEl?.value || '';
  const mult = (document.getElementById('hr-ret-mult') as HTMLInputElement | null)?.value || '1';
  const articles = !!(document.getElementById('hr-ret-articles') as HTMLInputElement | null)?.checked;
  ['hr-ret-mult-wrap', 'hr-ret-articles-wrap', 'hr-compliance-card'].forEach((id) =>
    document.getElementById(id)?.classList.toggle('hidden', !canAdmin)
  );
  try {
    const res = await apiGet<any>(
      `/api/hr/retirement-simulation?refDate=${encodeURIComponent(refDate)}&execMultiplier=${encodeURIComponent(mult)}&articlesRule=${articles}`
    );
    const k = res.kpis || {};
    const tile = (label: string, val: string, cls = '') =>
      `<div class="p-3 rounded-xl bg-[var(--card)] border border-[var(--border)]"><div class="text-[var(--muted-foreground)]">${label}</div><div class="text-base font-semibold tabular-nums mt-0.5 ${cls}">${val}</div></div>`;
    const kpiBox = document.getElementById('hr-ret-kpis');
    if (kpiBox) {
      kpiBox.innerHTML =
        tile(canAdmin ? '퇴직급여충당부채 추계' : '내 예상 퇴직금', fmt(k.totalSeveranceLiabilityKrw || 0), 'text-[var(--primary)]') +
        tile('퇴직금 대상 (1년 이상)', `${k.eligibleCount || 0} / ${k.employeeCount || 0}명`) +
        (canAdmin
          ? tile('월 적립 추천액', fmt(k.monthlyAccrualKrw || 0)) +
            tile('임원 한도 점검', `${k.executiveAlertCount || 0}건`, k.executiveAlertCount ? 'text-[var(--warning)]' : '')
          : '');
    }
    const jEl = document.getElementById('hr-ret-journal');
    if (jEl) {
      const j = res.journalSuggestion;
      jEl.classList.toggle('hidden', !j);
      if (j) {
        const canPost = hasPerm('ledger_edit') && !j.postedTxId && Number(j.debit.amountKrw) > 0;
        jEl.innerHTML = `<div class="flex flex-wrap items-center justify-between gap-2">
          <div><span class="font-semibold">${escHtml(j.memo)}</span> · 차변 ${escHtml(j.debit.account)} ${fmt(j.debit.amountKrw)} / 대변 ${escHtml(j.credit.account)} ${fmt(j.credit.amountKrw)}
            <div class="mt-0.5 text-[var(--muted-foreground)]">${escHtml(j.taxNote || '')}</div></div>
          ${
            j.postedTxId
              ? `<span class="px-1.5 py-0.5 rounded text-[10px] font-semibold bg-[var(--success)]/15 text-[var(--success)]">원장 반영 ${escHtml(j.postedTxId)}</span>`
              : canPost
                ? '<button type="button" onclick="postHrSeveranceAccrual()" class="btn-primary h-7 px-2.5 rounded-lg text-[11px] font-medium">이번 달 원장 반영</button>'
                : ''
          }
        </div>`;
      }
    }
    const rows: any[] = res.employees || [];
    const tBody = document.getElementById('hr-ret-tbody');
    if (tBody) {
      tBody.innerHTML = rows.length
        ? rows
            .map(
              (r) => `<tr class="hover:bg-[var(--content)]/50">
                <td class="p-2.5 whitespace-nowrap"><div class="font-medium">${escHtml(r.empName)}${r.isExecutive ? ' <span class="px-1 py-0.5 rounded bg-[var(--content)] border border-[var(--card-border)] text-[9px]">임원</span>' : ''}</div><div class="text-[10px] text-[var(--muted-foreground)]">${escHtml(r.empId)} · ${escHtml(r.deptName)} · 입사 ${escHtml(r.hireDate)}</div></td>
                <td class="p-2.5 text-right tabular-nums whitespace-nowrap">${Number(r.serviceDays).toLocaleString('ko-KR')}일<div class="text-[10px] text-[var(--muted-foreground)]">${r.serviceYears}년</div></td>
                <td class="p-2.5 text-right tabular-nums whitespace-nowrap">${fmt(r.threeMonthWageKrw)}<div class="text-[10px] text-[var(--muted-foreground)]">${r.threeMonthDays}일</div></td>
                <td class="p-2.5 text-right tabular-nums whitespace-nowrap">${fmt(r.avgDailyWageKrw)}</td>
                <td class="p-2.5 text-right tabular-nums whitespace-nowrap">${fmt(r.ordinaryDailyWageKrw)}</td>
                <td class="p-2.5 whitespace-nowrap">${r.dailyWageBasis === 'AVERAGE' ? '평균임금' : '통상임금'}</td>
                <td class="p-2.5 text-right tabular-nums whitespace-nowrap font-semibold">${r.eligible ? fmt(r.severanceKrw) : '<span class="text-[var(--muted-foreground)] font-normal">1년 미만</span>'}</td>
                <td class="p-2.5 text-right tabular-nums whitespace-nowrap">${r.eligible ? `${fmt((r.retirementIncomeTaxKrw || 0) + (r.localIncomeTaxKrw || 0))}<div class="text-[10px] text-[var(--muted-foreground)]">근속 ${r.serviceYearsForTax}년</div>` : '-'}</td>
                <td class="p-2.5 text-right tabular-nums whitespace-nowrap font-semibold text-[var(--primary)]">${r.eligible ? fmt(r.netSeveranceKrw) : '-'}</td>
              </tr>`
            )
            .join('')
        : `<tr><td colspan="9" class="py-6 text-center text-[var(--muted-foreground)]">조회 범위 안에 재직 임직원이 없습니다.</td></tr>`;
    }
    const execRows = rows.filter((r) => r.executive);
    document.getElementById('hr-exec-card')?.classList.toggle('hidden', !canAdmin || execRows.length === 0);
    const eBody = document.getElementById('hr-exec-tbody');
    if (eBody) {
      eBody.innerHTML = execRows
        .map((r) => {
          const x = r.executive;
          const verdict = x.flags.length
            ? x.flags.map((f: string) => `<div class="text-[var(--warning)]">${escHtml(f)}</div>`).join('')
            : '<span class="text-[var(--success)]">한도 이내</span>';
          return `<tr class="hover:bg-[var(--content)]/50">
            <td class="p-2.5 whitespace-nowrap font-medium">${escHtml(r.empName)}</td>
            <td class="p-2.5 text-right tabular-nums whitespace-nowrap">${x.yearsBefore2020}년 / ${x.yearsSince2020}년</td>
            <td class="p-2.5 text-right tabular-nums whitespace-nowrap">${fmt(x.plannedPayKrw)}</td>
            <td class="p-2.5 text-right tabular-nums whitespace-nowrap">${x.corpTaxLimitKrw === null ? '정관 규정' : fmt(x.corpTaxLimitKrw)}</td>
            <td class="p-2.5 text-right tabular-nums whitespace-nowrap">${fmt(x.incomeTaxLimitKrw)}</td>
            <td class="p-2.5 text-[11px]">${verdict}</td>
          </tr>`;
        })
        .join('');
    }
    if (canAdmin) await loadHrCompliance();
  } catch (err: any) {
    showToast(err?.message || '퇴직금 시뮬레이션 조회 실패');
  }
}

async function loadHrCompliance(): Promise<void> {
  try {
    const res = await apiGet<any>('/api/hr/compliance');
    const badge: Record<string, [string, string]> = {
      DONE: ['완료', 'bg-[var(--success)]/15 text-[var(--success)]'],
      OVERDUE: ['기한 경과', 'bg-[var(--error)]/15 text-[var(--error)]'],
      DUE_SOON: ['기한 임박', 'bg-[var(--warning)]/15 text-[var(--warning)]'],
      OPEN: ['대기', 'bg-[var(--content)] text-[var(--muted-foreground)]'],
    };
    const tasks: any[] = res.insuranceTasks || [];
    const iBody = document.getElementById('hr-ins-tbody');
    if (iBody) {
      iBody.innerHTML = tasks.length
        ? tasks
            .map((t) => {
              const [lbl, cls] = badge[t.status] || badge.OPEN;
              const act = t.done
                ? `<button type="button" onclick="toggleHrInsuranceTask('${escHtml(t.id)}', false)" class="btn-secondary h-6 px-2 rounded text-[10px]">완료 취소</button>`
                : `<button type="button" onclick="toggleHrInsuranceTask('${escHtml(t.id)}', true)" class="btn-primary h-6 px-2 rounded text-[10px]">처리 완료</button>`;
              return `<tr class="hover:bg-[var(--content)]/50">
                <td class="p-2.5 whitespace-nowrap font-medium">${escHtml(t.empName)} <span class="text-[10px] text-[var(--muted-foreground)]">${t.eventType === 'HIRE' ? '입사' : '퇴직'}</span></td>
                <td class="p-2.5">${escHtml(t.title)}</td>
                <td class="p-2.5 whitespace-nowrap tabular-nums">${escHtml(t.eventDate)}</td>
                <td class="p-2.5 whitespace-nowrap tabular-nums">${escHtml(t.dueDate)}${!t.done && t.daysLeft >= 0 ? ` <span class="text-[10px] text-[var(--muted-foreground)]">D-${t.daysLeft}</span>` : ''}</td>
                <td class="p-2.5 whitespace-nowrap"><span class="px-1.5 py-0.5 rounded text-[10px] font-semibold ${cls}">${lbl}</span></td>
                <td class="p-2.5 text-right whitespace-nowrap"><div class="table-action-group">${act}</div></td>
              </tr>`;
            })
            .join('')
        : `<tr><td colspan="6" class="py-6 text-center text-[var(--muted-foreground)]">입사·퇴직 발령이 등록되면 신고 항목이 자동으로 만들어집니다.</td></tr>`;
    }
    const yBox = document.getElementById('hr-youth-list');
    if (yBox) {
      const ys: any[] = res.youthReductions || [];
      yBox.innerHTML = ys.length
        ? ys
            .map((y) => {
              const cls =
                y.status === 'EXPIRED'
                  ? 'text-[var(--muted-foreground)]'
                  : y.status === 'D60'
                    ? 'text-[var(--warning)] font-semibold'
                    : 'text-[var(--success)]';
              const txt = y.status === 'EXPIRED' ? '만료' : `D-${y.daysLeft}`;
              return `<div class="flex flex-wrap items-center justify-between gap-x-2 gap-y-0.5 p-2 rounded-lg bg-[var(--content)]/60 border border-[var(--card-border)]">
                <span class="min-w-0"><span class="font-medium">${escHtml(y.empName)}</span> <span class="text-[10px] text-[var(--muted-foreground)]">입사 ${escHtml(y.hireDate)}</span></span>
                <span class="tabular-nums whitespace-nowrap ${cls}">${escHtml(y.expiryDate)} · ${txt}</span>
              </div>`;
            })
            .join('')
        : `<div class="text-[11px] text-[var(--muted-foreground)]">감면 대상 청년 직원이 없습니다.</div>`;
    }
  } catch (err: any) {
    showToast(err?.message || '4대보험·청년감면 가드 조회 실패');
  }
}

// ==================== Sprint 7-5: 성과평가 · 보너스 추천 · 법정교육 · 자격증 ====================
let hrTalentEval: any = null;
let hrTalentTrain: any = null;
let hrBonusLast: { period: string; pool: number } | null = null;
const HR_GRADES = ['S', 'A', 'B', 'C', 'D'];
const HR_EVAL_STATE: Record<string, [string, string]> = {
  GOALS: ['목표 등록', 'bg-[var(--content)] text-[var(--muted-foreground)]'],
  SELF_DONE: ['팀장평가 대기', 'bg-[var(--warning)]/15 text-[var(--warning)]'],
  LEAD_DONE: ['승인 대기', 'bg-[var(--primary)]/15 text-[var(--primary)]'],
  APPROVED: ['확정', 'bg-[var(--success)]/15 text-[var(--success)]'],
};

function hrTalentTile(label: string, val: string, cls = ''): string {
  return `<div class="p-3 rounded-xl bg-[var(--card)] border border-[var(--border)]"><div class="text-[var(--muted-foreground)]">${label}</div><div class="text-base font-semibold tabular-nums mt-0.5 ${cls}">${val}</div></div>`;
}

function hrGradeSelect(id: string, cur = ''): string {
  return `<select id="${id}" class="h-6 px-1 rounded bg-[var(--content)] border border-[var(--border)] text-[11px]">${HR_GRADES.map(
    (g) => `<option value="${g}" ${g === cur ? 'selected' : ''}>${g}</option>`
  ).join('')}</select>`;
}

function hrGoalRowHtml(title = '', weight = 0): string {
  return `<div class="hr-goal-row grid grid-cols-[1fr_72px_28px] gap-1.5 items-center">
    <input type="text" value="${escHtml(title)}" placeholder="목표 (예: 신제품 양산 일정 준수)" class="hr-goal-title px-2 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)]" oninput="updateHrGoalSum()" />
    <input type="number" min="5" max="100" step="5" value="${weight || ''}" placeholder="%" class="hr-goal-weight px-2 py-1.5 rounded-lg bg-[var(--content)] border border-[var(--border)] text-right tabular-nums" oninput="updateHrGoalSum()" />
    <button type="button" onclick="this.closest('.hr-goal-row').remove(); updateHrGoalSum()" class="h-7 rounded-lg text-[var(--muted-foreground)] hover:text-[var(--error)]" aria-label="목표 삭제">×</button>
  </div>`;
}

function addHrGoalRow(): void {
  const box = document.getElementById('hr-goal-rows');
  if (!box) return;
  if (box.querySelectorAll('.hr-goal-row').length >= 5) {
    showToast('목표는 5개까지 등록할 수 있습니다.');
    return;
  }
  box.insertAdjacentHTML('beforeend', hrGoalRowHtml());
  updateHrGoalSum();
}

function updateHrGoalSum(): void {
  const sum = Array.from(document.querySelectorAll<HTMLInputElement>('#hr-goal-rows .hr-goal-weight')).reduce(
    (s, el) => s + (Number(el.value) || 0),
    0
  );
  const el = document.getElementById('hr-goal-sum');
  if (el) {
    el.textContent = `가중치 합계 ${sum}%`;
    el.style.color = sum === 100 ? 'var(--success)' : 'var(--warning)';
  }
}

function fillHrGoalForm(): void {
  const sel = document.getElementById('hr-goal-emp') as HTMLSelectElement | null;
  const box = document.getElementById('hr-goal-rows');
  if (!sel || !box || !hrTalentEval) return;
  const ev = (hrTalentEval.evaluations || []).find((x: any) => x.empId === sel.value);
  const goals: any[] = ev?.goals?.length ? ev.goals : [{ title: '', weight: 60 }, { title: '', weight: 40 }];
  box.innerHTML = goals.map((g) => hrGoalRowHtml(g.title, g.weight)).join('');
  updateHrGoalSum();
}

async function loadHrTalent(): Promise<void> {
  if (!canAccessTab('hr')) return;
  const isMgr = hasPerm('hr_admin');
  const pSel = document.getElementById('hr-eval-period') as HTMLSelectElement | null;
  if (pSel && !pSel.options.length) {
    const y = new Date().getFullYear();
    const cur = `${y}-${new Date().getMonth() < 6 ? 'H1' : 'H2'}`;
    const label = (p: string) => (p.endsWith('-H1') ? `${p.slice(0, 4)} 상반기` : p.endsWith('-H2') ? `${p.slice(0, 4)} 하반기` : `${p} 연간`);
    pSel.innerHTML = [`${y}-H1`, `${y}-H2`, `${y}`, `${y - 1}-H2`]
      .map((p) => `<option value="${p}" ${p === cur ? 'selected' : ''}>${label(p)}</option>`)
      .join('');
  }
  document.getElementById('hr-bonus-card')?.classList.toggle('hidden', !isMgr);
  const applyBtn = document.getElementById('hr-bonus-apply-btn') as HTMLButtonElement | null;
  if (applyBtn) {
    applyBtn.disabled = !hasPerm('payroll');
    applyBtn.title = hasPerm('payroll') ? '' : '급여·보너스 권한이 있어야 반영할 수 있습니다.';
  }
  try {
    const [ev, tr] = await Promise.all([
      apiGet<any>(`/api/hr/evaluations?period=${encodeURIComponent(pSel?.value || '')}`),
      apiGet<any>('/api/hr/trainings'),
    ]);
    hrTalentEval = ev;
    hrTalentTrain = tr;
    renderHrEvaluations();
    renderHrTrainings();
  } catch (err: any) {
    showToast(err?.message || '성과·교육 현황 조회 실패');
  }
}

function renderHrEvaluations(): void {
  const ev = hrTalentEval;
  if (!ev) return;
  const k = ev.kpis || {};
  const kBox = document.getElementById('hr-eval-kpis');
  if (kBox) {
    kBox.innerHTML =
      hrTalentTile('평가 대상', `${k.startedCount || 0} / ${k.targetCount || 0}명`) +
      hrTalentTile('자기평가 완료', `${k.selfDoneCount || 0}명`) +
      hrTalentTile('팀장평가 대기', `${k.awaitingLeadCount || 0}건`, k.awaitingLeadCount ? 'text-[var(--warning)]' : '') +
      hrTalentTile('승인 대기', `${k.awaitingApprovalCount || 0}건`, k.awaitingApprovalCount ? 'text-[var(--primary)]' : '') +
      hrTalentTile('확정 등급', HR_GRADES.map((g) => `${g}&nbsp;${ev.gradeDistribution?.[g] || 0}`).join(' · '), 'text-[13px]');
  }
  const isLead = hasPerm('hr_team');
  const isMgr = hasPerm('hr_admin');
  const rows: any[] = ev.evaluations || [];
  const gradeCell = (g: string, by = '') =>
    g
      ? `<span class="font-semibold">${escHtml(g)}</span>${by ? `<div class="text-[10px] text-[var(--muted-foreground)]">${escHtml(by)}</div>` : ''}`
      : '<span class="text-[var(--muted-foreground)]">-</span>';
  const tBody = document.getElementById('hr-eval-tbody');
  if (tBody) {
    tBody.innerHTML = rows.length
      ? rows
          .map((r) => {
            const [lbl, cls] = HR_EVAL_STATE[r.state] || HR_EVAL_STATE.GOALS;
            const acts: string[] = [];
            if (r.isMine && (r.state === 'GOALS' || r.state === 'SELF_DONE')) {
              acts.push(
                `${hrGradeSelect(`hr-self-${r.id}`, r.selfGrade || 'B')}<button type="button" onclick="submitHrSelfEval('${escHtml(r.id)}')" class="btn-secondary h-6 px-2 rounded text-[10px]">자기평가</button>`
              );
            }
            if (isLead && !r.isMine && r.state !== 'APPROVED') {
              acts.push(
                `${hrGradeSelect(`hr-lead-${r.id}`, r.leadGrade || r.selfGrade || 'B')}<button type="button" onclick="submitHrLeadEval('${escHtml(r.id)}')" class="btn-secondary h-6 px-2 rounded text-[10px]">팀장평가</button>`
              );
            }
            if (isMgr && !r.isMine && r.state === 'LEAD_DONE') {
              acts.push(
                `<button type="button" onclick="approveHrEval('${escHtml(r.id)}')" class="btn-primary h-6 px-2 rounded text-[10px]">${escHtml(r.leadGrade)} 등급 승인</button>`
              );
            }
            const goals = (r.goals || [])
              .map((g: any) => `${escHtml(g.title)} <span class="text-[var(--muted-foreground)]">${Number(g.weight) || 0}%</span>`)
              .join('<br>');
            return `<tr class="hover:bg-[var(--content)]/50 align-top">
              <td class="p-2.5 whitespace-nowrap"><div class="font-medium">${escHtml(r.empName)}</div><div class="text-[10px] text-[var(--muted-foreground)]">${escHtml(r.evalNo)} · ${escHtml(r.deptName)}</div></td>
              <td class="p-2.5 text-[11px] min-w-[220px]">${goals}</td>
              <td class="p-2.5" title="${escHtml(r.selfComment || '')}">${gradeCell(r.selfGrade)}</td>
              <td class="p-2.5" title="${escHtml(r.leadComment || '')}">${gradeCell(r.leadGrade, r.leadBy)}</td>
              <td class="p-2.5">${gradeCell(r.finalGrade, r.approvedBy)}</td>
              <td class="p-2.5 whitespace-nowrap"><span class="px-1.5 py-0.5 rounded text-[10px] font-semibold ${cls}">${lbl}</span></td>
              <td class="p-2.5 text-right whitespace-nowrap"><div class="flex flex-col items-end gap-1">${acts.map((a) => `<div class="flex items-center gap-1">${a}</div>`).join('')}</div></td>
            </tr>`;
          })
          .join('')
      : `<tr><td colspan="7" class="py-6 text-center text-[var(--muted-foreground)]">이 기간에 등록된 평가가 없습니다. 아래에서 목표를 먼저 등록하세요.</td></tr>`;
  }
  const sel = document.getElementById('hr-goal-emp') as HTMLSelectElement | null;
  if (sel) {
    const prev = sel.value;
    const opts = new Map<string, string>();
    rows
      .filter((r) => r.state === 'GOALS' || r.state === 'SELF_DONE')
      .forEach((r) => opts.set(r.empId, `${r.empName} (${r.empId}) · 등록됨`));
    (ev.notStarted || []).forEach((r: any) => opts.set(r.empId, `${r.empName} (${r.empId})`));
    const pick = opts.has(prev) ? prev : opts.has(ev.myEmpId) ? ev.myEmpId : '';
    sel.innerHTML = Array.from(opts.entries())
      .map(([id, label]) => `<option value="${escHtml(id)}" ${id === pick ? 'selected' : ''}>${escHtml(label)}</option>`)
      .join('');
    sel.onchange = fillHrGoalForm;
    fillHrGoalForm();
  }
}

async function saveHrGoals(): Promise<void> {
  const empId = (document.getElementById('hr-goal-emp') as HTMLSelectElement | null)?.value || '';
  const goals = Array.from(document.querySelectorAll<HTMLElement>('#hr-goal-rows .hr-goal-row'))
    .map((row) => ({
      title: (row.querySelector('.hr-goal-title') as HTMLInputElement).value.trim(),
      weight: Number((row.querySelector('.hr-goal-weight') as HTMLInputElement).value || 0),
    }))
    .filter((g) => g.title || g.weight);
  if (!empId) {
    showToast('목표를 등록할 대상이 없습니다.');
    return;
  }
  try {
    await apiPost('/api/hr/evaluations', { empId, period: hrTalentEval?.period, goals });
    showToast('평가 목표를 저장했습니다.');
    await loadHrTalent();
  } catch (err: any) {
    showToast(err?.message || '목표 저장 실패');
  }
}

async function submitHrSelfEval(id: string): Promise<void> {
  const grade = (document.getElementById(`hr-self-${id}`) as HTMLSelectElement | null)?.value || '';
  try {
    await apiPost(`/api/hr/evaluations/${encodeURIComponent(id)}/self`, { grade });
    showToast(`자기평가 ${grade} 등급을 제출했습니다.`);
    await loadHrTalent();
  } catch (err: any) {
    showToast(err?.message || '자기평가 제출 실패');
  }
}

async function submitHrLeadEval(id: string): Promise<void> {
  const grade = (document.getElementById(`hr-lead-${id}`) as HTMLSelectElement | null)?.value || '';
  try {
    await apiPost(`/api/hr/evaluations/${encodeURIComponent(id)}/lead`, { grade });
    showToast(`팀장평가 ${grade} 등급을 기록했습니다.`);
    await loadHrTalent();
  } catch (err: any) {
    showToast(err?.message || '팀장평가 기록 실패');
  }
}

async function approveHrEval(id: string): Promise<void> {
  try {
    await apiPost(`/api/hr/evaluations/${encodeURIComponent(id)}/approve`, {});
    showToast('최종 등급을 승인했습니다.');
    await loadHrTalent();
  } catch (err: any) {
    showToast(err?.message || '최종 승인 실패');
  }
}

async function loadHrBonusRecommendation(): Promise<void> {
  const period = hrTalentEval?.period || '';
  const pool = Number((document.getElementById('hr-bonus-pool') as HTMLInputElement | null)?.value || 0);
  const box = document.getElementById('hr-bonus-result');
  try {
    const res = await apiGet<any>(
      `/api/hr/evaluations/bonus-recommendation?period=${encodeURIComponent(period)}&poolKrw=${pool}`
    );
    hrBonusLast = { period, pool };
    if (!box) return;
    const rows: any[] = res.rows || [];
    const th = 'py-1.5 font-medium';
    box.innerHTML = rows.length
      ? `<table class="w-full text-left mt-1">
          <thead class="text-[var(--muted-foreground)] border-b border-[var(--card-border)]"><tr><th class="${th}">임직원</th><th class="${th}">등급</th><th class="${th} text-right">기본급</th><th class="${th} text-right">현재 개별 보너스</th><th class="${th} text-right">추천액</th></tr></thead>
          <tbody class="divide-y divide-[var(--card-border)]">${rows
            .map(
              (r) => `<tr><td class="py-1.5">${escHtml(r.empName)}</td><td class="py-1.5 font-semibold">${escHtml(r.grade)} <span class="font-normal text-[var(--muted-foreground)]">×${r.weight}</span></td><td class="py-1.5 text-right tabular-nums">${fmt(r.baseSalaryKrw)}</td><td class="py-1.5 text-right tabular-nums text-[var(--muted-foreground)]">${fmt(r.currentCustomBonusKrw)}</td><td class="py-1.5 text-right tabular-nums font-semibold">${fmt(r.recommendedKrw)}</td></tr>`
            )
            .join('')}</tbody></table>
          <div class="mt-1.5 text-[var(--muted-foreground)]">배분 ${fmt(res.allocatedKrw)} · 절사 잔액 ${fmt(res.unallocatedKrw)}${res.excludedEmployees?.length ? ` · 미확정 제외 ${res.excludedEmployees.length}명` : ''}</div>`
      : '<div class="text-[var(--muted-foreground)]">이 기간에 승인된 평가가 없어 추천할 금액이 없습니다.</div>';
  } catch (err: any) {
    showToast(err?.message || '보너스 추천 계산 실패');
  }
}

async function applyHrBonusRecommendation(): Promise<void> {
  const period = hrTalentEval?.period || '';
  const pool = Number((document.getElementById('hr-bonus-pool') as HTMLInputElement | null)?.value || 0);
  if (!hrBonusLast || hrBonusLast.period !== period || hrBonusLast.pool !== pool) {
    showToast('추천액을 먼저 계산해 확인한 뒤 반영하세요.');
    return;
  }
  if (!confirm(`${period} 승인 등급 기준 추천액으로 개별 보너스 금액을 덮어씁니다. 계속할까요?`)) return;
  try {
    const res = await apiPost<any>('/api/hr/evaluations/bonus-recommendation/apply', { period, poolKrw: pool });
    const boot = await apiGet<any>('/api/bootstrap');
    if (Array.isArray(boot.employees)) {
      employeesSample = boot.employees;
      renderPayrollSim();
    }
    showToast(`${res.appliedCount}명의 개별 보너스에 합계 ${fmt(res.allocatedKrw)}을 반영했습니다.`);
    await loadHrBonusRecommendation();
  } catch (err: any) {
    showToast(err?.message || '개별 보너스 반영 실패');
  }
}

function renderHrTrainings(): void {
  const tr = hrTalentTrain;
  if (!tr) return;
  const k = tr.kpis || {};
  const kBox = document.getElementById('hr-train-kpis');
  if (kBox) {
    kBox.innerHTML =
      hrTalentTile(
        '법정교육 이수율',
        `${k.statutoryCompletionPct || 0}%`,
        (k.statutoryCompletionPct || 0) >= 100 ? 'text-[var(--success)]' : 'text-[var(--warning)]'
      ) +
      hrTalentTile('5개 과정 모두 이수', `${k.fullyDoneEmployeeCount || 0} / ${k.employeeCount || 0}명`) +
      hrTalentTile('자격증 30일 이내 만료', `${k.certDueSoonCount || 0}건`, k.certDueSoonCount ? 'text-[var(--warning)]' : '') +
      hrTalentTile('자격증 만료', `${k.certExpiredCount || 0}건`, k.certExpiredCount ? 'text-[var(--error)]' : '');
  }
  const yEl = document.getElementById('hr-train-year');
  if (yEl) yEl.textContent = String(tr.refYear);
  const courses: any[] = tr.courses || [];
  const head = document.getElementById('hr-train-thead');
  if (head) {
    head.innerHTML = `<tr><th class="p-2.5 font-medium">임직원</th>${courses
      .map(
        (c) =>
          `<th class="p-2.5 font-medium text-center" title="${escHtml(c.basis)}">${escHtml(String(c.title).replace('직장 내 ', '').replace(/교육$/, ''))}</th>`
      )
      .join('')}<th class="p-2.5 font-medium text-right">이수</th></tr>`;
  }
  const body = document.getElementById('hr-train-tbody');
  if (body) {
    const matrix: any[] = tr.statutoryMatrix || [];
    body.innerHTML = matrix.length
      ? matrix
          .map(
            (m) => `<tr class="hover:bg-[var(--content)]/50">
          <td class="p-2.5 whitespace-nowrap"><span class="font-medium">${escHtml(m.empName)}</span> <span class="text-[10px] text-[var(--muted-foreground)]">${escHtml(m.deptName)}</span></td>
          ${courses
            .map((c) => {
              const x = m.courses?.[c.code];
              return `<td class="p-2.5 text-center tabular-nums">${
                x?.done
                  ? `<span class="text-[var(--success)] font-semibold" title="${escHtml(x.completedDate)}">${escHtml(String(x.completedDate).slice(5))}</span>`
                  : '<span class="text-[var(--warning)]">미이수</span>'
              }</td>`;
            })
            .join('')}
          <td class="p-2.5 text-right tabular-nums">${m.doneCount}/${courses.length}</td>
        </tr>`
          )
          .join('')
      : `<tr><td colspan="${courses.length + 2}" class="py-6 text-center text-[var(--muted-foreground)]">조회 범위 안에 임직원이 없습니다.</td></tr>`;
  }
  const certBody = document.getElementById('hr-cert-tbody');
  if (certBody) {
    const badge: Record<string, [string, string]> = {
      EXPIRED: ['만료', 'bg-[var(--error)]/15 text-[var(--error)]'],
      DUE_SOON: ['만료 임박', 'bg-[var(--warning)]/15 text-[var(--warning)]'],
      VALID: ['유효', 'bg-[var(--success)]/15 text-[var(--success)]'],
    };
    const certs: any[] = tr.certificates || [];
    certBody.innerHTML = certs.length
      ? certs
          .map((c) => {
            const [lbl, cls] = badge[c.status] || badge.VALID;
            const canDel = hasPerm('hr_admin') || c.empId === tr.myEmpId;
            return `<tr class="hover:bg-[var(--content)]/50">
              <td class="p-2.5 whitespace-nowrap font-medium">${escHtml(c.empName)}</td>
              <td class="p-2.5">${escHtml(c.title)}${c.evidenceNote ? `<div class="text-[10px] text-[var(--muted-foreground)]">${escHtml(c.evidenceNote)}</div>` : ''}</td>
              <td class="p-2.5 whitespace-nowrap tabular-nums">${escHtml(c.completedDate || '-')}</td>
              <td class="p-2.5 whitespace-nowrap tabular-nums">${escHtml(c.expiryDate)}${c.daysLeft !== null && c.daysLeft >= 0 ? ` <span class="text-[10px] text-[var(--muted-foreground)]">D-${c.daysLeft}</span>` : ''}</td>
              <td class="p-2.5 whitespace-nowrap"><span class="px-1.5 py-0.5 rounded text-[10px] font-semibold ${cls}">${lbl}</span></td>
              <td class="p-2.5 text-right whitespace-nowrap">${canDel ? `<button type="button" onclick="deleteHrTraining('${escHtml(c.id)}')" class="btn-secondary h-6 px-2 rounded text-[10px]">삭제</button>` : ''}</td>
            </tr>`;
          })
          .join('')
      : `<tr><td colspan="6" class="py-6 text-center text-[var(--muted-foreground)]">등록된 자격증이 없습니다.</td></tr>`;
  }
  const empSel = document.getElementById('hr-train-emp') as HTMLSelectElement | null;
  if (empSel) {
    const prev = empSel.value;
    const list: any[] = hasPerm('hr_admin')
      ? tr.statutoryMatrix || []
      : (tr.statutoryMatrix || []).filter((m: any) => m.empId === tr.myEmpId);
    empSel.innerHTML = list
      .map(
        (m) =>
          `<option value="${escHtml(m.empId)}" ${m.empId === (prev || tr.myEmpId) ? 'selected' : ''}>${escHtml(m.empName)} (${escHtml(m.empId)})</option>`
      )
      .join('');
  }
  const cSel = document.getElementById('hr-train-course') as HTMLSelectElement | null;
  if (cSel && !cSel.options.length) {
    cSel.innerHTML = courses
      .map((c) => `<option value="${escHtml(c.code)}">${escHtml(c.title)} · ${escHtml(c.basis)}</option>`)
      .join('');
  }
  const doneEl = document.getElementById('hr-train-done') as HTMLInputElement | null;
  if (doneEl && !doneEl.value) doneEl.value = localIsoDate();
}

function onHrTrainKindChange(): void {
  const cert = (document.getElementById('hr-train-kind') as HTMLSelectElement | null)?.value === 'CERT';
  document.getElementById('hr-train-course-wrap')?.classList.toggle('hidden', cert);
  document.getElementById('hr-train-title-wrap')?.classList.toggle('hidden', !cert);
  document.getElementById('hr-train-exp-wrap')?.classList.toggle('hidden', !cert);
}

async function submitHrTraining(): Promise<void> {
  const val = (id: string) => (document.getElementById(id) as HTMLInputElement | HTMLSelectElement | null)?.value || '';
  const kind = val('hr-train-kind');
  const body: Record<string, string> = {
    empId: val('hr-train-emp'),
    kind,
    completedDate: val('hr-train-done'),
    evidenceNote: val('hr-train-note'),
  };
  if (kind === 'CERT') {
    body.title = val('hr-train-title');
    body.expiryDate = val('hr-train-exp');
  } else {
    body.courseCode = val('hr-train-course');
  }
  try {
    await apiPost('/api/hr/trainings', body);
    showToast(kind === 'CERT' ? '자격증을 등록했습니다.' : '법정교육 이수를 기록했습니다.');
    ['hr-train-title', 'hr-train-exp', 'hr-train-note'].forEach((id) => {
      const el = document.getElementById(id) as HTMLInputElement | null;
      if (el) el.value = '';
    });
    await loadHrTalent();
  } catch (err: any) {
    showToast(err?.message || '교육·자격 등록 실패');
  }
}

async function deleteHrTraining(id: string): Promise<void> {
  if (!confirm('이 교육·자격 기록을 삭제할까요?')) return;
  try {
    await apiDelete(`/api/hr/trainings/${encodeURIComponent(id)}`);
    showToast('기록을 삭제했습니다.');
    await loadHrTalent();
  } catch (err: any) {
    showToast(err?.message || '삭제 실패');
  }
}

async function postHrSeveranceAccrual(): Promise<void> {
  const refDate = (document.getElementById('hr-ret-date') as HTMLInputElement | null)?.value || '';
  if (!confirm('보충법 설정액을 이번 달 말일자 대체전표로 원장에 반영합니다. 같은 달은 한 번만 반영됩니다. 계속할까요?')) return;
  try {
    const res = await apiPost<any>('/api/hr/retirement-accrual/post', { refDate });
    showToast(`퇴직급여충당부채 ${fmt(res.amountKrw)} 원장 반영 (${res.txId})`);
    await Promise.all([loadHrRetirement(), loadAuthenticatedAppDataRefreshLedger()]);
  } catch (err: any) {
    showToast(err?.message || '원장 반영 실패');
  }
}

async function toggleHrInsuranceTask(taskId: string, done: boolean): Promise<void> {
  try {
    await apiPost(`/api/hr/insurance-tasks/${encodeURIComponent(taskId)}/done`, { done });
    showToast(done ? '신고 처리 완료로 기록했습니다.' : '완료 기록을 취소했습니다.');
    await loadHrCompliance();
  } catch (err: any) {
    showToast(err?.message || '신고 처리 기록 실패');
  }
}

async function saveHrManualPunch(): Promise<void> {
  const val = (id: string) => (document.getElementById(id) as HTMLInputElement | HTMLSelectElement | null)?.value || '';
  const payload = {
    empId: val('hr-mp-emp'),
    workDate: val('hr-mp-date'),
    regularHours: Number(val('hr-mp-reg') || 0),
    overtimeHours: Number(val('hr-mp-ot') || 0),
    nightHours: Number(val('hr-mp-night') || 0),
    holidayHours: Number(val('hr-mp-hol') || 0),
    note: val('hr-mp-note').trim(),
  };
  if (!payload.empId || !payload.workDate) {
    showToast('직원과 근무일을 선택하세요.');
    return;
  }
  try {
    const res = await apiPost<any>('/api/hr/punches/manual', payload);
    showToast(`출퇴근 보정 저장 (${res.punch?.empName || ''} · ${res.punch?.workDate || ''} · ${res.punch?.totalHours || 0}h)`);
    await loadHrTime52h();
  } catch (err: any) {
    showToast(err?.message || '출퇴근 보정 실패');
  }
}

function populateHrAppointmentAndDocSelectors(): void {
  const empPool = employeesSample.length > 0 ? employeesSample : cachedHrEmployees;
  const empOpts = empPool
    .map((e: any) => `<option value="${escHtml(e.id || e.empId)}">${escHtml(e.name)} (${escHtml(e.id || e.empId)})</option>`)
    .join('');
  ['hr-appt-emp', 'hr-doc-emp'].forEach((sid) => {
    const sel = document.getElementById(sid) as HTMLSelectElement | null;
    if (sel) {
      const prev = sel.value;
      sel.innerHTML = empOpts || `<option value="">직원 없음</option>`;
      if (prev && Array.from(sel.options).some((o) => o.value === prev)) sel.value = prev;
    }
  });
  const dSel = document.getElementById('hr-appt-dept') as HTMLSelectElement | null;
  if (dSel) {
    dSel.innerHTML = `<option value="">변경 안함</option>` + cachedHrDepartments.map((d) => `<option value="${escHtml(d.id)}">${escHtml(d.name)}</option>`).join('');
  }
  const rSel = document.getElementById('hr-appt-role') as HTMLSelectElement | null;
  if (rSel) {
    rSel.innerHTML = `<option value="">변경 안함</option>` + jobRolesCatalog.map((r) => `<option value="${escHtml(r.id)}">${escHtml(r.name)}</option>`).join('');
  }
}

async function loadHrAppointmentsAndDocs(): Promise<void> {
  if (!canAccessTab('hr')) return;
  try {
    const [appRes, docRes] = await Promise.all([
      apiGet<any>('/api/hr/appointments'),
      apiGet<any>('/api/hr/documents'),
    ]);
    cachedHrAppointments = appRes.appointments || [];
    cachedHrDocuments = docRes.documents || [];
    const canAdmin = hasPerm('hr_admin');
    const appTypeLbl: Record<string, string> = {
      HIRE: '신규채용',
      TRANSFER: '부서이동',
      PROMOTION: '승진·직무변경',
      SALARY: '급여조정',
      LEAVE_ABS: '휴직',
      RETURN: '복직',
      RESIGN: '퇴직발령',
    };
    const aBody = document.getElementById('hr-appt-tbody');
    if (aBody) {
      aBody.innerHTML = cachedHrAppointments.length
        ? cachedHrAppointments
            .map((a) => {
              const salCell =
                a.newSalaryKrw === null || a.newSalaryKrw === undefined
                  ? '-'
                  : a.prevSalaryKrw !== a.newSalaryKrw
                    ? `${fmt(a.prevSalaryKrw)} → ${fmt(a.newSalaryKrw)}`
                    : fmt(a.newSalaryKrw);
              return `<tr class="hover:bg-[var(--content)]/50">
                <td class="p-2.5 whitespace-nowrap"><div class="font-mono font-semibold">${escHtml(a.appNo)}</div><div class="text-[10px] text-[var(--muted-foreground)] tabular-nums">${escHtml(a.effectiveDate)}</div></td>
                <td class="p-2.5 whitespace-nowrap"><div class="font-medium">${escHtml(a.empName)}</div><span class="px-1.5 py-0.5 rounded bg-[var(--content)] border border-[var(--card-border)] text-[10px]">${escHtml(appTypeLbl[a.appType] || a.appType)}</span></td>
                <td class="p-2.5 whitespace-nowrap text-[11px]"><div>${escHtml(a.fromDeptName)} → <strong>${escHtml(a.toDeptName)}</strong></div><div class="text-[var(--muted-foreground)]">${escHtml(a.fromRoleName)} → ${escHtml(a.toRoleName)} ${a.toJobGrade ? `(${escHtml(a.toJobGrade)})` : ''}</div></td>
                <td class="p-2.5 text-right tabular-nums whitespace-nowrap">${salCell}</td>
                <td class="p-2.5 text-[11px] text-[var(--muted-foreground)]">${escHtml(a.reason || '-')}</td>
                <td class="p-2.5 text-right whitespace-nowrap"><div class="table-action-group">${canAdmin ? `<button type="button" onclick="deleteHrAppointmentRow('${escHtml(a.id)}')" class="btn-secondary h-6 px-2 rounded text-[10px] text-[var(--error)]">삭제</button>` : '-'}</div></td>
              </tr>`;
            })
            .join('')
        : `<tr><td colspan="6" class="py-5 text-center text-[var(--muted-foreground)]">등록된 인사발령 이력이 없습니다.</td></tr>`;
    }

    const dBody = document.getElementById('hr-docs-tbody');
    if (dBody) {
      dBody.innerHTML = cachedHrDocuments.length
        ? cachedHrDocuments
            .map((d) => {
              const stCls =
                d.state === 'SIGNED' || d.state === 'ISSUED'
                  ? 'bg-[var(--success)]/15 text-[var(--success)]'
                  : 'bg-[var(--warning)]/15 text-[var(--warning)]';
              const stTxt = d.state === 'SIGNED' ? '전자동의완료' : d.state === 'PENDING_SIGN' ? '서명대기' : '발급완료';
              return `<tr class="hover:bg-[var(--content)]/50">
                <td class="p-2.5 whitespace-nowrap"><div class="font-mono font-semibold">${escHtml(d.docNo)}</div><div class="text-[10px] text-[var(--muted-foreground)] tabular-nums">${escHtml(d.issuedDate)}</div></td>
                <td class="p-2.5 whitespace-nowrap"><div class="font-medium">${escHtml(d.title)}</div><div class="text-[10px] text-[var(--muted-foreground)]">${escHtml(d.docTypeLabel)}</div></td>
                <td class="p-2.5 whitespace-nowrap">${escHtml(d.deptName)} · ${escHtml(d.roleName)}</td>
                <td class="p-2.5 text-[11px] text-[var(--muted-foreground)]">${escHtml(d.purpose || '-')}</td>
                <td class="p-2.5 whitespace-nowrap"><span class="px-1.5 py-0.5 rounded text-[10px] font-semibold ${stCls}">${stTxt}</span>${d.signatureHash ? `<div class="font-mono text-[9px] text-[var(--muted-foreground)] mt-0.5">${escHtml(d.signatureHash.slice(0, 12))}...</div>` : ''}</td>
                <td class="p-2.5 text-right whitespace-nowrap"><div class="table-action-group"><button type="button" onclick="openHrDocumentPreview('${escHtml(d.id)}')" class="btn-secondary h-6 px-2 rounded text-[10px]">열람·인쇄</button>${d.state === 'PENDING_SIGN' ? `<button type="button" onclick="signHrDocumentNow('${escHtml(d.id)}')" class="btn-primary h-6 px-2 rounded text-[10px]">전자동의</button>` : ''}${canAdmin && d.state !== 'SIGNED' ? `<button type="button" onclick="deleteHrDocumentRow('${escHtml(d.id)}')" class="btn-secondary h-6 px-2 rounded text-[10px] text-[var(--error)]">삭제</button>` : ''}</div></td>
              </tr>`;
            })
            .join('')
        : `<tr><td colspan="6" class="py-5 text-center text-[var(--muted-foreground)]">발급된 인사 증명서·근로계약서가 없습니다.</td></tr>`;
    }
  } catch {}
}

async function openHrProfileModal(empId: string): Promise<void> {
  try {
    const res = await apiGet<any>(`/api/hr/employees/${encodeURIComponent(empId)}/profile`);
    const p = res.profile || {};
    const canAdmin = hasPerm('hr_admin');
    (document.getElementById('hr-prof-emp-id') as HTMLInputElement).value = p.empId || '';
    const tEl = document.getElementById('hr-prof-title');
    if (tEl) tEl.textContent = `통합 인사기록카드 — ${p.name} (${p.empId})`;
    const sEl = document.getElementById('hr-prof-sub');
    if (sEl) sEl.textContent = `${p.deptName || '미배정'} · ${p.roleName || p.employmentType} · 입사 ${p.hireDate || '-'}`;

    const dSel = document.getElementById('hr-prof-dept') as HTMLSelectElement;
    dSel.innerHTML = `<option value="">미배정</option>` + cachedHrDepartments.map((d) => `<option value="${escHtml(d.id)}">${escHtml(d.name)}</option>`).join('');
    dSel.value = p.deptId || '';
    dSel.disabled = !canAdmin;

    const rSel = document.getElementById('hr-prof-role') as HTMLSelectElement;
    rSel.innerHTML = `<option value="">미지정</option>` + jobRolesCatalog.map((r) => `<option value="${escHtml(r.id)}">${escHtml(r.name)}</option>`).join('');
    rSel.value = p.roleId || '';
    rSel.disabled = !canAdmin;

    const mSel = document.getElementById('hr-prof-mgr') as HTMLSelectElement;
    const pool = employeesSample.length > 0 ? employeesSample : cachedHrEmployees;
    mSel.innerHTML = `<option value="">미지정</option>` + pool.filter((e: any) => (e.id || e.empId) !== p.empId).map((e: any) => `<option value="${escHtml(e.id || e.empId)}">${escHtml(e.name)} (${escHtml(e.id || e.empId)})</option>`).join('');
    mSel.value = p.managerEmpId || '';
    mSel.disabled = !canAdmin;

    const emailEl = document.getElementById('hr-prof-email') as HTMLInputElement;
    emailEl.value = p.email || '';
    emailEl.disabled = !canAdmin;
    const gradeEl = document.getElementById('hr-prof-grade') as HTMLInputElement;
    gradeEl.value = p.jobGrade || '';
    gradeEl.disabled = !canAdmin;
    const schedEl = document.getElementById('hr-prof-sched') as HTMLSelectElement;
    schedEl.value = p.workScheduleType || 'STANDARD_9_18';
    schedEl.disabled = !canAdmin;
    document.getElementById('hr-prof-sync-wrap')?.classList.toggle('hidden', !canAdmin);

    (document.getElementById('hr-prof-phone') as HTMLInputElement).value = p.phone || '';
    (document.getElementById('hr-prof-emerg') as HTMLInputElement).value = p.emergencyContact || '';
    (document.getElementById('hr-prof-bank') as HTMLInputElement).value = p.bankName || '';
    (document.getElementById('hr-prof-acct') as HTMLInputElement).value = p.bankAccountMasked || '';

    document.getElementById('hr-profile-modal')?.classList.remove('hidden');
  } catch (err: any) {
    showToast(err?.message || '인사기록카드 조회 실패');
  }
}

function closeHrProfileModal(): void {
  document.getElementById('hr-profile-modal')?.classList.add('hidden');
}

async function saveHrProfileModal(): Promise<void> {
  const empId = (document.getElementById('hr-prof-emp-id') as HTMLInputElement | null)?.value || '';
  if (!empId) return;
  try {
    const payload: Record<string, any> = {
      phone: (document.getElementById('hr-prof-phone') as HTMLInputElement | null)?.value.trim() || '',
      emergencyContact: (document.getElementById('hr-prof-emerg') as HTMLInputElement | null)?.value.trim() || '',
      bankName: (document.getElementById('hr-prof-bank') as HTMLInputElement | null)?.value.trim() || '',
      bankAccountMasked: (document.getElementById('hr-prof-acct') as HTMLInputElement | null)?.value.trim() || '',
    };
    if (hasPerm('hr_admin')) {
      payload.email = (document.getElementById('hr-prof-email') as HTMLInputElement | null)?.value.trim() || '';
      payload.deptId = (document.getElementById('hr-prof-dept') as HTMLSelectElement | null)?.value || '';
      payload.roleId = (document.getElementById('hr-prof-role') as HTMLSelectElement | null)?.value || '';
      payload.jobGrade = (document.getElementById('hr-prof-grade') as HTMLInputElement | null)?.value.trim() || '';
      payload.managerEmpId = (document.getElementById('hr-prof-mgr') as HTMLSelectElement | null)?.value || '';
      payload.workScheduleType = (document.getElementById('hr-prof-sched') as HTMLSelectElement | null)?.value || 'STANDARD_9_18';
      payload.syncUserRole = Boolean((document.getElementById('hr-prof-sync-user') as HTMLInputElement | null)?.checked);
    }
    await apiPut(`/api/hr/employees/${encodeURIComponent(empId)}/profile`, payload);
    closeHrProfileModal();
    await loadHrOverview();
    if (isCurrentUserAdmin) void loadManagedUsers();
    showToast('통합 인사기록카드가 저장되었습니다.');
  } catch (err: any) {
    showToast(err?.message || '인사기록카드 저장 실패');
  }
}

async function submitHrAppointment(): Promise<void> {
  const empId = (document.getElementById('hr-appt-emp') as HTMLSelectElement | null)?.value || '';
  if (!empId) {
    showToast('대상 직원을 선택하세요.');
    return;
  }
  const salRaw = (document.getElementById('hr-appt-salary') as HTMLInputElement | null)?.value.trim() || '';
  try {
    const res = await apiPost<any>('/api/hr/appointments', {
      empId,
      appType: (document.getElementById('hr-appt-type') as HTMLSelectElement | null)?.value || 'TRANSFER',
      effectiveDate: (document.getElementById('hr-appt-date') as HTMLInputElement | null)?.value || '',
      toDeptId: (document.getElementById('hr-appt-dept') as HTMLSelectElement | null)?.value || '',
      toRoleId: (document.getElementById('hr-appt-role') as HTMLSelectElement | null)?.value || '',
      toJobGrade: (document.getElementById('hr-appt-grade') as HTMLInputElement | null)?.value.trim() || undefined,
      newSalaryKrw: salRaw ? Number(salRaw) : undefined,
      reason: (document.getElementById('hr-appt-reason') as HTMLInputElement | null)?.value.trim() || '',
      syncUserRole: Boolean((document.getElementById('hr-appt-sync-user') as HTMLInputElement | null)?.checked),
    });
    const boot = await apiGet<any>('/api/bootstrap');
    if (Array.isArray(boot.employees)) {
      employeesSample = boot.employees;
      renderPayrollSim();
    }
    await loadHrOverview();
    await loadHrAppointmentsAndDocs();
    if (isCurrentUserAdmin) void loadManagedUsers();
    showToast(`인사발령 ${res.appointment?.appNo} 확정 · 급여 마스터 자동 반영`);
  } catch (err: any) {
    showToast(err?.message || '인사발령 처리 실패');
  }
}

async function deleteHrAppointmentRow(appId: string): Promise<void> {
  try {
    await apiDelete(`/api/hr/appointments/${encodeURIComponent(appId)}`);
    await loadHrAppointmentsAndDocs();
    showToast('발령 이력이 삭제되었습니다.');
  } catch (err: any) {
    showToast(err?.message || '발령 이력 삭제 실패');
  }
}

async function issueHrDocumentNow(): Promise<void> {
  try {
    const res = await apiPost<any>('/api/hr/documents', {
      empId: (document.getElementById('hr-doc-emp') as HTMLSelectElement | null)?.value || '',
      docType: (document.getElementById('hr-doc-type') as HTMLSelectElement | null)?.value || 'EMPLOYMENT_CERT',
      purpose: (document.getElementById('hr-doc-purpose') as HTMLInputElement | null)?.value.trim() || '',
    });
    await loadHrAppointmentsAndDocs();
    openHrDocumentPreview(res.document?.id);
    showToast(`${res.document?.docNo} 발급 완료`);
  } catch (err: any) {
    showToast(err?.message || '인사 문서 발급 실패');
  }
}

async function quickIssueOwnCert(docType: 'EMPLOYMENT_CERT' | 'CAREER_CERT' = 'EMPLOYMENT_CERT', empId = ''): Promise<void> {
  try {
    const res = await apiPost<any>('/api/hr/documents', { docType, empId });
    setHrSubTab('PROFILE');
    await loadHrAppointmentsAndDocs();
    openHrDocumentPreview(res.document?.id);
    showToast(`${res.document?.docNo} 증명서가 발급되었습니다.`);
  } catch (err: any) {
    showToast(err?.message || '증명서 발급 실패');
  }
}

function openHrDocumentPreview(docId: string): void {
  const doc = cachedHrDocuments.find((d) => String(d.id) === String(docId));
  if (!doc) return;
  activePreviewHrDocId = String(doc.id);
  const b = doc.body || {};
  const head = document.getElementById('hr-doc-pv-head');
  if (head) head.textContent = `${doc.title} (${doc.docNo})`;
  const signBtn = document.getElementById('btn-hr-doc-pv-sign');
  if (signBtn) signBtn.classList.toggle('hidden', doc.state !== 'PENDING_SIGN');

  const isContract = doc.docType === 'LABOR_CONTRACT' || doc.docType === 'SALARY_CONTRACT';
  const contractBlock = isContract
    ? `<div class="p-3 rounded border border-slate-300 bg-slate-50 space-y-1 text-xs">
        <div class="font-bold">계약 급여 및 근로 조건</div>
        <div>• 기본 월 급여: <strong>${fmt(b.baseSalaryKrw || 0)}</strong> (비과세 식대 ${fmt(b.nonTaxMealKrw || 0)} / 차량 ${fmt(b.nonTaxCarKrw || 0)})</div>
        <div>• 근로시간·규정: ${escHtml(b.contractNotes || '주 40시간 기준, 근로기준법 및 4대보험 준수')}</div>
      </div>`
    : `<div class="py-4 text-center text-sm font-medium border-y border-slate-200">위 직원은 당사에 재직(${escHtml(b.hireDate || '-')} ~ ${escHtml(b.resignDate || '현재')})하고 있음을 증명합니다.</div>`;

  const sigBlock =
    doc.state === 'SIGNED'
      ? `<div class="p-2.5 rounded border border-emerald-300 bg-emerald-50 text-[11px] text-emerald-900">
          전자서명 완료: ${escHtml(doc.signedByEmail)} (${escHtml(String(doc.signedAt || '').slice(0, 19).replace('T', ' '))}) · 검증해시 <span class="font-mono">${escHtml(String(doc.signatureHash || '').slice(0, 24))}...</span>
        </div>`
      : '';

  const sheet = document.getElementById('hr-doc-pv-sheet');
  if (sheet) {
    sheet.innerHTML = `
      <div class="flex items-start justify-between border-b-2 border-slate-800 pb-3">
        <div>
          <div class="text-lg font-bold tracking-wide">${escHtml(doc.docTypeLabel)}</div>
          <div class="text-[11px] text-slate-500 font-mono">문서번호: ${escHtml(doc.docNo)}</div>
        </div>
        <div class="text-right text-[11px] text-slate-600">발급일: ${escHtml(doc.issuedDate)}</div>
      </div>
      <table class="w-full border border-slate-300 text-xs">
        <tbody>
          <tr class="border-b border-slate-300"><th class="p-2 bg-slate-100 text-left w-28">성명 · 사번</th><td class="p-2">${escHtml(b.empName || doc.empName)} (${escHtml(b.empId || doc.empId)})</td><th class="p-2 bg-slate-100 text-left w-24">소속 부서</th><td class="p-2">${escHtml(b.deptName || doc.deptName)}</td></tr>
          <tr class="border-b border-slate-300"><th class="p-2 bg-slate-100 text-left">직무 · 직위</th><td class="p-2">${escHtml(b.roleName || doc.roleName)} (${escHtml(b.jobGrade || '-')})</td><th class="p-2 bg-slate-100 text-left">입사일</th><td class="p-2">${escHtml(b.hireDate || '-')}</td></tr>
          <tr><th class="p-2 bg-slate-100 text-left">발급 용도</th><td colspan="3" class="p-2">${escHtml(b.purpose || doc.purpose || '-')}</td></tr>
        </tbody>
      </table>
      ${contractBlock}
      ${sigBlock}
      <div class="pt-4 text-right space-y-1">
        <div class="text-sm font-bold">${escHtml(b.companyName || '주식회사')}</div>
        <div class="text-[11px] text-slate-500">소재지: ${escHtml(b.companyRegion || '서울')} · 업종: ${escHtml(b.businessCode || '-')}</div>
      </div>`;
  }
  document.getElementById('hr-doc-preview-modal')?.classList.remove('hidden');
}

function closeHrDocumentPreview(): void {
  activePreviewHrDocId = '';
  document.getElementById('hr-doc-preview-modal')?.classList.add('hidden');
}

function printHrDocumentPreview(): void {
  window.print();
}

async function signHrDocumentNow(docId: string): Promise<void> {
  try {
    const res = await apiPost<any>(`/api/hr/documents/${encodeURIComponent(docId)}/sign`, {});
    await loadHrAppointmentsAndDocs();
    if (activePreviewHrDocId === docId) openHrDocumentPreview(docId);
    showToast(`전자동의 서명 완료 (${res.document?.docNo})`);
  } catch (err: any) {
    showToast(err?.message || '전자서명 실패');
  }
}

async function signHrDocumentFromPreview(): Promise<void> {
  if (!activePreviewHrDocId) return;
  await signHrDocumentNow(activePreviewHrDocId);
}

async function deleteHrDocumentRow(docId: string): Promise<void> {
  try {
    await apiDelete(`/api/hr/documents/${encodeURIComponent(docId)}`);
    await loadHrAppointmentsAndDocs();
    showToast('문서가 삭제되었습니다.');
  } catch (err: any) {
    showToast(err?.message || '문서 삭제 실패');
  }
}

function resetHrDepartmentForm(): void {
  (document.getElementById('hr-dept-id') as HTMLInputElement).value = '';
  (document.getElementById('hr-dept-code') as HTMLInputElement).value = '';
  (document.getElementById('hr-dept-code') as HTMLInputElement).disabled = false;
  (document.getElementById('hr-dept-name') as HTMLInputElement).value = '';
  (document.getElementById('hr-dept-parent') as HTMLSelectElement).value = '';
  (document.getElementById('hr-dept-mgr') as HTMLSelectElement).value = '';
  (document.getElementById('hr-dept-cc') as HTMLInputElement).value = '';
  const t = document.getElementById('hr-dept-form-title');
  if (t) t.textContent = '부서·팀 등록';
}

function editHrDepartment(deptId: string): void {
  const d = cachedHrDepartments.find((x) => x.id === deptId);
  if (!d) return;
  (document.getElementById('hr-dept-id') as HTMLInputElement).value = d.id;
  const codeEl = document.getElementById('hr-dept-code') as HTMLInputElement;
  codeEl.value = d.deptCode || '';
  codeEl.disabled = true;
  (document.getElementById('hr-dept-name') as HTMLInputElement).value = d.name || '';
  (document.getElementById('hr-dept-parent') as HTMLSelectElement).value = d.parentId || '';
  (document.getElementById('hr-dept-mgr') as HTMLSelectElement).value = d.managerEmpId || '';
  (document.getElementById('hr-dept-cc') as HTMLInputElement).value = d.costCenterCode || '';
  const t = document.getElementById('hr-dept-form-title');
  if (t) t.textContent = `부서 수정 (${d.name})`;
}

async function saveHrDepartment(): Promise<void> {
  const id = (document.getElementById('hr-dept-id') as HTMLInputElement | null)?.value.trim() || '';
  const body = {
    deptCode: (document.getElementById('hr-dept-code') as HTMLInputElement | null)?.value.trim().toUpperCase() || '',
    name: (document.getElementById('hr-dept-name') as HTMLInputElement | null)?.value.trim() || '',
    parentId: (document.getElementById('hr-dept-parent') as HTMLSelectElement | null)?.value || '',
    managerEmpId: (document.getElementById('hr-dept-mgr') as HTMLSelectElement | null)?.value || '',
    costCenterCode: (document.getElementById('hr-dept-cc') as HTMLInputElement | null)?.value.trim().toUpperCase() || '',
  };
  try {
    if (id) {
      await apiPut(`/api/hr/departments/${encodeURIComponent(id)}`, body);
      showToast(`부서 '${body.name}' 수정 완료`);
    } else {
      await apiPost('/api/hr/departments', body);
      showToast(`부서 '${body.name}' 등록 완료`);
    }
    resetHrDepartmentForm();
    await loadHrOverview();
  } catch (err: any) {
    showToast(err?.message || '부서 저장 실패');
  }
}

async function deleteHrDepartmentRow(deptId: string): Promise<void> {
  const d = cachedHrDepartments.find((x) => x.id === deptId);
  if (!window.confirm(`'${d?.name || deptId}' 부서를 삭제하시겠습니까?`)) return;
  try {
    await apiDelete(`/api/hr/departments/${encodeURIComponent(deptId)}`);
    resetHrDepartmentForm();
    await loadHrOverview();
    showToast('부서가 삭제되었습니다.');
  } catch (err: any) {
    showToast(err?.message || '부서 삭제 실패');
  }
}

function renderJobRolePermGrid(selectedKeys: string[]): void {
  const wrap = document.getElementById('jr-perms-list');
  if (!wrap) return;
  const sel = new Set(selectedKeys);
  wrap.innerHTML = PERMISSION_CATALOG.map((p) => {
    const on = sel.has(p.key);
    return `<label class="flex items-start gap-1.5 p-1.5 rounded bg-[var(--content)]/60 border border-[var(--card-border)] cursor-pointer text-[11px]">
      <input type="checkbox" name="jr-perm" value="${escHtml(p.key)}" ${on ? 'checked' : ''} class="mt-0.5 accent-[var(--primary)] shrink-0" />
      <span class="leading-tight">${escHtml(p.label)}</span>
    </label>`;
  }).join('');
}

function onJobRoleAccessLevelChange(): void {
  const lvl = (document.getElementById('jr-access-level') as HTMLSelectElement | null)?.value || 'USER';
  document.getElementById('jr-perms-box')?.classList.toggle('hidden', lvl === 'ADMIN');
}

function resetJobRoleForm(): void {
  (document.getElementById('jr-id') as HTMLInputElement).value = '';
  (document.getElementById('jr-name') as HTMLInputElement).value = '';
  (document.getElementById('jr-category') as HTMLSelectElement).value = '리더·관리직';
  (document.getElementById('jr-access-level') as HTMLSelectElement).value = 'USER';
  (document.getElementById('jr-tier') as HTMLSelectElement).value = '2';
  (document.getElementById('jr-sort') as HTMLInputElement).value = '55';
  (document.getElementById('jr-desc') as HTMLInputElement).value = '';
  (document.getElementById('jr-sync-users') as HTMLInputElement).checked = false;
  document.getElementById('jr-sync-wrap')?.classList.add('hidden');
  const titleEl = document.getElementById('jr-form-title');
  if (titleEl) titleEl.textContent = '새 직무 역할 추가';
  renderJobRolePermGrid(DEFAULT_USER_PERMISSIONS);
  onJobRoleAccessLevelChange();
}

function editJobRoleInModal(roleId: string): void {
  const r = jobRolesCatalog.find((x) => x.id === roleId);
  if (!r) return;
  (document.getElementById('jr-id') as HTMLInputElement).value = r.id;
  (document.getElementById('jr-name') as HTMLInputElement).value = r.name || '';
  (document.getElementById('jr-category') as HTMLSelectElement).value = r.category || '실무직';
  (document.getElementById('jr-access-level') as HTMLSelectElement).value = r.defaultAccessLevel || 'USER';
  (document.getElementById('jr-tier') as HTMLSelectElement).value = String(r.approvalTier ?? 0);
  (document.getElementById('jr-sort') as HTMLInputElement).value = String(r.sortOrder ?? 50);
  (document.getElementById('jr-desc') as HTMLInputElement).value = r.description || '';
  (document.getElementById('jr-sync-users') as HTMLInputElement).checked = false;
  document.getElementById('jr-sync-wrap')?.classList.remove('hidden');
  const titleEl = document.getElementById('jr-form-title');
  if (titleEl) titleEl.textContent = `직무 역할 수정 (${r.name})`;
  renderJobRolePermGrid(Array.isArray(r.defaultPermissions) ? r.defaultPermissions : DEFAULT_USER_PERMISSIONS);
  onJobRoleAccessLevelChange();
}

function renderJobRolesModalTable(): void {
  const tbody = document.getElementById('jr-tbody');
  if (!tbody) return;
  tbody.innerHTML = jobRolesCatalog.length
    ? jobRolesCatalog
        .map((r) => {
          const lvl = r.defaultAccessLevel === 'ADMIN' ? '관리자(전체)' : `사용자(${(r.defaultPermissions || []).length}권한)`;
          const delBtn = r.isSystem
            ? `<span class="text-[10px] text-[var(--muted-foreground)] px-1.5">보호</span>`
            : `<button type="button" onclick="requestDeleteJobRole('${escHtml(r.id)}')" class="btn-secondary h-6 px-2 rounded text-[10px] text-[var(--error)]">삭제</button>`;
          return `<tr class="hover:bg-[var(--content)]/50">
            <td class="p-2.5 whitespace-nowrap"><div class="font-semibold">${escHtml(r.name)}</div><div class="font-mono text-[10px] text-[var(--muted-foreground)]">${escHtml(r.roleCode)}</div></td>
            <td class="p-2.5 whitespace-nowrap">${escHtml(r.category)}</td>
            <td class="p-2.5 whitespace-nowrap"><span class="px-1.5 py-0.5 rounded bg-[var(--content)] border border-[var(--card-border)] text-[10px] font-medium">${escHtml(lvl)} · T${r.approvalTier}</span></td>
            <td class="p-2.5 text-[11px] text-[var(--muted-foreground)]">${escHtml(r.description || '-')}</td>
            <td class="p-2.5 text-right tabular-nums whitespace-nowrap">${r.userCount || 0}명</td>
            <td class="p-2.5 text-right whitespace-nowrap"><div class="table-action-group"><button type="button" onclick="editJobRoleInModal('${escHtml(r.id)}')" class="btn-secondary h-6 px-2 rounded text-[10px]">수정</button>${delBtn}</div></td>
          </tr>`;
        })
        .join('')
    : `<tr><td colspan="6" class="py-5 text-center text-[var(--muted-foreground)]">등록된 직무 역할이 없습니다.</td></tr>`;
}

async function openJobRolesModal(editRoleId = ''): Promise<void> {
  if (!hasPerm('hr_admin') && !isCurrentUserAdmin) {
    showToast('직무 역할 편집은 관리자 또는 전사 HR 권한이 필요합니다.');
    return;
  }
  try {
    const res = await apiGet<{ roles: any[] }>('/api/auth/roles');
    applyJobRolesCatalog(res.roles || []);
  } catch {}
  cancelDeleteJobRole();
  renderJobRolesModalTable();
  if (editRoleId) editJobRoleInModal(editRoleId);
  else resetJobRoleForm();
  const modal = document.getElementById('job-roles-modal');
  // 모달 마크업이 설정 탭 안에 있어, 다른 탭에서 열면 숨겨진 부모 때문에 보이지 않았다
  if (modal && modal.parentElement !== document.body) document.body.appendChild(modal);
  modal?.classList.remove('hidden');
}

function closeJobRolesModal(): void {
  cancelDeleteJobRole();
  document.getElementById('job-roles-modal')?.classList.add('hidden');
}

async function saveJobRoleFromModal(): Promise<void> {
  const id = (document.getElementById('jr-id') as HTMLInputElement | null)?.value.trim() || '';
  const name = (document.getElementById('jr-name') as HTMLInputElement | null)?.value.trim() || '';
  if (!name) {
    showToast('직무 역할명을 입력하세요.');
    return;
  }
  const defaultPermissions = Array.from(document.querySelectorAll<HTMLInputElement>('#jr-perms-list input[name="jr-perm"]:checked')).map((el) => el.value);
  const payload = {
    name,
    category: (document.getElementById('jr-category') as HTMLSelectElement | null)?.value || '실무직',
    defaultAccessLevel: (document.getElementById('jr-access-level') as HTMLSelectElement | null)?.value || 'USER',
    approvalTier: Number((document.getElementById('jr-tier') as HTMLSelectElement | null)?.value || 0),
    sortOrder: Number((document.getElementById('jr-sort') as HTMLInputElement | null)?.value || 55),
    description: (document.getElementById('jr-desc') as HTMLInputElement | null)?.value.trim() || '',
    defaultPermissions,
    syncUsers: Boolean((document.getElementById('jr-sync-users') as HTMLInputElement | null)?.checked),
  };
  try {
    if (id) {
      await apiPut(`/api/auth/roles/${encodeURIComponent(id)}`, payload);
      showToast(`직무 역할 '${name}' 수정 완료`);
    } else {
      await apiPost('/api/auth/roles', payload);
      showToast(`새 직무 역할 '${name}' 추가 완료`);
    }
    const rolesRes = await apiGet<{ roles: any[] }>('/api/auth/roles');
    applyJobRolesCatalog(rolesRes.roles || []);
    renderJobRolesModalTable();
    resetJobRoleForm();
    if (isCurrentUserAdmin) void loadManagedUsers();
    if (currentTab === 'hr') void loadHrOverview();
  } catch (err: any) {
    showToast(err?.message || '직무 역할 저장 실패');
  }
}

function cancelDeleteJobRole(): void {
  pendingDeleteJobRoleId = '';
  const bar = document.getElementById('jr-reassign-bar');
  if (bar) {
    bar.classList.add('hidden');
    bar.classList.remove('flex');
  }
}

async function requestDeleteJobRole(roleId: string): Promise<void> {
  const r = jobRolesCatalog.find((x) => x.id === roleId);
  if (!r) return;
  const used = Number(r.userCount || 0) + Number(r.employeeCount || 0);
  if (used > 0) {
    pendingDeleteJobRoleId = roleId;
    const lbl = document.getElementById('jr-reassign-label');
    if (lbl) lbl.textContent = `'${r.name}' 직무를 사용 중인 계정/직원(${used}건)을 아래 역할로 이관한 뒤 삭제합니다.`;
    const sel = document.getElementById('jr-reassign-target') as HTMLSelectElement | null;
    if (sel) {
      sel.innerHTML = jobRolesCatalog
        .filter((x) => x.id !== roleId)
        .map((x) => `<option value="${escHtml(x.id)}">${escHtml(x.name)}</option>`)
        .join('');
    }
    const bar = document.getElementById('jr-reassign-bar');
    if (bar) {
      bar.classList.remove('hidden');
      bar.classList.add('flex');
    }
    return;
  }
  if (!window.confirm(`'${r.name}' 직무 역할을 삭제하시겠습니까?`)) return;
  pendingDeleteJobRoleId = roleId;
  await confirmDeleteJobRole('');
}

async function confirmDeleteJobRole(explicitTargetId?: string): Promise<void> {
  if (!pendingDeleteJobRoleId) return;
  const targetId =
    explicitTargetId !== undefined
      ? explicitTargetId
      : (document.getElementById('jr-reassign-target') as HTMLSelectElement | null)?.value || '';
  try {
    const qs = targetId ? `?reassignToRoleId=${encodeURIComponent(targetId)}` : '';
    await apiDelete(`/api/auth/roles/${encodeURIComponent(pendingDeleteJobRoleId)}${qs}`);
    cancelDeleteJobRole();
    const rolesRes = await apiGet<{ roles: any[] }>('/api/auth/roles');
    applyJobRolesCatalog(rolesRes.roles || []);
    renderJobRolesModalTable();
    resetJobRoleForm();
    if (isCurrentUserAdmin) void loadManagedUsers();
    if (currentTab === 'hr') void loadHrOverview();
    showToast('직무 역할이 삭제되었습니다.');
  } catch (err: any) {
    showToast(err?.message || '직무 역할 삭제 실패');
  }
}

Object.assign(window, {
  editBonusAmount,
  setDartPeriodType,
  setDartPeriodKey,
  togglePayrollDeductDetail,
  saveInsuranceBasisSettings,
  orgZoom,
  orgDragStart,
  orgDragEnd,
  orgDragOver,
  orgDragLeave,
  orgDrop,
  orgAddDepartment,
  orgOpenNewEmployee,
  openOrgEmpMenu,
  orgMenuApply,
  orgMakeLeader,
  openOrgAddMember,
  orgAddMemberApply,
  openOrgDeptMenu,
  orgDeptMenuApply,
  closeOrgMenu,
  togglePayslipSelect,
  togglePayslipSelectAll,
  openPayslipDrawer,
  printPayslip,
  printSelectedPayslips,
  emailPayslip,
  emailSelectedPayslips,
  openPayslipMailSettings,
  savePayslipMailSettings,
  setPayrollSubTab,
  setHrSubTab,
  loadHrOverview,
  openHrProfileModal,
  closeHrProfileModal,
  saveHrProfileModal,
  submitHrAppointment,
  deleteHrAppointmentRow,
  issueHrDocumentNow,
  quickIssueOwnCert,
  openHrDocumentPreview,
  closeHrDocumentPreview,
  printHrDocumentPreview,
  signHrDocumentNow,
  signHrDocumentFromPreview,
  deleteHrDocumentRow,
  saveHrDepartment,
  editHrDepartment,
  resetHrDepartmentForm,
  deleteHrDepartmentRow,
  openJobRolesModal,
  closeJobRolesModal,
  editJobRoleInModal,
  resetJobRoleForm,
  saveJobRoleFromModal,
  requestDeleteJobRole,
  confirmDeleteJobRole,
  cancelDeleteJobRole,
  onJobRoleAccessLevelChange,
  loadHrAttendance,
  loadHrTime52h,
  hrClockIn,
  hrClockOut,
  submitHrLeave,
  decideHrLeave,
  saveHrManualPunch,
  submitHrOvertime,
  loadHrRetirement,
  toggleHrInsuranceTask,
  postHrSeveranceAccrual,
  loadHrTalent,
  addHrGoalRow,
  updateHrGoalSum,
  saveHrGoals,
  submitHrSelfEval,
  submitHrLeadEval,
  approveHrEval,
  loadHrBonusRecommendation,
  applyHrBonusRecommendation,
  onHrTrainKindChange,
  submitHrTraining,
  deleteHrTraining,
  decideHrOvertime,
  toggleAllHrPromo,
  recordLeavePromotion,
  saveAttendanceRow,
  submitLeaveRequest,
  decideLeaveRequest,
  loadExpenseClaims,
  toggleExpenseClaimSelection,
  toggleAllExpenseClaims,
  openExpenseClaimEditModal,
  openSelectedExpenseClaimEdit,
  closeExpenseClaimEditModal,
  saveExpenseClaimEdit,
  requestExpenseClaimApproval,
  bulkExpenseAction,
  submitExpenseClaim,
  decideExpenseClaim,
  deleteExpenseClaimRow,
  loadExpenseCards,
  saveExpenseCardRow,
  deleteExpenseCardRow,
  uploadExpenseCardStatement,
  switchExpenseInputMode,
  uploadExpenseReceipts,
  uploadExpensePdfStatement,
  loadDraftExpenseBatches,
  openSavedExpenseBatch,
  saveActiveExpenseBatchDraft,
  applyBulkToExpenseBatch,
  openSplitExpenseBatchRow,
  confirmSplitExpenseBatchRow,
  cancelSplitExpenseBatchRow,
  selectExpenseReceiptRow,
  adjustReceiptViewer,
  updateExpenseBatchCell,
  updateExpenseBatchAmount,
  removeExpenseBatchRow,
  openClaimReceiptPreview,
  toggleAllExpenseBatchRows,
  commitActiveExpenseBatch,
  reimburseExpenseClaimRow,
  setExpenseSubTab,
  loadVehicleLogs,
  submitVehicleLog,
  deleteVehicleLogRow,
  loadTripSettlements,
  submitTripSettlement,
  convertTripToClaimRow,
  deleteTripSettlementRow,
  loadExpenseTaxGuardAndReimburse,
  executePersonalReimburseBatch,
  downloadReimburseBankCsv,
  loadBudgetBva,
  saveBudgetRow,
  deleteBudgetRow,
  loadProjectsPnl,
  saveProjectRow,
  deleteProjectRow,
  loadClosingCockpit,
  jumpToClosingStep,
  lockClosingPeriodNow,
  loadFxRevaluation,
  postFxRevaluationNow,
  previewDocDispatchNow,
  copyDocDispatchBody,
  submitDocDispatchNow,
  loadDocDispatches,
  openWhatIfModal,
  closeWhatIfModal,
  runWhatIfSimNow,
  loadAiAnomaliesModal,
  jumpFromAnomaly,
  toggleLedgerRowCheck,
  toggleAllLedgerChecks,
  runLedgerBulkAction,
  onAiAttachFileSelected,
  clearAiAttachment,
  commitAiIntakeCard,
  cancelAiIntakeCard,
  openRapidPasteModal,
  closeRapidPasteModal,
  onRapidPasteInput,
  updateRapidCell,
  addRapidPasteRow,
  duplicateLastRapidRow,
  removeRapidPasteRow,
  submitRapidPasteGrid,
  openDocTemplateModal,
  closeDocTemplateModal,
  applyDocTemplateNow,
  saveCurrentAsDocTemplate,
  deleteDocTemplateNow,
  toggleHeaderPopover,
  closeHeaderPopover,
  selectThemeMode,
  selectThemeColor,
  openHelpGuideModal,
  closeHelpGuideModal,
  setHeaderNotifFilter,
  clickHeaderNotif,
  markAllHeaderNotifsRead,
  toggleMobileDrawer,
  toggleAiSessionsSidebar,
  toggleAiSessionsSortOrder,
  onAiSessionSearchInput,
  selectAiSession,
  startNewJeolseAiSession,
  openAiSessionMenu,
  togglePinAiSession,
  renameAiSession,
  deleteAiSession,
  quickDispatchDoc,
  dispatchPendingPlmOutbox,
  loadWmsTransferPanel,
  submitBarcodeScan,
  createWmsTransferOrder,
  actWmsTransfer,
  createWmsBin,
  importInventoryBatchFile,
  runMultilevelMrpPegging,
  executeMrpPlannedOrdersNow,
  scanPopWorkOrder,
  runPopStepAction,
  loadFinanceConnectorHub,
  saveFinanceConnector,
  testFinanceConnector,
  syncFinanceConnector,
  openFinHubModal,
  closeFinHubModal,
  submitEtaxInvoice,
  cancelEtaxInvoice,
  createPaymentBatchNow,
  processPaymentBatchNow,
  openConsolidationModal,
  closeConsolidationModal,
  saveLegalEntity,
  deleteLegalEntity,
  autoDetectEliminations,
  createEliminationNow,
  deleteEliminationNow,
  toggleSidebarCollapse,
  toggleCoreNavGroup,
  toggleErpNavGroup,
  switchTab,
  setWorkflowSubTab,
  setDashWfPage,
  loadCompletedWorkflows,
  openCompletedWorkflowModal,
  closeCompletedWorkflowModal,
  saveCompletedWorkflowEdit,
  deleteCompletedWorkflowRow,
  zoomWorkflowGraph,
  filterWorkflowByDept,
  loadWorkflowRadar,
  renderWorkflowRadarView,
  openWorkflowCaseGraph,
  openWorkflowNodeDrawer,
  openWorkflowBlueprintInStudio,
  executeWorkflowTaskAction,
  executeWorkflowReassign,
  executeWorkflowReturnToNode,
  executeWorkflowInsertNode,
  executeWorkflowRemoveNode,
  openCreateWorkflowCaseModal,
  openWorkflowResubmitModal,
  setMdmSubTab,
  loadMdmSummary,
  saveMdmItem,
  deleteMdmItem,
  saveMdmPartner,
  deleteMdmPartner,
  saveMdmCurrency,
  togglePeriodLock,
  loadPlmBridgeStatus,
  savePlmBinding,
  testPlmConnection,
  simulatePlmEcoHandoff,
  saveUserIdentityMap,
  retryPlmOutbox,
  setEngSubTab,
  loadEngineeringOverview,
  selectBomBaseline,
  deriveSelectedBomView,
  pushSelectedBomToTechMentor,
  runBomDiffView,
  runBomImpactAnalysis,
  createEcoOrder,
  releaseEcoOrder,
  openEcoWorkflowGraph,
  setPurchSubTab,
  loadPurchasingOverview,
  createNewPurchaseRequest,
  createNewPurchaseOrder,
  convertPrToPo,
  closePurchActionPanel,
  openPoReceivePanel,
  submitPoReceive,
  openPoMatchPanel,
  submitPoMatch,
  setInvSubTab,
  loadInventoryOverview,
  generateAutoPrsFromInventory,
  searchInventoryLotTrace,
  submitInventoryTxn,
  setSalesSubTab,
  loadSalesOverview,
  createNewSalesQuote,
  createNewSalesOrder,
  convertQuoteToSo,
  approveSalesCredit,
  closeSalesActionPanel,
  openSalesShipPanel,
  submitSalesShip,
  openSalesBillPanel,
  submitSalesBill,
  openSalesPayPanel,
  submitSalesPay,
  setProdSubTab,
  loadProductionOverview,
  loadMrpExplosion,
  createPrsFromMrp,
  createNewWorkOrder,
  issueWorkOrderMaterials,
  closeProdActionPanel,
  openWoMesPanel,
  submitWoMesReport,
  openWoCompletePanel,
  submitWoComplete,
  setQcSubTab,
  loadQualityOverview,
  createNewQcInspection,
  disposeNcrOrder,
  createCapaFromNcr,
  closeCapaOrder,
  escalateNcrToEcr,
  calibrateGaugeNow,
  setAsSubTab,
  loadAsOverview,
  createNewAsTicket,
  registerNewAsAsset,
  closeAsActionPanel,
  openAsRepairPanel,
  submitAsRepair,
  billAsTicketNow,
  escalateAsToNcr,
  loadDashboardErpOpsSummary,
  toggleDashGrants,
  setDashYear,
  setDashPeriodType,
  renderDashboard,
  setDartScope,
  setDartTab,
  toggleTaxChecksExpand,
  toggleMarginTargetEditor,
  applyDialTargetMargin,
  showChartTip,
  hideChartTip,
  setLedgerFilter,
  renderLedger,
  patchLedgerItem,
  runAiClassify,
  setBonusMode,
  setPayrollMonth,
  onBonusMonthChange,
  onBonusSliderInput,
  postMonthlyPayrollToLedger,
  postAnnualPayrollToLedger,
  renderPayrollSim,
  generateBonusAdvisory,
  syncGrantsNow,
  setGrantFilter,
  openGrantDrawer,
  toggleGrantApplyById,
  toggleGrantApply,
  setRateFilter,
  approveDraft,
  openEntryModal,
  openEditEmployeeModal,
  resetEmployeeModalForm,
  resignEditingEmployeeFromMonth,
  deleteEditingEmployee,
  closeEntryModal,
  autoSuggestDeduct,
  submitEntryModal,
  openKpiDrawer,
  openStatementItemDrawer,
  openTaxCheckDrawer,
  setDrawerSubFilter,
  closeKpiDrawer,
  toggleAccountPopover,
  closeAccountPopover,
  toggleAvatarPicker,
  selectAvatarIcon,
  selectAvatarColor,
  handleAvatarUpload,
  logoutUser,
  updateCompanyName,
  handleCompanyLogoUpload,
  resetCompanyLogo,
  updateBizTaxConfig,
  saveCompanyProfile,
  downloadDbBackup,
  toggleDashboardGauge,
  setDashboardGaugePreset,
  saveMyPassword,
  createManagedUser,
  onNewUserAccessLevelChange,
  syncNewUserAccessLevelFromRole,
  setNewUserPermPreset,
  onEditUserAccessLevelChange,
  openEditManagedUserModal,
  deleteEditingManagedUser,
  toggleManagedUserActive,
  deleteManagedUser,
  exportFinancialReportCsv,
  saveAiApiConfig,
  testAiConnection,
  toggleJeolseAi,
  clearJeolseAiChat,
  askJeolseAi,
  submitJeolseAi,
  openCommandPalette,
  closeCommandPalette,
  navigateToErpDeepLink,
  executeAiDeepLink,
  openMultiLineDocDrawer,
  openDocumentFlowDrawer,
  printErpDocById,
  cancelErpDocument,
  setErpTableSearch,
  setErpTableStateFilter,
  toggleErpTableSort,
  exportErpTableCsv,
  loadFixedAssets,
  createFixedAsset,
  postMonthlyDepreciationNow,
  loadCashflow13w,
  loadApOverview,
  submitApPayment,
  loadVendorScorecard,
  saveVendorPrice,
  loadStockCounts,
  submitStockCount,
  loadMonthlyStockLedger,
  exportMonthlyStockLedgerCsv,
  printInventoryLotQr,
  openErpReturnDrawer,
  submitErpReturn,
  loadErpReturns,
  cloneBomBaselineToDraft,
  addBomInlineLine,
  editBomInlineQty,
  deleteBomInlineLine,
  exportBomCsvDownload,
  importBomFromFileInput,
  loadProductionCrp,
  loadSubcontracts,
  createSubcontractOrder,
  issueSubcontractMaterials,
  completeSubcontractOrder,
  loadQualityAnalytics,
  createQcSpec,
  addQcSpecMeasurementPrompt,
  deleteQcSpec,
  loadAsPmSchedules,
  createAsPmSchedule,
  completeAsPmSchedule,
  openSerialTimelineDrawer,
  autofillItemUnitPrice,
  openQuickCreatePartnerDrawer,
  submitQuickPartnerDrawer,
  openQuickCreateItemDrawer,
  submitQuickItemDrawer,
  openEditErpDocDrawer,
  addEditDocLine,
  removeEditDocLine,
  updateEditDocLineField,
  submitEditErpDoc,
  deleteErpDocNow,
  duplicateErpDocNow,
  openDataAlertsDrawer,
  jumpToDataAlert,
  loadErpDataAlerts,
  openErpDocImportDrawer,
  openNotificationCenterDrawer,
  setNotifCategoryFilter,
  jumpToUnifiedNotif,
  loadCustomerPriceList,
  submitCustomerPrice,
  deleteCustomerPrice,
  printExportDocById,
  loadInventoryAging,
  loadAuditLogs,
  showToast
});

// ==================== Sprint 3-3 Helpers: Smart Picker, Multi-Line, Document Flow, PDF, Unified Tables ====================
let erpPickerCatalog: PickerCatalog = { items: [], partners: [] };
let multiLineEditor: MultiLineDocEditor | null = null;
let erpDocImportController: ErpDocImportDrawerController | null = null;
const erpTableFilters: Record<string, TableFilterState> = {};

function getTableFilter(key: string): TableFilterState {
  if (!erpTableFilters[key]) erpTableFilters[key] = getDefaultTableState();
  return erpTableFilters[key];
}

const TOOLBAR_EL_BY_KEY: Record<string, string> = {
  purch_po: 'purch-po-toolbar',
  inv_sum: 'inv-sum-toolbar',
  sales_so: 'sal-so-toolbar',
  sales_qt: 'sal-qt-toolbar',
  prod_wo: 'prd-wo-toolbar',
  qc_ncr: 'qc-ncr-toolbar',
  qc_insp: 'qc-insp-toolbar',
  as_rma: 'as-rma-toolbar'
};

function mountErpToolbar(elId: string, key: string, filter: TableFilterState, states: string[], placeholder: string): void {
  const el = document.getElementById(elId);
  if (!el || el.dataset.rendered === '1') return;
  el.innerHTML = renderTableToolbarHtml(key, filter, states, placeholder);
  el.dataset.rendered = '1';
}

function rerenderErpTable(key: string): void {
  if (key === 'purch_po') renderPurchasingOverview();
  else if (key === 'inv_sum') renderInventoryOverview();
  else if (key === 'sales_so' || key === 'sales_qt') renderSalesOverview();
  else if (key === 'prod_wo') renderProductionOverview();
  else if (key === 'qc_ncr' || key === 'qc_insp') renderQualityOverview();
  else if (key === 'as_rma') renderAsOverview();
}

function setErpTableSearch(key: string, val: string): void {
  const f = getTableFilter(key);
  f.search = val;
  rerenderErpTable(key);
}

function setErpTableStateFilter(key: string, val: string): void {
  const f = getTableFilter(key);
  f.state = val;
  rerenderErpTable(key);
}

function toggleErpTableSort(key: string): void {
  const f = getTableFilter(key);
  f.sortDir = f.sortDir === 'desc' ? 'asc' : 'desc';
  const tbEl = document.getElementById(TOOLBAR_EL_BY_KEY[key] || '');
  if (tbEl) tbEl.dataset.rendered = '';
  rerenderErpTable(key);
}

function exportErpTableCsv(key: string): void {
  const f = getTableFilter(key);
  if (key === 'purch_po' && purchOverviewData) {
    const rows = filterAndSortRows(purchOverviewData.pos || [], f, (p: any) => `${p.poNo} ${p.partnerName}`, (p: any) => p.state, (p: any) => p.orderDate || '');
    exportRowsToCsv('구매발주_목록.csv', ['발주번호', '발주일', '공급사', '통화', '원화합계', '상태', '연계전표'], rows.map((p: any) => [p.poNo, p.orderDate, p.partnerName, p.currency, p.totalKrw, p.state, p.linkedTxId || '']));
  } else if (key === 'inv_sum' && invOverviewData) {
    const rows = filterAndSortRows(invOverviewData.itemSummary || [], f, (r: any) => `${r.itemCode} ${r.itemName}`, (r: any) => r.ddmrpStatus, (r: any) => r.valuationKrw || 0);
    exportRowsToCsv('자재재고_현황.csv', ['품목코드', '품명', '현재고', '예약', '가용재고', '안전재고', '이동평균단가', '평가액', '신호'], rows.map((r: any) => [r.itemCode, r.itemName, r.qtyOnHand, r.qtyReserved, r.availableQty, r.safetyStock, r.avgUnitCost, r.valuationKrw, r.ddmrpStatus]));
  } else if (key === 'sales_so' && salesOverviewData) {
    const rows = filterAndSortRows(salesOverviewData.orders || [], f, (s: any) => `${s.soNo} ${s.partnerName}`, (s: any) => s.state, (s: any) => s.orderDate || '');
    exportRowsToCsv('영업수주_목록.csv', ['수주번호', '수주일', '납기일', '고객사', '원화합계', '수금액', '상태'], rows.map((s: any) => [s.soNo, s.orderDate, s.dueDate, s.partnerName, s.totalKrw, s.paidKrw, s.state]));
  } else if (key === 'sales_qt' && salesOverviewData) {
    const rows = filterAndSortRows(salesOverviewData.quotes || [], f, (q: any) => `${q.quoteNo} ${q.partnerName}`, (q: any) => q.state, (q: any) => q.quoteDate || '');
    exportRowsToCsv('영업견적_목록.csv', ['견적번호', '견적일', '고객사', '합계', '마진율(%)', '상태'], rows.map((q: any) => [q.quoteNo, q.quoteDate, q.partnerName, q.totalKrw, q.marginPct, q.state]));
  } else if (key === 'prod_wo' && prodOverviewData) {
    const rows = filterAndSortRows(prodOverviewData.workOrders || [], f, (w: any) => `${w.woNo} ${w.productName}`, (w: any) => w.state, (w: any) => w.startDate || '');
    exportRowsToCsv('생산작업지시_목록.csv', ['지시번호', '품목', '계획', '양품', '불량', '표준원가', '실제원가', '상태'], rows.map((w: any) => [w.woNo, w.productName, w.qtyPlanned, w.qtyGood, w.qtyScrap, w.stdTotalCost, w.actualTotalCost, w.state]));
  } else if (key === 'qc_ncr' && qcOverviewData) {
    const rows = filterAndSortRows(qcOverviewData.ncrs || [], f, (n: any) => `${n.ncrNo} ${n.itemName} ${n.defectDesc}`, (n: any) => n.state, (n: any) => n.ncrNo || '');
    exportRowsToCsv('품질_NCR_목록.csv', ['NCR번호', '품목', 'Lot', '심각도', '처분', '상태', '설명'], rows.map((n: any) => [n.ncrNo, n.itemName, n.lotNo, n.severity, n.disposition, n.state, n.defectDesc]));
  } else if (key === 'qc_insp' && qcOverviewData) {
    const rows = filterAndSortRows(qcOverviewData.inspections || [], f, (i: any) => `${i.inspNo} ${i.itemCode}`, (i: any) => i.result, (i: any) => i.inspDate || '');
    exportRowsToCsv('품질검사_성적서목록.csv', ['검사번호', '일자', '유형', '품목', '시료', '불량', '판정', '검사자'], rows.map((i: any) => [i.inspNo, i.inspDate, i.inspType, i.itemCode, i.sampleQty, i.defectQty, i.result, i.inspectorName]));
  } else if (key === 'as_rma' && asOverviewData) {
    const rows = filterAndSortRows(asOverviewData.tickets || [], f, (t: any) => `${t.ticketNo} ${t.serialNo} ${t.partnerName}`, (t: any) => t.state, (t: any) => t.receivedDate || '');
    exportRowsToCsv('AS_RMA_목록.csv', ['접수번호', '일자', '시리얼', '고객사', '보증', '청구액', '상태'], rows.map((t: any) => [t.ticketNo, t.receivedDate, t.serialNo, t.partnerName, t.warrantyType, t.totalChargeKrw, t.state]));
  }
  showToast('CSV 파일을 내보냈습니다');
}

async function loadPickerCatalog(): Promise<void> {
  try {
    erpPickerCatalog = await apiGet<PickerCatalog>('/api/mdm/picker-catalog');
    syncSmartPickerDatalists(erpPickerCatalog);
  } catch {
    // non-fatal
  }
}

async function ensurePickerCatalogLoaded(force: boolean = false): Promise<void> {
  if (!force && erpPickerCatalog.items.length > 0 && erpPickerCatalog.partners.length > 0) return;
  await loadPickerCatalog();
}

function getErpDocImportController(): ErpDocImportDrawerController {
  if (!erpDocImportController) {
    erpDocImportController = new ErpDocImportDrawerController({
      apiPostForm,
      apiPost,
      escHtml,
      showToast,
      onCommitted: async (kind, result) => {
        await ensurePickerCatalogLoaded(true);
        if (kind === 'PO') await loadPurchasingOverview();
        else await loadSalesOverview();
        if (hasPerm('mdm_view')) void loadMdmSummary();
        void loadErpDataAlerts();
        void loadUnifiedNotifications();
        const skippedCnt = Array.isArray(result?.skippedRows) ? result.skippedRows.length : 0;
        if (skippedCnt === 0) closeKpiDrawer();
        const docsCnt = Number(result?.createdCount || 0);
        const pCnt = Array.isArray(result?.autoCreatedPartners) ? result.autoCreatedPartners.length : 0;
        const iCnt = Array.isArray(result?.autoCreatedItems) ? result.autoCreatedItems.length : 0;
        const alCnt = Number(result?.incompleteAlertsCount || 0);
        showToast(
          `문서 ${docsCnt}건 일괄 등록 완료` +
            (pCnt + iCnt > 0 ? ` · 신규 거래처 ${pCnt} / 품목 ${iCnt} 자동생성` : '') +
            (skippedCnt > 0 ? ` · 누락 ${skippedCnt}행 확인 필요` : '') +
            (alCnt > 0 ? ` · 상단 입력점검 ${alCnt}건 확인` : '')
        );
      }
    });
  }
  return erpDocImportController;
}

function openErpDocImportDrawer(kind: ImportDocKind): void {
  openKpiDrawer(`IMPORT_DOC:${kind}`);
}

function getMultiLineDocEditor(): MultiLineDocEditor {
  if (!multiLineEditor) {
    multiLineEditor = new MultiLineDocEditor({
      apiPost,
      escHtml,
      showToast,
      closeDrawer: closeKpiDrawer,
      onCreated: async (kind) => {
        if (kind === 'PO') await loadPurchasingOverview();
        else await loadSalesOverview();
        await loadPickerCatalog();
        void loadErpDataAlerts();
        void loadUnifiedNotifications();
      },
      onQuickCreatePartner: (kind) => openQuickCreatePartnerDrawer('', kind === 'PO' ? 'SUPPLIER' : 'CUSTOMER'),
      onQuickCreateItem: (kind) => openQuickCreateItemDrawer('', '', kind)
    });
  }
  return multiLineEditor;
}

function openMultiLineDocDrawer(kind: MultiDocKind): void {
  openKpiDrawer(`MULTI_DOC:${kind}`);
}

function openDocumentFlowDrawer(docType: string, docId: string): void {
  openKpiDrawer(`DOC_FLOW:${docType}:${docId}`);
}

async function loadDocumentFlowIntoDrawer(docType: string, docId: string, bodyEl: HTMLElement, titleEl: HTMLElement): Promise<void> {
  try {
    const flow = await apiGet<any>(`/api/erp/document-flow/${encodeURIComponent(docType)}/${encodeURIComponent(docId)}`);
    titleEl.textContent = flow.title || `${flow.code} 문서 연결 흐름`;
    const steps: any[] = flow.steps || [];
    const nexts: any[] = flow.nextActions || [];
    const toneColor = (t: string) => (t === 'success' ? 'var(--success)' : t === 'error' ? 'var(--error)' : t === 'warning' ? 'var(--warning)' : 'var(--primary)');

    bodyEl.innerHTML = `<div class="space-y-4 text-xs">
      <div class="p-3.5 rounded-xl bg-[var(--content)] border border-[var(--card-border)] flex items-center justify-between gap-2">
        <div>
          <div class="text-[var(--muted-foreground)]">${escHtml(flow.docType)} 전체 수명주기 추적</div>
          <div class="text-sm font-semibold mt-0.5">${escHtml(flow.code)}</div>
        </div>
        <span class="px-2 py-0.5 rounded bg-[var(--card)] border border-[var(--border)] font-medium">${steps.length}단계 연결</span>
      </div>
      <div class="space-y-2">
        ${steps
          .map(
            (s, idx) => `<div class="p-3 rounded-xl bg-[var(--card)] border border-[var(--card-border)] flex items-center justify-between gap-2">
              <div class="min-w-0">
                <div class="flex items-center gap-2">
                  <span class="w-5 h-5 rounded-full bg-[var(--content)] border border-[var(--border)] text-[10px] font-bold flex items-center justify-center shrink-0">${idx + 1}</span>
                  <span class="font-semibold">${escHtml(s.stage)}</span>
                  <span class="font-mono text-[11px]" style="color:${toneColor(s.tone)}">${escHtml(s.code)}</span>
                </div>
                <div class="text-[11px] text-[var(--muted-foreground)] mt-1 pl-7">${escHtml(s.title)}${s.date ? ` · ${escHtml(s.date)}` : ''}${s.amountKrw ? ` · ${fmt(s.amountKrw)}` : ''}</div>
              </div>
              <div class="flex items-center gap-1.5 shrink-0">
                <span class="px-2 py-0.5 rounded text-[10px] font-semibold bg-[var(--content)]" style="color:${toneColor(s.tone)}">${escHtml(s.state)}</span>
                ${s.tab ? `<button type="button" onclick="navigateToErpDeepLink({tab:'${escHtml(s.tab)}',subTab:'${escHtml(s.subTab || '')}',entityId:'${escHtml(s.entityId || '')}',label:'${escHtml(s.code)}'})" class="btn-secondary h-7 px-2 rounded">이동 ›</button>` : ''}
              </div>
            </div>`
          )
          .join('')}
      </div>
      ${
        nexts.length > 0
          ? `<div class="p-3.5 rounded-xl bg-[var(--content)]/60 border border-[var(--card-border)] space-y-2">
              <div class="font-semibold">권장 다음 업무</div>
              ${nexts
                .map(
                  (nx) => `<button type="button" onclick="closeKpiDrawer(); navigateToErpDeepLink({tab:'${escHtml(nx.tab)}',subTab:'${escHtml(nx.subTab || '')}',label:'${escHtml(nx.label)}'})" class="w-full text-left p-2.5 rounded-lg bg-[var(--card)] border border-[var(--border)] hover:border-[var(--primary)] flex items-center justify-between">
                    <div><div class="font-semibold text-[var(--primary)]">${escHtml(nx.label)}</div><div class="text-[11px] text-[var(--muted-foreground)]">${escHtml(nx.hint)}</div></div>
                    <span class="text-[var(--primary)]">실행 ›</span>
                  </button>`
                )
                .join('')}
            </div>`
          : ''
      }
    </div>`;
  } catch (err: any) {
    bodyEl.innerHTML = `<div class="p-4 text-xs text-[var(--error)]">${escHtml(err?.message || '문서 연결 이력을 불러오지 못했습니다.')}</div>`;
  }
}

function printErpDocById(kind: OfficialPrintKind, id: string): void {
  let doc: any = null;
  if (kind === 'QUOTE') doc = (salesOverviewData?.quotes || []).find((x: any) => x.id === id);
  else if (kind === 'SO') doc = (salesOverviewData?.orders || []).find((x: any) => x.id === id);
  else if (kind === 'PO') doc = (purchOverviewData?.pos || []).find((x: any) => x.id === id);
  else if (kind === 'WO') doc = (prodOverviewData?.workOrders || []).find((x: any) => x.id === id);
  else if (kind === 'INSP') doc = (qcOverviewData?.inspections || []).find((x: any) => x.id === id);
  else if (kind === 'RMA') doc = (asOverviewData?.tickets || []).find((x: any) => x.id === id);
  if (!doc) {
    showToast('출력할 문서 정보를 찾을 수 없습니다');
    return;
  }
  printOfficialErpDocument(kind, doc, companyProfile);
}

async function cancelErpDocument(kind: 'QUOTE' | 'SO' | 'PO' | 'WO', id: string): Promise<void> {
  const endpoint =
    kind === 'QUOTE'
      ? `/api/sales/quotes/${encodeURIComponent(id)}/cancel`
      : kind === 'SO'
        ? `/api/sales/orders/${encodeURIComponent(id)}/cancel`
        : kind === 'PO'
          ? `/api/purchasing/pos/${encodeURIComponent(id)}/cancel`
          : `/api/production/work-orders/${encodeURIComponent(id)}/cancel`;
  try {
    await apiPost(endpoint, {});
    showToast('문서를 안전하게 취소 처리했습니다');
    if (kind === 'PO') await loadPurchasingOverview();
    else if (kind === 'WO') await loadProductionOverview();
    else await loadSalesOverview();
  } catch (err: any) {
    showToast(err?.message || '문서 취소 불가');
  }
}

// ==================== Sprint 3-4 Helpers: Fixed Assets, 13W Cashflow, AP, Vendors, Returns, Stock Count, Monthly Ledger, QR Labels ====================
let monthlyLedgerCache: any = null;

async function loadFixedAssets(): Promise<void> {
  if (!hasPerm('mdm_view')) return;
  try {
    const res = await apiGet<any>('/api/finance/fixed-assets');
    const k = res.kpis || {};
    const cntEl = document.getElementById('fa-kpi-cnt');
    const acqEl = document.getElementById('fa-kpi-acq');
    const bookEl = document.getElementById('fa-kpi-book');
    const monEl = document.getElementById('fa-kpi-mon');
    if (cntEl) cntEl.textContent = `${k.assetCount || 0}건`;
    if (acqEl) acqEl.textContent = fmt(k.totalAcqCostKrw || 0);
    if (bookEl) bookEl.textContent = fmt(k.totalBookValueKrw || 0);
    if (monEl) monEl.textContent = fmt(k.monthlyDeprTotalKrw || 0);

    const tbody = document.getElementById('fa-assets-tbody');
    if (!tbody) return;
    const assets: any[] = res.assets || [];
    const canEdit = hasPerm('mdm_edit');
    tbody.innerHTML =
      assets.length === 0
        ? `<tr><td colspan="7" class="py-6 text-center text-[var(--muted-foreground)]">등록된 고정자산이 없습니다.</td></tr>`
        : assets
            .map((a) => {
              const methodLbl = a.method === 'DECLINING_BALANCE' ? '정률법' : '정액법';
              const taxNote = a.vehicleTaxCapExceeded
                ? `<span class="px-1.5 py-0.5 rounded bg-[var(--warning)]/15 text-[var(--warning)] font-medium">업무차량 800만 초과 (+${fmt(a.vehicleAnnualExcessKrw || 0)})</span>`
                : `<span class="text-[var(--success)]">손금한도 적정</span>`;
              return `<tr class="hover:bg-[var(--content)]/50">
                <td class="py-2.5 px-3 whitespace-nowrap"><div class="font-mono font-semibold">${escHtml(a.assetCode)}</div><div class="text-[11px] text-[var(--muted-foreground)]">${escHtml(a.category)}</div></td>
                <td class="py-2.5 px-3"><div class="font-medium">${escHtml(a.name)}</div><div class="text-[11px] text-[var(--muted-foreground)]">${escHtml(a.location)} · 취득 ${escHtml(a.acquiredDate)}</div></td>
                <td class="py-2.5 px-3 text-right tabular-nums whitespace-nowrap">${fmt(a.acquisitionCostKrw)}</td>
                <td class="py-2.5 px-3 text-right tabular-nums whitespace-nowrap"><div>누계 ${fmt(a.accumulatedDeprKrw)}</div><div class="text-[11px] text-[var(--primary)] font-semibold">장부 ${fmt(a.bookValueKrw)}</div></td>
                <td class="py-2.5 px-3 text-right tabular-nums font-semibold whitespace-nowrap">${fmt(a.estMonthlyDeprKrw)}</td>
                <td class="py-2.5 px-3 text-[11px] whitespace-nowrap"><div>${methodLbl} (${a.usefulLifeYears}년) ${a.lastPostedYm ? `· 전기 ${escHtml(a.lastPostedYm)}` : ''}</div><div>${taxNote}</div></td>
                <td class="py-2.5 px-3 text-right whitespace-nowrap space-x-1">${canEdit ? `<button type="button" onclick="openEditErpDocDrawer('FIXED_ASSET', '${escHtml(a.id)}')" class="btn-secondary h-7 px-2 rounded text-[11px]">수정</button><button type="button" onclick="deleteErpDocNow('FIXED_ASSET', '${escHtml(a.id)}', '${escHtml(a.assetCode)}')" class="btn-secondary h-7 px-2 rounded text-[11px] text-[var(--error)]">삭제</button>` : ''}</td>
              </tr>`;
            })
            .join('');
  } catch (err: any) {
    showToast(err?.message || '고정자산 대장을 불러오지 못했습니다');
  }
}

async function createFixedAsset(): Promise<void> {
  const code = (document.getElementById('fa-code') as HTMLInputElement | null)?.value.trim().toUpperCase() || '';
  const name = (document.getElementById('fa-name') as HTMLInputElement | null)?.value.trim() || '';
  const category = (document.getElementById('fa-cat') as HTMLSelectElement | null)?.value || '기계장치';
  const cost = Number((document.getElementById('fa-cost') as HTMLInputElement | null)?.value || 0);
  if (!code || !name || cost <= 0) {
    showToast('자산코드, 자산명, 취득가액(>0)을 입력하세요');
    return;
  }
  try {
    await apiPost('/api/finance/fixed-assets', {
      assetCode: code,
      name,
      category,
      acquisitionCostKrw: cost,
      method: category === '기계장치' ? 'DECLINING_BALANCE' : 'STRAIGHT_LINE',
      usefulLifeYears: 5
    });
    const codeEl = document.getElementById('fa-code') as HTMLInputElement | null;
    const nameEl = document.getElementById('fa-name') as HTMLInputElement | null;
    if (codeEl) codeEl.value = '';
    if (nameEl) nameEl.value = '';
    await loadFixedAssets();
    showToast(`고정자산 ${code} 등록 완료`);
  } catch (err: any) {
    showToast(err?.message || '고정자산 등록 실패');
  }
}

async function postMonthlyDepreciationNow(): Promise<void> {
  const ym = (document.getElementById('fa-depr-ym') as HTMLInputElement | null)?.value.trim() || '2026-12';
  try {
    const res = await apiPost<any>('/api/finance/fixed-assets/depreciate', { periodYm: ym });
    await loadFixedAssets();
    await loadAuthenticatedAppDataRefreshLedger();
    if (res.alreadyPosted) {
      showToast(`${ym} 감가상각 전표(${res.txId})가 이미 전기되어 있습니다`);
    } else {
      showToast(`${ym} 감가상각비 ${fmt(res.postedAmountKrw)} (${res.txId}) 원장 전기 완료`);
    }
  } catch (err: any) {
    showToast(err?.message || '월간 감가상각 전기 실패');
  }
}

async function loadCashflow13w(): Promise<void> {
  if (!hasPerm('mdm_view')) return;
  try {
    const res = await apiGet<any>('/api/finance/cashflow-13w');
    const k = res.kpis || {};
    const openEl = document.getElementById('cf-kpi-open');
    const endEl = document.getElementById('cf-kpi-end');
    const minEl = document.getElementById('cf-kpi-min');
    const riskEl = document.getElementById('cf-kpi-risk');
    if (openEl) openEl.textContent = fmt(k.openingCashKrw || 0);
    if (endEl) endEl.textContent = fmt(k.projectedEnd13wKrw || 0);
    if (minEl) minEl.textContent = `${k.minBalanceWeek || 'W1'} (${fmt(k.minBalanceKrw || 0)})`;
    if (riskEl) {
      const risk = String(k.liquidityRisk || '안정');
      riskEl.textContent = risk;
      riskEl.className = `text-xl font-semibold mt-1 ${
        risk === '위험' ? 'text-[var(--error)]' : risk === '주의' ? 'text-[var(--warning)]' : 'text-[var(--success)]'
      }`;
    }

    const tbody = document.getElementById('cf-13w-tbody');
    if (!tbody) return;
    const weeks: any[] = res.weeks || [];
    tbody.innerHTML = weeks
      .map(
        (w) => `<tr class="hover:bg-[var(--content)]/50">
          <td class="py-2 px-3 font-mono font-semibold whitespace-nowrap">${escHtml(w.week)}</td>
          <td class="py-2 px-3 text-[var(--muted-foreground)] whitespace-nowrap">${escHtml(w.startDate)} ~ ${escHtml(w.endDate)}</td>
          <td class="py-2 px-3 text-right tabular-nums text-[var(--success)] whitespace-nowrap">+${fmt(w.arInflowKrw)}</td>
          <td class="py-2 px-3 text-right tabular-nums text-[var(--error)] whitespace-nowrap">-${fmt(w.apOutflowKrw)}</td>
          <td class="py-2 px-3 text-right tabular-nums text-[var(--warning)] whitespace-nowrap">${w.payrollOutflowKrw > 0 ? '-' + fmt(w.payrollOutflowKrw) : '0원'}</td>
          <td class="py-2 px-3 text-right tabular-nums font-medium whitespace-nowrap ${w.netCashflowKrw >= 0 ? 'text-[var(--success)]' : 'text-[var(--error)]'}">${w.netCashflowKrw >= 0 ? '+' : ''}${fmt(w.netCashflowKrw)}</td>
          <td class="py-2 px-3 text-right tabular-nums font-semibold whitespace-nowrap ${w.endingCashKrw < 0 ? 'text-[var(--error)]' : ''}">${fmt(w.endingCashKrw)}</td>
        </tr>`
      )
      .join('');
  } catch (err: any) {
    showToast(err?.message || '13주 현금흐름 예측을 불러오지 못했습니다');
  }
}

async function loadApOverview(): Promise<void> {
  if (!hasPerm('purch_view')) return;
  try {
    const res = await apiGet<any>('/api/purchasing/ap');
    const k = res.kpis || {};
    const ag = res.aging || {};
    const balEl = document.getElementById('ap-kpi-bal');
    const b0El = document.getElementById('ap-kpi-0-30');
    const ovEl = document.getElementById('ap-kpi-over30');
    if (balEl) balEl.textContent = fmt(k.apOutstandingKrw || 0);
    if (b0El) b0El.textContent = fmt(ag.bucket0_30 || 0);
    if (ovEl) ovEl.textContent = fmt(k.overdueOver30Krw || 0);

    const tbody = document.getElementById('purch-ap-tbody');
    if (!tbody) return;
    const bills: any[] = res.openBills || [];
    const canEdit = hasPerm('purch_edit');
    tbody.innerHTML =
      bills.length === 0
        ? `<tr><td colspan="6" class="py-6 text-center text-[var(--muted-foreground)]">미지급 매입채무가 없습니다.</td></tr>`
        : bills
            .map(
              (b) => `<tr class="hover:bg-[var(--content)]/50">
                <td class="py-2.5 px-3 font-mono font-semibold whitespace-nowrap">${escHtml(b.poNo)}</td>
                <td class="py-2.5 px-3 whitespace-nowrap"><div class="font-medium">${escHtml(b.partnerName)}</div><div class="text-[11px] text-[var(--muted-foreground)]">${escHtml(b.partnerCode)}</div></td>
                <td class="py-2.5 px-3 whitespace-nowrap"><div>만기 ${escHtml(b.dueDate)}</div><div class="text-[11px] ${b.overdueDays > 30 ? 'text-[var(--error)] font-semibold' : 'text-[var(--muted-foreground)]'}">경과 ${b.overdueDays}일</div></td>
                <td class="py-2.5 px-3 text-right tabular-nums whitespace-nowrap">${fmt(b.totalKrw)}</td>
                <td class="py-2.5 px-3 text-right tabular-nums font-semibold text-[var(--warning)] whitespace-nowrap">${fmt(b.balanceKrw)}</td>
                <td class="py-2.5 px-3 text-right whitespace-nowrap">${
                  canEdit
                    ? `<button type="button" onclick="submitApPayment('${escHtml(b.poId)}', ${Math.round(Number(b.balanceKrw || 0))}, '${escHtml(b.poNo)}')" class="btn-primary h-7 px-2.5 rounded font-medium">전액 지급</button>`
                    : `<span class="text-[var(--muted-foreground)]">${escHtml(b.state)}</span>`
                }</td>
              </tr>`
            )
            .join('');
  } catch (err: any) {
    showToast(err?.message || '매입채무(AP) 현황을 불러오지 못했습니다');
  }
}

async function submitApPayment(poId: string, defaultAmount: number, poNo: string): Promise<void> {
  const input = window.prompt(`${poNo} 지급 금액(원)을 입력하세요`, String(defaultAmount));
  if (input === null) return;
  const amount = Number(input.replace(/,/g, '').trim());
  if (!Number.isFinite(amount) || amount <= 0) {
    showToast('유효한 지급 금액(>0)을 입력하세요');
    return;
  }
  try {
    const res = await apiPost<any>('/api/purchasing/ap/payments', { poId, amountKrw: amount });
    await loadApOverview();
    showToast(`${res.poNo} ${fmt(amount)} 지급 완료 (잔액 ${fmt(res.remainingKrw)})`);
  } catch (err: any) {
    showToast(err?.message || 'AP 대금 지급 실패');
  }
}

async function loadVendorScorecard(): Promise<void> {
  if (!hasPerm('purch_view')) return;
  try {
    const res = await apiGet<any>('/api/purchasing/vendors/scorecard');
    const scoreBody = document.getElementById('purch-vendor-score-tbody');
    if (scoreBody) {
      const cards: any[] = res.scorecards || [];
      scoreBody.innerHTML =
        cards.length === 0
          ? `<tr><td colspan="6" class="py-6 text-center text-[var(--muted-foreground)]">등록된 공급사가 없습니다.</td></tr>`
          : cards
              .map((s) => {
                const badgeCls =
                  s.grade === 'A'
                    ? 'bg-[var(--success)]/15 text-[var(--success)]'
                    : s.grade === 'B'
                      ? 'bg-[var(--primary)]/15 text-[var(--primary)]'
                      : 'bg-[var(--warning)]/15 text-[var(--warning)]';
                return `<tr class="hover:bg-[var(--content)]/50">
                  <td class="py-2.5 px-3 whitespace-nowrap"><div class="font-medium">${escHtml(s.partnerName)}</div><div class="text-[11px] font-mono text-[var(--muted-foreground)]">${escHtml(s.partnerCode)}</div></td>
                  <td class="py-2.5 px-3 text-right tabular-nums whitespace-nowrap">${s.poCount}건 / ${fmt(s.totalSpendKrw)}</td>
                  <td class="py-2.5 px-3 text-right tabular-nums">${s.qualityScore}</td>
                  <td class="py-2.5 px-3 text-right tabular-nums">${s.deliveryScore}</td>
                  <td class="py-2.5 px-3 text-right tabular-nums">${s.priceScore}</td>
                  <td class="py-2.5 px-3 text-right whitespace-nowrap"><span class="font-semibold tabular-nums mr-1.5">${s.totalScore}점</span><span class="px-2 py-0.5 rounded font-semibold ${badgeCls}">${escHtml(s.grade)}등급</span></td>
                </tr>`;
              })
              .join('');
    }
    const priceBody = document.getElementById('purch-vendor-price-tbody');
    if (priceBody) {
      const prices: any[] = res.priceList || [];
      priceBody.innerHTML =
        prices.length === 0
          ? `<tr><td colspan="5" class="py-6 text-center text-[var(--muted-foreground)]">등록된 계약 단가가 없습니다.</td></tr>`
          : prices
              .map(
                (p) => `<tr class="hover:bg-[var(--content)]/50">
                  <td class="py-2 px-3 whitespace-nowrap"><span class="font-mono font-semibold">${escHtml(p.partnerCode)}</span> ${escHtml(p.partnerName)}</td>
                  <td class="py-2 px-3 whitespace-nowrap"><span class="font-mono">${escHtml(p.itemCode)}</span> ${escHtml(p.itemName)}</td>
                  <td class="py-2 px-3 text-right tabular-nums font-semibold whitespace-nowrap">${fmt(p.unitPrice)}</td>
                  <td class="py-2 px-3 text-right tabular-nums whitespace-nowrap">${p.moq} / ${p.leadTimeDays}일</td>
                  <td class="py-2 px-3 text-[var(--muted-foreground)]">${escHtml(p.validUntil)} ${escHtml(p.note)}</td>
                </tr>`
              )
              .join('');
    }
  } catch (err: any) {
    showToast(err?.message || '공급사 평가표 조회 실패');
  }
}

async function saveVendorPrice(): Promise<void> {
  const partnerCode = (document.getElementById('vp-partner') as HTMLInputElement | null)?.value.trim().toUpperCase() || '';
  const itemCode = (document.getElementById('vp-item') as HTMLInputElement | null)?.value.trim().toUpperCase() || '';
  const unitPrice = Number((document.getElementById('vp-price') as HTMLInputElement | null)?.value || 0);
  const moq = Number((document.getElementById('vp-moq') as HTMLInputElement | null)?.value || 1);
  const leadTimeDays = Number((document.getElementById('vp-lt') as HTMLInputElement | null)?.value || 7);
  if (!partnerCode || !itemCode || unitPrice <= 0) {
    showToast('공급사 코드, 품목코드, 계약단가(>0)를 입력하세요');
    return;
  }
  try {
    await apiPost('/api/purchasing/vendors/prices', { partnerCode, itemCode, unitPrice, moq, leadTimeDays });
    await loadVendorScorecard();
    showToast(`${partnerCode} · ${itemCode} 계약 단가 저장 완료`);
  } catch (err: any) {
    showToast(err?.message || '계약 단가 저장 실패');
  }
}

async function loadErpReturns(): Promise<void> {
  const tbody = document.getElementById('erp-returns-tbody');
  if (!tbody) return;
  try {
    const res = await apiGet<any>('/api/erp/returns');
    const rows: any[] = res.returns || [];
    tbody.innerHTML =
      rows.length === 0
        ? `<tr><td colspan="6" class="py-5 text-center text-[var(--muted-foreground)]">등록된 매출·매입 반품 이력이 없습니다.</td></tr>`
        : rows
            .map((r) => {
              const kindBadge =
                r.returnKind === 'SALES_RETURN'
                  ? `<span class="px-1.5 py-0.5 rounded bg-[var(--primary)]/15 text-[var(--primary)] font-medium">매출반품</span>`
                  : `<span class="px-1.5 py-0.5 rounded bg-[var(--warning)]/15 text-[var(--warning)] font-medium">매입반품</span>`;
              return `<tr class="hover:bg-[var(--content)]/50">
                <td class="py-2 px-3 whitespace-nowrap"><span class="font-mono font-semibold">${escHtml(r.returnNo)}</span> ${kindBadge} <span class="text-[11px] text-[var(--muted-foreground)]">${escHtml(r.refDocNo)}</span></td>
                <td class="py-2 px-3 whitespace-nowrap">${escHtml(r.partnerName || r.partnerCode)}</td>
                <td class="py-2 px-3"><span class="font-mono">${escHtml(r.itemCode)}</span> ${escHtml(r.itemName)}</td>
                <td class="py-2 px-3 text-right tabular-nums whitespace-nowrap">${r.qty}</td>
                <td class="py-2 px-3 text-right tabular-nums font-medium text-[var(--error)] whitespace-nowrap">-${fmt((r.supplyAmt || 0) + (r.vatAmt || 0))}</td>
                <td class="py-2 px-3 whitespace-nowrap"><span class="font-mono text-[var(--success)]">${escHtml(r.linkedTxId)}</span> <span class="text-[11px] text-[var(--muted-foreground)]">${escHtml(r.reason)}</span></td>
              </tr>`;
            })
            .join('');
  } catch {
    // non-fatal
  }
}

function openErpReturnDrawer(kind: 'SALES_RETURN' | 'PURCHASE_RETURN', docId: string): void {
  openKpiDrawer(`ERP_RETURN:${kind}:${docId}`);
}

function renderErpReturnDrawer(
  kind: 'SALES_RETURN' | 'PURCHASE_RETURN',
  docId: string,
  titleEl: HTMLElement,
  subEl: HTMLElement,
  badgeEl: HTMLElement,
  bodyEl: HTMLElement
): void {
  const isSales = kind === 'SALES_RETURN';
  titleEl.textContent = isSales ? '매출 반품 등록 (수정세금계산서 연동)' : '매입 반품 등록 (수정세금계산서 연동)';
  subEl.textContent = '창고 Lot 재고 자동 반영 및 음수(-) 원장 전표 생성';
  badgeEl.textContent = isSales ? 'Sales Return' : 'Purchase Return';

  const doc = isSales
    ? (salesOverviewData?.orders || []).find((x: any) => x.id === docId)
    : (purchOverviewData?.pos || []).find((x: any) => x.id === docId);
  const firstLine = (doc?.lines || [])[0] || {};
  const docNo = isSales ? doc?.soNo || '' : doc?.poNo || '';
  const defaultQty = Math.max(1, Number(isSales ? firstLine.qtyShipped || firstLine.qtyOrdered || 1 : firstLine.qtyReceived || firstLine.qtyOrdered || 1));

  bodyEl.innerHTML = `<div class="space-y-4 text-xs">
    <div class="p-3 rounded-lg bg-[var(--content)] border border-[var(--border)] space-y-1">
      <div class="font-semibold">${isSales ? '기준 수주서(SO)' : '기준 발주서(PO)'}: <span class="font-mono">${escHtml(docNo || docId)}</span></div>
      <div class="text-[var(--muted-foreground)]">거래처: ${escHtml(doc?.partnerName || '-')} (${escHtml(doc?.partnerCode || '')})</div>
    </div>
    <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
      <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">반품 품목코드</span><input id="ret-item" type="text" value="${escHtml(firstLine.itemCode || '')}" class="w-full px-2.5 py-2 rounded-lg bg-[var(--content)] border border-[var(--border)] uppercase" /></label>
      <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">반품 수량</span><input id="ret-qty" type="number" min="0.01" step="any" value="${defaultQty}" class="w-full px-2.5 py-2 rounded-lg bg-[var(--content)] border border-[var(--border)] text-right tabular-nums" /></label>
      <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">창고</span><input id="ret-wh" type="text" value="${isSales ? 'WH-FG' : 'WH-RAW'}" class="w-full px-2.5 py-2 rounded-lg bg-[var(--content)] border border-[var(--border)] uppercase" /></label>
      <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">반품 사유</span><input id="ret-reason" type="text" value="${isSales ? '고객 변심·사양 불일치 반품' : '자재 불량 반품 출고'}" class="w-full px-2.5 py-2 rounded-lg bg-[var(--content)] border border-[var(--border)]" /></label>
    </div>
    <div class="flex justify-end gap-2 pt-2">
      <button type="button" onclick="closeKpiDrawer()" class="btn-secondary px-3.5 py-2 rounded-lg">취소</button>
      <button type="button" onclick="submitErpReturn('${escHtml(kind)}', '${escHtml(docId)}', '${escHtml(docNo)}', '${escHtml(doc?.partnerCode || '')}')" class="btn-primary px-4 py-2 rounded-lg font-semibold">반품 확정 및 원장 전표 반영</button>
    </div>
  </div>`;
}

async function submitErpReturn(
  returnKind: 'SALES_RETURN' | 'PURCHASE_RETURN',
  refDocId: string,
  refDocNo: string,
  partnerCode: string
): Promise<void> {
  const itemCode = (document.getElementById('ret-item') as HTMLInputElement | null)?.value.trim().toUpperCase() || '';
  const qty = Number((document.getElementById('ret-qty') as HTMLInputElement | null)?.value || 0);
  const warehouseCode = (document.getElementById('ret-wh') as HTMLInputElement | null)?.value.trim().toUpperCase() || '';
  const reason = (document.getElementById('ret-reason') as HTMLInputElement | null)?.value.trim() || '';
  if (!itemCode || qty <= 0) {
    showToast('반품 품목과 0보다 큰 수량을 입력하세요');
    return;
  }
  try {
    const res = await apiPost<any>('/api/erp/returns', {
      returnKind,
      refDocId,
      refDocNo,
      partnerCode,
      itemCode,
      qty,
      warehouseCode,
      reason
    });
    closeKpiDrawer();
    await Promise.all([loadErpReturns(), loadInventoryOverview(), loadAuthenticatedAppDataRefreshLedger()]);
    if (returnKind === 'PURCHASE_RETURN') await loadPurchasingOverview();
    else await loadSalesOverview();
    showToast(`반품 ${res.returnOrder?.returnNo || ''} 확정 (${res.returnOrder?.linkedTxId || ''})`);
  } catch (err: any) {
    showToast(err?.message || '반품 등록 실패');
  }
}

async function loadStockCounts(): Promise<void> {
  if (!hasPerm('inv_view')) return;
  try {
    const res = await apiGet<any>('/api/inventory/stock-counts');
    const tbody = document.getElementById('inv-counts-tbody');
    if (!tbody) return;
    const rows: any[] = res.counts || [];
    tbody.innerHTML =
      rows.length === 0
        ? `<tr><td colspan="5" class="py-6 text-center text-[var(--muted-foreground)]">등록된 재고 실사 이력이 없습니다.</td></tr>`
        : rows
            .map(
              (c) => `<tr class="hover:bg-[var(--content)]/50">
                <td class="py-2.5 px-3 whitespace-nowrap"><div class="font-mono font-semibold">${escHtml(c.countNo)}</div><div class="text-[11px] text-[var(--muted-foreground)]">${escHtml(c.countDate)}</div></td>
                <td class="py-2.5 px-3"><span class="font-mono">${escHtml(c.warehouseCode)}</span> · <span class="font-mono font-semibold">${escHtml(c.itemCode)}</span> ${escHtml(c.itemName)} ${c.lotNo ? `(${escHtml(c.lotNo)})` : ''}</td>
                <td class="py-2.5 px-3 text-right tabular-nums whitespace-nowrap">${c.bookQty} / <span class="font-semibold">${c.countedQty}</span></td>
                <td class="py-2.5 px-3 text-right tabular-nums whitespace-nowrap ${c.diffQty === 0 ? 'text-[var(--success)]' : 'text-[var(--warning)] font-semibold'}">${c.diffQty >= 0 ? '+' : ''}${c.diffQty} (${fmt(c.diffValueKrw)})</td>
                <td class="py-2.5 px-3 whitespace-nowrap">
                  <span class="px-2 py-0.5 rounded bg-[var(--content)] border border-[var(--border)]">${escHtml(c.state)}</span>
                  ${c.workflowCaseId ? `<button type="button" onclick="openEcoWorkflowGraph('${escHtml(c.workflowCaseId)}')" class="btn-secondary h-7 px-2 rounded ml-1">INV-01 결재</button>` : ''}
                </td>
              </tr>`
            )
            .join('');
  } catch (err: any) {
    showToast(err?.message || '재고 실사 이력 조회 실패');
  }
}

async function submitStockCount(): Promise<void> {
  const warehouseCode = (document.getElementById('cnt-wh') as HTMLSelectElement | null)?.value || 'WH-RAW';
  const itemCode = (document.getElementById('cnt-item') as HTMLInputElement | null)?.value.trim().toUpperCase() || '';
  const lotNo = (document.getElementById('cnt-lot') as HTMLInputElement | null)?.value.trim() || '';
  const countedQty = Number((document.getElementById('cnt-qty') as HTMLInputElement | null)?.value || 0);
  const note = (document.getElementById('cnt-note') as HTMLInputElement | null)?.value.trim() || '정기 재고 실사';
  if (!itemCode || countedQty < 0) {
    showToast('품목코드와 0 이상의 실사 수량을 입력하세요');
    return;
  }
  try {
    const res = await apiPost<any>('/api/inventory/stock-counts', { warehouseCode, itemCode, lotNo, countedQty, note });
    await Promise.all([loadStockCounts(), loadInventoryOverview()]);
    const cnt = res.count || {};
    showToast(
      cnt.workflowCaseId
        ? `실사 ${cnt.countNo} 확정 (차이 ${cnt.diffQty}, INV-01 승인 워크플로우 기안)`
        : `실사 ${cnt.countNo} 완료 (장부·실사 일치)`
    );
  } catch (err: any) {
    showToast(err?.message || '재고 실사 등록 실패');
  }
}

async function loadMonthlyStockLedger(): Promise<void> {
  if (!hasPerm('inv_view')) return;
  const ym = (document.getElementById('inv-ledger-ym') as HTMLInputElement | null)?.value.trim() || '2026-12';
  try {
    const res = await apiGet<any>(`/api/inventory/monthly-ledger?periodYm=${encodeURIComponent(ym)}`);
    monthlyLedgerCache = res;
    const totEl = document.getElementById('inv-ledger-total-val');
    if (totEl) totEl.textContent = `기말 평가액 ${fmt(res.totalClosingValueKrw || 0)}`;
    const tbody = document.getElementById('inv-monthly-ledger-tbody');
    if (!tbody) return;
    const rows: any[] = res.rows || [];
    tbody.innerHTML =
      rows.length === 0
        ? `<tr><td colspan="7" class="py-6 text-center text-[var(--muted-foreground)]">수불 내역이 없습니다.</td></tr>`
        : rows
            .map(
              (r) => `<tr class="hover:bg-[var(--content)]/50">
                <td class="py-2 px-3 whitespace-nowrap"><span class="font-mono font-semibold">${escHtml(r.itemCode)}</span> ${escHtml(r.itemName)} <span class="text-[11px] text-[var(--muted-foreground)]">(${escHtml(r.uom)})</span></td>
                <td class="py-2 px-3 text-right tabular-nums">${r.openingQty}</td>
                <td class="py-2 px-3 text-right tabular-nums text-[var(--success)]">+${r.inQty}</td>
                <td class="py-2 px-3 text-right tabular-nums text-[var(--error)]">-${r.outQty}</td>
                <td class="py-2 px-3 text-right tabular-nums font-semibold">${r.closingQty}</td>
                <td class="py-2 px-3 text-right tabular-nums">${fmt(r.unitCost)}</td>
                <td class="py-2 px-3 text-right tabular-nums font-semibold">${fmt(r.closingValueKrw)}</td>
              </tr>`
            )
            .join('');
  } catch (err: any) {
    showToast(err?.message || '월별 재고 수불부 조회 실패');
  }
}

function exportMonthlyStockLedgerCsv(): void {
  const rows: any[] = monthlyLedgerCache?.rows || [];
  const ym = monthlyLedgerCache?.periodYm || '2026-12';
  if (rows.length === 0) {
    showToast('내보낼 수불부 데이터가 없습니다. 먼저 조회를 실행하세요');
    return;
  }
  exportRowsToCsv(
    `월별재고수불부_${ym}.csv`,
    ['품목코드', '품명', '단위', '기초재고', '당월입고', '당월출고', '기말재고', '이동평균단가', '기말평가액'],
    rows.map((r) => [r.itemCode, r.itemName, r.uom, r.openingQty, r.inQty, r.outQty, r.closingQty, r.unitCost, r.closingValueKrw])
  );
  showToast('월별 재고 수불부 CSV를 내보냈습니다');
}

function printInventoryLotQr(lotNo: string): void {
  const lot = (invOverviewData?.lots || []).find((l: any) => l.lotNo === lotNo);
  if (!lot) {
    showToast('Lot 정보를 찾을 수 없습니다');
    return;
  }
  printLotBarcodeLabel(lot, companyProfile?.name || '아인엑스(주)');
}

// ==================== Sprint 3-5 Helpers: BOM Inline/Import, Prod CRP & Subcontract, QC SPC/Pareto, AS PM & Serial Timeline ====================
async function cloneBomBaselineToDraft(): Promise<void> {
  if (!selectedBomBaselineId) {
    showToast('복제할 BOM 베이스라인을 먼저 선택하세요');
    return;
  }
  try {
    const res = await apiPost<any>(`/api/bom/baselines/${encodeURIComponent(selectedBomBaselineId)}/clone-draft`, {});
    if (res.baseline?.id) selectedBomBaselineId = res.baseline.id;
    await loadEngineeringOverview();
    showToast(`편집 가능한 DRAFT(${res.baseline?.baselineLabel || ''})가 생성되었습니다`);
  } catch (err: any) {
    showToast(err?.message || 'BOM DRAFT 복제 실패');
  }
}

async function addBomInlineLine(): Promise<void> {
  if (!selectedBomBaselineId) return;
  const childItemCode = (document.getElementById('bom-add-item') as HTMLInputElement | null)?.value.trim().toUpperCase() || '';
  const quantity = Number((document.getElementById('bom-add-qty') as HTMLInputElement | null)?.value || 0);
  const positionNo = Number((document.getElementById('bom-add-pos') as HTMLInputElement | null)?.value || 10);
  const parentKey = (document.getElementById('bom-add-parent') as HTMLInputElement | null)?.value.trim() || '';
  if (!childItemCode || quantity <= 0) {
    showToast('하위 품목코드와 0보다 큰 수량을 입력하세요');
    return;
  }
  try {
    await apiPost(`/api/bom/baselines/${encodeURIComponent(selectedBomBaselineId)}/lines`, {
      childItemCode,
      quantity,
      positionNo,
      parentKey
    });
    await loadEngineeringOverview();
    showToast(`${childItemCode} 행 추가 및 원가 롤업 완료`);
  } catch (err: any) {
    showToast(err?.message || 'BOM 행 추가 실패');
  }
}

async function editBomInlineQty(baselineId: string, occId: string, curQty: number, itemCode: string): Promise<void> {
  const val = window.prompt(`${itemCode} 소요수량을 입력하세요`, String(curQty));
  if (val === null) return;
  const qty = Number(val.trim());
  if (!Number.isFinite(qty) || qty <= 0) {
    showToast('0보다 큰 유효한 수량을 입력하세요');
    return;
  }
  try {
    await apiPatch(`/api/bom/baselines/${encodeURIComponent(baselineId)}/lines/${encodeURIComponent(occId)}`, { quantity: qty });
    await loadEngineeringOverview();
    showToast(`${itemCode} 소요수량 수정 완료`);
  } catch (err: any) {
    showToast(err?.message || 'BOM 행 수정 실패');
  }
}

async function deleteBomInlineLine(baselineId: string, occId: string, itemCode: string): Promise<void> {
  if (!window.confirm(`${itemCode} 구성 행을 삭제하시겠습니까?`)) return;
  try {
    await apiDelete(`/api/bom/baselines/${encodeURIComponent(baselineId)}/lines/${encodeURIComponent(occId)}`);
    await loadEngineeringOverview();
    showToast(`${itemCode} 행이 삭제되었습니다`);
  } catch (err: any) {
    showToast(err?.message || 'BOM 행 삭제 실패');
  }
}

function exportBomCsvDownload(): void {
  if (!selectedBomBaselineId) {
    showToast('내보낼 BOM을 먼저 선택하세요');
    return;
  }
  window.open(`/api/bom/baselines/${encodeURIComponent(selectedBomBaselineId)}/export-csv`, '_blank');
}

async function importBomFromFileInput(inputEl: HTMLInputElement): Promise<void> {
  const file = inputEl.files?.[0];
  if (!file || !selectedBomBaselineId) return;
  try {
    const fd = new FormData();
    fd.append('file', file);
    const res = await apiPostForm<any>(`/api/bom/baselines/${encodeURIComponent(selectedBomBaselineId)}/import`, fd);
    await loadEngineeringOverview();
    showToast(`BOM ${res.importedCount || 0}행 가져오기 완료`);
  } catch (err: any) {
    showToast(err?.message || 'BOM 파일 업로드 실패 (DRAFT 복제 후 시도하세요)');
  } finally {
    inputEl.value = '';
  }
}

async function loadProductionCrp(): Promise<void> {
  if (!hasPerm('prod_view')) return;
  try {
    const res = await apiGet<any>('/api/production/schedule-crp');
    const winEl = document.getElementById('crp-window-label');
    if (winEl) winEl.textContent = `${res.windowStart || ''} ~ ${res.windowEnd || ''}`;

    const wcEl = document.getElementById('crp-wc-list');
    if (wcEl) {
      const wcs: any[] = res.workCenters || [];
      wcEl.innerHTML = wcs
        .map((w) => {
          const barColor =
            w.status === 'OVERLOAD' ? 'var(--error)' : w.status === 'HIGH' ? 'var(--warning)' : 'var(--primary)';
          const fillW = Math.min(100, Number(w.loadPct || 0));
          return `<div class="p-3 rounded-lg bg-[var(--content)] border border-[var(--border)] space-y-1.5">
            <div class="flex items-center justify-between">
              <span class="font-semibold">${escHtml(w.name)} <span class="font-mono text-[11px] text-[var(--muted-foreground)]">(${escHtml(w.code)})</span></span>
              <span class="font-semibold tabular-nums" style="color:${barColor}">${w.loadPct}%</span>
            </div>
            <div class="h-2 w-full rounded-full bg-[var(--card)] overflow-hidden">
              <div class="h-full rounded-full" style="width:${fillW}%;background:${barColor}"></div>
            </div>
            <div class="text-[11px] text-[var(--muted-foreground)] flex justify-between">
              <span>배정 ${w.scheduledHours}h / 가용 ${w.horizonCapacityHrs}h</span>
              <span>WO ${w.activeWoCount}건 (${escHtml(w.status)})</span>
            </div>
          </div>`;
        })
        .join('');
    }

    const gBody = document.getElementById('crp-gantt-tbody');
    if (gBody) {
      const bars: any[] = res.ganttBars || [];
      gBody.innerHTML =
        bars.length === 0
          ? `<tr><td colspan="4" class="py-6 text-center text-[var(--muted-foreground)]">표시할 작업지시 일정이 없습니다.</td></tr>`
          : bars
              .map((b) => {
                const bg =
                  b.state === 'COMPLETED' ? 'var(--success)' : b.state === 'IN_PROGRESS' ? 'var(--primary)' : 'var(--warning)';
                return `<tr class="hover:bg-[var(--content)]/50">
                  <td class="py-2 px-3 whitespace-nowrap"><div class="font-mono font-semibold">${escHtml(b.woNo)}</div><div class="text-[11px] text-[var(--muted-foreground)]">${escHtml(b.productItemCode)} · ${escHtml(b.productName)}</div></td>
                  <td class="py-2 px-3 font-mono whitespace-nowrap">${escHtml(b.workCenterCode)}</td>
                  <td class="py-2 px-3 whitespace-nowrap text-[11px]"><div>${escHtml(b.startDate)} ~ ${escHtml(b.dueDate)}</div><div class="text-[var(--muted-foreground)]">${b.estHours}h · ${b.qtyGood}/${b.qtyPlanned}</div></td>
                  <td class="py-2 px-3">
                    <div class="relative h-6 w-full rounded bg-[var(--content)] border border-[var(--border)] overflow-hidden">
                      <div class="absolute top-0.5 bottom-0.5 rounded flex items-center px-1.5 text-[10px] font-semibold text-white whitespace-nowrap" style="left:${b.offsetPct}%;width:${b.widthPct}%;background:${bg};min-width:44px">
                        ${b.progressPct}%
                      </div>
                    </div>
                  </td>
                </tr>`;
              })
              .join('');
    }
  } catch (err: any) {
    showToast(err?.message || '생산 간트·설비부하 조회 실패');
  }
}

async function loadSubcontracts(): Promise<void> {
  if (!hasPerm('prod_view')) return;
  try {
    const res = await apiGet<any>('/api/production/subcontracts');
    const tbody = document.getElementById('prd-sub-tbody');
    if (!tbody) return;
    const rows: any[] = res.subcontracts || [];
    const canEdit = hasPerm('prod_edit');
    tbody.innerHTML =
      rows.length === 0
        ? `<tr><td colspan="6" class="py-6 text-center text-[var(--muted-foreground)]">등록된 외주 임가공 오더가 없습니다.</td></tr>`
        : rows
            .map(
              (s) => `<tr class="hover:bg-[var(--content)]/50">
                <td class="py-2.5 px-3 whitespace-nowrap"><div class="font-mono font-semibold">${escHtml(s.subNo)}</div><div class="text-[11px] text-[var(--muted-foreground)]">납기 ${escHtml(s.dueDate)}</div></td>
                <td class="py-2.5 px-3"><div class="font-medium">${escHtml(s.partnerName)} (${escHtml(s.partnerCode)})</div><div class="text-[11px] text-[var(--muted-foreground)]"><span class="font-mono">${escHtml(s.productItemCode)}</span> ${escHtml(s.productName)}</div></td>
                <td class="py-2.5 px-3 text-right tabular-nums whitespace-nowrap">${s.qtyOrdered} / <span class="font-semibold">${s.qtyReceived}</span></td>
                <td class="py-2.5 px-3 text-right tabular-nums font-medium whitespace-nowrap">${fmt(s.totalFeeKrw)}</td>
                <td class="py-2.5 px-3 whitespace-nowrap"><span class="px-2 py-0.5 rounded bg-[var(--content)] border border-[var(--border)]">${escHtml(s.state)}</span> ${s.linkedTxId ? `<span class="font-mono text-[var(--success)]">${escHtml(s.linkedTxId)}</span>` : ''}</td>
                <td class="py-2.5 px-3 text-right whitespace-nowrap space-x-1">
                  ${canEdit && s.state === 'OPEN' ? `<button type="button" onclick="issueSubcontractMaterials('${escHtml(s.id)}')" class="btn-secondary h-7 px-2 rounded">사급출고</button><button type="button" onclick="deleteErpDocNow('SUB', '${escHtml(s.id)}', '${escHtml(s.subNo)}')" class="btn-secondary h-7 px-2 rounded text-[var(--error)]">삭제</button>` : ''}
                  ${canEdit && s.state !== 'COMPLETED' ? `<button type="button" onclick="completeSubcontractOrder('${escHtml(s.id)}', ${Number(s.qtyOrdered)})" class="btn-primary h-7 px-2 rounded font-medium">완료입고</button>` : ''}
                </td>
              </tr>`
            )
            .join('');
  } catch (err: any) {
    showToast(err?.message || '외주 임가공 목록 조회 실패');
  }
}

async function createSubcontractOrder(): Promise<void> {
  const partnerCode = (document.getElementById('sub-partner') as HTMLInputElement | null)?.value.trim().toUpperCase() || '';
  const productItemCode = (document.getElementById('sub-item') as HTMLInputElement | null)?.value.trim().toUpperCase() || '';
  const qtyOrdered = Number((document.getElementById('sub-qty') as HTMLInputElement | null)?.value || 0);
  const unitFeeKrw = Number((document.getElementById('sub-fee') as HTMLInputElement | null)?.value || 0);
  const dueDate = (document.getElementById('sub-due') as HTMLInputElement | null)?.value || '';
  if (!partnerCode || !productItemCode || qtyOrdered <= 0 || unitFeeKrw <= 0) {
    showToast('외주처, 가공품목, 수량, 단가를 모두 입력하세요');
    return;
  }
  try {
    await apiPost('/api/production/subcontracts', { partnerCode, productItemCode, qtyOrdered, unitFeeKrw, dueDate });
    await loadSubcontracts();
    showToast(`${productItemCode} 외주 임가공 등록 완료`);
  } catch (err: any) {
    showToast(err?.message || '외주 임가공 등록 실패');
  }
}

async function issueSubcontractMaterials(subId: string): Promise<void> {
  try {
    await apiPost(`/api/production/subcontracts/${encodeURIComponent(subId)}/issue-materials`, {});
    await Promise.all([loadSubcontracts(), loadInventoryOverview()]);
    showToast('외주 사급자재 불출 완료');
  } catch (err: any) {
    showToast(err?.message || '사급자재 출고 실패');
  }
}

async function completeSubcontractOrder(subId: string, qtyOrdered: number): Promise<void> {
  try {
    const res = await apiPost<any>(`/api/production/subcontracts/${encodeURIComponent(subId)}/complete`, { qtyReceived: qtyOrdered });
    await Promise.all([loadSubcontracts(), loadInventoryOverview(), loadAuthenticatedAppDataRefreshLedger()]);
    showToast(`외주 완료 입고 및 외주가공비 전표(${res.subcontract?.linkedTxId || ''}) 반영 완료`);
  } catch (err: any) {
    showToast(err?.message || '외주 완료 입고 실패');
  }
}

async function loadQualityAnalytics(): Promise<void> {
  if (!hasPerm('qc_view')) return;
  try {
    const res = await apiGet<any>('/api/quality/analytics');
    const k = res.kpis || {};
    const cEl = document.getElementById('spc-kpi-cnt');
    const cpkEl = document.getElementById('spc-kpi-cpk');
    const lowEl = document.getElementById('spc-kpi-low');
    const defEl = document.getElementById('spc-kpi-def');
    if (cEl) cEl.textContent = `${k.specCount || 0}건`;
    if (cpkEl) cpkEl.textContent = String(k.avgCpk ?? 0);
    if (lowEl) lowEl.textContent = `${k.lowCpkCount || 0}건`;
    if (defEl) defEl.textContent = `${k.totalDefectEvents || 0}건`;

    const canEdit = hasPerm('qc_edit');
    const specBody = document.getElementById('qc-spec-tbody');
    if (specBody) {
      const specs: any[] = res.specs || [];
      specBody.innerHTML =
        specs.length === 0
          ? `<tr><td colspan="5" class="py-6 text-center text-[var(--muted-foreground)]">등록된 검사기준서가 없습니다.</td></tr>`
          : specs
              .map((s) => {
                const badgeCls =
                  s.grade === '우수'
                    ? 'bg-[var(--success)]/15 text-[var(--success)]'
                    : s.grade === '적정'
                      ? 'bg-[var(--primary)]/15 text-[var(--primary)]'
                      : 'bg-[var(--error)]/15 text-[var(--error)]';
                return `<tr class="hover:bg-[var(--content)]/50">
                  <td class="py-2 px-3"><div class="font-mono font-semibold">${escHtml(s.specCode)} · ${escHtml(s.itemCode)}</div><div class="text-[11px] text-[var(--muted-foreground)]">${escHtml(s.checkItem)} (n=${s.measurementCount})</div></td>
                  <td class="py-2 px-3 text-right tabular-nums whitespace-nowrap">${s.lsl} ~ ${s.usl} ${escHtml(s.unit)}</td>
                  <td class="py-2 px-3 text-right tabular-nums whitespace-nowrap">${s.mean} ± ${s.stdDev}</td>
                  <td class="py-2 px-3 text-right whitespace-nowrap"><span class="font-semibold tabular-nums mr-1">${s.cpk}</span><span class="px-1.5 py-0.5 rounded font-medium ${badgeCls}">${escHtml(s.grade)}</span></td>
                  <td class="py-2 px-3 text-right whitespace-nowrap space-x-1">
                    ${canEdit ? `<button type="button" onclick="addQcSpecMeasurementPrompt('${escHtml(s.id)}', '${escHtml(s.checkItem)}')" class="btn-secondary h-6 px-2 rounded text-[11px]">+측정</button><button type="button" onclick="deleteQcSpec('${escHtml(s.id)}')" class="btn-secondary h-6 px-2 rounded text-[11px] text-[var(--error)]">삭제</button>` : ''}
                  </td>
                </tr>`;
              })
              .join('');
    }

    const parBody = document.getElementById('qc-pareto-tbody');
    if (parBody) {
      const pRows: any[] = res.pareto || [];
      parBody.innerHTML =
        pRows.length === 0
          ? `<tr><td colspan="3" class="py-6 text-center text-[var(--muted-foreground)]">집계할 불량 데이터가 없습니다.</td></tr>`
          : pRows
              .map(
                (p) => `<tr class="hover:bg-[var(--content)]/50">
                  <td class="py-2 px-3"><div>${escHtml(p.category)}</div><div class="h-1.5 w-full rounded-full bg-[var(--content)] mt-1 overflow-hidden"><div class="h-full rounded-full bg-[var(--warning)]" style="width:${p.pct}%"></div></div></td>
                  <td class="py-2 px-3 text-right tabular-nums whitespace-nowrap">${p.defectQty} (${p.count}건)</td>
                  <td class="py-2 px-3 text-right tabular-nums whitespace-nowrap">${p.pct}% / <span class="font-semibold">${p.cumulativePct}%</span></td>
                </tr>`
              )
              .join('');
    }
  } catch (err: any) {
    showToast(err?.message || '품질 SPC·파레토 조회 실패');
  }
}

async function createQcSpec(): Promise<void> {
  const specCode = (document.getElementById('spec-code') as HTMLInputElement | null)?.value.trim().toUpperCase() || '';
  const itemCode = (document.getElementById('spec-item') as HTMLInputElement | null)?.value.trim().toUpperCase() || '';
  const checkItem = (document.getElementById('spec-check') as HTMLInputElement | null)?.value.trim() || '';
  const lsl = Number((document.getElementById('spec-lsl') as HTMLInputElement | null)?.value || 0);
  const usl = Number((document.getElementById('spec-usl') as HTMLInputElement | null)?.value || 1);
  const unit = (document.getElementById('spec-unit') as HTMLInputElement | null)?.value.trim() || 'mm';
  if (!specCode || !itemCode || !checkItem || usl <= lsl) {
    showToast('규격코드, 품목, 검사항목 및 USL > LSL 범위를 입력하세요');
    return;
  }
  try {
    await apiPost('/api/quality/specs', { specCode, itemCode, checkItem, lsl, usl, unit });
    const codeEl = document.getElementById('spec-code') as HTMLInputElement | null;
    const chkEl = document.getElementById('spec-check') as HTMLInputElement | null;
    if (codeEl) codeEl.value = '';
    if (chkEl) chkEl.value = '';
    await loadQualityAnalytics();
    showToast(`검사기준 ${specCode} 등록 완료`);
  } catch (err: any) {
    showToast(err?.message || '검사기준 등록 실패');
  }
}

async function addQcSpecMeasurementPrompt(specId: string, label: string): Promise<void> {
  const raw = window.prompt(`${label} 실측값들을 쉼표(,)로 구분하여 입력하세요 (예: 10.01, 9.98, 10.02)`, '');
  if (!raw) return;
  const values = raw
    .split(',')
    .map((x) => Number(x.trim()))
    .filter((n) => Number.isFinite(n));
  if (values.length === 0) {
    showToast('유효한 숫자를 입력하세요');
    return;
  }
  try {
    await apiPost(`/api/quality/specs/${encodeURIComponent(specId)}/measurements`, { values });
    await loadQualityAnalytics();
    showToast(`${values.length}개 실측치 반영 및 Cpk 재계산 완료`);
  } catch (err: any) {
    showToast(err?.message || '실측치 반영 실패');
  }
}

async function deleteQcSpec(specId: string): Promise<void> {
  if (!window.confirm('이 검사기준서를 삭제하시겠습니까?')) return;
  try {
    await apiDelete(`/api/quality/specs/${encodeURIComponent(specId)}`);
    await loadQualityAnalytics();
    showToast('검사기준서가 삭제되었습니다');
  } catch (err: any) {
    showToast(err?.message || '삭제 실패');
  }
}

async function loadAsPmSchedules(): Promise<void> {
  if (!hasPerm('as_view')) return;
  try {
    const res = await apiGet<any>('/api/as/pm-schedules');
    const tbody = document.getElementById('as-pm-tbody');
    if (!tbody) return;
    const rows: any[] = res.schedules || [];
    const canEdit = hasPerm('as_edit');
    tbody.innerHTML =
      rows.length === 0
        ? `<tr><td colspan="6" class="py-6 text-center text-[var(--muted-foreground)]">등록된 정기점검(PM) 일정이 없습니다.</td></tr>`
        : rows
            .map((p) => {
              const stCls =
                p.status === 'OVERDUE'
                  ? 'bg-[var(--error)]/15 text-[var(--error)] font-semibold'
                  : p.status === 'DUE_SOON'
                    ? 'bg-[var(--warning)]/15 text-[var(--warning)] font-medium'
                    : 'bg-[var(--success)]/15 text-[var(--success)]';
              return `<tr class="hover:bg-[var(--content)]/50">
                <td class="py-2.5 px-3 whitespace-nowrap"><div class="font-mono font-semibold">${escHtml(p.pmNo)}</div><div class="text-[11px] font-mono text-[var(--muted-foreground)]">${escHtml(p.serialNo)}</div></td>
                <td class="py-2.5 px-3"><div class="font-medium">${escHtml(p.title)}</div><div class="text-[11px] text-[var(--muted-foreground)]">${escHtml(p.partnerName)} · 담당 ${escHtml(p.technician)}</div></td>
                <td class="py-2.5 px-3 text-right tabular-nums whitespace-nowrap">${p.cycleDays}일 / ${p.completedCount}회</td>
                <td class="py-2.5 px-3 font-mono whitespace-nowrap">${escHtml(p.nextDueDate)}</td>
                <td class="py-2.5 px-3 whitespace-nowrap"><span class="px-2 py-0.5 rounded ${stCls}">${escHtml(p.status)}</span></td>
                <td class="py-2.5 px-3 text-right whitespace-nowrap space-x-1">
                  ${canEdit ? `<button type="button" onclick="completeAsPmSchedule('${escHtml(p.id)}', '${escHtml(p.pmNo)}')" class="btn-primary h-7 px-2 rounded font-medium">점검완료</button><button type="button" onclick="openEditErpDocDrawer('PM', '${escHtml(p.id)}')" class="btn-secondary h-7 px-2 rounded">수정</button><button type="button" onclick="deleteErpDocNow('PM', '${escHtml(p.id)}', '${escHtml(p.pmNo)}')" class="btn-secondary h-7 px-2 rounded text-[var(--error)]">삭제</button>` : ''}
                  <button type="button" onclick="openSerialTimelineDrawer('${escHtml(p.serialNo)}')" class="btn-secondary h-7 px-2 rounded">생애주기</button>
                </td>
              </tr>`;
            })
            .join('');
  } catch (err: any) {
    showToast(err?.message || '정기점검(PM) 목록 조회 실패');
  }
}

async function createAsPmSchedule(): Promise<void> {
  const serialNo = (document.getElementById('pm-serial') as HTMLInputElement | null)?.value.trim().toUpperCase() || '';
  const title = (document.getElementById('pm-title') as HTMLInputElement | null)?.value.trim() || '';
  const cycleDays = Number((document.getElementById('pm-cycle') as HTMLInputElement | null)?.value || 180);
  const nextDueDate = (document.getElementById('pm-due') as HTMLInputElement | null)?.value || '';
  const technician = (document.getElementById('pm-tech') as HTMLInputElement | null)?.value.trim() || '이서비스';
  if (!serialNo || !title) {
    showToast('시리얼 번호와 점검 제목을 입력하세요');
    return;
  }
  try {
    await apiPost('/api/as/pm-schedules', { serialNo, title, cycleDays, nextDueDate, technician });
    const tEl = document.getElementById('pm-title') as HTMLInputElement | null;
    if (tEl) tEl.value = '';
    await loadAsPmSchedules();
    showToast(`${serialNo} 정기점검 일정 등록 완료`);
  } catch (err: any) {
    showToast(err?.message || '정기점검 일정 등록 실패');
  }
}

async function completeAsPmSchedule(pmId: string, pmNo: string): Promise<void> {
  try {
    const res = await apiPost<any>(`/api/as/pm-schedules/${encodeURIComponent(pmId)}/complete`, {});
    await loadAsPmSchedules();
    showToast(`${pmNo} 점검 완료 (차기 예정일 ${res.schedule?.nextDueDate || ''})`);
  } catch (err: any) {
    showToast(err?.message || '정기점검 완료 처리 실패');
  }
}

function openSerialTimelineDrawer(serialNo: string): void {
  openKpiDrawer(`SERIAL_TIMELINE:${serialNo}`);
}

async function loadSerialTimelineIntoDrawer(serialNo: string, bodyEl: HTMLElement): Promise<void> {
  try {
    const res = await apiGet<any>(`/api/as/serials/${encodeURIComponent(serialNo)}/timeline`);
    const a = res.asset || {};
    const events: any[] = res.events || [];
    bodyEl.innerHTML = `<div class="space-y-4 text-xs">
      <div class="p-3 rounded-lg bg-[var(--content)] border border-[var(--border)] space-y-1">
        <div class="font-semibold">${escHtml(a.serialNo)} · ${escHtml(a.productName)} (${escHtml(a.productItemCode)})</div>
        <div class="text-[var(--muted-foreground)]">고객: ${escHtml(a.partnerName)} · 현장: ${escHtml(a.installSite)} · 보증: ${escHtml(a.shippedDate)} ~ ${escHtml(a.warrantyUntil)}</div>
      </div>
      <div class="space-y-2 border-l-2 border-[var(--border)] pl-3 ml-1">
        ${events
          .map((e) => {
            const c =
              e.tone === 'error'
                ? 'var(--error)'
                : e.tone === 'warning'
                  ? 'var(--warning)'
                  : e.tone === 'success'
                    ? 'var(--success)'
                    : 'var(--primary)';
            return `<div class="p-2.5 rounded-lg bg-[var(--card)] border border-[var(--border)] space-y-1">
              <div class="flex items-center justify-between gap-2">
                <span class="font-semibold" style="color:${c}">[${escHtml(e.stageLabel)}] ${escHtml(e.code)}</span>
                <span class="font-mono text-[11px] text-[var(--muted-foreground)]">${escHtml(e.date)}</span>
              </div>
              <div class="font-medium">${escHtml(e.title)}</div>
              <div class="text-[11px] text-[var(--muted-foreground)]">${escHtml(e.detail)}</div>
            </div>`;
          })
          .join('')}
      </div>
    </div>`;
  } catch (err: any) {
    bodyEl.innerHTML = `<div class="p-4 text-xs text-[var(--error)]">${escHtml(err?.message || '시리얼 생애주기 조회 실패')}</div>`;
  }
}

// ==================== Sprint 4-2 Helpers: Quick-Create, Doc Edit/Delete/Duplicate, Data Alerts Jump-to-Fix ====================
let erpDataAlertsCache: any = { totalCount: 0, errorCount: 0, warningCount: 0, alerts: [] };
let editDocState: { kind: string; id: string; partnerCode: string; dateVal: string; currency: string; note: string; lines: Array<{ itemCode: string; qty: number; unitPrice: number }>; qtyPlanned: number; faName: string; faCategory: string; faLocation: string; faLife: number; faMethod: string; pmTitle: string; pmCycle: number; pmTech: string; pmNote: string; mdmRaw?: any } | null = null;

function autofillItemUnitPrice(itemCode: string, priceInputId: string, mode: 'SO' | 'QUOTE' | 'PO'): void {
  const code = (itemCode || '').trim().toUpperCase();
  const priceEl = document.getElementById(priceInputId) as HTMLInputElement | null;
  if (!code || !priceEl) return;

  if (mode === 'SO' || mode === 'QUOTE') {
    const partnerSel = document.getElementById(mode === 'SO' ? 'sal-so-partner' : 'sal-qt-partner') as HTMLSelectElement | null;
    const pCode = (partnerSel?.value || '').trim().toUpperCase();
    const contract = customerPricesCache.find((cp) => cp.partnerCode === pCode && cp.itemCode === code);
    if (contract && Number(contract.unitPrice) > 0) {
      priceEl.value = String(contract.unitPrice);
      const currSel = document.getElementById(mode === 'SO' ? 'sal-so-currency' : '') as HTMLSelectElement | null;
      if (currSel && contract.currency) currSel.value = contract.currency;
      return;
    }
  }

  const it = erpPickerCatalog.items.find((x) => x.itemCode === code);
  if (!it) return;
  const suggested = mode === 'PO' ? Number(it.standardCost || 0) : Math.round(Number(it.standardCost || 0) * 1.38);
  if (suggested > 0) priceEl.value = String(suggested);
}

function openQuickCreatePartnerDrawer(targetSelectId: string, defaultType: string = 'CUSTOMER'): void {
  openKpiDrawer(`QUICK_PARTNER:${targetSelectId}:${defaultType}`);
}

function renderQuickPartnerDrawer(
  targetSelectId: string,
  defaultType: string,
  titleEl: HTMLElement,
  subEl: HTMLElement,
  badgeEl: HTMLElement,
  bodyEl: HTMLElement
): void {
  titleEl.textContent = defaultType === 'SUPPLIER' ? '신규 공급사 즉시 등록' : '신규 고객사(거래처) 즉시 등록';
  subEl.textContent = '거래처 코드를 비우면 자동 채번되며 저장 즉시 선택됩니다.';
  badgeEl.textContent = 'Quick Partner';
  bodyEl.innerHTML = `<div class="space-y-3 text-xs">
    <div class="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
      <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">거래처명 *</span><input id="qp-name" type="text" placeholder="예: (주)미래테크" class="w-full px-2.5 py-2 rounded-lg bg-[var(--content)] border border-[var(--border)]" /></label>
      <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">거래처 코드 (비우면 자동채번)</span><input id="qp-code" type="text" placeholder="자동 생성" class="w-full px-2.5 py-2 rounded-lg bg-[var(--content)] border border-[var(--border)] uppercase" /></label>
      <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">구분</span>
        <select id="qp-type" class="w-full px-2.5 py-2 rounded-lg bg-[var(--content)] border border-[var(--border)]">
          <option value="CUSTOMER" ${defaultType === 'CUSTOMER' ? 'selected' : ''}>고객사</option>
          <option value="SUPPLIER" ${defaultType === 'SUPPLIER' ? 'selected' : ''}>공급사</option>
          <option value="BOTH" ${defaultType === 'BOTH' ? 'selected' : ''}>겸용(매출·매입)</option>
        </select>
      </label>
      <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">사업자번호</span><input id="qp-bizno" type="text" placeholder="123-45-67890" class="w-full px-2.5 py-2 rounded-lg bg-[var(--content)] border border-[var(--border)]" /></label>
      <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">기본 통화</span>
        <select id="qp-currency" class="w-full px-2.5 py-2 rounded-lg bg-[var(--content)] border border-[var(--border)]"><option value="KRW">KRW</option><option value="USD">USD</option><option value="EUR">EUR</option><option value="JPY">JPY</option></select>
      </label>
      <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">여신한도 (원)</span><input id="qp-credit" type="number" min="0" value="50000000" class="w-full px-2.5 py-2 rounded-lg bg-[var(--content)] border border-[var(--border)] text-right tabular-nums" /></label>
      <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">담당자</span><input id="qp-contact" type="text" placeholder="담당자 이름" class="w-full px-2.5 py-2 rounded-lg bg-[var(--content)] border border-[var(--border)]" /></label>
      <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">연락처 / 이메일</span><input id="qp-email" type="text" placeholder="contact@company.co.kr" class="w-full px-2.5 py-2 rounded-lg bg-[var(--content)] border border-[var(--border)]" /></label>
    </div>
    <div class="flex justify-end gap-2 pt-2">
      <button type="button" onclick="closeKpiDrawer()" class="btn-secondary px-3.5 py-2 rounded-lg">취소</button>
      <button type="button" onclick="submitQuickPartnerDrawer('${escHtml(targetSelectId)}')" class="btn-primary px-4 py-2 rounded-lg font-semibold">저장 후 바로 사용</button>
    </div>
  </div>`;
  requestAnimationFrame(() => document.getElementById('qp-name')?.focus());
}

async function submitQuickPartnerDrawer(targetSelectId: string): Promise<void> {
  const name = (document.getElementById('qp-name') as HTMLInputElement | null)?.value.trim() || '';
  const partnerCode = (document.getElementById('qp-code') as HTMLInputElement | null)?.value.trim().toUpperCase() || '';
  const partnerType = (document.getElementById('qp-type') as HTMLSelectElement | null)?.value || 'CUSTOMER';
  const bizNo = (document.getElementById('qp-bizno') as HTMLInputElement | null)?.value.trim() || '';
  const currency = (document.getElementById('qp-currency') as HTMLSelectElement | null)?.value || 'KRW';
  const creditLimit = Number((document.getElementById('qp-credit') as HTMLInputElement | null)?.value || 0);
  const contactName = (document.getElementById('qp-contact') as HTMLInputElement | null)?.value.trim() || '';
  const contactEmail = (document.getElementById('qp-email') as HTMLInputElement | null)?.value.trim() || '';
  if (!name) {
    showToast('거래처명을 입력하세요');
    return;
  }
  try {
    const res = await apiPost<any>('/api/erp/quick-partner', {
      partnerCode,
      name,
      partnerType,
      bizNo,
      currency,
      creditLimit,
      contactName,
      contactEmail
    });
    const createdCode = res.partner?.partnerCode || '';
    await loadPickerCatalog();
    if (targetSelectId && createdCode) {
      const sel = document.getElementById(targetSelectId) as HTMLSelectElement | null;
      if (sel) sel.value = createdCode;
    }
    if (hasPerm('mdm_view')) void loadMdmSummary();
    void loadErpDataAlerts();
    void loadUnifiedNotifications();
    closeKpiDrawer();
    showToast(`거래처 ${res.partner?.name || ''} (${createdCode}) 등록 완료`);
  } catch (err: any) {
    showToast(err?.message || '거래처 등록 실패');
  }
}

function openQuickCreateItemDrawer(targetInputId: string, targetPriceId: string = '', mode: string = 'SO'): void {
  openKpiDrawer(`QUICK_ITEM:${targetInputId}:${targetPriceId}:${mode}`);
}

function renderQuickItemDrawer(
  targetInputId: string,
  targetPriceId: string,
  mode: string,
  titleEl: HTMLElement,
  subEl: HTMLElement,
  badgeEl: HTMLElement,
  bodyEl: HTMLElement
): void {
  titleEl.textContent = '신규 품목(제품) 즉시 등록';
  subEl.textContent = '품목코드를 비우면 자동 채번되며 저장 즉시 품목·단가가 채워집니다.';
  badgeEl.textContent = 'Quick Item';
  const defType = mode === 'PO' ? 'RAW' : 'FINISHED';
  bodyEl.innerHTML = `<div class="space-y-3 text-xs">
    <div class="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
      <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">제품/품목명 *</span><input id="qi-name" type="text" placeholder="예: AI 스마트 밸브 모듈" class="w-full px-2.5 py-2 rounded-lg bg-[var(--content)] border border-[var(--border)]" /></label>
      <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">품목코드 (비우면 자동채번)</span><input id="qi-code" type="text" placeholder="자동 생성" class="w-full px-2.5 py-2 rounded-lg bg-[var(--content)] border border-[var(--border)] uppercase" /></label>
      <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">품목 구분</span>
        <select id="qi-type" class="w-full px-2.5 py-2 rounded-lg bg-[var(--content)] border border-[var(--border)]">
          <option value="FINISHED" ${defType === 'FINISHED' ? 'selected' : ''}>완제품</option>
          <option value="SEMI">반제품</option>
          <option value="RAW" ${defType === 'RAW' ? 'selected' : ''}>원자재</option>
          <option value="CONSUMABLE">소모품/포장</option>
          <option value="SERVICE">AS/서비스</option>
        </select>
      </label>
      <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">규격 (Spec)</span><input id="qi-spec" type="text" placeholder="24V DC / IP65" class="w-full px-2.5 py-2 rounded-lg bg-[var(--content)] border border-[var(--border)]" /></label>
      <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">단위 (UOM)</span><input id="qi-uom" type="text" value="EA" class="w-full px-2.5 py-2 rounded-lg bg-[var(--content)] border border-[var(--border)] uppercase" /></label>
      <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">표준원가 (원)</span><input id="qi-cost" type="number" min="0" value="150000" class="w-full px-2.5 py-2 rounded-lg bg-[var(--content)] border border-[var(--border)] text-right tabular-nums" /></label>
    </div>
    <div class="flex justify-end gap-2 pt-2">
      <button type="button" onclick="closeKpiDrawer()" class="btn-secondary px-3.5 py-2 rounded-lg">취소</button>
      <button type="button" onclick="submitQuickItemDrawer('${escHtml(targetInputId)}', '${escHtml(targetPriceId)}', '${escHtml(mode)}')" class="btn-primary px-4 py-2 rounded-lg font-semibold">저장 후 바로 사용</button>
    </div>
  </div>`;
  requestAnimationFrame(() => document.getElementById('qi-name')?.focus());
}

async function submitQuickItemDrawer(targetInputId: string, targetPriceId: string, mode: string): Promise<void> {
  const name = (document.getElementById('qi-name') as HTMLInputElement | null)?.value.trim() || '';
  const itemCode = (document.getElementById('qi-code') as HTMLInputElement | null)?.value.trim().toUpperCase() || '';
  const itemType = (document.getElementById('qi-type') as HTMLSelectElement | null)?.value || 'FINISHED';
  const spec = (document.getElementById('qi-spec') as HTMLInputElement | null)?.value.trim() || '';
  const uom = (document.getElementById('qi-uom') as HTMLInputElement | null)?.value.trim().toUpperCase() || 'EA';
  const standardCost = Number((document.getElementById('qi-cost') as HTMLInputElement | null)?.value || 0);
  if (!name) {
    showToast('품목명을 입력하세요');
    return;
  }
  try {
    const res = await apiPost<any>('/api/erp/quick-item', { itemCode, name, itemType, spec, uom, standardCost });
    const createdCode = res.item?.itemCode || '';
    await loadPickerCatalog();
    if (targetInputId && createdCode) {
      const inp = document.getElementById(targetInputId) as HTMLInputElement | null;
      if (inp) inp.value = createdCode;
    }
    if (targetPriceId && createdCode) {
      autofillItemUnitPrice(createdCode, targetPriceId, (mode as 'SO' | 'QUOTE' | 'PO') || 'SO');
    }
    if (hasPerm('mdm_view')) void loadMdmSummary();
    void loadErpDataAlerts();
    void loadUnifiedNotifications();
    closeKpiDrawer();
    showToast(`품목 ${res.item?.name || ''} (${createdCode}) 등록 완료`);
  } catch (err: any) {
    showToast(err?.message || '품목 등록 실패');
  }
}

function openEditErpDocDrawer(kind: string, id: string, focusField: string = ''): void {
  openKpiDrawer(`EDIT_ERP_DOC:${kind}:${id}:${focusField}`);
}

async function renderEditErpDocDrawer(
  kind: string,
  id: string,
  focusField: string,
  titleEl: HTMLElement,
  subEl: HTMLElement,
  badgeEl: HTMLElement,
  bodyEl: HTMLElement
): Promise<void> {
  await ensurePickerCatalogLoaded();
  if (kind === 'SO') {
    if (!salesOverviewData) await loadSalesOverview();
    let doc = (salesOverviewData?.orders || []).find((x: any) => x.id === id);
    if (!doc && hasPerm('sales_view')) {
      await loadSalesOverview();
      doc = (salesOverviewData?.orders || []).find((x: any) => x.id === id);
    }
    if (!doc) { bodyEl.innerHTML = `<div class="p-4 text-xs text-[var(--error)]">수주서를 찾을 수 없습니다.</div>`; return; }
    editDocState = {
      kind, id,
      partnerCode: doc.partnerCode,
      dateVal: doc.dueDate || '',
      currency: doc.currency || 'KRW',
      note: doc.note || '',
      lines: (doc.lines || []).map((l: any) => ({ itemCode: l.itemCode, qty: Number(l.qtyOrdered || 1), unitPrice: Number(l.unitPrice || 0) })),
      qtyPlanned: 1, faName: '', faCategory: '', faLocation: '', faLife: 5, faMethod: 'STRAIGHT_LINE', pmTitle: '', pmCycle: 180, pmTech: '', pmNote: ''
    };
    titleEl.textContent = `수주서 수정 (${doc.soNo})`;
    subEl.textContent = '거래처, 납기일, 품목·수량·단가 및 비고를 수정합니다.';
    badgeEl.textContent = 'SO 수정';
    drawEditDocForm(bodyEl, focusField);
  } else if (kind === 'QUOTE') {
    if (!salesOverviewData) await loadSalesOverview();
    let doc = (salesOverviewData?.quotes || []).find((x: any) => x.id === id);
    if (!doc && hasPerm('sales_view')) {
      await loadSalesOverview();
      doc = (salesOverviewData?.quotes || []).find((x: any) => x.id === id);
    }
    if (!doc) { bodyEl.innerHTML = `<div class="p-4 text-xs text-[var(--error)]">견적서를 찾을 수 없습니다.</div>`; return; }
    editDocState = {
      kind, id,
      partnerCode: doc.partnerCode,
      dateVal: doc.validUntil || '',
      currency: doc.currency || 'KRW',
      note: doc.note || '',
      lines: (doc.lines || []).map((l: any) => ({ itemCode: l.itemCode, qty: Number(l.qty || 1), unitPrice: Number(l.unitPrice || 0) })),
      qtyPlanned: 1, faName: '', faCategory: '', faLocation: '', faLife: 5, faMethod: 'STRAIGHT_LINE', pmTitle: '', pmCycle: 180, pmTech: '', pmNote: ''
    };
    titleEl.textContent = `견적서 수정 (${doc.quoteNo})`;
    subEl.textContent = '고객사, 유효일, 품목·단가를 수정합니다.';
    badgeEl.textContent = 'Quote 수정';
    drawEditDocForm(bodyEl, focusField);
  } else if (kind === 'PO') {
    if (!purchOverviewData) await loadPurchasingOverview();
    let doc = (purchOverviewData?.pos || []).find((x: any) => x.id === id);
    if (!doc && hasPerm('purch_view')) {
      await loadPurchasingOverview();
      doc = (purchOverviewData?.pos || []).find((x: any) => x.id === id);
    }
    if (!doc) { bodyEl.innerHTML = `<div class="p-4 text-xs text-[var(--error)]">발주서를 찾을 수 없습니다.</div>`; return; }
    editDocState = {
      kind, id,
      partnerCode: doc.partnerCode,
      dateVal: doc.expectedDate || '',
      currency: doc.currency || 'KRW',
      note: doc.note || '',
      lines: (doc.lines || []).map((l: any) => ({ itemCode: l.itemCode, qty: Number(l.qtyOrdered || 1), unitPrice: Number(l.unitPrice || 0) })),
      qtyPlanned: 1, faName: '', faCategory: '', faLocation: '', faLife: 5, faMethod: 'STRAIGHT_LINE', pmTitle: '', pmCycle: 180, pmTech: '', pmNote: ''
    };
    titleEl.textContent = `발주서 수정 (${doc.poNo})`;
    subEl.textContent = '공급사, 입고 예정일, 품목·수량·단가를 수정합니다.';
    badgeEl.textContent = 'PO 수정';
    drawEditDocForm(bodyEl, focusField);
  } else if (kind === 'WO') {
    if (!prodOverviewData) await loadProductionOverview();
    let doc = (prodOverviewData?.workOrders || []).find((x: any) => x.id === id);
    if (!doc && hasPerm('prod_view')) {
      await loadProductionOverview();
      doc = (prodOverviewData?.workOrders || []).find((x: any) => x.id === id);
    }
    if (!doc) { bodyEl.innerHTML = `<div class="p-4 text-xs text-[var(--error)]">작업지시를 찾을 수 없습니다.</div>`; return; }
    editDocState = {
      kind, id, partnerCode: '', dateVal: doc.dueDate || '', currency: 'KRW', note: doc.note || '',
      lines: [], qtyPlanned: Number(doc.qtyPlanned || 1),
      faName: '', faCategory: '', faLocation: '', faLife: 5, faMethod: 'STRAIGHT_LINE', pmTitle: '', pmCycle: 180, pmTech: '', pmNote: ''
    };
    titleEl.textContent = `작업지시 수정 (${doc.woNo})`;
    subEl.textContent = `${doc.productItemCode} ${doc.productName}`;
    badgeEl.textContent = 'WO 수정';
    bodyEl.innerHTML = `<div class="space-y-3 text-xs">
      <div class="grid grid-cols-2 gap-2.5">
        <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">완료 납기일</span><input id="edit-doc-date" type="date" value="${escHtml(editDocState.dateVal)}" class="w-full px-2.5 py-2 rounded-lg bg-[var(--content)] border border-[var(--border)]" /></label>
        <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">계획 수량</span><input id="edit-wo-qty" type="number" min="1" value="${editDocState.qtyPlanned}" ${doc.materialsIssued ? 'disabled' : ''} class="w-full px-2.5 py-2 rounded-lg bg-[var(--content)] border border-[var(--border)] text-right tabular-nums" /></label>
      </div>
      <label class="space-y-1 block"><span class="text-[var(--muted-foreground)] block">지시 비고</span><input id="edit-doc-note" type="text" value="${escHtml(editDocState.note)}" class="w-full px-2.5 py-2 rounded-lg bg-[var(--content)] border border-[var(--border)]" /></label>
      <div class="flex justify-end gap-2 pt-2">
        <button type="button" onclick="closeKpiDrawer()" class="btn-secondary px-3.5 py-2 rounded-lg">취소</button>
        <button type="button" onclick="submitEditErpDoc()" class="btn-primary px-4 py-2 rounded-lg font-semibold">저장</button>
      </div>
    </div>`;
  } else if (kind === 'FIXED_ASSET') {
    const res = await apiGet<any>('/api/finance/fixed-assets');
    const fa = (res.assets || []).find((a: any) => a.id === id);
    if (!fa) { bodyEl.innerHTML = `<div class="p-4 text-xs text-[var(--error)]">고정자산을 찾을 수 없습니다.</div>`; return; }
    editDocState = {
      kind, id, partnerCode: '', dateVal: '', currency: 'KRW', note: '', lines: [], qtyPlanned: 1,
      faName: fa.name, faCategory: fa.category, faLocation: fa.location || '', faLife: fa.usefulLifeYears || 5, faMethod: fa.method || 'STRAIGHT_LINE',
      pmTitle: '', pmCycle: 180, pmTech: '', pmNote: ''
    };
    titleEl.textContent = `고정자산 수정 (${fa.assetCode})`;
    subEl.textContent = '자산명, 분류, 보관위치, 내용연수 및 상각방법을 수정합니다.';
    badgeEl.textContent = '자산 수정';
    bodyEl.innerHTML = `<div class="space-y-3 text-xs">
      <div class="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
        <label class="sm:col-span-2 space-y-1"><span class="text-[var(--muted-foreground)] block">자산명</span><input id="edit-fa-name" type="text" value="${escHtml(editDocState.faName)}" class="w-full px-2.5 py-2 rounded-lg bg-[var(--content)] border border-[var(--border)]" /></label>
        <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">분류</span><input id="edit-fa-cat" type="text" value="${escHtml(editDocState.faCategory)}" class="w-full px-2.5 py-2 rounded-lg bg-[var(--content)] border border-[var(--border)]" /></label>
        <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">보관 위치</span><input id="edit-fa-loc" type="text" value="${escHtml(editDocState.faLocation)}" class="w-full px-2.5 py-2 rounded-lg bg-[var(--content)] border border-[var(--border)]" /></label>
        <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">내용연수(년)</span><input id="edit-fa-life" type="number" min="1" max="40" value="${editDocState.faLife}" class="w-full px-2.5 py-2 rounded-lg bg-[var(--content)] border border-[var(--border)] text-right" /></label>
        <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">상각방법</span>
          <select id="edit-fa-method" class="w-full px-2.5 py-2 rounded-lg bg-[var(--content)] border border-[var(--border)]">
            <option value="STRAIGHT_LINE" ${editDocState.faMethod === 'STRAIGHT_LINE' ? 'selected' : ''}>정액법</option>
            <option value="DECLINING_BALANCE" ${editDocState.faMethod === 'DECLINING_BALANCE' ? 'selected' : ''}>정률법</option>
          </select>
        </label>
      </div>
      <div class="flex justify-end gap-2 pt-2">
        <button type="button" onclick="closeKpiDrawer()" class="btn-secondary px-3.5 py-2 rounded-lg">취소</button>
        <button type="button" onclick="submitEditErpDoc()" class="btn-primary px-4 py-2 rounded-lg font-semibold">저장</button>
      </div>
    </div>`;
  } else if (kind === 'PM') {
    const res = await apiGet<any>('/api/as/pm-schedules');
    const pm = (res.schedules || []).find((p: any) => p.id === id);
    if (!pm) { bodyEl.innerHTML = `<div class="p-4 text-xs text-[var(--error)]">정기점검 일정을 찾을 수 없습니다.</div>`; return; }
    editDocState = {
      kind, id, partnerCode: '', dateVal: pm.nextDueDate || '', currency: 'KRW', note: '', lines: [], qtyPlanned: 1,
      faName: '', faCategory: '', faLocation: '', faLife: 5, faMethod: 'STRAIGHT_LINE',
      pmTitle: pm.title, pmCycle: pm.cycleDays || 180, pmTech: pm.technician || '', pmNote: pm.checklistNote || ''
    };
    titleEl.textContent = `정기점검(PM) 수정 (${pm.pmNo})`;
    subEl.textContent = `${pm.serialNo} · ${pm.partnerName}`;
    badgeEl.textContent = 'PM 수정';
    bodyEl.innerHTML = `<div class="space-y-3 text-xs">
      <div class="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
        <label class="sm:col-span-2 space-y-1"><span class="text-[var(--muted-foreground)] block">점검 제목</span><input id="edit-pm-title" type="text" value="${escHtml(editDocState.pmTitle)}" class="w-full px-2.5 py-2 rounded-lg bg-[var(--content)] border border-[var(--border)]" /></label>
        <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">차기 예정일</span><input id="edit-pm-due" type="date" value="${escHtml(editDocState.dateVal)}" class="w-full px-2.5 py-2 rounded-lg bg-[var(--content)] border border-[var(--border)]" /></label>
        <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">주기(일)</span><input id="edit-pm-cycle" type="number" min="7" value="${editDocState.pmCycle}" class="w-full px-2.5 py-2 rounded-lg bg-[var(--content)] border border-[var(--border)] text-right" /></label>
        <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">담당자</span><input id="edit-pm-tech" type="text" value="${escHtml(editDocState.pmTech)}" class="w-full px-2.5 py-2 rounded-lg bg-[var(--content)] border border-[var(--border)]" /></label>
        <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">점검 체크리스트</span><input id="edit-pm-note" type="text" value="${escHtml(editDocState.pmNote)}" class="w-full px-2.5 py-2 rounded-lg bg-[var(--content)] border border-[var(--border)]" /></label>
      </div>
      <div class="flex justify-end gap-2 pt-2">
        <button type="button" onclick="closeKpiDrawer()" class="btn-secondary px-3.5 py-2 rounded-lg">취소</button>
        <button type="button" onclick="submitEditErpDoc()" class="btn-primary px-4 py-2 rounded-lg font-semibold">저장</button>
      </div>
    </div>`;
  } else if (kind === 'PARTNER') {
    await ensurePickerCatalogLoaded(true);
    let p = erpPickerCatalog.partners.find((x: any) => String(x.id) === String(id));
    if (!p && hasPerm('mdm_view')) {
      const res = await apiGet<any>('/api/mdm/summary');
      p = (res.partners || []).find((x: any) => String(x.id) === String(id));
    }
    if (!p) { bodyEl.innerHTML = `<div class="p-4 text-xs text-[var(--error)]">거래처 기준정보를 찾을 수 없습니다.</div>`; return; }
    editDocState = {
      kind, id: String(p.id), partnerCode: p.partnerCode, dateVal: '', currency: p.currency || 'KRW', note: '', lines: [],
      qtyPlanned: 1, faName: '', faCategory: '', faLocation: '', faLife: 5, faMethod: 'STRAIGHT_LINE',
      pmTitle: '', pmCycle: 180, pmTech: '', pmNote: '', mdmRaw: p
    };
    titleEl.textContent = `거래처 보완 수정 (${p.partnerCode})`;
    subEl.textContent = '사업자번호·담당자·결제조건 등 미입력 기준정보를 보완합니다.';
    badgeEl.textContent = '거래처 수정';
    bodyEl.innerHTML = `<div class="space-y-3 text-xs">
      <div class="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
        <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">거래처명</span><input id="edit-ptn-name" type="text" value="${escHtml(p.name)}" class="w-full px-2.5 py-2 rounded-lg bg-[var(--content)] border border-[var(--border)]" /></label>
        <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">사업자번호</span><input id="edit-ptn-bizno" type="text" value="${escHtml(p.bizNo || '')}" placeholder="123-45-67890" class="w-full px-2.5 py-2 rounded-lg bg-[var(--content)] border border-[var(--border)]" /></label>
        <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">담당자명</span><input id="edit-ptn-contact" type="text" value="${escHtml(p.contactName || '')}" class="w-full px-2.5 py-2 rounded-lg bg-[var(--content)] border border-[var(--border)]" /></label>
        <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">연락처</span><input id="edit-ptn-phone" type="text" value="${escHtml(p.contactPhone || '')}" class="w-full px-2.5 py-2 rounded-lg bg-[var(--content)] border border-[var(--border)]" /></label>
        <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">결제조건</span><input id="edit-ptn-terms" type="text" value="${escHtml(p.paymentTerms || 'NET30')}" class="w-full px-2.5 py-2 rounded-lg bg-[var(--content)] border border-[var(--border)] uppercase" /></label>
        <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">여신한도 (원)</span><input id="edit-ptn-credit" type="number" min="0" value="${Number(p.creditLimit || 0)}" class="w-full px-2.5 py-2 rounded-lg bg-[var(--content)] border border-[var(--border)] text-right tabular-nums" /></label>
      </div>
      <div class="flex justify-end gap-2 pt-2">
        <button type="button" onclick="closeKpiDrawer()" class="btn-secondary px-3.5 py-2 rounded-lg">취소</button>
        <button type="button" onclick="submitEditErpDoc()" class="btn-primary px-4 py-2 rounded-lg font-semibold">저장</button>
      </div>
    </div>`;
  } else if (kind === 'ITEM') {
    await ensurePickerCatalogLoaded(true);
    let it = erpPickerCatalog.items.find((x: any) => String(x.id) === String(id));
    if (!it && hasPerm('mdm_view')) {
      const res = await apiGet<any>('/api/mdm/summary');
      it = (res.items || []).find((x: any) => String(x.id) === String(id));
    }
    if (!it) { bodyEl.innerHTML = `<div class="p-4 text-xs text-[var(--error)]">품목 기준정보를 찾을 수 없습니다.</div>`; return; }
    editDocState = {
      kind, id: String(it.id), partnerCode: '', dateVal: '', currency: it.currency || 'KRW', note: '', lines: [],
      qtyPlanned: 1, faName: '', faCategory: '', faLocation: '', faLife: 5, faMethod: 'STRAIGHT_LINE',
      pmTitle: '', pmCycle: 180, pmTech: '', pmNote: '', mdmRaw: it
    };
    titleEl.textContent = `품목 보완 수정 (${it.itemCode})`;
    subEl.textContent = '표준원가·규격·안전재고 등 미입력 기준정보를 보완합니다.';
    badgeEl.textContent = '품목 수정';
    bodyEl.innerHTML = `<div class="space-y-3 text-xs">
      <div class="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
        <label class="sm:col-span-2 space-y-1"><span class="text-[var(--muted-foreground)] block">품목명</span><input id="edit-itm-name" type="text" value="${escHtml(it.name)}" class="w-full px-2.5 py-2 rounded-lg bg-[var(--content)] border border-[var(--border)]" /></label>
        <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">표준원가</span><input id="edit-itm-cost" type="number" min="0" value="${Number(it.standardCost || 0)}" class="w-full px-2.5 py-2 rounded-lg bg-[var(--content)] border border-[var(--border)] text-right tabular-nums" /></label>
        <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">규격</span><input id="edit-itm-spec" type="text" value="${escHtml(it.spec || '')}" class="w-full px-2.5 py-2 rounded-lg bg-[var(--content)] border border-[var(--border)]" /></label>
        <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">안전재고</span><input id="edit-itm-safety" type="number" min="0" value="${Number(it.safetyStock || 0)}" class="w-full px-2.5 py-2 rounded-lg bg-[var(--content)] border border-[var(--border)] text-right tabular-nums" /></label>
        <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">리드타임(일)</span><input id="edit-itm-lead" type="number" min="0" value="${Number(it.leadTimeDays || 5)}" class="w-full px-2.5 py-2 rounded-lg bg-[var(--content)] border border-[var(--border)] text-right tabular-nums" /></label>
      </div>
      <div class="flex justify-end gap-2 pt-2">
        <button type="button" onclick="closeKpiDrawer()" class="btn-secondary px-3.5 py-2 rounded-lg">취소</button>
        <button type="button" onclick="submitEditErpDoc()" class="btn-primary px-4 py-2 rounded-lg font-semibold">저장</button>
      </div>
    </div>`;
  }

  if (focusField) {
    requestAnimationFrame(() => {
      const fEl = document.getElementById(focusField) as HTMLElement | null;
      if (fEl) {
        fEl.focus();
        fEl.style.boxShadow = '0 0 0 2px var(--warning)';
        setTimeout(() => { fEl.style.boxShadow = ''; }, 1800);
      }
    });
  }
}

function drawEditDocForm(bodyEl: HTMLElement, focusField: string = ''): void {
  if (!editDocState) return;
  const s = editDocState;
  const isPo = s.kind === 'PO';
  const partners = erpPickerCatalog.partners.filter((p) =>
    isPo ? p.partnerType === 'SUPPLIER' || p.partnerType === 'BOTH' : p.partnerType === 'CUSTOMER' || p.partnerType === 'BOTH'
  );
  const partnerOpts = partners
    .map((p) => `<option value="${escHtml(p.partnerCode)}" ${p.partnerCode === s.partnerCode ? 'selected' : ''}>${escHtml(p.name)} (${escHtml(p.partnerCode)})</option>`)
    .join('');

  const itemOpts = (selCode: string) =>
    erpPickerCatalog.items
      .map((it) => `<option value="${escHtml(it.itemCode)}" ${it.itemCode === selCode ? 'selected' : ''}>[${escHtml(it.itemCode)}] ${escHtml(it.name)}</option>`)
      .join('');

  const supplyTot = s.lines.reduce((acc, ln) => acc + Number(ln.qty || 0) * Number(ln.unitPrice || 0), 0);
  const vatTot = s.currency === 'KRW' ? Math.round(supplyTot * 0.1) : 0;

  bodyEl.innerHTML = `<div class="space-y-3 text-xs">
    <div class="grid grid-cols-2 gap-2.5">
      <label class="col-span-2 space-y-1"><span class="text-[var(--muted-foreground)] block">${isPo ? '공급사' : '고객사'}</span>
        <select id="edit-doc-partner" onchange="updateEditDocLineField(-1, 'partnerCode', this.value)" class="w-full px-2.5 py-2 rounded-lg bg-[var(--content)] border border-[var(--border)]">${partnerOpts}</select>
      </label>
      <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">${s.kind === 'QUOTE' ? '유효일' : '납기/입고예정일'}</span>
        <input id="edit-doc-date" type="date" value="${escHtml(s.dateVal)}" onchange="updateEditDocLineField(-1, 'dateVal', this.value)" class="w-full px-2.5 py-2 rounded-lg bg-[var(--content)] border border-[var(--border)]" />
      </label>
      <label class="space-y-1"><span class="text-[var(--muted-foreground)] block">비고</span>
        <input id="edit-doc-note" type="text" value="${escHtml(s.note)}" oninput="updateEditDocLineField(-1, 'note', this.value)" class="w-full px-2.5 py-2 rounded-lg bg-[var(--content)] border border-[var(--border)]" />
      </label>
    </div>
    <div id="edit-doc-lines" class="space-y-2">
      <div class="flex items-center justify-between">
        <span class="font-semibold">품목 명세 (${s.lines.length}행)</span>
        <button type="button" onclick="addEditDocLine()" class="btn-secondary h-7 px-2.5 rounded-lg">+ 행 추가</button>
      </div>
      ${s.lines
        .map(
          (ln, idx) => `<div class="p-2.5 rounded-lg bg-[var(--content)]/60 border border-[var(--border)] grid grid-cols-12 gap-2 items-end">
            <label class="col-span-5 space-y-0.5"><span class="text-[10px] text-[var(--muted-foreground)] block">품목</span><select onchange="updateEditDocLineField(${idx}, 'itemCode', this.value)" class="w-full px-2 py-1.5 rounded bg-[var(--card)] border border-[var(--border)]">${itemOpts(ln.itemCode)}</select></label>
            <label class="col-span-3 space-y-0.5"><span class="text-[10px] text-[var(--muted-foreground)] block">수량</span><input id="edit-doc-qty-${idx}" type="number" min="0.01" step="any" value="${ln.qty}" onchange="updateEditDocLineField(${idx}, 'qty', this.value)" class="w-full px-2 py-1.5 rounded bg-[var(--card)] border border-[var(--border)] text-right tabular-nums" /></label>
            <label class="col-span-3 space-y-0.5"><span class="text-[10px] text-[var(--muted-foreground)] block">단가</span><input id="edit-doc-price-${idx}" type="number" min="0" step="any" value="${ln.unitPrice}" onchange="updateEditDocLineField(${idx}, 'unitPrice', this.value)" class="w-full px-2 py-1.5 rounded bg-[var(--card)] border border-[var(--border)] text-right tabular-nums" /></label>
            <div class="col-span-1 text-right">${s.lines.length > 1 ? `<button type="button" onclick="removeEditDocLine(${idx})" class="btn-secondary h-8 w-full rounded text-[var(--error)]">✕</button>` : ''}</div>
          </div>`
        )
        .join('')}
    </div>
    <div class="p-3 rounded-lg bg-[var(--content)] border border-[var(--border)] flex justify-between font-semibold tabular-nums">
      <span>합계 (${escHtml(s.currency)})</span>
      <span>${Math.round(supplyTot + vatTot).toLocaleString('ko-KR')} (공급 ${Math.round(supplyTot).toLocaleString('ko-KR')} + 세액 ${vatTot.toLocaleString('ko-KR')})</span>
    </div>
    <div class="flex justify-end gap-2 pt-1">
      <button type="button" onclick="closeKpiDrawer()" class="btn-secondary px-3.5 py-2 rounded-lg">취소</button>
      <button type="button" onclick="submitEditErpDoc()" class="btn-primary px-4 py-2 rounded-lg font-semibold">수정 저장</button>
    </div>
  </div>`;

  if (focusField) {
    requestAnimationFrame(() => {
      const fEl = document.getElementById(focusField) as HTMLElement | null;
      if (fEl) {
        fEl.focus();
        fEl.style.boxShadow = '0 0 0 2px var(--warning)';
        setTimeout(() => { fEl.style.boxShadow = ''; }, 1800);
      }
    });
  }
}

function addEditDocLine(): void {
  if (!editDocState) return;
  const it = erpPickerCatalog.items[0];
  editDocState.lines.push({
    itemCode: it?.itemCode || '',
    qty: 1,
    unitPrice: it ? (editDocState.kind === 'PO' ? it.standardCost : Math.round(it.standardCost * 1.38)) : 0
  });
  const bodyEl = document.getElementById('drawer-body');
  if (bodyEl) drawEditDocForm(bodyEl);
}

function removeEditDocLine(idx: number): void {
  if (!editDocState || editDocState.lines.length <= 1) return;
  editDocState.lines.splice(idx, 1);
  const bodyEl = document.getElementById('drawer-body');
  if (bodyEl) drawEditDocForm(bodyEl);
}

function updateEditDocLineField(idx: number, field: string, value: string): void {
  if (!editDocState) return;
  if (idx < 0) {
    if (field === 'partnerCode') editDocState.partnerCode = value;
    else if (field === 'dateVal') editDocState.dateVal = value;
    else if (field === 'note') editDocState.note = value;
    return;
  }
  const ln = editDocState.lines[idx];
  if (!ln) return;
  if (field === 'itemCode') ln.itemCode = value;
  else if (field === 'qty') ln.qty = Math.max(0.01, Number(value || 1));
  else if (field === 'unitPrice') ln.unitPrice = Math.max(0, Number(value || 0));
  const bodyEl = document.getElementById('drawer-body');
  if (bodyEl && field !== 'note') drawEditDocForm(bodyEl);
}

async function submitEditErpDoc(): Promise<void> {
  if (!editDocState) return;
  const s = editDocState;
  try {
    if (s.kind === 'SO') {
      await apiPatch(`/api/sales/orders/${encodeURIComponent(s.id)}`, {
        partnerCode: s.partnerCode,
        dueDate: s.dateVal,
        note: s.note,
        lines: s.lines
      });
      await loadSalesOverview();
    } else if (s.kind === 'QUOTE') {
      await apiPatch(`/api/sales/quotes/${encodeURIComponent(s.id)}`, {
        partnerCode: s.partnerCode,
        validUntil: s.dateVal,
        note: s.note,
        lines: s.lines
      });
      await loadSalesOverview();
    } else if (s.kind === 'PO') {
      await apiPatch(`/api/purchasing/pos/${encodeURIComponent(s.id)}`, {
        partnerCode: s.partnerCode,
        expectedDate: s.dateVal,
        note: s.note,
        lines: s.lines
      });
      await loadPurchasingOverview();
    } else if (s.kind === 'WO') {
      const dueDate = (document.getElementById('edit-doc-date') as HTMLInputElement | null)?.value || s.dateVal;
      const qtyPlanned = Number((document.getElementById('edit-wo-qty') as HTMLInputElement | null)?.value || s.qtyPlanned);
      const note = (document.getElementById('edit-doc-note') as HTMLInputElement | null)?.value || '';
      await apiPatch(`/api/production/work-orders/${encodeURIComponent(s.id)}`, { dueDate, qtyPlanned, note });
      await loadProductionOverview();
    } else if (s.kind === 'FIXED_ASSET') {
      const name = (document.getElementById('edit-fa-name') as HTMLInputElement | null)?.value.trim() || '';
      const category = (document.getElementById('edit-fa-cat') as HTMLInputElement | null)?.value.trim() || '';
      const location = (document.getElementById('edit-fa-loc') as HTMLInputElement | null)?.value.trim() || '';
      const usefulLifeYears = Number((document.getElementById('edit-fa-life') as HTMLInputElement | null)?.value || 5);
      const method = (document.getElementById('edit-fa-method') as HTMLSelectElement | null)?.value || 'STRAIGHT_LINE';
      await apiPatch(`/api/finance/fixed-assets/${encodeURIComponent(s.id)}`, { name, category, location, usefulLifeYears, method });
      await loadFixedAssets();
    } else if (s.kind === 'PM') {
      const title = (document.getElementById('edit-pm-title') as HTMLInputElement | null)?.value.trim() || '';
      const nextDueDate = (document.getElementById('edit-pm-due') as HTMLInputElement | null)?.value || '';
      const cycleDays = Number((document.getElementById('edit-pm-cycle') as HTMLInputElement | null)?.value || 180);
      const technician = (document.getElementById('edit-pm-tech') as HTMLInputElement | null)?.value.trim() || '';
      const checklistNote = (document.getElementById('edit-pm-note') as HTMLInputElement | null)?.value.trim() || '';
      await apiPatch(`/api/as/pm-schedules/${encodeURIComponent(s.id)}`, { title, nextDueDate, cycleDays, technician, checklistNote });
      await loadAsPmSchedules();
    } else if (s.kind === 'PARTNER' && s.mdmRaw) {
      const raw = s.mdmRaw;
      const name = (document.getElementById('edit-ptn-name') as HTMLInputElement | null)?.value.trim() || raw.name;
      const bizNo = (document.getElementById('edit-ptn-bizno') as HTMLInputElement | null)?.value.trim() || '';
      const contactName = (document.getElementById('edit-ptn-contact') as HTMLInputElement | null)?.value.trim() || '';
      const contactPhone = (document.getElementById('edit-ptn-phone') as HTMLInputElement | null)?.value.trim() || '';
      const paymentTerms = (document.getElementById('edit-ptn-terms') as HTMLInputElement | null)?.value.trim() || raw.paymentTerms || 'NET30';
      const creditLimit = Number((document.getElementById('edit-ptn-credit') as HTMLInputElement | null)?.value || 0);
      await apiPatch(`/api/erp/quick-partner/${encodeURIComponent(s.id)}`, {
        name,
        bizNo,
        contactName,
        contactEmail: raw.contactEmail || '',
        contactPhone,
        paymentTerms,
        creditLimit
      });
      if (hasPerm('mdm_view')) await loadMdmSummary();
      if (hasPerm('sales_view')) void loadSalesOverview();
      if (hasPerm('purch_view')) void loadPurchasingOverview();
      await ensurePickerCatalogLoaded(true);
    } else if (s.kind === 'ITEM' && s.mdmRaw) {
      const raw = s.mdmRaw;
      const name = (document.getElementById('edit-itm-name') as HTMLInputElement | null)?.value.trim() || raw.name;
      const standardCost = Number((document.getElementById('edit-itm-cost') as HTMLInputElement | null)?.value || 0);
      const spec = (document.getElementById('edit-itm-spec') as HTMLInputElement | null)?.value.trim() || '';
      const safetyStock = Number((document.getElementById('edit-itm-safety') as HTMLInputElement | null)?.value || 0);
      const leadTimeDays = Number((document.getElementById('edit-itm-lead') as HTMLInputElement | null)?.value || 5);
      await apiPatch(`/api/erp/quick-item/${encodeURIComponent(s.id)}`, {
        name,
        standardCost,
        spec,
        safetyStock,
        leadTimeDays
      });
      if (hasPerm('mdm_view')) await loadMdmSummary();
      if (hasPerm('sales_view')) void loadSalesOverview();
      if (hasPerm('purch_view')) void loadPurchasingOverview();
      if (hasPerm('inv_view')) void loadInventoryOverview();
      await ensurePickerCatalogLoaded(true);
    }
    void loadErpDataAlerts();
    void loadUnifiedNotifications();
    closeKpiDrawer();
    showToast('수정 내용이 저장되었습니다');
  } catch (err: any) {
    showToast(err?.message || '문서 수정 실패');
  }
}

async function deleteErpDocNow(kind: string, id: string, label: string): Promise<void> {
  if (!window.confirm(`${label} 문서를 완전히 삭제하시겠습니까? (출하/입고/원장전기가 없는 문서만 삭제 가능)`)) return;
  const endpoint =
    kind === 'SO'
      ? `/api/sales/orders/${encodeURIComponent(id)}`
      : kind === 'QUOTE'
        ? `/api/sales/quotes/${encodeURIComponent(id)}`
        : kind === 'PO'
          ? `/api/purchasing/pos/${encodeURIComponent(id)}`
          : kind === 'WO'
            ? `/api/production/work-orders/${encodeURIComponent(id)}`
            : kind === 'SUB'
              ? `/api/production/subcontracts/${encodeURIComponent(id)}`
              : kind === 'FIXED_ASSET'
                ? `/api/finance/fixed-assets/${encodeURIComponent(id)}`
                : `/api/as/pm-schedules/${encodeURIComponent(id)}`;
  try {
    await apiDelete(endpoint);
    if (kind === 'PO') await loadPurchasingOverview();
    else if (kind === 'WO') await loadProductionOverview();
    else if (kind === 'SUB') await loadSubcontracts();
    else if (kind === 'FIXED_ASSET') await loadFixedAssets();
    else if (kind === 'PM') await loadAsPmSchedules();
    else await loadSalesOverview();
    void loadErpDataAlerts();
    void loadUnifiedNotifications();
    showToast(`${label} 삭제 완료`);
  } catch (err: any) {
    showToast(err?.message || '삭제할 수 없습니다');
  }
}

async function duplicateErpDocNow(kind: 'SO' | 'PO', id: string): Promise<void> {
  const endpoint = kind === 'PO' ? `/api/purchasing/pos/${encodeURIComponent(id)}/duplicate` : `/api/sales/orders/${encodeURIComponent(id)}/duplicate`;
  try {
    const res = await apiPost<any>(endpoint, {});
    if (kind === 'PO') {
      await loadPurchasingOverview();
      showToast(`${res.po?.poNo || ''} 발주서 복제 등록 완료`);
    } else {
      await loadSalesOverview();
      showToast(`${res.order?.soNo || ''} 수주서 복제 등록 완료`);
    }
    void loadErpDataAlerts();
    void loadUnifiedNotifications();
  } catch (err: any) {
    showToast(err?.message || '문서 복제 실패');
  }
}

async function loadErpDataAlerts(): Promise<void> {
  try {
    const res = await apiGet<any>('/api/erp/data-alerts');
    erpDataAlertsCache = res;
    const badge = document.getElementById('header-data-alerts-badge');
    const dot = document.getElementById('header-data-alerts-dot');
    const cnt = Number(res.totalCount || 0);
    if (badge) badge.textContent = `${cnt}건`;
    if (dot) {
      dot.className = `w-2 h-2 rounded-full ${
        Number(res.errorCount || 0) > 0 ? 'bg-[var(--error)]' : cnt > 0 ? 'bg-[var(--warning)]' : 'bg-[var(--success)]'
      }`;
    }
  } catch {
    // non-fatal
  }
}

function openDataAlertsDrawer(): void {
  void loadErpDataAlerts().then(() => openKpiDrawer('DATA_ALERTS'));
}

function renderDataAlertsDrawer(bodyEl: HTMLElement): void {
  const alerts: any[] = erpDataAlertsCache?.alerts || [];
  if (alerts.length === 0) {
    bodyEl.innerHTML = `<div class="p-6 text-center space-y-2 text-xs">
      <div class="text-sm font-semibold text-[var(--success)]">모든 입력 자료가 양식에 맞게 완성되어 있습니다.</div>
      <div class="text-[var(--muted-foreground)]">미입력 항목이나 단가/일자 오류가 없습니다.</div>
    </div>`;
    return;
  }
  bodyEl.innerHTML = `<div class="space-y-2.5 text-xs">
    <div class="p-3 rounded-lg bg-[var(--content)] border border-[var(--border)] flex items-center justify-between">
      <span>보완이 필요한 항목 <strong class="text-[var(--warning)]">${alerts.length}건</strong></span>
      <span class="text-[11px] text-[var(--muted-foreground)]">항목 클릭 시 수정 화면 즉시 진입</span>
    </div>
    ${alerts
      .map(
        (al, idx) => `<button type="button" onclick="jumpToDataAlert(${idx})" class="w-full text-left p-3 rounded-xl bg-[var(--card)] border border-[var(--border)] hover:border-[var(--primary)] transition-colors space-y-1">
          <div class="flex items-center justify-between gap-2">
            <span class="font-semibold">[${escHtml(al.domainLabel)}] <span class="font-mono">${escHtml(al.docCode)}</span></span>
            <span class="px-1.5 py-0.5 rounded text-[10px] font-semibold ${al.severity === 'error' ? 'bg-[var(--error)]/15 text-[var(--error)]' : 'bg-[var(--warning)]/15 text-[var(--warning)]'}">${escHtml(al.missingField)}</span>
          </div>
          <div class="font-medium">${escHtml(al.title)}</div>
          <div class="text-[11px] text-[var(--muted-foreground)]">${escHtml(al.detail)}</div>
        </button>`
      )
      .join('')}
  </div>`;
}

async function jumpToDataAlert(idx: number): Promise<void> {
  const al = (erpDataAlertsCache?.alerts || [])[idx];
  if (!al?.action) return;
  const act = al.action;
  closeKpiDrawer();
  if (canAccessTab(act.tab)) {
    switchTab(act.tab);
    if (act.tab === 'sales' && act.subTab) setSalesSubTab(act.subTab);
    else if (act.tab === 'purchasing' && act.subTab) setPurchSubTab(act.subTab);
    else if (act.tab === 'mdm' && act.subTab) setMdmSubTab(act.subTab);
    else if (act.tab === 'as' && act.subTab) setAsSubTab(act.subTab);
    else if (act.tab === 'workflow' && act.subTab) setWorkflowSubTab(act.subTab);
  }

  if (act.editKind === 'WF_BP') {
    openWorkflowBlueprintInStudio(act.entityId);
    return;
  }
  if (['SO', 'QUOTE', 'PO', 'WO', 'FIXED_ASSET', 'PM', 'PARTNER', 'ITEM'].includes(act.editKind)) {
    openEditErpDocDrawer(act.editKind, act.entityId, act.focusField || '');
  }
}

// ==================== Sprint 4-5 Helpers: Unified Notification Center, Customer Prices, CI/PL, Aging & Audit ====================
let unifiedNotifsCache: any = { totalCount: 0, errorCount: 0, warningCount: 0, infoCount: 0, categoryCounts: {}, notifications: [] };
let notifCategoryFilter = 'ALL';
let customerPricesCache: any[] = [];

function syncBellBadges(): void {
  const list: any[] = unifiedNotifsCache?.notifications || [];
  const unread = list.filter((n, idx) => !headerNotifReadIds.has(String(n.id || n.docCode || idx))).length;
  const txt = unread > 99 ? '99+' : String(unread);
  [document.getElementById('hdr-bell-count'), document.getElementById('mobile-bell-count')].forEach((el) => {
    if (!el) return;
    el.textContent = txt;
    el.classList.toggle('hidden', unread <= 0);
  });
}

async function loadUnifiedNotifications(): Promise<void> {
  try {
    const res = await apiGet<any>('/api/erp/notifications');
    unifiedNotifsCache = res;
    syncBellBadges();
    if (headerPopoverKind === 'notifications') {
      renderHeaderPopoverBody();
    }
  } catch {
    // non-fatal
  }
}

function openNotificationCenterDrawer(): void {
  void loadUnifiedNotifications().then(() => openKpiDrawer('NOTIF_CENTER'));
}

function setNotifCategoryFilter(cat: string): void {
  notifCategoryFilter = cat || 'ALL';
  const bodyEl = document.getElementById('drawer-body');
  if (bodyEl) renderNotificationCenterDrawer(bodyEl);
}

function renderNotificationCenterDrawer(bodyEl: HTMLElement): void {
  const allNotifs: any[] = unifiedNotifsCache?.notifications || [];
  const counts: Record<string, number> = unifiedNotifsCache?.categoryCounts || {};
  const cats: Array<{ key: string; label: string }> = [
    { key: 'ALL', label: `전체 (${allNotifs.length})` },
    { key: 'DATA_ALERT', label: `입력점검 (${counts.DATA_ALERT || 0})` },
    { key: 'WORKFLOW', label: `결재·병목 (${counts.WORKFLOW || 0})` },
    { key: 'INVENTORY', label: `재고·체화 (${counts.INVENTORY || 0})` },
    { key: 'SALES', label: `여신·연체 (${counts.SALES || 0})` },
    { key: 'QUALITY', label: `품질·계측 (${counts.QUALITY || 0})` },
    { key: 'AS', label: `AS·PM (${counts.AS || 0})` },
    { key: 'HR', label: `인사·근태 (${counts.HR || 0})` }
  ];
  const filtered =
    notifCategoryFilter === 'ALL'
      ? allNotifs.map((n, idx) => ({ n, idx }))
      : allNotifs.map((n, idx) => ({ n, idx })).filter(({ n }) => n.category === notifCategoryFilter);

  bodyEl.innerHTML = `<div class="space-y-3 text-xs">
    <div class="flex flex-wrap gap-1.5">
      ${cats
        .map(
          (c) =>
            `<button type="button" onclick="setNotifCategoryFilter('${c.key}')" class="${
              notifCategoryFilter === c.key ? 'btn-primary' : 'btn-secondary'
            } h-7 px-2.5 rounded-lg text-[11px]">${escHtml(c.label)}</button>`
        )
        .join('')}
    </div>
    ${
      filtered.length === 0
        ? `<div class="p-6 text-center rounded-xl bg-[var(--content)] border border-[var(--border)] text-[var(--muted-foreground)]">표시할 알림이 없습니다.</div>`
        : `<div class="space-y-2">${filtered
            .map(
              ({ n, idx }) => `<button type="button" onclick="jumpToUnifiedNotif(${idx})" class="w-full text-left p-3 rounded-xl bg-[var(--card)] border border-[var(--border)] hover:border-[var(--primary)] transition-colors space-y-1">
                <div class="flex items-center justify-between gap-2">
                  <span class="font-semibold">[${escHtml(n.categoryLabel)}] <span class="font-mono">${escHtml(n.docCode)}</span></span>
                  <span class="px-1.5 py-0.5 rounded text-[10px] font-semibold ${
                    n.severity === 'error'
                      ? 'bg-[var(--error)]/15 text-[var(--error)]'
                      : n.severity === 'warning'
                        ? 'bg-[var(--warning)]/15 text-[var(--warning)]'
                        : 'bg-[var(--primary)]/15 text-[var(--primary)]'
                  }">${escHtml(n.badge)}</span>
                </div>
                <div class="font-medium">${escHtml(n.title)}</div>
                <div class="text-[11px] text-[var(--muted-foreground)]">${escHtml(n.detail)}</div>
              </button>`
            )
            .join('')}</div>`
    }
  </div>`;
}

function jumpToUnifiedNotif(idx: number): void {
  const n = (unifiedNotifsCache?.notifications || [])[idx];
  if (!n?.action) return;
  const act = n.action;
  if (act.editKind) {
    closeKpiDrawer();
    if (canAccessTab(act.tab)) {
      switchTab(act.tab);
      if (act.tab === 'sales' && act.subTab) setSalesSubTab(act.subTab);
      else if (act.tab === 'purchasing' && act.subTab) setPurchSubTab(act.subTab);
      else if (act.tab === 'mdm' && act.subTab) setMdmSubTab(act.subTab);
      else if (act.tab === 'as' && act.subTab) setAsSubTab(act.subTab);
      else if (act.tab === 'workflow' && act.subTab) setWorkflowSubTab(act.subTab);
    }
    if (act.editKind === 'WF_BP') openWorkflowBlueprintInStudio(act.entityId);
    else openEditErpDocDrawer(act.editKind, act.entityId, act.focusField || '');
    return;
  }
  closeKpiDrawer();
  navigateToErpDeepLink({
    label: n.title || n.docCode,
    subtitle: n.detail || '',
    badge: n.badge || '',
    badgeTone: n.severity || 'primary',
    tab: act.tab,
    subTab: act.subTab || '',
    entityId: act.entityId || ''
  });
}

async function loadCustomerPriceList(): Promise<void> {
  if (!hasPerm('sales_view')) return;
  try {
    const res = await apiGet<any>('/api/sales/customer-prices');
    customerPricesCache = res.prices || [];
    const partnerSel = document.getElementById('sal-cp-partner') as HTMLSelectElement | null;
    if (partnerSel && erpPickerCatalog.partners.length > 0) {
      const custs = erpPickerCatalog.partners.filter((p) => p.partnerType === 'CUSTOMER' || p.partnerType === 'BOTH');
      if (custs.length > 0) {
        const prev = partnerSel.value;
        partnerSel.innerHTML = custs.map((p) => `<option value="${escHtml(p.partnerCode)}">${escHtml(p.name)} (${escHtml(p.partnerCode)})</option>`).join('');
        if (prev && custs.some((c) => c.partnerCode === prev)) partnerSel.value = prev;
      }
    }
    const tbody = document.getElementById('sal-cp-tbody');
    if (!tbody) return;
    const canEdit = hasPerm('sales_edit');
    tbody.innerHTML =
      customerPricesCache.length === 0
        ? `<tr><td colspan="6" class="py-6 text-center text-[var(--muted-foreground)]">등록된 고객사 계약단가가 없습니다.</td></tr>`
        : customerPricesCache
            .map(
              (cp) => `<tr class="hover:bg-[var(--content)]/50">
                <td class="py-2.5 px-3"><div class="font-medium">${escHtml(cp.partnerName)}</div><div class="font-mono text-[11px] text-[var(--muted-foreground)]">${escHtml(cp.partnerCode)}</div></td>
                <td class="py-2.5 px-3"><div class="font-medium">${escHtml(cp.itemName)}</div><div class="font-mono text-[11px] text-[var(--muted-foreground)]">${escHtml(cp.itemCode)}</div></td>
                <td class="py-2.5 px-3 text-right tabular-nums font-semibold">${Number(cp.unitPrice || 0).toLocaleString('ko-KR')} ${escHtml(cp.currency)}</td>
                <td class="py-2.5 px-3 text-right tabular-nums">${cp.minQty} EA · ${cp.discountPct}%</td>
                <td class="py-2.5 px-3 text-[11px] text-[var(--muted-foreground)]">${escHtml(cp.validFrom)} ~ ${escHtml(cp.validUntil)}</td>
                <td class="py-2.5 px-3 text-right">${canEdit ? `<button type="button" onclick="deleteCustomerPrice('${escHtml(cp.id)}')" class="btn-secondary h-7 px-2 rounded text-[var(--error)]">삭제</button>` : '-'}</td>
              </tr>`
            )
            .join('');
  } catch {
    // non-fatal
  }
}

async function submitCustomerPrice(): Promise<void> {
  const partnerCode = (document.getElementById('sal-cp-partner') as HTMLSelectElement | null)?.value || '';
  const itemCode = (document.getElementById('sal-cp-item') as HTMLInputElement | null)?.value.trim().toUpperCase() || '';
  const unitPrice = Number((document.getElementById('sal-cp-price') as HTMLInputElement | null)?.value || 0);
  const currency = (document.getElementById('sal-cp-currency') as HTMLSelectElement | null)?.value || 'KRW';
  const discountPct = Number((document.getElementById('sal-cp-discount') as HTMLInputElement | null)?.value || 0);
  const validUntil = (document.getElementById('sal-cp-until') as HTMLInputElement | null)?.value || '2027-12-31';
  try {
    await apiPost('/api/sales/customer-prices', { partnerCode, itemCode, unitPrice, currency, minQty: 1, discountPct, validUntil });
    await loadCustomerPriceList();
    showToast(`${partnerCode} / ${itemCode} 고객 계약단가 저장 완료`);
  } catch (err: any) {
    showToast(err?.message || '계약단가 저장 실패');
  }
}

async function deleteCustomerPrice(priceId: string): Promise<void> {
  try {
    await apiDelete(`/api/sales/customer-prices/${encodeURIComponent(priceId)}`);
    await loadCustomerPriceList();
    showToast('고객 계약단가를 삭제했습니다');
  } catch (err: any) {
    showToast(err?.message || '계약단가 삭제 실패');
  }
}

async function printExportDocById(kind: 'CI' | 'PL', soId: string): Promise<void> {
  try {
    const doc = await apiGet<any>(`/api/sales/orders/${encodeURIComponent(soId)}/export-doc`);
    printOfficialErpDocument(kind, doc, companyProfile);
  } catch (err: any) {
    showToast(err?.message || '수출 서류 출력 실패');
  }
}

async function loadInventoryAging(): Promise<void> {
  if (!hasPerm('inv_view')) return;
  const threshold = Number((document.getElementById('inv-aging-threshold') as HTMLSelectElement | null)?.value || 90);
  try {
    const res = await apiGet<any>(`/api/inventory/aging?thresholdDays=${threshold}`);
    const k = res.kpis || {};
    document.getElementById('inv-aging-total')!.textContent = fmt(k.totalValuationKrw || 0);
    document.getElementById('inv-aging-dead')!.textContent = fmt(k.deadStockValueKrw || 0);
    document.getElementById('inv-aging-ratio')!.textContent = `${k.deadStockRatioPct || 0}%`;
    document.getElementById('inv-aging-180')!.textContent = fmt(k.obsolete180ValueKrw || 0);

    const bBox = document.getElementById('inv-aging-buckets');
    if (bBox) {
      bBox.innerHTML = (res.buckets || [])
        .map(
          (b: any) => `<div class="p-3 rounded-lg bg-[var(--content)] border border-[var(--border)]">
            <div class="text-[11px] text-[var(--muted-foreground)]">${escHtml(b.label)}</div>
            <div class="text-sm font-semibold tabular-nums mt-1">${fmt(b.valueKrw || 0)}</div>
            <div class="text-[11px] text-[var(--muted-foreground)]">${b.lotCount || 0}개 Lot</div>
          </div>`
        )
        .join('');
    }
    const tbody = document.getElementById('inv-aging-tbody');
    if (tbody) {
      const lots: any[] = res.lots || [];
      tbody.innerHTML =
        lots.length === 0
          ? `<tr><td colspan="6" class="py-6 text-center text-[var(--muted-foreground)]">재고 Lot 데이터가 없습니다.</td></tr>`
          : lots
              .map(
                (l) => `<tr class="hover:bg-[var(--content)]/50">
                  <td class="py-2.5 px-3"><div class="font-mono font-semibold">${escHtml(l.lotNo)}</div><div class="text-[11px] text-[var(--muted-foreground)]">${escHtml(l.warehouseCode)}</div></td>
                  <td class="py-2.5 px-3"><div class="font-medium">${escHtml(l.itemName)}</div><div class="font-mono text-[11px] text-[var(--muted-foreground)]">${escHtml(l.itemCode)}</div></td>
                  <td class="py-2.5 px-3 text-right tabular-nums">${l.qtyOnHand} ${escHtml(l.uom)}</td>
                  <td class="py-2.5 px-3 text-right tabular-nums font-semibold">${fmt(l.stockValueKrw)}</td>
                  <td class="py-2.5 px-3 tabular-nums">${escHtml(l.lastMoveDate)} (<strong>${l.idleDays}일</strong> 경과)</td>
                  <td class="py-2.5 px-3"><span class="px-2 py-0.5 rounded text-[11px] font-semibold ${
                    l.status === 'OBSOLETE'
                      ? 'bg-[var(--error)]/15 text-[var(--error)]'
                      : l.status === 'SLOW_MOVING'
                        ? 'bg-[var(--warning)]/15 text-[var(--warning)]'
                        : 'bg-[var(--success)]/15 text-[var(--success)]'
                  }">${escHtml(l.status)}</span></td>
                </tr>`
              )
              .join('');
    }
  } catch (err: any) {
    showToast(err?.message || '장기체화 재고 분석 실패');
  }
}

async function loadAuditLogs(): Promise<void> {
  const tbody = document.getElementById('mdm-audit-tbody');
  if (!tbody) return;
  const mod = (document.getElementById('audit-filter-module') as HTMLSelectElement | null)?.value || '';
  const q = (document.getElementById('audit-filter-q') as HTMLInputElement | null)?.value.trim() || '';
  try {
    const res = await apiGet<any>(`/api/erp/audit-logs?module=${encodeURIComponent(mod)}&q=${encodeURIComponent(q)}&limit=100`);
    const logs: any[] = res.logs || [];
    tbody.innerHTML =
      logs.length === 0
        ? `<tr><td colspan="5" class="py-6 text-center text-[var(--muted-foreground)]">감사로그 내역이 없습니다.</td></tr>`
        : logs
            .map(
              (lg) => `<tr class="hover:bg-[var(--content)]/50">
                <td class="py-2 px-3 font-mono text-[11px] whitespace-nowrap">${escHtml(String(lg.createdAt || '').slice(0, 19).replace('T', ' '))}</td>
                <td class="py-2 px-3 whitespace-nowrap"><div class="font-medium">${escHtml(lg.actorName || '-')}</div><div class="text-[11px] text-[var(--muted-foreground)]">${escHtml(lg.actorEmail)}</div></td>
                <td class="py-2 px-3 whitespace-nowrap"><span class="px-1.5 py-0.5 rounded bg-[var(--content)] border border-[var(--border)] font-mono text-[11px]">${escHtml(lg.module)} · ${escHtml(lg.action)}</span></td>
                <td class="py-2 px-3 font-mono text-[11px] whitespace-nowrap">${escHtml(lg.entityId || '-')}</td>
                <td class="py-2 px-3">${escHtml(lg.summary)}</td>
              </tr>`
            )
            .join('');
  } catch (err: any) {
    tbody.innerHTML = `<tr><td colspan="5" class="py-6 text-center text-[var(--error)]">${escHtml(err?.message || '관리자 전용 감사로그입니다.')}</td></tr>`;
  }
}

function syncViewportHeight(): void {
  const vh = Math.floor(window.visualViewport?.height || window.innerHeight || 0);
  if (vh > 0) {
    document.documentElement.style.setProperty('--app-dvh', `${vh}px`);
  }
}

function initHorizontalDragScroll(el: HTMLElement | null): void {
  if (!el || el.dataset.dragScrollBound === '1') return;
  el.dataset.dragScrollBound = '1';

  let isPointerDown = false;
  let activePointerId: number | null = null;
  let startX = 0;
  let startScrollLeft = 0;
  let didDrag = false;
  let touchStartX = 0;

  el.addEventListener(
    'touchstart',
    (e: TouchEvent) => {
      if (e.touches.length === 1) {
        touchStartX = e.touches[0].clientX;
        didDrag = false;
      }
    },
    { passive: true }
  );

  el.addEventListener(
    'touchmove',
    (e: TouchEvent) => {
      if (e.touches.length === 1 && Math.abs(e.touches[0].clientX - touchStartX) > 6) {
        didDrag = true;
      }
    },
    { passive: true }
  );

  el.addEventListener('touchend', () => {
    if (didDrag) {
      setTimeout(() => {
        didDrag = false;
      }, 80);
    }
  });

  el.addEventListener('pointerdown', (e: PointerEvent) => {
    if (e.pointerType === 'touch' || e.button !== 0) return;
    isPointerDown = true;
    activePointerId = e.pointerId;
    startX = e.clientX;
    startScrollLeft = el.scrollLeft;
    didDrag = false;
  });

  window.addEventListener('pointermove', (e: PointerEvent) => {
    if (!isPointerDown || e.pointerId !== activePointerId) return;
    const dx = e.clientX - startX;
    if (!didDrag && Math.abs(dx) > 5) {
      didDrag = true;
      el.classList.remove('cursor-grab');
      el.classList.add('cursor-grabbing');
    }
    if (didDrag) {
      e.preventDefault();
      el.scrollLeft = startScrollLeft - dx;
    }
  });

  const endMouseDrag = (e: PointerEvent) => {
    if (!isPointerDown || e.pointerId !== activePointerId) return;
    isPointerDown = false;
    activePointerId = null;
    el.classList.remove('cursor-grabbing');
    el.classList.add('cursor-grab');
    if (didDrag) {
      setTimeout(() => {
        didDrag = false;
      }, 80);
    }
  };
  window.addEventListener('pointerup', endMouseDrag);
  window.addEventListener('pointercancel', endMouseDrag);

  el.addEventListener(
    'click',
    (e: MouseEvent) => {
      if (didDrag) {
        e.preventDefault();
        e.stopPropagation();
      }
    },
    true
  );

  el.addEventListener(
    'wheel',
    (e: WheelEvent) => {
      if (el.scrollWidth > el.clientWidth && Math.abs(e.deltaY) > Math.abs(e.deltaX)) {
        e.preventDefault();
        el.scrollLeft += e.deltaY;
      }
    },
    { passive: false }
  );
}

window.addEventListener('DOMContentLoaded', async () => {
  initThemeSystem(() => syncThemeToggleButtons());
  syncThemeToggleButtons();
  syncViewportHeight();
  window.addEventListener('resize', syncViewportHeight);
  window.addEventListener('orientationchange', () => setTimeout(syncViewportHeight, 120));
  window.visualViewport?.addEventListener('resize', syncViewportHeight);
  hydrateIcons();
  initJeolseAiResize();
  initTouchDragDrop();
  initMainSidebarResizer();
  initAiSidebarResizer();
  initJeolseAiComposerEvents();
  initHorizontalDragScroll(document.getElementById('ai-quick-chips'));
  getCommandPalette();
  initLampLogin({
    onSuccess: async () => {
      await loadAuthenticatedApp();
      showToast('로그인되었습니다');
    },
    onToast: showToast
  });

  const urlParams = new URLSearchParams(window.location.search);
  const forceLogin = urlParams.get('login') === '1';
  if (forceLogin) {
    urlParams.delete('login');
    const cleanQuery = urlParams.toString();
    window.history.replaceState({}, '', window.location.pathname + (cleanQuery ? '?' + cleanQuery : ''));
    await apiPost('/api/auth/logout').catch(() => {});
    currentUser = null;
    renderAuthState();
    return;
  }

  try {
    const me = await apiGet<{ authenticated: boolean; user: any }>('/api/auth/me');
    if (me.authenticated && me.user) {
      await loadAuthenticatedApp();
      return;
    }
  } catch {
    // Fall through to Lamp Login
  }
  currentUser = null;
  renderAuthState();
});
