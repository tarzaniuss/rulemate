import { useState, type ReactNode } from 'react';
import { Badge, Box, Button, Group, Text, Tooltip } from '@mantine/core';
import { useT } from '../i18n';

interface Props {
  quote: string;
  translation?: string | null;
  checked?: boolean | null;
  verified?: boolean | null;
  /** "Document, p. N" text shown in the single footer line */
  source: string;
  /** extra small items (expansion, unverified) placed after the source */
  extra?: ReactNode;
  /** the "in rules" link element */
  rulesLink: ReactNode;
  testId?: string;
}

/** Italic quote with one compact footer line: [badge] source · Original · In rules. */
export function QuoteText({ quote, translation, checked, verified, source, extra, rulesLink, testId }: Props) {
  const t = useT().quote;
  const [showOrigState, setShowOrig] = useState(false);
  const hasTr = !!translation && checked === true && verified !== false;
  const showOrig = !hasTr || showOrigState;
  return (
    <Box data-testid={testId}>
      <Text size="sm" fs="italic" style={{ overflowWrap: 'anywhere' }} data-testid="quote-text" data-lang-kind={showOrig ? 'original' : 'translation'}>
        {showOrig ? quote : translation}
      </Text>
      <Group gap={6} mt={2} align="center" data-testid="quote-footer">
        {hasTr && (
          <Tooltip label={showOrig ? t.originalTip : t.translationTip} events={{ hover: true, focus: true, touch: true }} withArrow>
            <Badge size="xs" variant="light" color="gray" radius="sm" tabIndex={0} data-testid="quote-label" style={{ cursor: 'help' }}>
              {showOrig ? t.original : t.translation}
            </Badge>
          </Tooltip>
        )}
        <Text size="xs" c="dimmed" style={{ overflowWrap: 'anywhere' }}>
          {source}
        </Text>
        {extra}
        {hasTr && (
          <>
            <Text size="xs" c="dimmed" aria-hidden>
              ·
            </Text>
            <Button size="compact-xs" variant="subtle" px={2} h={18} onClick={() => setShowOrig(!showOrig)} data-testid="quote-toggle">
              {showOrig ? t.showTranslation : t.showOriginal}
            </Button>
          </>
        )}
        <Text size="xs" c="dimmed" aria-hidden>
          ·
        </Text>
        {rulesLink}
      </Group>
    </Box>
  );
}
