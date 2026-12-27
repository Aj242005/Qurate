import type { ReactNode } from 'react';
import { Link } from 'react-router';
import ThemeToggle from '@/components/ui/ThemeToggle';
import './auth.css';

export default function AuthScene({ children }: { children: ReactNode }) {
  return (
    <div className="q-auth-shell">
      <header className="q-auth-header">
        <Link to="/" className="focus-ring" aria-label="Qurate home">qurate.</Link>
        <ThemeToggle />
      </header>
      <main className="q-auth-content">{children}</main>
      <aside className="q-auth-story" aria-label="Example question">
        <figure>
          <figcaption>Ask Qurate</figcaption>
          <blockquote>“Which region led <em>last quarter?</em>”</blockquote>
        </figure>
      </aside>
    </div>
  );
}
