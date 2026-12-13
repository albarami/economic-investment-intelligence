import { useEffect, useState } from 'react';
import { loadPublicLayer } from '../api/public-layer';
import { AnswerShell } from '../shell/AnswerShell';

function requestParam(name: string): string | null {
  const search = globalThis.location?.search;
  if (typeof search !== 'string') return null;
  return new URLSearchParams(search).get(name);
}

export function MountedPublicShell({
  extractUrl,
}: {
  extractUrl: string | null;
}) {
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
  const language = requestParam('lang') === 'ar' ? 'ar' : 'en';
  const theme = requestParam('theme') === 'light' ? 'light' : 'dark';
  return (
    <AnswerShell
      language={language}
      theme={theme}
      extractUrl={extractUrl}
      sourceLayers={mounted?.payload ?? null}
      registry={mounted?.registry ?? null}
    />
  );
}
