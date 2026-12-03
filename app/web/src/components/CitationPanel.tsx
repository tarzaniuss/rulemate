import { useEffect, useLayoutEffect, useRef, useState, type KeyboardEvent, type PointerEvent } from 'react';
import { ActionIcon, Alert, Anchor, Badge, Box, Button, Group, Loader, Modal, Text } from '@mantine/core';
import { useQuery } from '@tanstack/react-query';
import { api } from '../api/client';
import { useT } from '../i18n';
import type { PanelCitation, PanelState } from '../state/citationPanel';
import { HEADER_H } from './AppShell';
import { rectStyle } from '../utils/highlightKind';

export const PANEL_MIN = 300;
export const PANEL_MAX = 720;
export const PANEL_DEFAULT = 500;
const WIDTH_KEY = 'rulemate.panelWidth.v2';

export function loadPanelWidth(): number {
  try {
    const n = Number(localStorage.getItem(WIDTH_KEY));
    return Number.isFinite(n) && n >= PANEL_MIN && n <= PANEL_MAX ? n : PANEL_DEFAULT;
  } catch {
    return PANEL_DEFAULT;
  }
}
function savePanelWidth(w: number) {
  try {
    localStorage.setItem(WIDTH_KEY, String(Math.round(w)));
  } catch {
    /* storage unavailable */
  }
}

const IMG_STEP = 0.2;
/** a page this much wider than tall is a two-page spread */
export const SPREAD_ASPECT = 1.2;
const imageUrl = (id: string, page: number, scale: number) =>
  `/api/documents/${encodeURIComponent(id)}/page-image?page=${page}&scale=${scale}`;

interface Rect {
  x0: number;
  y0: number;
  x1: number;
  y1: number;
}

export const highlightQuery = (doc: string, page: number, quote: string, chunk?: string | null) => ({
  queryKey: ['highlight', doc, page, quote, chunk ?? null] as const,
  retry: false as const,
  queryFn: async () => {
    const res = await api.GET('/api/documents/{document_id}/highlight', {
      params: { path: { document_id: doc }, query: { page, quote, ...(chunk ? { chunk_id: chunk } : {}) } },
    });
    if (!res.data) throw new Error('highlight failed');
    return res.data;
  },
});

export const useHighlight = (c: PanelCitation, enabled: boolean) => useQuery({ ...highlightQuery(c.doc, c.page, c.quote, c.chunk), enabled });

/** Small labels under the card title: how the place was found, and a corrected page. */
function KindNotes({ c, scan }: { c: PanelCitation; scan: boolean }) {
  const t = useT().panel;
  const d = useHighlight(c, !scan).data;
  if (!d || (d.kind !== 'approx' && d.kind !== 'chunk' && !d.page_corrected)) return null;
  return (
    <Group gap={6} mb={6} data-testid="panel-kind-notes">
      {d.kind === 'approx' && (
        <Text
          size="xs"
          fw={600}
          c="orange.8"
          data-testid="panel-kind-approx"
          title={d.coverage != null ? t.coverageTip(Math.round(d.coverage * 100)) : undefined}
        >
          {t.approxShort}
        </Text>
      )}
      {d.kind === 'chunk' && (
        <Badge size="xs" variant="light" color="orange" data-testid="panel-kind-chunk">
          {t.kindChunk}
        </Badge>
      )}
      {d.page_corrected && (
        <Text size="xs" c="dimmed" title={t.correctedTip} data-testid="panel-corrected">
          {t.corrected}
        </Text>
      )}
    </Group>
  );
}

