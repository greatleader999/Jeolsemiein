/**
 * Sprint 5-1: TechMentor-aligned Header Popovers (Theme Picker, Contextual Menu Help, Bell Notifications)
 */

export type ThemePreference = 'dark' | 'light' | 'system';
export type ColorScheme = 'default' | 'blue' | 'brown' | 'forest';

const THEME_PREF_KEY = 'jeolse.theme.pref';
const THEME_COLOR_KEY = 'jeolse.theme.color';

export const THEME_MODE_OPTIONS: Array<{ value: ThemePreference; label: string }> = [
  { value: 'dark', label: '다크 모드' },
  { value: 'light', label: '라이트 모드' },
  { value: 'system', label: '시스템 모드' }
];

export const COLOR_SCHEME_OPTIONS: Array<{
  value: ColorScheme;
  label: string;
  darkBg: string;
  darkCard: string;
  darkAccent: string;
  lightBg: string;
  lightCard: string;
  lightAccent: string;
}> = [
  {
    value: 'default',
    label: '기본 (틸)',
    darkBg: '#0b1120',
    darkCard: '#1e293b',
    darkAccent: '#14b8a6',
    lightBg: '#f8fafc',
    lightCard: '#e2e8f0',
    lightAccent: '#0f766e'
  },
  {
    value: 'blue',
    label: '블루',
    darkBg: '#081224',
    darkCard: '#162542',
    darkAccent: '#38bdf8',
    lightBg: '#f4f7fc',
    lightCard: '#dce5f4',
    lightAccent: '#1d4ed8'
  },
  {
    value: 'brown',
    label: '브라운',
    darkBg: '#14110f',
    darkCard: '#29221e',
    darkAccent: '#d99b4e',
    lightBg: '#faf7f4',
    lightCard: '#ede3d8',
    lightAccent: '#b45309'
  },
  {
    value: 'forest',
    label: '포레스트',
    darkBg: '#09130e',
    darkCard: '#172b21',
    darkAccent: '#34d399',
    lightBg: '#f3f9f5',
    lightCard: '#d8ebdf',
    lightAccent: '#15803d'
  }
];

function readThemeStorage(key: string): string | null {
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
}

function writeThemeStorage(key: string, val: string): void {
  try {
    window.localStorage.setItem(key, val);
  } catch {
    // Non-fatal in private browsing
  }
}

export function getThemePreference(): ThemePreference {
  const raw = readThemeStorage(THEME_PREF_KEY);
  return raw === 'light' || raw === 'system' ? raw : 'dark';
}

export function getColorScheme(): ColorScheme {
  const raw = readThemeStorage(THEME_COLOR_KEY);
  return raw === 'blue' || raw === 'brown' || raw === 'forest' ? raw : 'default';
}

export function getResolvedTheme(): 'dark' | 'light' {
  const pref = getThemePreference();
  if (pref === 'system') {
    return typeof window !== 'undefined' && window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
  }
  return pref;
}

export function applyThemeAttributes(): { pref: ThemePreference; resolved: 'dark' | 'light'; color: ColorScheme } {
  const pref = getThemePreference();
  const resolved = getResolvedTheme();
  const color = getColorScheme();
  document.documentElement.dataset.theme = resolved;
  document.documentElement.dataset.themePreference = pref;
  document.documentElement.dataset.colorScheme = color;
  document.documentElement.style.colorScheme = resolved;
  return { pref, resolved, color };
}

export function setThemePreference(pref: ThemePreference): void {
  writeThemeStorage(THEME_PREF_KEY, pref);
  applyThemeAttributes();
}

export function setColorScheme(color: ColorScheme): void {
  writeThemeStorage(THEME_COLOR_KEY, color);
  applyThemeAttributes();
}

export function initThemeSystem(onUpdate?: () => void): void {
  applyThemeAttributes();
  if (typeof window !== 'undefined' && window.matchMedia) {
    const mq = window.matchMedia('(prefers-color-scheme: dark)');
    mq.addEventListener('change', () => {
      if (getThemePreference() === 'system') {
        applyThemeAttributes();
        onUpdate?.();
      }
    });
  }
}

