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
  const resetForm = document.getElementById('lamp-reset-form') as HTMLFormElement | null;
  const gmailQuickForm = document.getElementById('lamp-gmail-quick-form') as HTMLFormElement | null;
  const attemptBanner = document.getElementById('login-attempt-banner');
  const resetDeliveryMsg = document.getElementById('reset-delivery-msg');
  const googleBtn = document.getElementById('btn-google-signin');
  const toggleRegBtn = document.getElementById('btn-toggle-register');
  const toggleResetBtn = document.getElementById('btn-toggle-reset');
  const backLoginBtn = document.getElementById('btn-back-login');
  const backFromResetBtn = document.getElementById('btn-back-from-reset');
  const backFromGmailBtn = document.getElementById('btn-back-from-gmail');
  const sendResetCodeBtn = document.getElementById('btn-send-reset-code') as HTMLButtonElement | null;
  const fillDemoBtn = document.getElementById('btn-fill-demo');

  let isLit = true;
  let googleEnabled = false;

  const showAuthPanel = (panel: 'login' | 'register' | 'reset' | 'gmail') => {
    form?.classList.toggle('hidden', panel !== 'login');
    registerForm?.classList.toggle('hidden', panel !== 'register');
    resetForm?.classList.toggle('hidden', panel !== 'reset');
    gmailQuickForm?.classList.toggle('hidden', panel !== 'gmail');
  };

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
          : '클릭 후 개인 @gmail.com 입력만으로 바로 로그인 가능 (OAuth 설정 시 자동 전환)';
      }
    })
    .catch(() => {});

  if (googleBtn) {
    googleBtn.addEventListener('click', () => {
      if (googleEnabled) {
        window.location.href = '/api/auth/google/start';
        return;
      }
      showAuthPanel('gmail');
      const emailInp = document.getElementById('gmail-quick-email') as HTMLInputElement | null;
      if (emailInp) {
        const curEmail = ((document.getElementById('login-email') as HTMLInputElement)?.value || '').trim();
        if (curEmail.includes('@')) emailInp.value = curEmail;
        emailInp.focus();
      }
    });
  }

  if (toggleRegBtn) {
    toggleRegBtn.addEventListener('click', () => showAuthPanel('register'));
  }

  if (toggleResetBtn) {
    toggleResetBtn.addEventListener('click', () => {
      const loginEmail = ((document.getElementById('login-email') as HTMLInputElement)?.value || '').trim();
      const resetEmailEl = document.getElementById('reset-email') as HTMLInputElement | null;
      if (resetEmailEl && loginEmail) resetEmailEl.value = loginEmail;
      if (resetDeliveryMsg) {
        resetDeliveryMsg.textContent = '';
        resetDeliveryMsg.classList.add('hidden');
      }
      showAuthPanel('reset');
      resetEmailEl?.focus();
    });
  }

  if (backLoginBtn) {
    backLoginBtn.addEventListener('click', () => showAuthPanel('login'));
  }

  if (backFromResetBtn) {
    backFromResetBtn.addEventListener('click', () => showAuthPanel('login'));
  }

  if (backFromGmailBtn) {
    backFromGmailBtn.addEventListener('click', () => showAuthPanel('login'));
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
      attemptBanner?.classList.add('hidden');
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
        attemptBanner?.classList.add('hidden');
        await callbacks.onSuccess(res.user);
      } catch (err: any) {
        const msg = err?.message || '로그인에 실패했습니다.';
        if (attemptBanner) {
          attemptBanner.textContent = msg;
          attemptBanner.classList.remove('hidden');
        }
        callbacks.onToast(msg);
      }
    });
  }

  if (gmailQuickForm) {
    gmailQuickForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const email = ((document.getElementById('gmail-quick-email') as HTMLInputElement)?.value || '').trim();
      const name = ((document.getElementById('gmail-quick-name') as HTMLInputElement)?.value || '').trim();
      try {
        const res = await apiPost<{ user: any }>('/api/auth/google/quick-login', { email, name });
        gmailQuickForm.reset();
        showAuthPanel('login');
        await callbacks.onSuccess(res.user);
      } catch (err: any) {
        callbacks.onToast(err?.message || 'Gmail 로그인에 실패했습니다.');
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

  if (sendResetCodeBtn) {
    sendResetCodeBtn.addEventListener('click', async () => {
      const email = ((document.getElementById('reset-email') as HTMLInputElement)?.value || '').trim();
      if (!email) {
        callbacks.onToast('인증코드를 받을 이메일 주소를 입력하세요.');
        return;
      }
      const prevText = sendResetCodeBtn.textContent || '인증코드 발송';
      sendResetCodeBtn.disabled = true;
      sendResetCodeBtn.textContent = '발송 중...';
      try {
        const res = await apiPost<{ ok: boolean; delivery: string; message: string }>('/api/auth/password-reset/request', { email });
        if (resetDeliveryMsg) {
          resetDeliveryMsg.textContent = res.message;
          resetDeliveryMsg.classList.remove('hidden');
        }
        callbacks.onToast(res.message);
        (document.getElementById('reset-code') as HTMLInputElement | null)?.focus();
      } catch (err: any) {
        const msg = err?.message || '인증코드 발송에 실패했습니다.';
        if (resetDeliveryMsg) {
          resetDeliveryMsg.textContent = msg;
          resetDeliveryMsg.classList.remove('hidden');
        }
        callbacks.onToast(msg);
      } finally {
        sendResetCodeBtn.disabled = false;
        sendResetCodeBtn.textContent = prevText;
      }
    });
  }

  if (resetForm) {
    resetForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const email = ((document.getElementById('reset-email') as HTMLInputElement)?.value || '').trim();
      const code = ((document.getElementById('reset-code') as HTMLInputElement)?.value || '').trim();
      const newPassword = (document.getElementById('reset-new-password') as HTMLInputElement)?.value || '';
      try {
        const res = await apiPost<{ ok: boolean; user: any; message: string }>('/api/auth/password-reset/confirm', {
          email,
          code,
          newPassword
        });
        attemptBanner?.classList.add('hidden');
        showAuthPanel('login');
        resetForm.reset();
        callbacks.onToast(res.message || '비밀번호가 재설정되었습니다.');
        await callbacks.onSuccess(res.user);
      } catch (err: any) {
        const msg = err?.message || '비밀번호 재설정에 실패했습니다.';
        if (resetDeliveryMsg) {
          resetDeliveryMsg.textContent = msg;
          resetDeliveryMsg.classList.remove('hidden');
        }
        callbacks.onToast(msg);
      }
    });
  }

  if (gmailQuickForm) {
    gmailQuickForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const email = ((document.getElementById('gmail-quick-email') as HTMLInputElement)?.value || '').trim();
      const name = ((document.getElementById('gmail-quick-name') as HTMLInputElement)?.value || '').trim();
      try {
        const res = await apiPost<{ user: any }>('/api/auth/google/quick-login', { email, name });
        gmailQuickForm.reset();
        showAuthPanel('login');
        await callbacks.onSuccess(res.user);
      } catch (err: any) {
        callbacks.onToast(err?.message || 'Gmail 로그인에 실패했습니다.');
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
