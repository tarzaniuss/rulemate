import { useState } from 'react';
import { Text } from '@mantine/core';

const PALETTE = [
  ['#3b6fb6', '#274a7d'],
  ['#2f8f83', '#1f625a'],
  ['#c0583b', '#8a3a24'],
  ['#8a5bb0', '#5e3a82'],
  ['#c28a2b', '#8a5f17'],
  ['#4f9a4a', '#33692f'],
  ['#c24f7a', '#8a3055'],
  ['#4a7fa8', '#2f5675'],
  ['#7a6a55', '#52463a'],
  ['#5a64c4', '#3a4291'],
];

function hash(s: string): number {
  let h = 0;
  for (let i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) >>> 0;
  return h;
}

/** Shelf tile proportions; change here to switch the whole library grid. */
export const COVER_ASPECT = '2 / 3';

export function CoverTile({
  title,
  coverUrl,
  thumbUrl,
  ratio = '2 / 3',
  showTitle = true,
  shelf = false,
}: {
  title: string;
  coverUrl?: string | null;
  /** small picture (BGG thumbnail, a few KB) shown at once while the full cover loads */
  thumbUrl?: string | null;
  ratio?: string;
  showTitle?: boolean;
  /** shelf mode: tile with COVER_ASPECT, image cropped to fill */
  shelf?: boolean;
}) {
  const [broken, setBroken] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [thumbOk, setThumbOk] = useState(false);
  const preview = thumbUrl && thumbUrl !== coverUrl ? thumbUrl : null;
  const box = {
    aspectRatio: shelf ? COVER_ASPECT : ratio,
    width: '100%',
    borderRadius: shelf ? 10 : 8,
    ...(shelf ? { border: '1px solid light-dark(var(--mantine-color-gray-3), var(--mantine-color-dark-4))', boxSizing: 'border-box' as const } : {}),
    overflow: 'hidden',
    position: 'relative' as const,
  };
  if (coverUrl && !broken) {
    return (
      <div style={box} className={`${shelf ? 'rm-cover ' : ''}${loaded || thumbOk ? '' : 'rm-skel'}`} data-testid="cover-img" data-loaded={loaded || undefined}>
        {preview && !loaded && (
          <img
            src={preview}
            alt=""
            aria-hidden
            referrerPolicy="no-referrer"
            data-testid="cover-preview"
            onLoad={() => setThumbOk(true)}
            style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', objectFit: 'cover', display: 'block', opacity: thumbOk ? 1 : 0 }}
          />
        )}
        <img
          src={coverUrl}
          alt=""
          loading="lazy"
          referrerPolicy="no-referrer"
          onLoad={() => setLoaded(true)}
          onError={() => setBroken(true)}
          style={{ position: 'relative', width: '100%', height: '100%', objectFit: 'cover', objectPosition: 'center', display: 'block', opacity: loaded ? 1 : 0, transition: 'opacity 200ms' }}
        />
      </div>
    );
  }
  const [a, b] = PALETTE[hash(title) % PALETTE.length];
  const initial = (title.trim().match(/[\p{L}\p{N}]/u)?.[0] ?? '?').toUpperCase();
  return (
    <div
      className={shelf ? 'rm-cover' : undefined}
      style={{
        ...box,
        background: `linear-gradient(160deg, ${a}, ${b})`,
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
      }}
      data-testid="cover-tile"
    >
      <Text fw={700} style={{ fontSize: 'clamp(32px, 9vw, 56px)', lineHeight: 1, color: '#fff' }}>
        {initial}
      </Text>
      {showTitle && (
        <Text
          size="xs"
          lineClamp={2}
          ta="center"
          px={8}
          mt={8}
          style={{ color: 'rgba(255,255,255,0.7)' }}
        >
          {title}
        </Text>
      )}
    </div>
  );
}
