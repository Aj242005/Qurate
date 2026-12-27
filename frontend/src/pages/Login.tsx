import { useEffect, useRef, useState } from 'react';
import { afterLogin } from '@/lib/authNavigation';
import { emailAuth, type Delivery, type EmailChallenge } from '@/lib/api';
import { motion, useReducedMotion } from 'motion/react';
import { useNavigate, NavLink, useSearchParams } from 'react-router';
import { useDispatch, useSelector } from 'react-redux';
import { Mail, Lock, Eye, EyeOff, Loader2, ArrowLeft } from 'lucide-react';
import { loginUser, clearError } from '@/store/authSlice';
import type { RootState, AppDispatch } from '@/store/store';
import GradientButton from '@/components/ui/GradientButton';
import AuthScene from '@/components/auth/AuthScene';

type Mode = 'password' | 'login' | 'reset';
const fieldClass = 'focus-ring w-full border border-[var(--input)] bg-[var(--card)] py-3 pl-10 pr-4 text-base text-[var(--foreground)] outline-none';
const iconClass = 'absolute left-3.5 top-1/2 -translate-y-1/2 text-[var(--muted-foreground)]';

function PasswordField({ id, label, value, onChange, recovery = false, onForgot }: {
  id: string; label: string; value: string; onChange: (s: string) => void; recovery?: boolean; onForgot?: () => void;
}) {
  const [visible, setVisible] = useState(false);
  return <div>
    <div className="mb-1.5 flex items-center justify-between gap-2">
      <label htmlFor={id} className="text-sm font-semibold">{label}</label>
      {onForgot && <button className="q-auth-link focus-ring" type="button" onClick={onForgot}>Forgot password?</button>}
    </div>
    <div className="relative">
      <Lock size={16} className={iconClass} />
      <input id={id} type={visible ? 'text' : 'password'} autoComplete={recovery ? 'new-password' : 'current-password'}
        value={value} required minLength={recovery ? 12 : undefined}
        placeholder={recovery ? 'At least 12 characters' : 'Enter your password'}
        className={fieldClass + ' pr-12'} onChange={e => onChange(e.target.value)} />
      <button type="button" onClick={() => setVisible(v => !v)}
        className="focus-ring absolute right-1 top-1/2 flex h-11 w-11 -translate-y-1/2 items-center justify-center rounded text-[var(--muted-foreground)]"
        aria-label={(visible ? 'Hide ' : 'Show ') + label.toLowerCase()} aria-pressed={visible}>
        {visible ? <EyeOff size={16} /> : <Eye size={16} />}
      </button>
    </div>
  </div>;
}