export function buildThemePopoverHtml(): string {
  const pref = getThemePreference();
  const resolved = getResolvedTheme();
  const activeColor = getColorScheme();
  const isDark = resolved === 'dark';

  const modeRadios = THEME_MODE_OPTIONS.map((opt) => {
    const checked = pref === opt.value;
    return `<label class="inline-flex items-center gap-1.5 cursor-pointer text-xs select-none">
      <input type="radio" name="jeolse-theme-mode" value="${opt.value}" ${checked ? 'checked' : ''} onchange="selectThemeMode('${opt.value}')" class="accent-[var(--primary)] cursor-pointer" />
      <span class="${checked ? 'font-semibold text-[var(--foreground)]' : 'text-[var(--muted-foreground)]'}">${opt.label}</span>
    </label>`;
  }).join('');

  const paletteCards = COLOR_SCHEME_OPTIONS.map((opt) => {
    const selected = activeColor === opt.value;
    const bg = isDark ? opt.darkBg : opt.lightBg;
    const card = isDark ? opt.darkCard : opt.lightCard;
    const acc = isDark ? opt.darkAccent : opt.lightAccent;
    const fg = isDark ? '#e2e8f0' : '#0f172a';
    return `<button type="button" onclick="selectThemeColor('${opt.value}')" data-selected="${selected ? 'true' : 'false'}" class="tm-theme-card text-left focus-ring">
      <span class="tm-theme-preview" style="background:${bg}; color:${fg};">
        <span class="tm-theme-preview__side" style="background:${card};"></span>
        <span class="tm-theme-preview__main">
          <span class="tm-theme-preview__line"></span>
          <span class="tm-theme-preview__pill" style="background:${acc};"></span>
        </span>
      </span>
      <span class="flex items-center justify-between text-xs font-medium">
        <span>${opt.label}</span>
        ${selected ? '<span class="text-[var(--primary)] font-bold">✓</span>' : ''}
      </span>
    </button>`;
  }).join('');

  return `<div class="p-4 space-y-4 text-xs">
    <div class="flex items-center justify-between">
      <strong class="text-sm font-semibold">테마 선택</strong>
      <button type="button" onclick="closeHeaderPopover()" class="btn-icon w-7 h-7" aria-label="테마 선택 닫기">✕</button>
    </div>
    <div class="space-y-2">
      <div class="text-[11px] font-semibold text-[var(--muted-foreground)]">화면 모드</div>
      <div class="flex flex-wrap items-center gap-3">${modeRadios}</div>
    </div>
    <div class="space-y-2">
      <div class="text-[11px] font-semibold text-[var(--muted-foreground)]">색상</div>
      <div class="grid grid-cols-2 gap-2">${paletteCards}</div>
    </div>
    <p class="text-[11px] text-[var(--muted-foreground)] leading-relaxed pt-1 border-t border-[var(--card-border)]">
      모드를 바꿔도 선택한 색상은 유지됩니다. 시스템 모드는 기기 설정을 따릅니다.
    </p>
  </div>`;
}

export interface MenuHelpEntry {
  tabId: string;
  title: string;
  subtitle: string;
  summary: string;
  steps: string[];
  tip: string;
  aiPrompt: string;
}

