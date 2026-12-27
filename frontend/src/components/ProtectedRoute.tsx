import { useSelector } from 'react-redux';
import { Navigate, useLocation } from 'react-router';
import { loginDestination } from '@/lib/authNavigation';
import type { RootState } from '@/store/store';
import type { ReactNode } from 'react';

interface ProtectedRouteProps {
  children: ReactNode;
}

export default function ProtectedRoute({ children }: ProtectedRouteProps) {
  const { isAuthenticated } = useSelector((state: RootState) => state.auth);
  const location = useLocation();

  if (!isAuthenticated) {
    return <Navigate to={loginDestination(location)} replace />;
  }

  return <>{children}</>;
}
