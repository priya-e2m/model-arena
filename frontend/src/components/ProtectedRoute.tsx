import { useEffect } from 'react';
import type { ReactNode } from 'react';
import { useAuth } from '../context/AuthContext';
import { Skeleton, SkeletonRegion } from './Skeleton';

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
  const { user, isLoading, setAuthNotice } = useAuth();

  useEffect(() => {
    if (!isLoading && !user) {
      setAuthNotice?.('Please log in to continue.');
      onRedirectToLogin(currentPath);
    }
  }, [isLoading, user, currentPath, onRedirectToLogin, setAuthNotice]);

  if (isLoading) {
    return (
      <SkeletonRegion label="Checking session..." className="arena-gate-skeleton">
        <Skeleton width="42%" height={12} />
        <Skeleton width="78%" height={24} />
        <Skeleton width="100%" height={12} />
        <Skeleton width="65%" height={12} />
      </SkeletonRegion>
    );
  }

  if (!user) {
    return null;
  }

  return <>{children}</>;
}
