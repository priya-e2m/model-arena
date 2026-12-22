import { useEffect, useRef, useState } from 'react';

/**
 * Delays showing a loading indicator by `delayMs` to avoid flashing on fast
 * responses, and once shown keeps it visible for at least `minVisibleMs`.
 */
export function useDelayedLoading(
  isLoading: boolean,
  delayMs = 200,
  minVisibleMs = 400,
): boolean {
  const [visible, setVisible] = useState(false);
  const shownAtRef = useRef<number | null>(null);

  useEffect(() => {
    if (isLoading) {
      if (visible) {
        return;
      }
      const delayTimer = window.setTimeout(() => {
        shownAtRef.current = Date.now();
        setVisible(true);
      }, delayMs);

      return () => {
        window.clearTimeout(delayTimer);
      };
    }

    if (!visible) {
      return;
    }

    const elapsed = shownAtRef.current ? Date.now() - shownAtRef.current : minVisibleMs;
    const remaining = Math.max(0, minVisibleMs - elapsed);

    if (remaining === 0) {
      shownAtRef.current = null;
      setVisible(false);
      return;
    }

    const hideTimer = window.setTimeout(() => {
      shownAtRef.current = null;
      setVisible(false);
    }, remaining);

    return () => {
      window.clearTimeout(hideTimer);
    };
  }, [isLoading, visible, delayMs, minVisibleMs]);

  return visible;
}
