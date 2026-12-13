import { apiGet, apiPost } from '../api/client';

export interface LampLoginCallbacks {
  onSuccess: (user: any) => Promise<void>;
  onToast: (msg: string) => void;
}

export function initLampLogin(callbacks: LampLoginCallbacks): void {
  const stage = document.getElementById('logged-out-view');
  const cordBtn = document.getElementById('lamp-cord-trigger');
  const cordGroup = document.getElementById('lamp-cord-group');
  const bulbEl = document.getElementById('lamp-bulb-glow');
  const subtitleEl = document.getElementById('lamp-subtitle');
  const form = document.getElementById('lamp-login-form') as HTMLFormElement | null;
  const registerForm = document.getElementById('lamp-register-form') as HTMLFormElement | null;
  const googleBtn = document.getElementById('btn-google-signin');
  const toggleRegBtn = document.getElementById('btn-toggle-register');
  const backLoginBtn = document.getElementById('btn-back-login');
  const fillDemoBtn = document.getElementById('btn-fill-demo');

  let isLit = true;
  let googleEnabled = false;

  const syncLampVisual = () => {
    if (!stage) return;
    stage.setAttribute('data-lit', isLit ? 'true' : 'false');
    if (bulbEl) {
      bulbEl.setAttribute('fill', isLit ? '#FFE9A8' : '#4B4A47');
      bulbEl.setAttribute('fill-opacity', isLit ? '1' : '0.45');
    }
    if (subtitleEl) {
      subtitleEl.textContent = isLit
        ? '전등이 켜졌습니다 — 계속하려면 로그인하세요'
        : '전등 줄을 당기거나 클릭해 불을 켜세요';
    }
  };

  if (cordBtn) {
    cordBtn.addEventListener('click', () => {
      if (cordGroup) {
        cordGroup.classList.add('pulling');
        setTimeout(() => cordGroup.classList.remove('pulling'), 200);
      }
      isLit = !isLit;
      syncLampVisual();
    });
  }

  apiGet<{ enabled: boolean }>('/api/auth/google/status')
    .then((res) => {
      googleEnabled = Boolean(res?.enabled);
      const hint = document.getElementById('google-oauth-hint');
      if (hint) {
        hint.textContent = googleEnabled
          ? 'Google OAuth 연결됨 — 클릭 시 Google 계정 선택 창으로 이동합니다'
          : '사내 LAN 모드 — 환경설정(.env)에 Google Client ID 등록 시 OAuth 활성화';
      }
    })
    .catch(() => {});

  if (googleBtn) {
    googleBtn.addEventListener('click', () => {
      if (googleEnabled) {
        window.location.href = '/api/auth/google/start';
        return;
      }
      // Show clean guidance + switch to Gmail account registration/login smoothly
      if (form && registerForm) {
        form.classList.add('hidden');
        registerForm.classList.remove('hidden');
        const emailInp = document.getElementById('reg-email') as HTMLInputElement | null;
        if (emailInp) {
          emailInp.placeholder = 'myname@gmail.com (개인 Gmail 바로 등록)';
          emailInp.focus();
        }
      }
      callbacks.onToast('사내/로컬 모드: 개인 @gmail.com을 등록하거나 Google OAuth Client ID를 .env에 설정하세요.');
    });
  }

  if (toggleRegBtn && form && registerForm) {
    toggleRegBtn.addEventListener('click', () => {
      form.classList.add('hidden');
      registerForm.classList.remove('hidden');
    });
  }

  if (backLoginBtn && form && registerForm) {
    backLoginBtn.addEventListener('click', () => {
      registerForm.classList.add('hidden');
      form.classList.remove('hidden');
    });
  }

  if (fillDemoBtn) {
    fillDemoBtn.addEventListener('click', () => {
      const emailEl = document.getElementById('login-email') as HTMLInputElement | null;
      const pwEl = document.getElementById('login-password') as HTMLInputElement | null;
      if (emailEl) emailEl.value = 'admin@jeolsemiein.local';
      if (pwEl) pwEl.value = 'jeolsemiein2026!';
      if (!isLit) {
        isLit = true;
        syncLampVisual();
      }
      callbacks.onToast('기본 관리자 계정 정보가 입력되었습니다. Sign In을 누르세요.');
    });
  }

  if (form) {
    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      if (!isLit) {
        isLit = true;
        syncLampVisual();
      }
      const email = ((document.getElementById('login-email') as HTMLInputElement)?.value || '').trim();
      const password = (document.getElementById('login-password') as HTMLInputElement)?.value || '';
      const remember = Boolean((document.getElementById('login-remember') as HTMLInputElement)?.checked);
      try {
        const res = await apiPost<{ user: any }>('/api/auth/login', { email, password, remember });
        await callbacks.onSuccess(res.user);
      } catch (err: any) {
        callbacks.onToast(err?.message || '로그인에 실패했습니다.');
      }
    });
  }

  if (registerForm) {
    registerForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const email = ((document.getElementById('reg-email') as HTMLInputElement)?.value || '').trim();
      const name = ((document.getElementById('reg-name') as HTMLInputElement)?.value || '').trim();
      const role = (document.getElementById('reg-role') as HTMLSelectElement)?.value || '대표자';
      const password = (document.getElementById('reg-password') as HTMLInputElement)?.value || '';
      try {
        const res = await apiPost<{ user: any }>('/api/auth/register', { email, name, role, password });
        await callbacks.onSuccess(res.user);
      } catch (err: any) {
        callbacks.onToast(err?.message || '계정 등록에 실패했습니다.');
      }
    });
  }

  syncLampVisual();

  const urlParams = new URLSearchParams(window.location.search);
  const gErr = urlParams.get('google_error');
  if (gErr) {
    const reasonMap: Record<string, string> = {
      access_denied: 'Google 로그인이 사용자에 의해 취소되었습니다.',
      invalid_oauth_state: 'Google 로그인 보안 상태(state)가 만료되었습니다. 다시 시도해 주세요.',
      google_token_exchange_failed: 'Google 인증 토큰 확인에 실패했습니다. Client ID/Secret 및 리디렉션 URI를 확인하세요.'
    };
    callbacks.onToast(reasonMap[gErr] || gErr);
    urlParams.delete('google_error');
    const cleanQuery = urlParams.toString();
    window.history.replaceState({}, '', window.location.pathname + (cleanQuery ? '?' + cleanQuery : ''));
  }
}
