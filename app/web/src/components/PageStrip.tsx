import { useLayoutEffect, useRef } from 'react';
import { Box, ScrollArea, Text, UnstyledButton } from '@mantine/core';

const thumbUrl = (id: string, page: number) => `/api/documents/${encodeURIComponent(id)}/page-thumb?page=${page}`;

interface Props {
  docId: string;
  total: number;
  page: number;
  /** page width / height, for the placeholder before the picture arrives */
  ratio: number;
  vertical: boolean;
  /** height of the shown page: the side strip never runs longer than the page */
  maxHeight?: number;
  label: string;
  pageLabel: (n: number) => string;
  onPick: (page: number) => void;
}

const THUMB_W = 64;

/** Small pictures of every page; only the visible ones load (lazy); the current one is kept in view. */
export function PageStrip({ docId, total, page, ratio, vertical, maxHeight, label, pageLabel, onPick }: Props) {
  const viewport = useRef<HTMLDivElement>(null);
  const current = useRef<HTMLButtonElement>(null);
  const thumbH = Math.round(THUMB_W / Math.max(0.3, ratio));

  // keep the current page in the middle of the strip; only the strip scrolls, never the window
  useLayoutEffect(() => {
    const vp = viewport.current;
    const el = current.current;
    if (!vp || !el) return;
    if (vertical) vp.scrollTop = el.offsetTop - vp.clientHeight / 2 + el.offsetHeight / 2;
    else vp.scrollLeft = el.offsetLeft - vp.clientWidth / 2 + el.offsetWidth / 2;
  }, [page, docId, vertical]);

  const pages = Array.from({ length: total }, (_, i) => i + 1);
  return (
    <ScrollArea
      viewportRef={viewport}
      type="hover"
      scrollbarSize={6}
      offsetScrollbars
      // reaching the end of the strip must not start scrolling the page itself
      viewportProps={{ style: { overscrollBehavior: 'contain' } }}
      aria-label={label}
      data-testid="page-strip"
      data-orientation={vertical ? 'vertical' : 'horizontal'}
      style={{
        ...(vertical
          ? { width: THUMB_W + 28, flex: 'none', position: 'sticky', top: 72, height: `min(calc(100dvh - 96px), ${Math.max(200, maxHeight ?? 0)}px)` }
          : { width: '100%' }),
      }}
    >
      <Box style={{ display: 'flex', flexDirection: vertical ? 'column' : 'row', gap: 8, padding: 8 }} component="nav">
        {pages.map((p) => {
          const on = p === page;
          return (
            <UnstyledButton
              key={p}
              ref={on ? current : undefined}
              onClick={() => onPick(p)}
              aria-label={pageLabel(p)}
              aria-current={on ? 'page' : undefined}
              data-testid="page-thumb"
              data-page={p}
              style={{ flex: 'none', width: THUMB_W, textAlign: 'center' }}
            >
              <Box
                style={{
                  width: THUMB_W,
                  height: thumbH,
                  borderRadius: 4,
                  overflow: 'hidden',
                  background: 'var(--mantine-color-body)',
                  outline: on ? '2px solid var(--mantine-primary-color-filled)' : '1px solid var(--mantine-color-default-border)',
                  outlineOffset: on ? 1 : 0,
                }}
              >
                <img
                  src={thumbUrl(docId, p)}
                  alt=""
                  loading="lazy"
                  decoding="async"
                  draggable={false}
                  style={{ display: 'block', width: '100%', height: '100%', objectFit: 'cover' }}
                  onError={(e) => (e.currentTarget.style.visibility = 'hidden')}
                />
              </Box>
              <Text size="xs" mt={2} fw={on ? 600 : 400} c={on ? undefined : 'dimmed'}>
                {p}
              </Text>
            </UnstyledButton>
          );
        })}
      </Box>
    </ScrollArea>
  );
}