export default function Login() {
  const [mode, setMode] = useState<Mode>('password');
  const [delivery, setDelivery] = useState<Delivery>();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [repeat, setRepeat] = useState('');
  const [code, setCode] = useState('');
  const [challenge, setChallenge] = useState<EmailChallenge>();
  const [seconds, setSeconds] = useState(0);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const [problem, setProblem] = useState('');
  const codeInput = useRef<HTMLInputElement>(null);
  const dispatch = useDispatch<AppDispatch>();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const reduceMotion = useReducedMotion();
  const { loading, error } = useSelector((state: RootState) => state.auth);
  const waiting = loading || busy;
  const reset = mode === 'reset';
  const wantsCode = mode !== 'password';
  const next = params.get('next');

  useEffect(() => {
    if (!wantsCode) return;
    let current = true;
    emailAuth<{ delivery: Delivery }>('status').then(result => {
      if (current) setDelivery(result.delivery);
    }).catch(() => { if (current) setDelivery('unavailable'); });
    return () => { current = false; };
  }, [wantsCode]);

  useEffect(() => {
    if (!challenge) return;
    codeInput.current?.focus();
    const until = Date.now() + challenge.resend_after * 1000;
    const timer = window.setInterval(() => {
      const remaining = Math.max(0, Math.ceil((until - Date.now()) / 1000));
      setSeconds(remaining);
      if (!remaining) window.clearInterval(timer);
    }, 500);
    return () => window.clearInterval(timer);
  }, [challenge]);

  function clearMessages() {
    if (error) dispatch(clearError());
    setProblem('');
    setNotice('');
  }

  function changeMode(target: Mode) {
    clearMessages();
    setMode(target);
    setPassword('');
    setRepeat('');
    setChallenge(undefined);
    setCode('');
  }

  async function sendCode() {
    if (waiting || !wantsCode) return;
    clearMessages();
    setBusy(true);
    try {
      const result = await emailAuth<EmailChallenge>('request', { email: email.trim(), purpose: mode });
      setSeconds(result.resend_after);
      setCode('');
      setChallenge(result);
    } catch (e) {
      setProblem(e instanceof Error ? e.message : 'Could not request a code. Try again.');
    } finally {
      setBusy(false);
    }
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (waiting) return;
    clearMessages();
    if (wantsCode && !challenge) return sendCode();
    const address = email.trim();
    if (reset && challenge) {
      if (password !== repeat) return setProblem('The new passwords do not match.');
      if (new TextEncoder().encode(password).length > 72) return setProblem('Use a password of at most 72 UTF-8 bytes.');
      setBusy(true);
      try {
        await emailAuth('reset', { email: address, code, challenge_id: challenge.challenge_id, new_password: password });
        changeMode('password');
        setNotice('Password changed. You’re signed out on all devices. Sign in with your new password.');
      } catch (err) {
        setProblem(err instanceof Error ? err.message : 'Could not change your password. Try again.');
      } finally {
        setBusy(false);
      }
      return;
    }
    const result = await dispatch(loginUser(challenge
      ? { email: address, code, challenge_id: challenge.challenge_id }
      : { email: address, password }));
    if (loginUser.fulfilled.match(result)) navigate(afterLogin(next));
  }

  const action = !wantsCode ? 'Sign in' : !challenge ? (reset ? 'Send reset code' : 'Send sign-in code')
    : reset ? 'Change password' : 'Verify and sign in';

  return <AuthScene>
    <motion.div className="q-auth-form-card" initial={reduceMotion ? false : { opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }} transition={{ duration: .2 }}>
      {(reset || challenge) && <button type="button" className="q-auth-link focus-ring mb-5 inline-flex items-center gap-2"
        disabled={waiting} onClick={() => changeMode('password')}><ArrowLeft size={15} />Back to sign in</button>}
      <h1>{reset ? <>Reset <em>password</em></> : challenge ? <>Check your <em>email</em></> : <>Welcome <em>back</em></>}</h1>
      <p className="text-sm text-[var(--muted-foreground)]">
        {challenge ? <>If <strong className="break-all text-[var(--foreground)]">{email.trim()}</strong> is registered, enter the six-digit code from your latest email. It expires in {challenge.expires_in / 60} minutes.</>
          : reset ? 'Enter your account email to get a password reset code.'
          : wantsCode ? 'Get a one-time sign-in code in your inbox.' : 'Sign in to your workspace.'}
      </p>

      {!reset && !challenge && <div role="group" aria-label="Sign-in method" className="q-auth-method">
        <button className="focus-ring" disabled={waiting} type="button" aria-pressed={!wantsCode}
          onClick={() => changeMode('password')}>Password</button>
        <button className="focus-ring" disabled={waiting} type="button" aria-pressed={wantsCode}
          onClick={() => changeMode('login')}>Email code</button>
      </div>}
      {wantsCode && delivery === 'testing' && <p className="q-auth-note" role="status">
        Test mode. Only the inbox linked to the Resend account can receive codes.
      </p>}
      {wantsCode && delivery === 'unavailable' && <p role="alert" className="q-auth-note">
        Email codes are temporarily unavailable. Try password sign-in or come back later.
      </p>}
      {notice && <p className="q-auth-note" role="status">{notice}</p>}
      {(problem || error) && <p role="alert" className="q-auth-note text-[var(--destructive)]">{problem || error}</p>}

      <form onSubmit={submit} className="mt-6">
        <fieldset disabled={waiting} className="min-w-0 space-y-5">
          {!challenge ? <div>
            <label htmlFor="login-email" className="mb-1.5 block text-sm font-semibold">Email</label>
            <div className="relative">
              <Mail size={16} className={iconClass} />
              <input id="login-email" type="email" autoComplete="username" required value={email}
                placeholder="you@example.com" className={fieldClass} onChange={e => { clearMessages(); setEmail(e.target.value); }} />
            </div>
          </div> : <div>
            <div className="mb-1.5 flex items-center justify-between gap-2">
              <label htmlFor="login-code" className="text-sm font-semibold">{reset ? 'Reset code' : 'Sign-in code'}</label>
              <button className="q-auth-link focus-ring" type="button" onClick={() => changeMode(mode)}>Change email</button>
            </div>
            <input ref={codeInput} id="login-code" className="q-code-field focus-ring w-full border bg-[var(--card)]"
              type="text" inputMode="numeric" autoComplete="one-time-code" placeholder="000000"
              value={code} pattern="[0-9]{6}" required
              onChange={e => { clearMessages(); setCode(e.target.value.replace(/[^0-9]/g, '').slice(0, 6)); }} />
          </div>}
          {!wantsCode && <PasswordField id="login-password" label="Password" value={password}
            onChange={v => { clearMessages(); setPassword(v); }} onForgot={() => changeMode('reset')} />}
          {challenge && reset && <>
            <PasswordField recovery id="reset-password" label="New password" value={password}
              onChange={v => { clearMessages(); setPassword(v); }} />
            <PasswordField recovery id="repeat-password" label="Confirm password" value={repeat}
              onChange={v => { clearMessages(); setRepeat(v); }} />
          </>}
          <GradientButton type="submit" disabled={waiting || (wantsCode && delivery === 'unavailable')} className="w-full">
            {waiting ? <span className="flex items-center justify-center gap-2"><Loader2 size={16} className="animate-spin" />Please wait</span> : action}
          </GradientButton>
          {challenge && <div className="text-center">
            <button className="q-auth-link focus-ring" type="button" disabled={seconds > 0} onClick={sendCode}>
              {seconds ? 'Resend code in ' + seconds + 's' : 'Resend code'}
            </button>
          </div>}
        </fieldset>
      </form>
      {!reset && !challenge && <p className="mt-6 text-center text-sm text-[var(--muted-foreground)]">
        New to Qurate?{' '}
        <NavLink to={next ? '/signup?next=' + encodeURIComponent(next) : '/signup'} className="q-auth-link focus-ring">Sign up</NavLink>
      </p>}
    </motion.div>
  </AuthScene>;
}
