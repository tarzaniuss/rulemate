import { ActionIcon, Anchor, Avatar, Box, Button, Group, Menu, SegmentedControl, Text, useComputedColorScheme, useMantineColorScheme } from '@mantine/core';
import { Link, Outlet } from 'react-router-dom';
import { LANGS, useLang, useT } from '../i18n';
import { useAuth } from '../state/auth';
import { saveSettings } from '../state/userSync';

export const HEADER_H = 52;

/** Shared frame: sticky header with the product name, language and theme switches. */
export function AppShell() {
  const all = useT();
  const t = all.shell;
  const { lang, setLang } = useLang();
  const { setColorScheme } = useMantineColorScheme();
  const scheme = useComputedColorScheme('light', { getInitialValueInEffect: false });
  const dark = scheme === 'dark';

  return (
    <Box mih="100vh">
      <Box
        component="header"
        data-testid="app-header"
        px="md"
        style={{
          position: 'sticky',
          top: 0,
          zIndex: 100,
          height: HEADER_H,
          display: 'flex',
          alignItems: 'center',
          background: 'var(--rm-surface)',
          borderBottom: '1px solid light-dark(var(--mantine-color-gray-3), var(--mantine-color-dark-4))',
        }}
      >
        <Group justify="space-between" wrap="nowrap" gap="xs" w="100%">
          <Anchor
            component={Link}
            to="/"
            underline="never"
            c="inherit"
            aria-label={all.appName}
            title={t.homeLink}
            data-testid="brand"
            style={{ minWidth: 0 }}
          >
            <Group gap={2} wrap="nowrap" align="center">
              <Box
                aria-hidden
                style={{
                  flex: '0 0 auto',
                  width: 28,
                  height: 28,
                  borderRadius: '50%',
                  background: 'var(--mantine-color-ink-7)',
                  boxShadow: '0 2px 0 var(--rm-ink-edge)',
                  color: '#fff',
                  fontFamily: 'var(--mantine-font-family-headings)',
                  fontWeight: 700,
                  fontSize: 14,
                  display: 'grid',
                  placeItems: 'center',
                }}
              >
                R
              </Box>
              <Text fw={700} size="lg" lh={1} ff="heading" data-testid="brand-name" aria-hidden>
                {all.appName.slice(1)}
              </Text>
            </Group>
          </Anchor>
          <Group gap="xs" wrap="nowrap" style={{ flex: '0 0 auto' }}>
            <SegmentedControl
              size="xs"
              data-testid="lang-switch"
              aria-label="Language"
              value={lang}
              onChange={(v) => setLang(v === 'en' ? 'en' : 'uk')}
              data={LANGS.map((l) => ({ value: l, label: l === 'uk' ? 'UA' : 'EN' }))}
            />
            <ActionIcon
              variant="default"
              size="lg"
              data-testid="theme-toggle"
              data-scheme={scheme}
              aria-label={dark ? t.themeToLight : t.themeToDark}
              title={dark ? t.themeToLight : t.themeToDark}
              onClick={() => {
                const next = dark ? 'light' : 'dark';
                setColorScheme(next);
                saveSettings({ theme: next }); // + the account, when signed in
              }}
            >
              {dark ? '☀' : '☾'}
            </ActionIcon>
            <ProfileButton />
          </Group>
        </Group>
      </Box>
      <Outlet />
    </Box>
  );
}

/** Guest: "Sign in"; signed in: the initial, with the name, email and "Sign out" in a menu. */
function ProfileButton() {
  const t = useT().auth;
  const { me, loading, openAuth, logout } = useAuth();
  if (loading) return null;
  if (!me)
    return (
      <Button size="xs" variant="filled" onClick={() => openAuth()} data-testid="sign-in">
        {t.signIn}
      </Button>
    );
  return (
    <Menu position="bottom-end" withinPortal>
      <Menu.Target>
        <ActionIcon variant="transparent" size="lg" radius="xl" aria-label={me.name} data-testid="profile-button">
          <Avatar size={32} radius="xl" color="ink" variant="filled">
            {me.name.trim().charAt(0).toUpperCase() || '?'}
          </Avatar>
        </ActionIcon>
      </Menu.Target>
      <Menu.Dropdown data-testid="profile-menu">
        <Menu.Label>
          <Text size="sm" fw={600} c="var(--mantine-color-text)" data-testid="profile-name">
            {me.name}
          </Text>
          <Text size="xs" c="dimmed">
            {me.email}
            {me.is_admin ? ` · ${t.admin}` : ''}
          </Text>
        </Menu.Label>
        <Menu.Divider />
        <Menu.Item component={Link} to="/profile" data-testid="profile-link">
          {t.profile}
        </Menu.Item>
        <Menu.Item onClick={() => void logout()} data-testid="sign-out">
          {t.logout}
        </Menu.Item>
      </Menu.Dropdown>
    </Menu>
  );
}

