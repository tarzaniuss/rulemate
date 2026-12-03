import { Badge, Loader, Text, Tooltip } from '@mantine/core';
import type { components } from '../api/schema';
import { useT } from '../i18n';

type Und = components['schemas']['UnderstandingStatus'];

/** Quiet status of the background "understanding" job. Nothing when ready or unknown.
 *  variant "badge": small pill for cover tiles; "line": inline text for the game header. */
export function UnderstandingBadge({
  value,
  variant,
}: {
  value: Und | null | undefined;
  variant: 'badge' | 'line';
}) {
  const t = useT().understanding;
  if (!value || value.status === 'ready') return null;
  const building = value.status === 'building';
  const label = building ? (value.progress ? t.buildingPct(value.progress) : t.building) : t[value.status];
  const hint = building ? t.buildingHint : value.status === 'failed' ? t.failedHint : t.missingHint;
  if (variant === 'badge') {
    return (
      <Tooltip label={hint} multiline w={220} withArrow events={{ hover: true, focus: true, touch: true }}>
        {building ? (
          <Badge
            size="sm"
            variant="filled"
            color="dark"
            leftSection={<Loader size={9} color="white" />}
            data-testid="understanding-badge"
            data-state={value.status}
            style={{ position: 'absolute', left: 6, bottom: 6, textTransform: 'none' }}
          >
            {label}
          </Badge>
        ) : (
          <Badge
            size="xs"
            variant="default"
            data-testid="understanding-badge"
            data-state={value.status}
            aria-label={label}
            tabIndex={0}
            style={{ position: 'absolute', left: 6, bottom: 6, textTransform: 'none', opacity: 0.85 }}
          >
            ·
          </Badge>
        )}
      </Tooltip>
    );
  }
  return (
    <Tooltip label={hint} multiline w={240} withArrow events={{ hover: true, focus: true, touch: true }}>
      <Text
        size="xs"
        c="dimmed"
        tabIndex={0}
        data-testid="understanding-note"
        data-state={value.status}
        style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}
      >
        {building && <Loader size={10} />}
        {label}
      </Text>
    </Tooltip>
  );
}