export const MENU_HELP_CATALOG: MenuHelpEntry[] = [
  {
    tabId: 'dashboard',
    title: '경영 대시보드',
    subtitle: '실시간 손익 · 세무조정 · 재무보고서 · 전사 현황',
    summary: '기간별 매출·영업이익·부가세·세후 순이익과 K-GAAP/IFRS 5종 재무제표를 별도·연결 기준으로 한눈에 확인합니다.',
    steps: [
      '상단 필터에서 연도·월/분기/반기/기말 및 항목 분류를 선택하세요.',
      'KPI 카드나 한도 점검 항목을 클릭하면 우측 슬라이딩 창에 상세 내역이 열립니다.',
      '법인·연결관리 버튼으로 종속기업 등록 및 연결 재무제표를 조회할 수 있습니다.'
    ],
    tip: '설정 > 화면 게이지에서 원하는 계기판(최대 9종)을 켜고 끌 수 있습니다.',
    aiPrompt: '오늘 전사 현황 브리핑과 가장 시급한 리스크 정리해줘'
  },
  {
    tabId: 'ledger',
    title: '매입 · 매출 · 비용',
    subtitle: '은행·카드·홈택스 일괄 입력 및 AI 자동 분류',
    summary: '개별 전표 입력부터 은행 거래내역·법인카드·홈택스 전자세금계산서 CSV/XLS/XLSX 일괄 업로드까지 처리합니다.',
    steps: [
      'CSV·엑셀 자료 입력 버튼으로 금융/홈택스 파일을 올리면 계정과 공제여부가 자동 판정됩니다.',
      '자동 분류 버튼으로 미분류 전표를 일괄 분류한 뒤 ✓ 버튼으로 확정하세요.',
      '전자세금계산서 발행·대량이체 버튼으로 수동·연계 발행도 병행할 수 있습니다.'
    ],
    tip: '불공제·검토 필요 필터로 가산세 위험 전표만 빠르게 걸러낼 수 있습니다.',
    aiPrompt: '원장에서 검토가 필요한 미확정 전표와 불공제 내역 정리해줘'
  },
  {
    tabId: 'payroll',
    title: '급여 · 보너스',
    subtitle: '월별 인원변동 · 비과세 · 상여 시뮬레이션',
    summary: '임직원의 월별 입·퇴사 일할계산, 비과세 수당, 보너스 조건에 따른 4대보험·법인세 절감 효과를 계산합니다.',
    steps: [
      '임직원 행을 클릭하면 월 급여·식대/차량 비과세·개별 보너스를 수정할 수 있습니다.',
      '보너스 슬라이더와 배분 기준(비례/균등/직원만/개인별)으로 절세 구간을 시뮬레이션하세요.',
      '당월 또는 연간 결산 반영 버튼을 누르면 원장과 대시보드에 즉시 반영됩니다.'
    ],
    tip: '대표이사는 고용보험·산재보험 제외 규칙이 자동 적용됩니다.',
    aiPrompt: '당월 급여 총액과 최적 보너스 지급 구간 분석해줘'
  },
  {
    tabId: 'taxrates',
    title: '세율 · 4대보험',
    subtitle: '적용 세율 관리 및 법령 개정 초안 승인',
    summary: '법인세·부가세·4대보험 요율을 관리하고 법령 개정 초안을 검토·승인합니다.',
    steps: [
      '상단 승인 대기 초안 카드에서 개정 요율과 근거를 확인하세요.',
      '승인 버튼을 누르면 즉시 급여·세무 계산 엔진에 새 요율이 적용됩니다.',
      '카테고리 필터로 4대보험·법인세·부가세 기준만 모아볼 수 있습니다.'
    ],
    tip: '사이바 하단 "세율 승인 대기" 배지에서도 바로 이동할 수 있습니다.',
    aiPrompt: '적용 중인 세율과 4대보험 개정 초안 보여줘'
  },
  {
    tabId: 'grants',
    title: '지원사업',
    subtitle: '기업 맞춤형 정부·지자체 공고 AI 2차 검증',
    summary: '본사·연구소·공장 소재지, 업종, 주력제품, 인증 정보를 기반으로 R&D·창업·고용·세제혜택 공고를 매칭합니다.',
    steps: [
      '공고 동기화 버튼으로 최신 표준 공고와 기업 조건을 대조하세요.',
      '카드를 클릭해 절세AI 2차 적합도 검증 근거와 신청 요건을 확인하세요.',
      '상단 "반영"을 선택하면 지원사업 예상 수혜금액이 대시보드 가결산에 반영됩니다.'
    ],
    tip: '설정 > 기업 기본 정보에 연구소·공장 지역과 주요 생산품을 입력하면 정확도가 올라갑니다.',
    aiPrompt: '신청 가능한 최신 지원사업 알려줘'
  },
  {
    tabId: 'workflow',
    title: '워크플로우',
    subtitle: '진행현황 · 병목 레이더 · DAG 편집기',
    summary: '전자결재·PLM ECO·여신·창고이동 승인을 그래픽 DAG와 병목 레이더로 추적하고 드래그앤드롭으로 설계합니다.',
    steps: [
      '전사 진행 병목 레이더에서 지연 단계(SLA 초과)와 부서별 현황을 확인하세요.',
      '내 할 일 탭에서 검토·승인·반려(회송)를 1클릭으로 처리할 수 있습니다.',
      'Workflow 편집기에서 노드를 드래그·연결하고 담당자와 조건을 설정한 뒤 게시하세요.'
    ],
    tip: '사이드바와 대시보드 현황판에서 병목 건수가 빨간 점으로 실시간 깜박입니다.',
    aiPrompt: '현재 워크플로우 병목 발생 위치와 지연 현황 알려줘'
  },
  {
    tabId: 'sales',
    title: '영업 · 수주',
    subtitle: '견적 · 수주 · 여신검증 · 출하 · 매출확정(AR)',
    summary: '견적부터 수주(파일 일괄입력 포함), 가용재고(ATP) 확인, 출하, 매출전표 전기, 수금(AR)까지 관리합니다.',
    steps: [
      '신규 수주서 등록 또는 수주 파일 일괄 입력으로 엑셀/CSV/워드/한글 발주서를 올리세요.',
      '거래처 여신 초과 시 SAL-01 워크플로우가 자동 기안됩니다.',
      '출하 → 매출확정 → 수금 순서로 처리하면 회계 원장과 자동 연결됩니다.'
    ],
    tip: '수주 행의 [흐름] 버튼으로 견적→작업지시→출하→수금 전체 연결을 확인할 수 있습니다.',
    aiPrompt: '미수금 연체 현황과 주요 고객사 수주 잔고 알려줘'
  },
  {
    tabId: 'engineering',
    title: '설계 · BOM',
    subtitle: 'E-BOM · M-BOM/S-BOM 파생 · ECR/ECO · TechMentor PLM',
    summary: 'E-BOM 불변성을 유지하며 제조(M-BOM)·서비스(S-BOM) 뷰를 파생하고, 설계변경(ECO)과 TechMentor PLM을 양방향 연계합니다.',
    steps: [
      'E-BOM을 선택한 뒤 M-BOM 또는 S-BOM 파생 버튼으로 현장용 BOM을 만드세요.',
      '설계 변경 시 변경 영향(Impact) 분석 후 ECO를 등록하고 릴리즈하세요.',
      '상단 PLM Outbox 일괄 전송으로 TechMentor 연계 이벤트를 동기화할 수 있습니다.'
    ],
    tip: '상위 E-BOM이 ECO로 개정되면 파생 BOM과 미완료 작업지시에 갱신 필요 알림이 자동 표시됩니다.',
    aiPrompt: '현재 진행 중인 ECO 설계변경과 영향 품목 정리해줘'
  },
  {
    tabId: 'production',
    title: '생산 · MES',
    subtitle: '작업지시 · 다단계 MRP 페깅 · POP 현장 터미널',
    summary: '수주 수요 기반 다단계 MRP 순소요 폭발부터 작업지시(WO), 공정 POP 스캔 실적 보고, 외주·완료 입고까지 관리합니다.',
    steps: [
      '다단계 MRP 페깅 탭에서 수주→반제품→원자재 부족분을 계산하고 일괄 WO/PR을 생성하세요.',
      '작업지시 발행 후 자재 불출 → POP 현장 터미널에서 바코드 스캔·공정 착수/완료를 입력하세요.',
      '생산 완료 처리 시 완제품 재고와 원가 차이(표준 vs 실적)가 자동 정산됩니다.'
    ],
    tip: 'QR/바코드 라벨 출력 기능으로 현장에서 바로 스캔할 수 있습니다.',
    aiPrompt: '현재 진행 중인 작업지시 현황과 원자재 부족 품목 알려줘'
  },
  {
    tabId: 'purchasing',
    title: '구매',
    subtitle: '구매요청(PR) · 발주(PO) · 3-Way 매칭 · 매입반품',
    summary: '안전재고·MRP 기반 구매요청을 발주서(PO)로 전환하고, 입고 대비 송장 3-Way 매칭 및 외상매입(AP)을 관리합니다.',
    steps: [
      'DDMRP·MRP에서 생성된 구매요청(PR)을 선택해 발주서(PO)로 전환하세요.',
      '물품 도착 시 입고 처리 후 공급사 단가·수량을 검증하는 3-Way 매칭을 실행하세요.',
      '외주 가공이나 불량 반품 시 매입반품/외주 탭에서 정산할 수 있습니다.'
    ],
    tip: '외화 발주는 환율과 함께 원화 환산 금액이 자동 계산됩니다.',
    aiPrompt: '미발주 구매요청(PR)과 3-Way 매칭 대기 건 알려줘'
  },
  {
    tabId: 'inventory',
    title: '자재 · 재고',
    subtitle: '다중 창고 · 이동평균 원가 · 로케이션/바코드 WMS',
    summary: '창고별 Lot/Bin 재고, DDMRP 경보, 창고 간 승인이동(INV-02), Code 128B 바코드 스캔, 실사·CSV 일괄입력을 제공합니다.',
    steps: [
      '품목별 안전재고 대비 DDMRP 상태(RED/YELLOW)를 확인하고 PR을 자동 생성하세요.',
      '창고이동·WMS바코드 탭에서 로케이션(Bin) 관리와 스캔 입고/출고/이동을 실행하세요.',
      '대규모 초기 재고나 실사 반영은 CSV·XLSX 일괄 업로드로 한 번에 처리할 수 있습니다.'
    ],
    tip: '격리창고(WH-QUAR) 재고는 가용재고(ATP)와 일반 출고에서 자동 제외됩니다.',
    aiPrompt: '안전재고 미달 품목과 장기 체화 재고 현황 알려줘'
  },
  {
    tabId: 'quality',
    title: '품질 · QM',
    subtitle: 'IQC/IPQC/OQC 검사 · NCR/CAPA · ECR 승격 · 계측기',
    summary: '수입·공정·출하 검사와 부적합(NCR), 시정조치(CAPA), 설계변경 요청(ECR) 승격, 계측기 교정 및 SPC 분석을 관리합니다.',
    steps: [
      '입고 Lot 또는 작업지시 건에 대해 품질검사를 등록하고 불량 시 NCR을 발행하세요.',
      '설계 원인이 있는 NCR은 1클릭으로 설계·BOM의 ECR로 승격할 수 있습니다.',
      '계측기 교정 만료일과 Xbar-R SPC 관리도 추이를 주기적으로 점검하세요.'
    ],
    tip: '검사 불합격 수량은 격리창고(WH-QUAR) 또는 폐기 수불과 연동됩니다.',
    aiPrompt: '미결 NCR과 교정기한 초과 계측기 내역 알려줘'
  },
  {
    tabId: 'as',
    title: 'AS · 서비스',
    subtitle: '납품 시리얼 · S-BOM 추적 · 유/무상 RMA · 정기점검',
    summary: '출하된 제품의 시리얼 자산(Installed Base), S-BOM 구성 이력, 무상/유상 수리 청구 및 정기점검(PM)을 추적합니다.',
    steps: [
      '시리얼 자산 등록 시 작업지시·M-BOM/S-BOM 계보가 자동 연결됩니다.',
      'RMA 접수 후 무상/유상 수리 판정 및 교체 부품·공임을 청구하세요.',
      '시리얼 생애주기 타임라인에서 생산→품질→출하→AS 전체 이력을 조회하세요.'
    ],
    tip: '유상 AS 청구 확정 시 매출 원장과 자동 연동됩니다.',
    aiPrompt: '정기점검 기한 초과 자산과 미결 RMA 현황 알려줘'
  },
  {
    tabId: 'mdm',
    title: '기준정보 · MDM',
    subtitle: '품목 · 거래처 · 환율 · 기간 잠금 · 감사로그',
    summary: '전사 공통 품목, 고객사/공급사, 환율, 회계·재고 마감 기간 잠금 및 관리자 감사로그를 관리합니다.',
    steps: [
      '신규 품목과 거래처 코드를 등록하세요(참조 중인 코드는 오삭제 방지를 위해 409 보호).',
      '월말·기말 결산 완료 후 기간 잠금(Period Lock)을 걸면 과거 소급 입력이 차단됩니다.',
      '품목명/거래처명을 수정하면 연결된 수주·발주·BOM·AS 데이터에 자동 동기화됩니다.'
    ],
    tip: '상단 통합검색(Ctrl+K)으로 등록된 모든 문서·품목·거래처를 0.1초 만에 찾을 수 있습니다.',
    aiPrompt: '최근 관리자 감사로그와 기간 잠금 상태 알려줘'
  },
  {
    tabId: 'settings',
    title: '설정',
    subtitle: '기업정보 · AI 모델 · 외부 금융/홈택스 · 계정 권한',
    summary: '기업 프로필·사업장 소재지, 절세AI API 키 및 폴백 모델, 대시보드 게이지, 외부 금융·홈택스 허브, 사용자 권한을 설정합니다.',
    steps: [
      '기업 기본 정보(업종·지역·주요제품)를 입력해 세무 계산과 지원사업 매칭을 최적화하세요.',
      'AI 공급자 API 키와 상세 모델명을 입력하고 [테스트]로 연결을 확인하세요.',
      '외부 금융·홈택스 연계 허브는 미설정 시 수동·CSV로 동작하며, 키 등록 시 자동 활성화됩니다.'
    ],
    tip: '외부 API 자격증명은 PBKDF2 + CTR + HMAC 방식으로 서버에 암호화 저장됩니다.',
    aiPrompt: '현재 시스템 연동 상태와 AI 설정 확인해줘'
  }
];

