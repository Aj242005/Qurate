import { useState } from 'react';
import { motion, useReducedMotion } from 'motion/react';
import { useNavigate, NavLink, useSearchParams } from 'react-router';
import { useDispatch, useSelector } from 'react-redux';
import { Mail, Lock, Eye, EyeOff, Loader2 } from 'lucide-react';
import { loginUser, clearError } from '@/store/authSlice';
import type { RootState, AppDispatch } from '@/store/store';
import GradientButton from '@/components/ui/GradientButton';
import ThemeToggle from '@/components/ui/ThemeToggle';
import AuthScene from '@/components/auth/AuthScene';

export default function Login() {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const dispatch = useDispatch<AppDispatch>();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const reduceMotion = useReducedMotion();
  const { loading, error } = useSelector((state: RootState) => state.auth);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    dispatch(clearError());
    const result = await dispatch(loginUser({ email: email.trim(), password }));
    if (loginUser.fulfilled.match(result)) {
      const next = searchParams.get('next');
      navigate(next?.startsWith('/join?token=') ? next : '/dashboard');
    }
  };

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
          <h1 className="text-2xl font-black tracking-[-0.02em]">Welcome back</h1>
          <p className="mt-2 text-sm text-[var(--muted-foreground)]">
            Sign in and keep working with your data.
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

        <form onSubmit={handleSubmit} className="space-y-5">
          <div>
            <label htmlFor="login-email" className="mb-1.5 block text-sm font-semibold">
              Email
            </label>
            <div className="relative">
              <Mail size={16} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-[var(--muted-foreground)]" />
              <input
                id="login-email"
                type="email"
                autoComplete="username"
                value={email}
                onChange={(e) => {
                  setEmail(e.target.value);
                  if (error) dispatch(clearError());
                }}
                required
                placeholder="you@example.com"
                className="focus-ring w-full rounded-xl border border-[var(--border)] bg-[var(--card)] py-3 pl-10 pr-4 text-base text-[var(--foreground)] placeholder:text-[var(--muted-foreground)] outline-none transition-colors focus:border-[var(--primary)]"
              />
            </div>
          </div>

          <div>
            <label htmlFor="login-password" className="mb-1.5 block text-sm font-semibold">
              Password
            </label>
            <div className="relative">
              <Lock size={16} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-[var(--muted-foreground)]" />
              <input
                id="login-password"
                type={showPassword ? 'text' : 'password'}
                autoComplete="current-password"
                value={password}
                onChange={(e) => {
                  setPassword(e.target.value);
                  if (error) dispatch(clearError());
                }}
                required
                placeholder="Enter your password"
                className="focus-ring w-full rounded-xl border border-[var(--border)] bg-[var(--card)] py-3 pl-10 pr-12 text-base text-[var(--foreground)] placeholder:text-[var(--muted-foreground)] outline-none transition-colors focus:border-[var(--primary)]"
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
                <Loader2 size={16} className="animate-spin" /> Signing in
              </span>
            ) : (
              'Sign in'
            )}
          </GradientButton>
        </form>

        <p className="mt-6 text-center text-sm text-[var(--muted-foreground)]">
          Do not have an account?{' '}
          <NavLink to={searchParams.get('next') ? `/signup?next=${encodeURIComponent(searchParams.get('next')!)}` : '/signup'} className="focus-ring rounded-md font-semibold text-[var(--primary)] hover:underline">
            Sign up
          </NavLink>
        </p>
      </motion.div>
    </div>
  );
}
