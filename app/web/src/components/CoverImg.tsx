import { useState, type ReactNode } from 'react';

/** Small fixed-size cover (by link only, cropped to fill); renders `fallback` when the link is missing or fails. */
export function CoverImg({
  src,
  fallback,
  width,
  height,
  radius = 8,
  testId = 'cover-thumb',
}: {
  src?: string | null;
  fallback: ReactNode;
  width: number;
  height: number;
  radius?: number;
  testId?: string;
}) {
  const [broken, setBroken] = useState<string | null>(null);
  if (!src || broken === src) return <>{fallback}</>;
  return (
    <img
      src={src}
      alt=""
      loading="lazy"
      referrerPolicy="no-referrer"
      data-testid={testId}
      onError={() => setBroken(src)}
      style={{ flex: '0 0 auto', width, height, borderRadius: radius, objectFit: 'cover', display: 'block' }}
    />
  );
}