export function getMenuHelpEntry(tabId: string): MenuHelpEntry {
  return MENU_HELP_CATALOG.find((m) => m.tabId === tabId) || MENU_HELP_CATALOG[0];
}

export function buildHelpPopoverHtml(currentTab: string, escHtml: (v: unknown) => string): string {
  const cur = getMenuHelpEntry(currentTab);
  const others = MENU_HELP_CATALOG.filter((m) => m.tabId !== cur.tabId);
  return `<div class="p-3.5 space-y-3 text-xs">
    <div class="flex items-center justify-between pb-2 border-b border-[var(--card-border)]">
      <strong class="text-sm font-semibold">도움말 · 메뉴 가이드</strong>
      <button type="button" onclick="closeHeaderPopover()" class="btn-icon w-7 h-7" aria-label="도움말 닫기">✕</button>
    </div>

    <div class="p-3 rounded-xl bg-[var(--primary)]/10 border border-[var(--primary)]/35 space-y-2">
      <div class="flex items-center justify-between gap-2">
        <span class="px-1.5 py-0.5 rounded bg-[var(--primary)] text-[var(--primary-foreground)] text-[10px] font-bold">현재 메뉴</span>
        <button type="button" onclick="closeHeaderPopover(); toggleJeolseAi(true); askJeolseAi('${escHtml(cur.aiPrompt)}')" class="text-[11px] font-semibold text-[var(--primary)] hover:underline">절세AI에게 물어보기 →</button>
      </div>
      <div class="font-semibold text-sm">${escHtml(cur.title)} <span class="text-[11px] font-normal text-[var(--muted-foreground)]">· ${escHtml(cur.subtitle)}</span></div>
      <p class="text-[var(--muted-foreground)] leading-relaxed">${escHtml(cur.summary)}</p>
      <ul class="space-y-1 text-[11px] text-[var(--foreground)]/90 pl-1">
        ${cur.steps.map((s, idx) => `<li><strong>${idx + 1}.</strong> ${escHtml(s)}</li>`).join('')}
      </ul>
      <div class="pt-1 flex justify-end">
        <button type="button" onclick="openHelpGuideModal('${escHtml(cur.tabId)}')" class="btn-secondary h-7 px-2.5 rounded-lg text-[11px] font-medium">상세 설명 보기</button>
      </div>
    </div>

    <div class="space-y-1">
      <div class="text-[11px] font-semibold text-[var(--muted-foreground)] px-1 pb-0.5">전체 메뉴 간단 설명</div>
      <div class="max-h-56 overflow-y-auto ai-sessions-scroll space-y-1 pr-0.5">
        ${others
          .map(
            (m) => `<button type="button" onclick="openHelpGuideModal('${escHtml(m.tabId)}')" class="w-full text-left p-2 rounded-lg hover:bg-[var(--content)] transition-colors flex items-center justify-between gap-2">
              <div class="min-w-0">
                <div class="font-medium truncate">${escHtml(m.title)}</div>
                <div class="text-[11px] text-[var(--muted-foreground)] truncate">${escHtml(m.subtitle)}</div>
              </div>
              <span class="text-[var(--muted-foreground)] shrink-0">›</span>
            </button>`
          )
          .join('')}
      </div>
    </div>
  </div>`;
}

