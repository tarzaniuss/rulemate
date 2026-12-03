import { Badge, Container, Group, Loader, Stack, Text, Title } from '@mantine/core';
import { useQuery } from '@tanstack/react-query';
import { api } from '../api/client';
import { useT } from '../i18n';

function StateBadge({ value }: { value: 'ok' | 'error' }) {
  const t = useT();
  return (
    <Badge color={value === 'ok' ? 'green' : 'red'}>{t.status[value]}</Badge>
  );
}

export function StatusPage() {
  const t = useT();
  const { data, isLoading, isError } = useQuery({
    queryKey: ['status'],
    queryFn: async () => {
      const res = await api.GET('/api/status');
      if (!res.data) throw new Error('status failed');
      return res.data;
    },
  });

  return (
    <Container size="sm" py="md">
      <Stack>
        <Title order={2}>{t.appName}</Title>
        <Title order={4}>{t.status.title}</Title>
        {isLoading && <Loader size="sm" aria-label={t.status.loading} />}
        {isError && <Text c="red">{t.status.loadError}</Text>}
        {data && (
          <Stack gap="xs">
            <Text data-testid="version">
              {t.status.version}: {data.version}
            </Text>
            <Group>
              <Text>{t.status.db}</Text>
              <StateBadge value={data.db} />
            </Group>
            <Group>
              <Text>{t.status.qdrant}</Text>
              <StateBadge value={data.qdrant} />
            </Group>
          </Stack>
        )}
      </Stack>
    </Container>
  );
}
