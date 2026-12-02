import { useState } from 'react';
import { motion, useReducedMotion } from 'motion/react';
import { useNavigate, NavLink, useSearchParams } from 'react-router';
import { useDispatch, useSelector } from 'react-redux';
import { Mail, Lock, User, Eye, EyeOff, Loader2 } from 'lucide-react';
import { signUpUser, clearError, loginUser, setAuthError } from '@/store/authSlice';
import type { RootState, AppDispatch } from '@/store/store';
import GradientButton from '@/components/ui/GradientButton';
import ThemeToggle from '@/components/ui/ThemeToggle';
import AuthScene from '@/components/auth/AuthScene';

export default function SignUp() {
  const [form, setForm] = useState({
    name: '',
    email: '',
    password: '',
  });
  const [showPassword, setShowPassword] = useState(false);
  const dispatch = useDispatch<AppDispatch>();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const reduceMotion = useReducedMotion();
  const { loading, error } = useSelector((state: RootState) => state.auth);

  const update = (field: keyof typeof form, value: string) => {
    setForm((prev) => ({ ...prev, [field]: value }));
    if (error) dispatch(clearError());
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    dispatch(clearError());
    const result = await dispatch(
      signUpUser({
        ...form,
        email: form.email.trim(),
      })
    );
    if (signUpUser.fulfilled.match(result)) {
      const loginResult = await dispatch(loginUser({ email: form.email.trim(), password: form.password }));
      if (loginUser.fulfilled.match(loginResult)) {
        const next = searchParams.get('next');
        navigate(next?.startsWith('/join?token=') ? next : '/dashboard');
      } else {
        dispatch(setAuthError('Your account was created, but sign in could not finish. Please sign in with your new account.'));
      }
    }
  };

  const inputClass =
    'focus-ring w-full rounded-xl border border-[var(--border)] bg-[var(--card)] py-3 text-base text-[var(--foreground)] placeholder:text-[var(--muted-foreground)] outline-none transition-colors focus:border-[var(--primary)]';

  return (
    <div className="q-auth-shell">
      <div className="q-auth-header fixed left-0 right-0 top-0 z-50 flex items-center justify-between px-6 py-4">
        <NavLink to="/" className="focus-ring flex items-center gap-2 rounded-xl">
          <img src="/favicon.svg" alt="Qurate" className="h-7 w-7" />
          <span className="text-xl font-semibold tracking-[-.05em]">Qurate</span>
        </NavLink>
        <ThemeToggle />
      </div>
      <AuthScene />

      <motion.div
        initial={{ opacity: 0, y: reduceMotion ? 0 : 24, scale: reduceMotion ? 1 : 0.98 }}
        animate={{ opacity: 1, y: 0, scale: 1 }}
        transition={{ duration: reduceMotion ? 0.16 : 0.35, ease: 'easeOut' }}
        className="q-auth-form-card"
      >
        <div className="mb-8 text-center">
          <h1 className="text-3xl font-semibold tracking-[-0.05em]">Create your workspace</h1>
          <p className="mt-2 text-sm text-[var(--muted-foreground)]">
            Create a table or import a spreadsheet, then ask your first question.
          </p>
        </div>

        {error && (
          <motion.div
            initial={{ opacity: 0, y: -10 }}
            animate={{ opacity: 1, y: 0 }}
            className="mb-4 rounded-xl border border-[var(--destructive)]/30 bg-[var(--destructive)]/10 px-4 py-3 text-sm text-[var(--destructive)]"
            role="alert"
            aria-live="assertive"
          >
            {error}
          </motion.div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label htmlFor="signup-name" className="mb-1.5 block text-sm font-semibold">Name</label>
            <div className="relative">
              <User size={16} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-[var(--muted-foreground)]" />
              <input
                id="signup-name"
                type="text"
                value={form.name}
                onChange={(e) => update('name', e.target.value)}
                required
                maxLength={50}
                autoComplete="name"
                placeholder="Aarav Mehta"
                className={`${inputClass} pl-10 pr-4`}
              />
            </div>
          </div>

          <div>
            <label htmlFor="signup-email" className="mb-1.5 block text-sm font-semibold">Email</label>
            <div className="relative">
              <Mail size={16} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-[var(--muted-foreground)]" />
              <input
                id="signup-email"
                type="email"
                value={form.email}
                onChange={(e) => update('email', e.target.value)}
                required
                maxLength={254}
                autoComplete="email"
                placeholder="you@example.com"
                className={`${inputClass} pl-10 pr-4`}
              />
            </div>
          </div>

          <div>
            <label htmlFor="signup-password" className="mb-1.5 block text-sm font-semibold">Password</label>
            <div className="relative">
              <Lock size={16} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-[var(--muted-foreground)]" />
              <input
                id="signup-password"
                type={showPassword ? 'text' : 'password'}
                autoComplete="new-password"
                value={form.password}
                onChange={(e) => update('password', e.target.value)}
                required
                minLength={12}
                placeholder="At least 12 characters"
                className={`${inputClass} pl-10 pr-12`}
              />
              <button
                type="button"
                onClick={() => setShowPassword(!showPassword)}
                className="focus-ring absolute right-1 top-1/2 flex h-11 w-11 -translate-y-1/2 items-center justify-center rounded-lg text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
                aria-label={showPassword ? 'Hide password' : 'Show password'}
                aria-pressed={showPassword}
              >
                {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
              </button>
            </div>
          </div>

          <GradientButton type="submit" disabled={loading} className="w-full">
            {loading ? (
              <span className="flex items-center justify-center gap-2">
                <Loader2 size={16} className="animate-spin" /> Creating account
              </span>
            ) : (
              'Create account'
            )}
          </GradientButton>
        </form>

        <p className="mt-6 text-center text-sm text-[var(--muted-foreground)]">
          Already have an account?{' '}
          <NavLink to={searchParams.get('next') ? `/login?next=${encodeURIComponent(searchParams.get('next')!)}` : '/login'} className="focus-ring rounded-md font-semibold text-[var(--primary)] hover:underline">
            Sign in
          </NavLink>
        </p>
      </motion.div>
    </div>
  );
}