export function buildHelpDetailModalHtml(tabId: string, escHtml: (v: unknown) => string): string {
  const entry = getMenuHelpEntry(tabId);
  return `<div class="space-y-4 text-xs">
    <div class="space-y-1">
      <div class="text-base font-semibold">${escHtml(entry.title)}</div>
      <div class="text-[var(--muted-foreground)]">${escHtml(entry.subtitle)}</div>
    </div>
    <p class="p-3 rounded-xl bg-[var(--content)] border border-[var(--card-border)] leading-relaxed">${escHtml(entry.summary)}</p>
    <div class="space-y-2">
      <div class="font-semibold">빠른 사용 순서</div>
      <ol class="space-y-1.5 pl-1">
        ${entry.steps.map((s, idx) => `<li class="p-2 rounded-lg bg-[var(--card)] border border-[var(--border)]"><strong class="text-[var(--primary)]">Step ${idx + 1}.</strong> ${escHtml(s)}</li>`).join('')}
      </ol>
    </div>
    <div class="p-2.5 rounded-lg bg-[var(--warning)]/10 border border-[var(--warning)]/30 text-[11px] leading-relaxed">
      <strong>실무 팁:</strong> ${escHtml(entry.tip)}
    </div>
    <div class="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-[var(--card-border)]">
      <button type="button" onclick="closeHelpGuideModal(); switchTab('${escHtml(entry.tabId)}')" class="btn-secondary h-8 px-3 rounded-lg font-medium">이 메뉴로 이동</button>
      <button type="button" onclick="closeHelpGuideModal(); toggleJeolseAi(true); askJeolseAi('${escHtml(entry.aiPrompt)}')" class="btn-primary h-8 px-3 rounded-lg font-medium">절세AI로 관련 질문하기</button>
    </div>
  </div>`;
}

