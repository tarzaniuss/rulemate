import { createContext, useContext, type MouseEvent } from 'react';

export interface PanelCitation {
  doc: string;
  page: number;
  quote: string;
  /** retrieved chunk that verified the quote; sent to /highlight when present */
  chunk?: string | null;
  /** checked translation of the quote, when one can be shown */
  translation?: string | null;
  /** citation number inside the answer, when there is one */
  num?: number;
  /** 'figure' = a stored description of a figure (not a verbatim quote) */
  kind?: 'figure' | null;
}

export interface PanelState {
  items: PanelCitation[];
  active: number;
  /** key of the chat turn that owns the list (its chips and rows follow the active card) */
  owner: string | null;
}

export interface CitationPanelApi {
  state: PanelState | null;
  /** shows the list `items` with the card `active` expanded */
  open: (items: PanelCitation[], active: number, owner?: string | null) => void;
  activate: (index: number) => void;
  close: () => void;
  /** closes the panel unless it is pinned (called when a new question is sent) */
  closeUnlessPinned: () => void;
}

const noop: CitationPanelApi = {
  state: null,
  open: () => undefined,
  activate: () => undefined,
  close: () => undefined,
  closeUnlessPinned: () => undefined,
};

export const CitationPanelContext = createContext<CitationPanelApi>(noop);
export const useCitationPanel = () => useContext(CitationPanelContext);

/** Click handler for a "show in rules" link: a plain click opens the side panel, modified clicks keep the link. */
export function useSourceClick(): (e: MouseEvent, c: PanelCitation | null) => void {
  const { open } = useCitationPanel();
  return (e, c) => {
    if (!c || !c.quote || e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    open([c], 0, null);
  };
}
