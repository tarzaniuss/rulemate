import { lazy, Suspense, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { Anchor, Badge, Box, Button, Group, Loader, Menu, NumberInput, Stack, Text } from '@mantine/core';
import { useQuery } from '@tanstack/react-query';
import { useMediaQuery } from '@mantine/hooks';
import { PageStrip } from './PageStrip';
import { api } from '../api/client';
import type { components } from '../api/schema';
import { useT } from '../i18n';
import { rectStyle } from '../utils/highlightKind';

const PdfPageFallback = lazy(() => import('./PdfPageFallback'));

type GameDocument = components['schemas']['GameDocument'];

const MAX_WIDTH = 900;
const MIN_SCALE = 0.5;
const MAX_SCALE = 3;
const IMG_STEP = 0.2;
/** Server-side render scale: wide enough for the displayed width on this screen, in 0.2 steps, 1.0-3.0. */
const imageScale = (cssWidth: number, naturalW: number, dpr: number) => {
  const need = (cssWidth * dpr) / Math.max(1, naturalW);
  const stepped = Math.ceil(need / IMG_STEP - 1e-6) * IMG_STEP;
  return Math.round(Math.min(3, Math.max(1, stepped)) * 10) / 10;
};
const imageUrl = (id: string, page: number, scale: number) =>
  `/api/documents/${encodeURIComponent(id)}/page-image?page=${page}&scale=${scale}`;
/** Bottom of the app's sticky header on screen (0 if there is none). */
const headerBottom = () => {
  const h = document.querySelector('header');
  const pos = h ? getComputedStyle(h).position : '';
  return h && (pos === 'sticky' || pos === 'fixed') ? h.getBoundingClientRect().bottom : 0;
};
const clampScale = (v: number) => (Number.isFinite(v) ? Math.min(MAX_SCALE, Math.max(MIN_SCALE, +v.toFixed(3))) : 1);

interface Props {
  docs: GameDocument[];
  initialDoc: string | null;
  initialPage: number | null;
  initialQuote: string | null;
  initialChunk?: string | null;
  onConsumed?: () => void;
}

const SHOW_MS = 10000;
const FADE_MS = 1000;
type Phase = 'on' | 'fading' | 'off';

/** A PDF can be read as soon as it exists (not `new`); scans and failed indexing do not block reading. */
const openable = (d: GameDocument) =>
  d.status === 'ready' || d.status === 'preparing' || d.status === 'failed' || d.status === 'unsupported_scan';

export function RulesPanel({ docs, initialDoc, initialPage, initialQuote, initialChunk, onConsumed }: Props) {
  const t = useT().rules;
  const wideStrip = useMediaQuery('(min-width: 700px)', undefined, { getInitialValueInEffect: false });
  const tp = useT().panel;
  const firstOpenable = docs.find((d) => d.role === 'base' && openable(d)) ?? docs.find(openable);
  const start = docs.find((d) => d.id === initialDoc && openable(d)) ?? firstOpenable;
  const fromLink = !!start && start.id === initialDoc;
  const [docId, setDocId] = useState<string | null>(start?.id ?? null);
  const [page, setPage] = useState<number>(fromLink && initialPage ? initialPage : 1);
  // null = fit width (scale derived from the container); a number = manual scale
  const [manual, setManual] = useState<number | null>(null);
  const [natural, setNatural] = useState<[number, number]>([612, 792]);
  const [width, setWidth] = useState(0);
  const wrapRef = useRef<HTMLDivElement>(null);
  const markRef = useRef<HTMLDivElement>(null);

  // the quote highlight belongs to one (doc, page, quote); any navigation drops it
  const [target, setTarget] = useState<{ doc: string; page: number; quote: string; chunk: string | null } | null>(() =>
    fromLink && initialDoc && initialPage && initialQuote ? { doc: initialDoc, page: initialPage, quote: initialQuote, chunk: initialChunk ?? null } : null,
  );
  const [phase, setPhase] = useState<Phase>('on');
  const isScan = docs.find((d) => d.id === target?.doc)?.status === 'unsupported_scan';

  useLayoutEffect(() => {
    const el = wrapRef.current;
    if (!el) return;
    const update = () => setWidth(el.clientWidth);
    update();
    const ro = new ResizeObserver(update);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const hl = useQuery({
    queryKey: ['highlight', target?.doc, target?.page, target?.quote, target?.chunk ?? null],
    enabled: !!target && !isScan,
    retry: false,
    queryFn: async () => {
      const res = await api.GET('/api/documents/{document_id}/highlight', {
        params: { path: { document_id: target!.doc }, query: { page: target!.page, quote: target!.quote, ...(target!.chunk ? { chunk_id: target!.chunk } : {}) } },
      });
      if (!res.data) throw new Error('highlight failed');
      return res.data;
    },
  });
  // the backend may find the quote on a neighbouring page: that page is shown
  const resolvedPage = hl.data?.page_corrected ? hl.data.page : target?.page;
  const kind = hl.data?.kind ?? 'exact';
  const wantHighlight = !!target && !isScan && docId === target.doc && page === resolvedPage;
  if (target && hl.data?.page_corrected && page === target.page && hl.data.page !== page) setPage(hl.data.page);
  const allRects = wantHighlight && kind !== 'none' ? (hl.data?.rects ?? []) : [];
  const rects = phase === 'off' ? [] : allRects;
  const highlightFailed = (!!target && !isScan && docId === target.doc && page === target.page && hl.isError) || (wantHighlight && hl.isSuccess && allRects.length === 0);
  const settled = !!target && (isScan || hl.isSuccess || hl.isError);
  const consumedRef = useRef(false);
  useEffect(() => {
    if (!settled || consumedRef.current) return;
    consumedRef.current = true;
    onConsumed?.();
  }, [settled, onConsumed]);

  useEffect(() => {
    if (!target || allRects.length === 0 || phase !== 'on') return;
    const a = setTimeout(() => setPhase('fading'), SHOW_MS);
    return () => clearTimeout(a);
  }, [target, allRects.length, phase]);
  useEffect(() => {
    if (phase !== 'fading') return;
    const b = setTimeout(() => setPhase('off'), FADE_MS);
    return () => clearTimeout(b);
  }, [phase]);
  const dismiss = () => setPhase('off');
  useEffect(() => {
    if (allRects.length === 0 || phase === 'off') return;
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setPhase('off');
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [allRects.length, phase]);

  const [rendered, setRendered] = useState<string | null>(null);
  const [imgError, setImgError] = useState<string | null>(null);
  const [loadedSrc, setLoadedSrc] = useState<string | null>(null);
  const [lastLoaded, setLastLoaded] = useState<{ key: string; src: string } | null>(null);
  // the page box has a 1px border on each side (content-box): leave room for it, or a needless scrollbar appears
  const fit = clampScale(Math.min(width - 2, MAX_WIDTH) / natural[0]);
  const scale = manual ?? fit;
  const pageKey = `${docId}|${page}|${scale}`;
  const imgSrcNow = docId ? imageUrl(docId, page, imageScale(natural[0] * scale, natural[0], typeof window !== 'undefined' ? window.devicePixelRatio || 1 : 1)) : null;
  const boxWKey = Math.round(natural[0] * scale);
  const pageReady = rendered === pageKey || (!!imgSrcNow && loadedSrc === imgSrcNow);
  const scrolledFor = useRef<object | null>(null);
  const [scrollDone, setScrollDone] = useState<object | null>(null);
  // once per navigation: bring the highlighted area to the middle of the screen (never on later zoom/scroll)
  useEffect(() => {
    if (!target || !wantHighlight || allRects.length === 0 || !pageReady || scrolledFor.current === target) return;
    const tg = target;
    let raf2 = 0;
    let doneTimer: ReturnType<typeof setTimeout> | undefined;
    const raf1 = requestAnimationFrame(() => {
      raf2 = requestAnimationFrame(() => {
        const el = markRef.current;
        if (!el || scrolledFor.current === tg) return;
        scrolledFor.current = tg;
        const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
        const tall = el.getBoundingClientRect().height > window.innerHeight * 0.8;
        el.scrollIntoView?.({ block: tall ? 'start' : 'center', behavior: reduce ? 'auto' : 'smooth' });
        doneTimer = setTimeout(() => setScrollDone(tg), reduce ? 0 : 900);
      });
    });
    return () => {
      cancelAnimationFrame(raf1);
      cancelAnimationFrame(raf2);
      clearTimeout(doneTimer);
    };
  }, [target, wantHighlight, allRects.length, pageReady, boxWKey]);

  const doc = docs.find((d) => d.id === docId);
  const total = doc?.pages ?? null;
  const go = (p: number) => {
    setTarget(null);
    setPage(Math.max(1, total ? Math.min(total, p) : p));
  };
  const heavy = !!doc?.heavy;
  const dpr = typeof window !== 'undefined' ? window.devicePixelRatio || 1 : 1;
  const imgScale = imageScale(natural[0] * scale, natural[0], dpr);
  const imgSrc = docId ? imageUrl(docId, page, imgScale) : null;
  useEffect(() => {
    if (!docId) return;
    const last = total ?? Infinity;
    for (const p of [page - 1, page + 1, page + 2]) {
      if (p < 1 || p > last) continue;
      const im = new Image();
      im.src = imageUrl(docId, p, imgScale);
    }
  }, [docId, page, imgScale, total]);
  const fallback = !!imgSrc && imgError === imgSrc;
  const boxW = natural[0] * scale;
  const boxH = natural[1] * scale;
  // zoom keeps one point of the page where it is on screen: the cursor (Ctrl+wheel) or the middle of the visible part
  const boxRef = useRef<HTMLDivElement>(null);
  const anchorRef = useRef<{ fx: number; fy: number; px: number; py: number; centre: boolean } | null>(null);
  const zoomTo = (next: number, cx?: number, cy?: number) => {
    const v = clampScale(Math.round(next * 100) / 100);
    const box = boxRef.current;
    const wrap = wrapRef.current;
    if (box && wrap) {
      const r = box.getBoundingClientRect();
      const w = wrap.getBoundingClientRect();
      const left = Math.max(r.left, w.left, 0);
      const right = Math.min(r.right, w.right, window.innerWidth);
      const top = Math.max(r.top, w.top, 0);
      const bottom = Math.min(r.bottom, w.bottom, window.innerHeight);
      const px = cx ?? (left + right) / 2;
      const py = cy ?? (top + bottom) / 2;
      const cl = (x: number) => Math.min(1, Math.max(0, x));
      anchorRef.current = { fx: cl((px - r.left) / r.width), fy: cl((py - r.top) / r.height), px, py, centre: cx === undefined };
    }
    setManual(v);
  };
  const zoomBy = (d: number) => zoomTo(scale * (d > 0 ? 1.25 : 0.8));
  useLayoutEffect(() => {
    const a = anchorRef.current;
    const box = boxRef.current;
    const wrap = wrapRef.current;
    if (!a || !box || !wrap) return;
    anchorRef.current = null;
    if (wrap.dataset.zoomed === 'true') {
      // the zoomed viewer fills the screen under the sticky app header and the toolbar: bring the toolbar up
      const hb = headerBottom();
      const tb = toolbarRef.current?.getBoundingClientRect();
      const shift = tb ? Math.max(0, tb.top - hb - 8) : 0;
      if (shift > 0) {
        window.scrollBy(0, shift);
        a.py -= shift;
      }
    }
    const r = box.getBoundingClientRect();
    if (a.centre) {
      // buttons: the same page point goes to the middle of the (possibly new) visible area
      const w = wrap.getBoundingClientRect();
      a.px = (Math.max(w.left, 0) + Math.min(w.right, window.innerWidth)) / 2;
      a.py = (Math.max(w.top, headerBottom()) + Math.min(w.bottom, window.innerHeight)) / 2;
    }
    const dx = r.left + a.fx * r.width - a.px;
    const dy = r.top + a.fy * r.height - a.py;
    wrap.scrollLeft += dx;
    if (wrap.scrollHeight > wrap.clientHeight + 1) wrap.scrollTop += dy;
    else window.scrollBy(0, dy);
  }, [scale]);
  // Ctrl + wheel (and the touchpad pinch, which arrives as Ctrl + wheel) zooms the page, not the browser
  useEffect(() => {
    const wrap = wrapRef.current;
    if (!wrap) return;
    const onWheel = (e: WheelEvent) => {
      if (!e.ctrlKey) return;
      e.preventDefault();
      zoomTo(scale * Math.exp(-e.deltaY * 0.002), e.clientX, e.clientY);
    };
    wrap.addEventListener('wheel', onWheel, { passive: false });
    return () => wrap.removeEventListener('wheel', onWheel);
  });
  // a zoomed page (wider than the viewer) gets its own scroll area with both scrollbars on screen, and can be dragged
  const zoomed = boxW > width + 1;
  const toolbarRef = useRef<HTMLDivElement>(null);
  // screen height left for the zoomed viewer: below the sticky header and the toolbar
  const [chrome, setChrome] = useState(120);
  useLayoutEffect(() => {
    if (!zoomed) return;
    const tb = toolbarRef.current?.getBoundingClientRect();
    const c = Math.round(Math.max(0, headerBottom()) + (tb?.height ?? 30) + 28 + 14); // + the frame's padding and border
    if (c !== chrome) setChrome(c);
  }, [zoomed, chrome]);
  const drag = useRef<{ x: number; y: number; l: number; t: number; moved: boolean } | null>(null);
  const [dragging, setDragging] = useState(false);
  const fileUrl = docId ? `/api/documents/${encodeURIComponent(docId)}/pdf` : null;
  const ps = hl.data?.page_size;

  const union = (() => {
    if (!ps || rects.length === 0) return null;
    const f = rects[0]!;
    return { x0: f.x0, y0: f.y0, x1: f.x1, y1: f.y1 };
  })();
  const renderAnchor = () =>
    union && ps ? (
      <div
        ref={markRef}
        data-testid="highlight-anchor"
        aria-hidden
        style={{
          position: 'absolute',
          pointerEvents: 'none',
          visibility: 'hidden',
          scrollMarginTop: 72,
          left: `${(union.x0 / ps[0]) * 100}%`,
          top: `${(union.y0 / ps[1]) * 100}%`,
          width: `${((union.x1 - union.x0) / ps[0]) * 100}%`,
          height: `${((union.y1 - union.y0) / ps[1]) * 100}%`,
        }}
      />
    ) : null;

  const renderRect = (r: { x0: number; y0: number; x1: number; y1: number }, i: number) => (
    <div
      key={i}
      data-testid="highlight-rect"
      data-kind={kind}
      aria-label={t.highlightLabel}
      onClick={dismiss}
      style={{
        position: 'absolute',
        left: `${(r.x0 / (ps?.[0] ?? 1)) * 100}%`,
        top: `${(r.y0 / (ps?.[1] ?? 1)) * 100}%`,
        width: `${((r.x1 - r.x0) / (ps?.[0] ?? 1)) * 100}%`,
        height: `${((r.y1 - r.y0) / (ps?.[1] ?? 1)) * 100}%`,
        boxSizing: 'border-box',
        ...rectStyle(kind),
        cursor: 'pointer',
        animation: phase === 'on' ? 'rules-hl-pulse 0.75s ease-in-out 2' : undefined,
        opacity: phase === 'fading' ? 0 : 1,
        transition: `opacity ${FADE_MS}ms ease`,
      }}
    />
  );

  if (!firstOpenable)
    return (
      <Text c="dimmed" data-testid="rules-empty">
        {t.noDocs}
      </Text>
    );

  return (
    <Stack gap="sm" data-testid="rules-panel">
      <style>{`@keyframes rules-hl-pulse{0%,100%{box-shadow:0 0 0 0 rgba(255,160,0,0)}50%{box-shadow:0 0 0 6px rgba(255,160,0,.85),0 0 14px 6px rgba(255,160,0,.6)}}@media (prefers-reduced-motion: reduce){[data-testid="highlight-rect"]{animation:none !important}}`}</style>
      {(() => {
        // one drop-down list of the documents, the same on a phone and on a PC
        const tagOf = (d: GameDocument) =>
          d.status === 'unsupported_scan' ? t.scanTag : d.ocr ? t.ocrTag : !openable(d) ? t.unavailableTag : d.role === 'base' ? t.baseTag : null;
        const label = (d: GameDocument) => {
          const tag = tagOf(d);
          return `${d.title}${tag ? ` · ${tag}` : ''}`;
        };
        const cur = docs.find((d) => d.id === docId);
        if (docs.length < 2)
          return cur ? (
            <Text size="sm" fw={600} data-testid="rules-doc-single">
              {label(cur)}
            </Text>
          ) : null;
        return (
          <Menu position="bottom-start" withinPortal width="target" offset={4}>
            <Menu.Target>
              <Button
                variant="default"
                radius="md"
                justify="space-between"
                fullWidth
                maw={460}
                aria-label={t.documents}
                data-testid="rules-doc-picker"
                rightSection={
                  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
                    <path d="M6 9l6 6l6 -6" />
                  </svg>
                }
                styles={{ label: { overflow: 'hidden', textOverflow: 'ellipsis' } }}
              >
                {cur ? label(cur) : t.documents}
              </Button>
            </Menu.Target>
            <Menu.Dropdown data-testid="rules-doc-menu">
              {docs.map((d) => (
                <Menu.Item
                  key={d.id}
                  disabled={!openable(d)}
                  aria-current={d.id === docId ? 'true' : undefined}
                  data-testid={`rules-doc-${d.id}`}
                  rightSection={d.pages ? <Text size="xs" c="dimmed">{d.pages} {t.pagesShort}</Text> : null}
                  style={d.id === docId ? { background: 'var(--mantine-primary-color-light)', color: 'var(--mantine-primary-color-light-color)' } : undefined}
                  onClick={() => {
                    setTarget(null);
                    setDocId(d.id);
                    setPage(1);
                  }}
                >
                  {label(d)}
                </Menu.Item>
              ))}
            </Menu.Dropdown>
          </Menu>
        );
      })()}

      <Group ref={toolbarRef} gap={6} wrap="wrap" align="center" data-testid="rules-toolbar">
        <Button
          size="compact-md"
          variant="default"
          aria-label={t.prev}
          disabled={page <= 1}
          onClick={() => go(page - 1)}
          data-testid="rules-prev"
        >
          ‹
        </Button>
        <NumberInput
          size="xs"
          w={64}
          min={1}
          max={total ?? undefined}
          hideControls
          clampBehavior="strict"
          value={page}
          aria-label={t.pageLabel}
          data-testid="rules-page-input"
          onChange={(v) => typeof v === 'number' && go(v)}
        />
        <Text size="sm" data-testid="rules-page-total">
          {total ? `${t.of} ${total}` : ''}
        </Text>
        <Button
          size="compact-md"
          variant="default"
          aria-label={t.next}
          disabled={!!total && page >= total}
          onClick={() => go(page + 1)}
          data-testid="rules-next"
        >
          ›
        </Button>
        <Group gap={4} ml="auto">
          <Button
            size="compact-md"
            variant="default"
            aria-label={t.zoomOut}
            onClick={() => zoomBy(-0.25)}
          >
            −
          </Button>
          <Button size="compact-md" variant="default" onClick={() => setManual(null)} data-testid="rules-fit">
            {t.fitWidth}
          </Button>
          <Button
            size="compact-md"
            variant="default"
            aria-label={t.zoomIn}
            onClick={() => zoomBy(0.25)}
          >
            +
          </Button>
        </Group>
      </Group>

      {allRects.length > 0 && (
        <Group gap={6}>
          {kind === 'approx' && (
            <Badge
              size="sm"
              variant="light"
              color="orange"
              data-testid="highlight-kind-approx"
              title={hl.data?.coverage != null ? tp.coverageTip(Math.round(hl.data.coverage * 100)) : undefined}
            >
              {tp.kindApprox}
            </Badge>
          )}
          {kind === 'chunk' && (
            <Badge size="sm" variant="light" color="orange" data-testid="highlight-kind-chunk">
              {tp.kindChunk}
            </Badge>
          )}
          {phase === 'off' ? (
            <Button size="compact-sm" variant="light" onClick={() => setPhase('on')} data-testid="highlight-restore">
              {t.highlightRestore}
            </Button>
          ) : (
            <Button size="compact-sm" variant="light" color="yellow" onClick={dismiss} data-testid="highlight-clear">
              × {t.highlightClear}
            </Button>
          )}
        </Group>
      )}

      {highlightFailed && (
        <Text size="xs" c="dimmed" data-testid="highlight-failed">
          {t.highlightFailed}
        </Text>
      )}

      <Box
        // one frame like a PDF reader: a grey canvas with the page strip on the left (or on top) and the page on it
        style={{
          display: 'flex',
          flexDirection: wideStrip ? 'row' : 'column',
          alignItems: 'stretch',
          background: 'var(--mantine-color-default-hover)',
          border: '1px solid var(--mantine-color-default-border)',
          borderRadius: 8,
        }}
        data-testid="rules-body"
      >
      {docId && total && total > 1 ? (
        <Box
          style={
            wideStrip
              ? { flex: 'none', borderRight: '1px solid var(--mantine-color-default-border)' }
              : { borderBottom: '1px solid var(--mantine-color-default-border)' }
          }
        >
        <PageStrip
          docId={docId}
          total={total}
          page={page}
          ratio={natural[0] / natural[1]}
          vertical={!!wideStrip}
          maxHeight={boxH + 2}
          label={t.pages}
          pageLabel={t.pageN}
          onPick={go}
        />
        </Box>
      ) : null}
      <Box style={{ flex: 1, minWidth: 0, padding: wideStrip ? 12 : 8 }}>
      <Box
        ref={wrapRef}
        style={
          zoomed
            ? { flex: 1, minWidth: 0, width: '100%', height: `calc(100dvh - ${chrome}px)`, minHeight: 320, overflow: 'auto', cursor: dragging ? 'grabbing' : 'grab', overscrollBehavior: 'contain' }
            : { flex: 1, minWidth: 0, width: '100%', overflowX: 'auto', paddingBottom: target ? '40vh' : 16 }   // room to bring a quote near the page bottom to the middle
        }
        onPointerDown={(e) => {
          const wrap = wrapRef.current;
          if (!zoomed || !wrap || e.pointerType !== 'mouse' || e.button !== 0) return;
          drag.current = { x: e.clientX, y: e.clientY, l: wrap.scrollLeft, t: wrap.scrollTop, moved: false };
        }}
        onPointerMove={(e) => {
          const d = drag.current;
          const wrap = wrapRef.current;
          if (!d || !wrap) return;
          if (!d.moved && Math.hypot(e.clientX - d.x, e.clientY - d.y) < 4) return;
          if (!d.moved) {
            d.moved = true;
            setDragging(true);
            wrap.setPointerCapture?.(e.pointerId);
          }
          wrap.scrollLeft = d.l - (e.clientX - d.x);
          wrap.scrollTop = d.t - (e.clientY - d.y);
        }}
        onPointerUp={() => {
          drag.current = null;
          setDragging(false);
        }}
        onPointerCancel={() => {
          drag.current = null;
          setDragging(false);
        }}
        data-zoomed={zoomed ? 'true' : undefined}
        data-testid="rules-viewer" data-page={page} data-scrolled={!!target && scrollDone === target ? 'true' : undefined}>
        {imgSrc && width > 0 && imgError !== imgSrc && (
          <Box
            ref={boxRef}
            pos="relative"
            mx={boxW < width ? 'auto' : undefined}
            data-testid="rules-image-box"
            style={{
              width: boxW,
              height: boxH,
              border: '1px solid var(--mantine-color-gray-3)',
              boxSizing: 'content-box',
              background: 'var(--mantine-color-gray-1)',
            }}
          >
            {loadedSrc !== imgSrc && lastLoaded?.key === `${docId}|${page}` && (
              // the same page at the previous zoom stays visible (stretched) until the sharper image arrives: no blink
              <img src={lastLoaded.src} alt="" aria-hidden draggable={false} style={{ position: 'absolute', inset: 0, width: '100%', height: '100%' }} />
            )}
            {loadedSrc !== imgSrc && lastLoaded?.key !== `${docId}|${page}` && (
              <Box pos="absolute" inset={0} style={{ display: 'grid', placeItems: 'center' }} data-testid="rules-image-skeleton">
                <Loader size="sm" aria-label={t.loadingPage} />
              </Box>
            )}
            <img
              key={imgSrc}
              src={imgSrc}
              alt={`${t.pageLabel} ${page}`}
              data-testid="rules-page-image"
              draggable={false}
              onLoad={(e) => {
                const im = e.currentTarget;
                const w = im.naturalWidth / imgScale;
                const h = im.naturalHeight / imgScale;
                if (w > 0 && h > 0) setNatural((n) => (Math.abs(n[0] - w) < 0.5 && Math.abs(n[1] - h) < 0.5 ? n : [w, h]));
                setLoadedSrc(imgSrc);
                setLastLoaded({ key: `${docId}|${page}`, src: imgSrc });
                setRendered(pageKey);
              }}
              onError={() => setImgError(imgSrc)}
              style={{ display: 'block', position: 'relative', width: '100%', height: '100%', opacity: loadedSrc === imgSrc ? 1 : 0 }}
            />
            {renderAnchor()}
            {rects.map((r, i) => renderRect(r, i))}
          </Box>
        )}
        {fallback && fileUrl && width > 0 && (
          <Box
            pos="relative"
            mx={boxW < width ? 'auto' : undefined}
            data-testid="rules-fallback-box"
            style={{ width: boxW, height: boxH, border: '1px solid var(--mantine-color-gray-3)', boxSizing: 'content-box' }}
          >
            <Suspense fallback={<Loader size="sm" aria-label={t.loadingPdf} />}>
              <PdfPageFallback
                file={fileUrl}
                page={page}
                scale={scale}
                loadingLabel={t.loadingPdf}
                errorText={t.loadError}
                onSize={(w, h) => setNatural((n) => (n[0] === w && n[1] === h ? n : [w, h]))}
                onRendered={() => setRendered(pageKey)}
              />
            </Suspense>
            {renderAnchor()}
            {rects.map((r, i) => renderRect(r, i))}
          </Box>
        )}
        {heavy && docId && (
          <Group gap={6} mt={6} data-testid="rules-heavy-note">
            <Text size="xs" c="dimmed">
              {t.fastMode}
            </Text>
            <Anchor size="xs" href={fileUrl ?? undefined} target="_blank" rel="noreferrer" data-testid="rules-open-original">
              {t.openOriginal}
            </Anchor>
          </Group>
        )}
      </Box>
      </Box>
      </Box>
    </Stack>
  );
}