export function buildNotificationPopoverHtml(
  cache: any,
  readIds: Set<string>,
  activeCategory: string,
  escHtml: (v: unknown) => string
): string {
  const allNotifs: any[] = cache?.notifications || [];
  const totalCount = allNotifs.length;
  const unreadCount = allNotifs.filter((n) => !readIds.has(String(n.id || n.docCode || ''))).length;
  const counts: Record<string, number> = cache?.categoryCounts || {};
  const cats = [
    { key: 'ALL', label: `전체 ${totalCount}` },
    { key: 'DATA_ALERT', label: `점검 ${counts.DATA_ALERT || 0}` },
    { key: 'WORKFLOW', label: `병목 ${counts.WORKFLOW || 0}` },
    { key: 'INVENTORY', label: `재고 ${counts.INVENTORY || 0}` },
    { key: 'SALES', label: `여신 ${counts.SALES || 0}` },
    { key: 'QUALITY', label: `품질 ${counts.QUALITY || 0}` },
    { key: 'AS', label: `AS ${counts.AS || 0}` }
  ];
  const filtered =
    activeCategory === 'ALL'
      ? allNotifs.map((n, idx) => ({ n, idx }))
      : allNotifs.map((n, idx) => ({ n, idx })).filter(({ n }) => n.category === activeCategory);

  return `<div class="p-3.5 space-y-2.5 text-xs">
    <div class="flex items-center justify-between gap-2 pb-2 border-b border-[var(--card-border)]">
      <div class="flex items-center gap-2">
        <strong class="text-sm font-semibold">알림</strong>
        <span class="px-1.5 py-0.5 rounded bg-[var(--content)] border border-[var(--card-border)] text-[10px] tabular-nums font-semibold">${totalCount}</span>
        <span class="text-[11px] font-medium ${unreadCount > 0 ? 'text-[var(--warning)]' : 'text-[var(--success)]'}">${
          unreadCount > 0 ? `${unreadCount}개 안읽음` : '모두 읽음'
        }</span>
      </div>
      <button type="button" onclick="closeHeaderPopover()" class="btn-icon w-7 h-7" aria-label="알림 닫기">✕</button>
    </div>

    <div class="flex items-center gap-1 overflow-x-auto no-scrollbar pb-0.5">
      ${cats
        .map(
          (c) =>
            `<button type="button" onclick="setHeaderNotifFilter('${c.key}')" class="${
              activeCategory === c.key ? 'btn-primary' : 'btn-secondary'
            } h-6 px-2 rounded-md text-[10px] whitespace-nowrap shrink-0">${escHtml(c.label)}</button>`
        )
        .join('')}
    </div>

    ${
      filtered.length === 0
        ? `<div class="p-5 text-center rounded-xl bg-[var(--content)] border border-[var(--border)] text-[var(--muted-foreground)]">표시할 알림이 없습니다.</div>`
        : `<div class="max-h-72 overflow-y-auto ai-sessions-scroll space-y-1.5 pr-0.5">
            ${filtered
              .map(({ n, idx }) => {
                const nid = String(n.id || n.docCode || idx);
                const isRead = readIds.has(nid);
                const badgeCls =
                  n.severity === 'error'
                    ? 'bg-[var(--error)]/15 text-[var(--error)]'
                    : n.severity === 'warning'
                      ? 'bg-[var(--warning)]/15 text-[var(--warning)]'
                      : 'bg-[var(--primary)]/15 text-[var(--primary)]';
                return `<div role="button" tabindex="0" onclick="clickHeaderNotif(${idx}, '${escHtml(nid)}')" onkeydown="if(event.key==='Enter'){clickHeaderNotif(${idx}, '${escHtml(nid)}')}" class="w-full text-left p-2.5 rounded-xl border transition-colors space-y-1 cursor-pointer ${
                  isRead
                    ? 'bg-[var(--content)]/45 border-[var(--card-border)] opacity-75 hover:opacity-100'
                    : 'bg-[var(--card)] border-[var(--border)] hover:border-[var(--primary)]'
                }">
                  <div class="flex items-center justify-between gap-2">
                    <span class="font-semibold flex items-center gap-1.5 truncate">
                      ${!isRead ? `<span class="dash-status-dot" style="background:${n.severity === 'error' ? 'var(--error)' : 'var(--warning)'}"></span>` : ''}
                      <span class="truncate">[${escHtml(n.categoryLabel)}] <span class="font-mono">${escHtml(n.docCode)}</span></span>
                    </span>
                    <span class="flex items-center gap-1 shrink-0">
                      <span class="px-1.5 py-0.5 rounded text-[10px] font-semibold ${badgeCls}">${escHtml(n.badge)}</span>
                      <button type="button" onclick="event.stopPropagation(); dismissHeaderNotif('${escHtml(nid)}')" aria-label="이 알림 삭제" title="이 알림 삭제" class="w-5 h-5 rounded inline-flex items-center justify-center text-[var(--muted-foreground)] hover:text-[var(--error)] hover:bg-[var(--error)]/10">✕</button>
                    </span>
                  </div>
                  <div class="font-medium leading-snug">${escHtml(n.title)}</div>
                  <div class="text-[11px] text-[var(--muted-foreground)] truncate">${escHtml(n.detail)}</div>
                </div>`;
              })
              .join('')}
          </div>`
    }

    <div class="pt-2 border-t border-[var(--card-border)] flex items-center justify-between gap-2">
      <button type="button" onclick="markAllHeaderNotifsRead()" class="text-[11px] text-[var(--muted-foreground)] hover:text-[var(--foreground)] font-medium">모두 읽음 처리</button>
      <button type="button" onclick="closeHeaderPopover(); openNotificationCenterDrawer()" class="text-[11px] text-[var(--primary)] font-semibold hover:underline">전체 알림센터 열기 →</button>
    </div>
  </div>`;
}