/** Zoomed excerpt of one page around the highlighted rectangles, with the highlight drawn on top. */
function Excerpt({
  c,
  scan,
  lines = 5,
  maxHeight,
  lazy = false,
  testId = 'panel-excerpt',
}: {
  c: PanelCitation;
  scan: boolean;
  /** lines of context above and below the highlighted area */
  lines?: number;
  /** clip the picture to this height (keeps the highlight in view) */
  maxHeight?: number;
  /** wait until the block scrolls near the viewport before loading anything */
  lazy?: boolean;
  testId?: string;
}) {
  const t = useT().panel;
  const wrapRef = useRef<HTMLDivElement>(null);
  const [w, setW] = useState(0);
  const [near, setNear] = useState(!lazy || typeof IntersectionObserver === 'undefined');
  const [loaded, setLoaded] = useState<string | null>(null);
  const [failed, setFailed] = useState<string | null>(null);
  const [natural, setNatural] = useState<[number, number] | null>(null);

  useLayoutEffect(() => {
    const el = wrapRef.current;
    if (!el) return;
    const update = () => setW(el.clientWidth);
    update();
    const ro = new ResizeObserver(update);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  useEffect(() => {
    const el = wrapRef.current;
    if (near || !el) return;
    const io = new IntersectionObserver(
      (es) => {
        if (es.some((e) => e.isIntersecting)) {
          setNear(true);
          io.disconnect();
        }
      },
      { rootMargin: '240px' },
    );
    io.observe(el);
    return () => io.disconnect();
  }, [near]);

  const hl = useHighlight(c, !scan);
  const kind = hl.data?.kind ?? 'exact';
  const rects: Rect[] = kind === 'none' ? [] : (hl.data?.rects ?? []);
  const settled = scan || hl.isSuccess || hl.isError;
  const page = hl.data?.page_corrected ? hl.data.page : c.page;
  // no place known: the whole page is shown, scaled to the card width
  const wholePage = !scan && settled && rects.length === 0;
  const ps: [number, number] = (hl.data?.page_size as [number, number] | undefined) ?? natural ?? [612, 792];

  // crop region in PDF points: union of the rects plus `lines` lines above and below, never the whole page unless
  // the highlight itself spans most of it. On a spread (page much wider than tall) with the highlight inside one
  // half, the crop is that half.
  let x0 = 0;
  let y0 = 0;
  let cw = ps[0];
  let ch = wholePage ? ps[1] : ps[1] * 0.35;
  let hlTop = 0;
  if (rects.length > 0) {
    const ux0 = Math.min(...rects.map((r) => r.x0));
    const uy0 = Math.min(...rects.map((r) => r.y0));
    const ux1 = Math.max(...rects.map((r) => r.x1));
    const uy1 = Math.max(...rects.map((r) => r.y1));
    // line height = the smallest box (a box can be a whole block); the margin is capped at a tenth of the page
    const line = Math.max(8, Math.min(...rects.map((r) => r.y1 - r.y0)));
    const m = Math.min(line * lines, ps[1] * 0.1);
    y0 = Math.max(0, uy0 - m);
    ch = Math.min(ps[1], uy1 + m) - y0;
    const half = ps[0] / 2;
    const spread = ps[0] / ps[1] > SPREAD_ASPECT;
    const side = Math.floor(((ux0 + ux1) / 2) / half);
    const inHalf = spread && ux0 >= side * half - half * 0.04 && ux1 <= (side + 1) * half + half * 0.04;
    if (inHalf) {
      cw = half;
      x0 = side * half;
    } else {
      cw = Math.min(ps[0], Math.max(ux1 - ux0 + 24, ps[0] * 0.45));
      x0 = Math.min(Math.max(0, (ux0 + ux1) / 2 - cw / 2), ps[0] - cw);
    }
    hlTop = uy0 - y0;
  }
  const z = w > 0 ? w / cw : 0; // css px per PDF point
  const dpr = typeof window !== 'undefined' ? Math.max(2, window.devicePixelRatio || 1) : 2;
  const scale = Math.round(Math.min(3, Math.max(1, Math.ceil((z * dpr) / IMG_STEP - 1e-6) * IMG_STEP)) * 10) / 10;
  const src = near && settled && z > 0 ? imageUrl(c.doc, page, scale) : null;
  const fullH = ch * z;
  const clip = wholePage ? undefined : maxHeight;
  const boxH = clip ? Math.min(fullH, clip) : fullH;
  // when clipped, slide the picture so the highlighted area stays visible
  const shift = clip && fullH > clip ? Math.min(Math.max(0, hlTop * z - 24), fullH - clip) : 0;
  // reserve the final height before anything arrives: clipped cards are exactly maxHeight, open ones use an estimate
  const estH = w > 0 ? Math.round((132 * w) / (ps[0] * 0.45)) : 160;
  const skeletonH = rects.length > 0 ? Math.round(boxH) : maxHeight ? maxHeight : estH;

  return (
    <Box ref={wrapRef} data-testid={testId} style={{ width: '100%' }}>
      {wholePage && (
        <Text size="xs" c="dimmed" mb={6} data-testid="panel-no-highlight">
          {t.noExact}
        </Text>
      )}
      {!src && (
        <Box
          data-testid="panel-skeleton"
          style={{
            height: skeletonH,
            borderRadius: 6,
            background: 'light-dark(var(--mantine-color-gray-1), var(--mantine-color-dark-6))',
            display: 'grid',
            placeItems: 'center',
          }}
        >
          {near && <Loader size="xs" aria-label={t.loading} />}
        </Box>
      )}
      {src && (
        <Box
          data-testid="panel-excerpt-box"
          style={{
            position: 'relative',
            overflow: 'hidden',
            width: '100%',
            height: boxH,
            borderRadius: 6,
            border: '1px solid light-dark(var(--mantine-color-gray-3), var(--mantine-color-dark-4))',
            background: '#fff',
          }}
        >
          {loaded !== src && failed !== src && (
            <Box pos="absolute" inset={0} style={{ display: 'grid', placeItems: 'center' }}>
              <Loader size="sm" aria-label={t.loading} />
            </Box>
          )}
          {failed === src && (
            <Alert color="red" p="xs" data-testid="panel-image-error">
              {t.imageError}
            </Alert>
          )}
          <Box style={{ position: 'absolute', left: 0, top: -shift, width: '100%', height: fullH }}>
            <img
              key={src}
              src={src}
              alt=""
              data-testid="panel-page-image"
              draggable={false}
              onLoad={(e) => {
                const im = e.currentTarget;
                setLoaded(src);
                if (im.naturalWidth > 0) setNatural([im.naturalWidth / scale, im.naturalHeight / scale]);
              }}
              onError={() => setFailed(src)}
              style={{
                position: 'absolute',
                display: 'block',
                maxWidth: 'none',
                width: ps[0] * z,
                height: ps[1] * z,
                left: -x0 * z,
                top: -y0 * z,
                opacity: loaded === src ? 1 : 0,
              }}
            />
            {loaded === src && kind === 'exact' && rects.length > 0 && (
              <svg
                data-testid="panel-dim"
                aria-hidden
                viewBox={`0 0 ${ps[0] * z} ${ps[1] * z}`}
                preserveAspectRatio="none"
                style={{ position: 'absolute', left: -x0 * z, top: -y0 * z, width: ps[0] * z, height: ps[1] * z, pointerEvents: 'none' }}
              >
                <path
                  fillRule="evenodd"
                  fill="rgba(0,0,0,0.12)"
                  d={`M0 0H${ps[0] * z}V${ps[1] * z}H0Z ${rects
                    .map((r) => `M${r.x0 * z} ${r.y0 * z}h${(r.x1 - r.x0) * z}v${(r.y1 - r.y0) * z}h${-(r.x1 - r.x0) * z}Z`)
                    .join(' ')}`}
                />
              </svg>
            )}
            {loaded === src &&
              rects.map((r, i) => (
                <div
                  key={i}
                  data-testid="panel-highlight-rect"
                  data-kind={kind}
                  style={{
                    position: 'absolute',
                    left: (r.x0 - x0) * z,
                    top: (r.y0 - y0) * z,
                    width: (r.x1 - r.x0) * z,
                    height: (r.y1 - r.y0) * z,
                    boxSizing: 'border-box',
                    ...rectStyle(kind),
                    pointerEvents: 'none',
                  }}
                />
              ))}
          </Box>
        </Box>
      )}
    </Box>
  );
}

interface DocInfo {
  title: string;
  scan: boolean;
  /** recognised scan (OCR): the quote may contain recognition errors */
  ocr?: boolean;
}

/** One quote of the page in the list: readable text (translation first); the active one can switch to the original. */
function QuoteItem({
  item,
  index,
  active,
  onActivate,
  cardRef,
}: {
  item: PanelCitation;
  index: number;
  active: boolean;
  onActivate: () => void;
  cardRef: (el: HTMLDivElement | null) => void;
}) {
  const t = useT().panel;
  const [orig, setOrig] = useState(false);
  const tr = item.translation;
  const showTr = !!tr && !orig;
  return (
    <Box
      ref={cardRef}
      data-testid="panel-card"
      data-active={active || undefined}
      data-index={index}
      onClick={active ? undefined : onActivate}
      style={{
        borderRadius: 8,
        padding: '7px 10px',
        cursor: active ? undefined : 'pointer',
        border: `1px solid ${active ? 'var(--rm-hl)' : 'transparent'}`,
        background: active ? 'var(--rm-hl-soft)' : undefined,
        display: 'flex',
        gap: 9,
        alignItems: 'flex-start',
      }}
    >
      <span
        aria-hidden
        style={{
          width: 8,
          height: 8,
          borderRadius: 4,
          marginTop: 7,
          flex: '0 0 auto',
          background: active ? 'var(--mantine-color-orange-6)' : 'light-dark(var(--mantine-color-gray-4), var(--mantine-color-dark-3))',
        }}
      />
      <Box style={{ flex: 1, minWidth: 0 }}>
        <Text
          lh={1.5}
          lineClamp={active ? undefined : 2}
          style={{ fontSize: 14.5, overflowWrap: 'anywhere', fontStyle: tr && orig ? 'italic' : undefined }}
          data-testid={tr && orig ? 'panel-original' : 'panel-text'}
          data-kind={showTr ? 'translation' : 'original'}
        >
          {showTr ? tr : item.quote}
        </Text>
        {active && tr && (
          <Anchor
            component="button"
            type="button"
            size="xs"
            mt={2}
            onClick={(e) => {
              e.stopPropagation();
              setOrig((v) => !v);
            }}
            data-testid="panel-original-toggle"
          >
            {orig ? t.showTranslation : t.original}
          </Anchor>
        )}
      </Box>
    </Box>
  );
}

/** The quotes of one page: the page picture once (around the active quote), then the list of its quotes. */
function PageGroup({
  items,
  idx,
  active,
  info,
  onActivate,
  onOpenPage,
  cards,
}: {
  items: PanelCitation[];
  idx: number[];
  active: number;
  info: DocInfo;
  onActivate: (i: number) => void;
  onOpenPage: (item: PanelCitation, page: number) => void;
  cards: { current: (HTMLDivElement | null)[] };
}) {
  const t = useT().panel;
  const [zoom, setZoom] = useState(false);
  const cur = idx.includes(active) ? active : idx[0];
  const item = items[cur];
  const hlData = useHighlight(item, !info.scan).data;
  const shownPage = hlData?.page_corrected ? hlData.page : item.page;
  const title = t.pageTitle(info.title, shownPage) + (item.kind === 'figure' ? ` · ${t.figureShort}` : '');
  return (
    <Box data-testid="panel-group" style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
      <Group gap={6} wrap="nowrap" align="center">
        <Text size="sm" fw={600} lineClamp={2} style={{ flex: 1, minWidth: 0, overflowWrap: 'anywhere' }} title={title} data-testid="panel-title">
          {title}
        </Text>
        <Button size="compact-xs" variant="light" style={{ flex: '0 0 auto' }} onClick={() => onOpenPage(item, shownPage)} data-testid="panel-open-page">
          {t.openPage}
        </Button>
      </Group>
      <KindNotes c={item} scan={info.scan} />
      <Box
        onClick={() => setZoom(true)}
        style={{ cursor: 'zoom-in' }}
        role="button"
        aria-label={t.zoomLabel}
        tabIndex={0}
        onKeyDown={(e) => {
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault();
            setZoom(true);
          }
        }}
        data-testid="panel-zoom"
      >
        <Excerpt key={cur} c={item} scan={info.scan} />
      </Box>
      <Box style={{ display: 'flex', flexDirection: 'column', gap: 2 }} data-testid="panel-quotes">
        {idx.map((i) => (
          <QuoteItem
            key={`${items[i].quote}|${i}`}
            item={items[i]}
            index={i}
            active={i === active}
            onActivate={() => onActivate(i)}
            cardRef={(el) => {
              cards.current[i] = el;
            }}
          />
        ))}
      </Box>
      <Modal opened={zoom} onClose={() => setZoom(false)} size="min(900px, 92vw)" title={title} centered data-testid="panel-lightbox" zIndex={400}>
        {zoom && <KindNotes c={item} scan={info.scan} />}
        {zoom && <Excerpt c={item} scan={info.scan} lines={6} testId="lightbox-excerpt" />}
        <Group justify="flex-end" mt="sm">
          <Button
            variant="light"
            data-testid="lightbox-open-page"
            onClick={() => {
              setZoom(false);
              onOpenPage(item, shownPage);
            }}
          >
            {t.openPage}
          </Button>
        </Group>
      </Modal>
    </Box>
  );
}

/** Page tab label: the page where the quote was actually found (the highlight may correct a neighbouring page). */
function PageTabLabel({ item, scan, n }: { item: PanelCitation; scan: boolean; n: number }) {
  const t = useT().panel;
  const d = useHighlight(item, !scan).data;
  return <>{t.pageTab(d?.page_corrected ? d.page : item.page, n)}</>;
}

interface Props {
  state: PanelState;
  docInfo: (id: string) => DocInfo;
  pinned: boolean;
  onPin: () => void;
  onClose: () => void;
  onActivate: (index: number) => void;
  onOpenPage: (item: PanelCitation) => void;
  /** bottom sheet instead of a right column */
  sheet: boolean;
  width: number;
  onWidth: (w: number) => void;
}

const SLIDE_CSS = `@keyframes cp-in{from{transform:translateX(24px);opacity:0}to{transform:none;opacity:1}}@keyframes cp-up{from{transform:translateY(40px);opacity:0}to{transform:none;opacity:1}}.cp-in{animation:cp-in 160ms ease-out}.cp-up{animation:cp-up 180ms ease-out}@media (prefers-reduced-motion: reduce){.cp-in,.cp-up{animation:none}}`;

export function CitationPanel({ state, docInfo, pinned, onPin, onClose, onActivate, onOpenPage, sheet, width, onWidth }: Props) {
  const t = useT().panel;
  const { items, active } = state;
  const nPages = new Set(items.map((it) => `${it.doc}|${it.page}`)).size;
  const title = items[0]?.num != null ? t.answerTitle(items.length) : t.label;
  const [dragY, setDragY] = useState(0);
  const dragStart = useRef<number | null>(null);
  const cards = useRef<(HTMLDivElement | null)[]>([]);

  useEffect(() => {
    const onKey = (e: globalThis.KeyboardEvent) => {
      if (e.key === 'Escape' && !e.defaultPrevented && !document.querySelector('[data-testid="lightbox-excerpt"]')) onClose();
    };
    // capture phase: runs before the lightbox (a Modal) removes itself on the same key press
    window.addEventListener('keydown', onKey, true);
    return () => window.removeEventListener('keydown', onKey, true);
  }, [onClose]);

  // the active card comes into view (after the layout change of expanding it)
  // runs once per activation / new answer, never because sizes changed while images load
  const sig = items.map((it) => `${it.doc}|${it.page}|${it.quote}`).join('||');
  useEffect(() => {
    const id = window.setTimeout(() => {
      const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
      cards.current[active]?.scrollIntoView?.({ block: 'nearest', behavior: reduce ? 'auto' : 'smooth' });
    }, 30);
    return () => window.clearTimeout(id);
  }, [active, sig]);

  // column resize by dragging the left edge (pointer) or with the arrow keys
  const startW = useRef(width);
  const startX = useRef<number | null>(null);
  const clamp = (v: number) => Math.min(PANEL_MAX, Math.max(PANEL_MIN, v));
  const onResizeDown = (e: PointerEvent<HTMLDivElement>) => {
    e.currentTarget.setPointerCapture(e.pointerId);
    startX.current = e.clientX;
    startW.current = width;
  };
  const onResizeMove = (e: PointerEvent<HTMLDivElement>) => {
    if (startX.current == null) return;
    onWidth(clamp(startW.current + (startX.current - e.clientX)));
  };
  const onResizeUp = (e: PointerEvent<HTMLDivElement>) => {
    if (startX.current == null) return;
    const w = clamp(startW.current + (startX.current - e.clientX));
    startX.current = null;
    onWidth(w);
    savePanelWidth(w);
  };
  const onResizeKey = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
    e.preventDefault();
    const w = clamp(width + (e.key === 'ArrowLeft' ? 16 : -16));
    onWidth(w);
    savePanelWidth(w);
  };

  const header = (
    <Group gap={6} wrap="nowrap" px="sm" py={8} style={{ flex: '0 0 auto' }}>
      <Text size="sm" fw={700} lineClamp={2} style={{ flex: 1, minWidth: 0 }} data-testid="panel-heading">
        {title}
        {nPages > 1 && (
          <Text span size="xs" c="dimmed" fw={400} ml={6} data-testid="panel-pages-count">
            {t.pagesCount(items.length, nPages)}
          </Text>
        )}
      </Text>
      <ActionIcon
        variant={pinned ? 'filled' : 'subtle'}
        color={pinned ? 'blue' : 'gray'}
        size="md"
        aria-pressed={pinned}
        aria-label={pinned ? t.unpin : t.pin}
        title={pinned ? t.unpin : t.pin}
        onClick={onPin}
        data-testid="panel-pin"
      >
        <svg width="16" height="16" viewBox="0 0 16 16" fill="currentColor" aria-hidden>
          <path d="M5 1h6v1.5l-1 1V7l2 2.5V11H8.75v4h-1.5v-4H4V9.5L6 7V3.5l-1-1z" />
        </svg>
      </ActionIcon>
      <ActionIcon variant="subtle" color="gray" size="md" aria-label={t.close} title={t.close} onClick={onClose} data-testid="panel-close">
        ×
      </ActionIcon>
    </Group>
  );

  // quotes grouped by page, in the order the pages first appear in the answer
  const groups: { doc: string; page: number; idx: number[] }[] = [];
  items.forEach((it, i) => {
    const g = groups.find((x) => x.doc === it.doc && x.page === it.page);
    if (g) g.idx.push(i);
    else groups.push({ doc: it.doc, page: it.page, idx: [i] });
  });
  const cur = groups.find((g) => g.idx.includes(active)) ?? groups[0];
  const anyOcr = items.some((it) => docInfo(it.doc).ocr);
  const body = (
    <Box
      data-testid="panel-list"
      style={{ flex: 1, minHeight: 0, overflowY: 'auto', scrollbarGutter: 'stable', display: 'flex', flexDirection: 'column', gap: 10 }}
      px="sm"
      pb="sm"
    >
      {groups.length > 1 && (
        <Group gap={6} wrap="wrap" data-testid="panel-pages" role="tablist" aria-label={t.label}>
          {groups.map((g) => {
            const on = g === cur;
            return (
              <Button
                key={`${g.doc}|${g.page}`}
                size="compact-sm"
                radius="xl"
                variant={on ? 'filled' : 'default'}
                role="tab"
                aria-selected={on}
                onClick={() => onActivate(g.idx[0])}
                data-testid="panel-page-tab"
              >
                <PageTabLabel item={items[g.idx[0]]!} scan={docInfo(g.doc).scan} n={g.idx.length} />
              </Button>
            );
          })}
        </Group>
      )}
      {anyOcr && (
        <Text size="xs" c="dimmed" data-testid="panel-ocr-note">
          {t.scanNote}
        </Text>
      )}
      {cur && (
        <PageGroup
          key={`${cur.doc}|${cur.page}`}
          items={items}
          idx={cur.idx}
          active={active}
          info={docInfo(cur.doc)}
          onActivate={onActivate}
          onOpenPage={(it, pg) => onOpenPage(pg === it.page ? it : { ...it, page: pg })}
          cards={cards}
        />
      )}
    </Box>
  );

  const surface = 'light-dark(var(--mantine-color-gray-0), var(--mantine-color-dark-8))';
  const line = '1px solid light-dark(var(--mantine-color-gray-3), var(--mantine-color-dark-4))';

  if (sheet) {
    const down = (e: PointerEvent<HTMLDivElement>) => {
      e.currentTarget.setPointerCapture(e.pointerId);
      dragStart.current = e.clientY;
    };
    const move = (e: PointerEvent<HTMLDivElement>) => {
      if (dragStart.current != null) setDragY(Math.max(0, e.clientY - dragStart.current));
    };
    const up = () => {
      const far = dragY > 70;
      dragStart.current = null;
      setDragY(0);
      if (far) onClose();
    };
    return (
      <Box
        component="aside"
        role="complementary"
        aria-label={t.label}
        data-testid="citation-panel"
        data-mode="sheet"
        className="cp-up"
        style={{
          position: 'fixed',
          left: 0,
          right: 0,
          bottom: 0,
          height: '72vh',
          zIndex: 120,
          display: 'flex',
          flexDirection: 'column',
          background: surface,
          borderTop: line,
          borderRadius: '14px 14px 0 0',
          boxShadow: '0 -6px 24px rgba(0,0,0,0.18)',
          transform: dragY ? `translateY(${dragY}px)` : undefined,
        }}
      >
        <style>{SLIDE_CSS}</style>
        <div
          data-testid="panel-handle"
          role="presentation"
          aria-label={t.handle}
          onPointerDown={down}
          onPointerMove={move}
          onPointerUp={up}
          onPointerCancel={up}
          style={{ flex: '0 0 auto', padding: '8px 0 2px', display: 'grid', placeItems: 'center', touchAction: 'none', cursor: 'grab' }}
        >
          <div style={{ width: 40, height: 4, borderRadius: 2, background: 'var(--mantine-color-gray-5)' }} />
        </div>
        {header}
        {body}
      </Box>
    );
  }

  return (
    <Box
      component="aside"
      role="complementary"
      aria-label={t.label}
      data-testid="citation-panel"
      data-mode="column"
      data-width={Math.round(width)}
      className="cp-in"
      style={{
        position: 'sticky',
        top: HEADER_H,
        height: `calc(100vh - ${HEADER_H}px)`,
        width,
        flex: '0 0 auto',
        display: 'flex',
        flexDirection: 'column',
        background: surface,
        borderLeft: line,
      }}
    >
      <style>{SLIDE_CSS}</style>
      <div
        role="separator"
        aria-orientation="vertical"
        aria-label={t.resize}
        aria-valuemin={PANEL_MIN}
        aria-valuemax={PANEL_MAX}
        aria-valuenow={Math.round(width)}
        tabIndex={0}
        data-testid="panel-resize"
        onPointerDown={onResizeDown}
        onPointerMove={onResizeMove}
        onPointerUp={onResizeUp}
        onKeyDown={onResizeKey}
        style={{ position: 'absolute', left: -4, top: 0, bottom: 0, width: 8, cursor: 'col-resize', touchAction: 'none', zIndex: 2 }}
      />
      {header}
      {body}
    </Box>
  );
}
