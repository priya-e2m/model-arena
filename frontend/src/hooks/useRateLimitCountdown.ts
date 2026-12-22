import { useCallback, useEffect, useState } from 'react';
import { formatCountdown } from '../lib/rateLimit';

export function useRateLimitCountdown() {
  const [remainingSeconds, setRemainingSeconds] = useState<number>(0);
  const [isLockout, setIsLockout] = useState<boolean>(false);
  const [announcement, setAnnouncement] = useState<string>('');

  const startCountdown = useCallback((seconds: number) => {
    const clamped = Math.max(0, Math.ceil(seconds));
    setRemainingSeconds(clamped);
    setIsLockout(clamped > 60);
    if (clamped > 0) {
      setAnnouncement(`Rate limited. Try again in ${formatCountdown(clamped)}.`);
    }
  }, []);

  const resetCountdown = useCallback(() => {
    setRemainingSeconds(0);
    setIsLockout(false);
    setAnnouncement('');
  }, []);

  useEffect(() => {
    if (remainingSeconds <= 0) {
      return;
    }

    const timer = window.setInterval(() => {
      setRemainingSeconds((prev) => {
        const next = Math.max(0, prev - 1);
        if (next === 0) {
          setIsLockout(false);
          setAnnouncement('Rate limit expired. You can try again now.');
        } else if (next % 10 === 0) {
          setAnnouncement(`Try again in ${formatCountdown(next)}.`);
        }
        return next;
      });
    }, 1000);

    return () => window.clearInterval(timer);
  }, [remainingSeconds > 0]);

  return {
    remainingSeconds,
    isLimited: remainingSeconds > 0,
    isLockout,
    formattedCountdown: formatCountdown(remainingSeconds),
    announcement,
    startCountdown,
    resetCountdown,
  };
}
