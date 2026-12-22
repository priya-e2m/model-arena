import { useEffect } from 'react';
import type { ReactNode } from 'react';
import { LoaderCircle } from 'lucide-react';
import { useAuth } from '../context/AuthContext';

interface ProtectedRouteProps {
  children: ReactNode;
  currentPath: string;
  onRedirectToLogin: (intendedPath: string) => void;
}

export function ProtectedRoute({
  children,
  currentPath,
  onRedirectToLogin,
}: ProtectedRouteProps) {
  const { user, isLoading } = useAuth();

  useEffect(() => {
    if (!isLoading && !user) {
      onRedirectToLogin(currentPath);
    }
  }, [isLoading, user, currentPath, onRedirectToLogin]);

  if (isLoading) {
    return (
      <div className="auth-loading" role="status" aria-live="polite">
        <LoaderCircle size={20} className="spin" />
        <span>Checking session...</span>
      </div>
    );
  }

  if (!user) {
    return null;
  }

  return <>{children}</>;
}
