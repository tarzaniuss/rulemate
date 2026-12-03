import { useState } from 'react';
import { Alert, Button, Group, Paper, PasswordInput, Stack, Text, TextInput, Title } from '@mantine/core';
import { useQueryClient } from '@tanstack/react-query';
import { api } from '../api/client';
import { useT } from '../i18n';
import { useAuth, type Me } from '../state/auth';

const MIN_PASSWORD = 8;

/** The signed-in user's own page: change the name and the password (deleting the account is not offered yet). */
export function ProfilePage() {
  const t = useT().profile;
  const { me, loading, openAuth } = useAuth();
  if (loading) return null;
  if (!me)
    return (
      <Stack maw={520} mx="auto" mt="xl" data-testid="profile-guest">
        <Title order={2}>{t.title}</Title>
        <Text c="dimmed">{t.guest}</Text>
        <Group>
          <Button onClick={() => openAuth()}>{t.signIn}</Button>
        </Group>
      </Stack>
    );
  return <ProfileForms key={me.id} me={me} />;
}

function ProfileForms({ me }: { me: Me }) {
  const t = useT().profile;
  const qc = useQueryClient();
  const [name, setName] = useState(me.name);
  const [nameMsg, setNameMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [nameBusy, setNameBusy] = useState(false);

  const [current, setCurrent] = useState('');
  const [next, setNext] = useState('');
  const [pwMsg, setPwMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [pwBusy, setPwBusy] = useState(false);

  const saveName = async (e: React.FormEvent) => {
    e.preventDefault();
    setNameMsg(null);
    const v = name.trim();
    if (!v) return setNameMsg({ ok: false, text: t.errEmptyName });
    setNameBusy(true);
    const res = await api.PATCH('/api/me', { body: { name: v } }).catch(() => null);
    setNameBusy(false);
    if (!res?.data) return setNameMsg({ ok: false, text: t.errServer });
    qc.setQueryData<Me | null>(['me'], res.data);
    setNameMsg({ ok: true, text: t.nameSaved });
  };

  const savePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setPwMsg(null);
    if (!current) return setPwMsg({ ok: false, text: t.errCurrentEmpty });
    if (next.length < MIN_PASSWORD) return setPwMsg({ ok: false, text: t.errShort(MIN_PASSWORD) });
    setPwBusy(true);
    const res = await api.POST('/api/me/password', { body: { current, new: next } }).catch(() => null);
    setPwBusy(false);
    if (!res?.data) {
      const status = res?.response?.status;
      return setPwMsg({ ok: false, text: status === 403 ? t.errWrongCurrent : status === 422 ? t.errShort(MIN_PASSWORD) : t.errServer });
    }
    setCurrent('');
    setNext('');
    setPwMsg({ ok: true, text: t.passwordSaved });
  };

  return (
    <Stack maw={520} mx="auto" mt="md" gap="lg" data-testid="profile-page">
      <div>
        <Title order={2}>{t.title}</Title>
        <Text c="dimmed" size="sm" data-testid="profile-email">
          {me.email}
        </Text>
      </div>

      <Paper withBorder radius="md" p="lg" component="form" onSubmit={saveName}>
        <Stack gap="sm">
          <Text fw={600}>{t.nameTitle}</Text>
          <Group align="flex-end" wrap="nowrap" gap="sm">
            <TextInput
              style={{ flex: 1 }}
              label={t.nameLabel}
              value={name}
              maxLength={80}
              onChange={(e) => {
                setName(e.currentTarget.value);
                setNameMsg(null);
              }}
              data-testid="profile-name-input"
            />
            <Button type="submit" variant="default" loading={nameBusy} data-testid="profile-name-save">
              {t.save}
            </Button>
          </Group>
          {nameMsg && (
            <Text size="sm" c={nameMsg.ok ? 'green' : 'red'} data-testid="profile-name-msg">
              {nameMsg.text}
            </Text>
          )}
        </Stack>
      </Paper>

      <Paper withBorder radius="md" p="lg" component="form" onSubmit={savePassword}>
        <Stack gap="sm">
          <Text fw={600}>{t.passwordTitle}</Text>
          <PasswordInput
            label={t.currentPassword}
            value={current}
            autoComplete="current-password"
            onChange={(e) => {
              setCurrent(e.currentTarget.value);
              setPwMsg(null);
            }}
            data-testid="profile-current"
          />
          <PasswordInput
            label={t.newPassword}
            description={t.passwordHint(MIN_PASSWORD)}
            value={next}
            autoComplete="new-password"
            onChange={(e) => {
              setNext(e.currentTarget.value);
              setPwMsg(null);
            }}
            data-testid="profile-new"
          />
          <Group>
            <Button type="submit" variant="default" loading={pwBusy} data-testid="profile-password-save">
              {t.changePassword}
            </Button>
          </Group>
          {pwMsg &&
            (pwMsg.ok ? (
              <Alert color="green" variant="light" data-testid="profile-password-msg">
                {pwMsg.text}
              </Alert>
            ) : (
              <Text size="sm" c="red" data-testid="profile-password-msg">
                {pwMsg.text}
              </Text>
            ))}
        </Stack>
      </Paper>
    </Stack>
  );
}
