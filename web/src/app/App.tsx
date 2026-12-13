import { useEffect, useState } from 'react';
import { loadPublicLayer } from '../api/public-layer';
import { AnswerShell } from '../shell/AnswerShell';

export function App() {
  const [mounted, setMounted] = useState<Awaited<
    ReturnType<typeof loadPublicLayer>
  > | null>(null);
  useEffect(() => {
    let active = true;
    loadPublicLayer('zone_electricity_growth')
      .then((result) => {
        if (active) setMounted(result);
      })
      .catch(() => {
        if (active) setMounted(null);
      });
    return () => {
      active = false;
    };
  }, []);
  const selection = new URLSearchParams(
    typeof window === 'undefined' ? '' : window.location.search,
  );
  const language = selection.get('lang') === 'ar' ? 'ar' : 'en';
  const theme = selection.get('theme') === 'light' ? 'light' : 'dark';
  return (
    <AnswerShell
      language={language}
      theme={theme}
      extractUrl={null}
      sourceLayers={mounted?.payload ?? null}
      registry={mounted?.registry ?? null}
    />
  );
}
