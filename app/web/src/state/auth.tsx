import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { Alert, Anchor, Button, Modal, PasswordInput, Stack, Text, TextInput } from '@mantine/core';
import { useMantineColorScheme } from '@mantine/core';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../api/client';
import type { components } from '../api/schema';
import { useLang, useT } from '../i18n';
import { forgetLocal, pullState, setSignedIn } from './userSync';

export type Me = components['schemas']['Me'];

interface AuthCtx {
  me: Me | null;
  loading: boolean;
  /** Open the sign-in window; `reason` says why it is needed (e.g. "to add a game"). */
  openAuth: (reason?: string) => void;
  logout: () => Promise<void>;
}

const Ctx = createContext<AuthCtx>({ me: null, loading: false, openAuth: () => undefined, logout: async () => undefined });

export function useAuth() {
  return useContext(Ctx);
}

const MIN_PASSWORD = 8;

function AuthModal({ reason, onClose, onDone }: { reason?: string; onClose: () => void; onDone: () => void }) {
  const t = useT().auth;
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [name, setName] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (mode === 'register' && password.length < MIN_PASSWORD) {
      setError(t.errShort(MIN_PASSWORD));
      return;
    }
    setBusy(true);
    try {
      const res =
        mode === 'login'
          ? await api.POST('/api/auth/login', { body: { email, password } })
          : await api.POST('/api/auth/register', { body: { email, password, name: name || null } });
      if (res.data) {
        onDone();
        return;
      }
      const code = (res.error as { detail?: unknown } | undefined)?.detail;
      setError(
        code === 'bad_credentials'
          ? t.errCredentials
          : code === 'email_taken'
            ? t.errTaken
            : code === 'bad_email'
              ? t.errEmail
              : code === 'short_password'
                ? t.errShort(MIN_PASSWORD)
                : t.errServer,
      );
    } catch {
      setError(t.errServer);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal opened onClose={onClose} title={mode === 'login' ? t.loginTitle : t.registerTitle} centered data-testid="auth-modal">
      <form onSubmit={submit}>
        <Stack gap="sm">
          {reason && (
            <Text size="sm" c="dimmed" data-testid="auth-reason">
              {reason}
            </Text>
          )}
          {mode === 'register' && (
            <TextInput label={t.name} value={name} onChange={(e) => setName(e.currentTarget.value)} maxLength={80} autoComplete="nickname" data-testid="auth-name" />
          )}
          <TextInput label={t.email} type="email" required value={email} onChange={(e) => setEmail(e.currentTarget.value)} autoComplete="email" data-testid="auth-email" data-autofocus />
          <PasswordInput
            label={t.password}
            required
            value={password}
            onChange={(e) => setPassword(e.currentTarget.value)}
            autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
            description={mode === 'register' ? t.passwordHint(MIN_PASSWORD) : undefined}
            data-testid="auth-password"
          />
          {error && (
            <Alert color="red" py={6} data-testid="auth-error">
              {error}
            </Alert>
          )}
          <Button type="submit" loading={busy} data-testid="auth-submit">
            {mode === 'login' ? t.login : t.register}
          </Button>
          <Text size="sm" ta="center">
            {mode === 'login' ? t.noAccount : t.haveAccount}{' '}
            <Anchor
              component="button"
              type="button"
              onClick={() => {
                setMode(mode === 'login' ? 'register' : 'login');
                setError(null);
              }}
              data-testid="auth-switch"
            >
              {mode === 'login' ? t.toRegister : t.toLogin}
            </Anchor>
          </Text>
        </Stack>
      </form>
    </Modal>
  );
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const { setLang } = useLang();
  const { setColorScheme } = useMantineColorScheme();
  const [modal, setModal] = useState<{ reason?: string } | null>(null);
  const me = useQuery({
    queryKey: ['me'],
    staleTime: 60_000,
    queryFn: async () => {
      const res = await api.GET('/api/auth/me');
      return (res.data ?? null) as Me | null;
    },
  });
  const user = me.data ?? null;
  useEffect(() => setSignedIn(!!user), [user]);

  const refreshAll = useCallback(() => {
    void qc.invalidateQueries({ predicate: (q) => q.queryKey[0] !== 'me' });
  }, [qc]);

  const onSignedIn = useCallback(async () => {
    setModal(null);
    await qc.invalidateQueries({ queryKey: ['me'] });
    setSignedIn(true);
    try {
      const s = await pullState();
      if (s.lang) setLang(s.lang);
      if (s.theme) setColorScheme(s.theme);
    } catch {
      /* the account values come next time */
    }
    refreshAll();
  }, [qc, setLang, setColorScheme, refreshAll]);

  const logout = useCallback(async () => {
    await api.POST('/api/auth/logout').catch(() => undefined);
    setSignedIn(false);
    forgetLocal();
    qc.setQueryData(['me'], null);
    refreshAll();
  }, [qc, refreshAll]);

  const value = useMemo(
    () => ({ me: user, loading: me.isLoading, openAuth: (reason?: string) => setModal({ reason }), logout }),
    [user, me.isLoading, logout],
  );
  return (
    <Ctx.Provider value={value}>
      {children}
      {modal && <AuthModal reason={modal.reason} onClose={() => setModal(null)} onDone={() => void onSignedIn()} />}
    </Ctx.Provider>
  );
}
