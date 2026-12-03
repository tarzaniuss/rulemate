import { Badge, Group } from '@mantine/core';
import { useT } from '../i18n';

/** "Powered by BGG" mark; show it wherever BGG data or covers are displayed. */
export function BggCredit({
  href,
  testId = 'bgg-credit',
}: {
  href?: string | null;
  testId?: string;
}) {
  const t = useT().home;
  return (
    <Group gap={6} wrap="nowrap" data-testid={testId}>
      <Badge
        component="a"
        href={href || 'https://boardgamegeek.com'}
        target="_blank"
        rel="noreferrer"
        variant="outline"
        color="orange"
        size="xs"
        style={{ cursor: 'pointer' }}
      >
        {t.bggBadge}
      </Badge>
    </Group>
  );
}
