import type { CSSProperties } from 'react';
import type { components } from '../api/schema';

export type HighlightKind = components['schemas']['HighlightResponse']['kind'];

/** Look of one highlight rectangle for each way the backend found it. */
export function rectStyle(kind: HighlightKind): CSSProperties {
  const color = 'light-dark(#E8590C, #FF8A3D)';
  switch (kind) {
    case 'approx':
      return { background: 'rgba(255, 140, 0, 0.14)', border: `2px dashed ${color}`, borderRadius: 3, mixBlendMode: 'multiply' };
    case 'chunk':
      return { background: 'rgba(255, 140, 0, 0.06)', border: `1px dashed ${color}`, borderRadius: 3, mixBlendMode: 'multiply' };
    default:
      return { background: 'rgba(255, 140, 0, 0.28)', border: `2px solid ${color}`, borderRadius: 3, mixBlendMode: 'multiply' };
  }
}
