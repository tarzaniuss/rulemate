import { useEffect, useMemo, useRef, useState } from "react";
import {
  Alert,
  Button,
  Group,
  Image,
  Loader,
  Modal,
  ScrollArea,
  SegmentedControl,
  SimpleGrid,
  Stack,
  Text,
  TextInput,
  UnstyledButton,
} from "@mantine/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import { useT } from "../i18n";

const TITLE_MAX = 120;
const IMAGE_MAX = 5 * 1024 * 1024;
const IMAGE_TYPES = ["image/jpeg", "image/png", "image/webp"];
const PAGE_STEP = 12;

const thumbUrl = (id: string, page: number) =>
  `/api/documents/${encodeURIComponent(id)}/page-thumb?page=${page}`;

function useRefresh(gameId: number) {
  const qc = useQueryClient();
  return () => {
    void qc.invalidateQueries({ queryKey: ["games"] });
    void qc.invalidateQueries({ queryKey: ["game", gameId] });
  };
}

/** «Перейменувати»: one field, saved on Enter or the button (1–120 characters after trimming). */
export function RenameModal({
  gameId,
  title,
  onClose,
}: {
  gameId: number;
  title: string;
  onClose: () => void;
}) {
  const t = useT().library;
  const refresh = useRefresh(gameId);
  const [value, setValue] = useState(title);
  const clean = value.trim().replace(/\s+/g, " ");
  const valid = clean.length >= 1 && clean.length <= TITLE_MAX;
  const save = useMutation({
    mutationFn: async () => {
      const res = await api.PATCH("/api/games/{game_id}", {
        params: { path: { game_id: gameId } },
        body: { title: clean },
      });
      if (!res.data) throw new Error("rename failed");
    },
    onSuccess: () => {
      refresh();
      onClose();
    },
  });
  return (
    <Modal opened onClose={onClose} title={t.renameTitle} centered>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (valid && clean !== title) save.mutate();
          else if (clean === title) onClose();
        }}
      >
        <Stack>
          <TextInput
            label={t.renameLabel}
            description={t.renameHint}
            value={value}
            maxLength={TITLE_MAX + 20}
            data-autofocus
            onChange={(e) => setValue(e.currentTarget.value)}
            error={value.length > 0 && !valid ? t.renameHint : undefined}
            data-testid="rename-input"
          />
          {save.isError && <Alert color="red">{t.renameError}</Alert>}
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose}>
              {t.cancel}
            </Button>
            <Button
              type="submit"
              disabled={!valid}
              loading={save.isPending}
              data-testid="rename-save"
            >
              {t.save}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}

type Choice =
  { kind: "page"; page: number } | { kind: "file"; file: File } | null;

/** «Змінити обкладинку»: a page of the rule book PDF (thumbnails) or an own image (jpg/png/webp, up to 5 MB). */
export function CoverModal({
  gameId,
  onClose,
}: {
  gameId: number;
  onClose: () => void;
}) {
  const t = useT().library;
  const refresh = useRefresh(gameId);
  const [mode, setMode] = useState<"pdf" | "file">("pdf");
  const [choice, setChoice] = useState<Choice>(null);
  const [shown, setShown] = useState(PAGE_STEP);
  const [error, setError] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);

  const card = useQuery({
    queryKey: ["game", gameId],
    queryFn: async () => {
      const res = await api.GET("/api/games/{game_id}", {
        params: { path: { game_id: gameId } },
      });
      if (!res.data) throw new Error("card failed");
      return res.data;
    },
  });
  const base = card.data?.documents.base[0];
  const pages = base?.pages ?? 0;

  const preview = useMemo(
    () => (choice?.kind === "file" ? URL.createObjectURL(choice.file) : null),
    [choice],
  );
  useEffect(
    () => () => {
      if (preview) URL.revokeObjectURL(preview);
    },
    [preview],
  );

  const errorFor = (status: number) =>
    status === 413
      ? t.coverErrBig
      : status === 415
        ? t.coverErrType
        : status === 422
          ? t.coverErrRead
          : t.coverError;

  const save = useMutation({
    mutationFn: async (c: Exclude<Choice, null>) => {
      const path = { game_id: gameId };
      const res =
        c.kind === "page"
          ? await api.PUT("/api/games/{game_id}/cover", {
              params: { path },
              body: { page: c.page },
            })
          : await api.POST("/api/games/{game_id}/cover/image", {
              params: { path },
              body: { file: c.file as unknown as string },
              bodySerializer: () => {
                const fd = new FormData();
                fd.append("file", c.file);
                return fd;
              },
            });
      if (!res.data) throw new Error(errorFor(res.response.status));
    },
    onSuccess: () => {
      refresh();
      onClose();
    },
    onError: (e: Error) => setError(e.message),
  });
  const reset = useMutation({
    mutationFn: async () => {
      const res = await api.DELETE("/api/games/{game_id}/cover", {
        params: { path: { game_id: gameId } },
      });
      if (!res.data) throw new Error(t.coverError);
    },
    onSuccess: () => {
      refresh();
      onClose();
    },
    onError: (e: Error) => setError(e.message),
  });

  const pick = (f: File | undefined) => {
    if (!f) return;
    if (!IMAGE_TYPES.includes(f.type)) return setError(t.coverErrType);
    if (f.size > IMAGE_MAX) return setError(t.coverErrBig);
    setError(null);
    setChoice({ kind: "file", file: f });
  };

  return (
    <Modal
      opened
      onClose={onClose}
      title={t.coverTitle}
      centered
      size="lg"
      data-testid="cover-modal"
    >
      <Stack>
        <SegmentedControl
          value={mode}
          onChange={(v) => {
            setMode(v as "pdf" | "file");
            setChoice(null);
            setError(null);
          }}
          data={[
            { value: "pdf", label: t.coverFromPdf },
            { value: "file", label: t.coverFromFile },
          ]}
          data-testid="cover-mode"
        />
        {mode === "pdf" && (
          <Stack gap="xs">
            {card.isLoading && <Loader size="sm" />}
            {card.data && !base && <Text c="dimmed">{t.coverNoPdf}</Text>}
            {base && (
              <>
                <Text size="sm" c="dimmed">
                  {t.coverPdfHint}
                </Text>
                <ScrollArea.Autosize mah="52vh" type="auto" offsetScrollbars>
                  <SimpleGrid
                    cols={{ base: 3, xs: 4, sm: 6 }}
                    spacing="xs"
                    p={3}
                    data-testid="cover-pages"
                  >
                    {Array.from(
                      { length: Math.min(pages, shown) },
                      (_, i) => i + 1,
                    ).map((p) => {
                      const on = choice?.kind === "page" && choice.page === p;
                      return (
                        <UnstyledButton
                          key={p}
                          onClick={() => setChoice({ kind: "page", page: p })}
                          aria-pressed={on}
                          aria-label={t.coverPage(p)}
                          data-testid="cover-page"
                          style={{
                            borderRadius: 6,
                            padding: 3,
                            outline: on
                              ? "3px solid var(--mantine-color-blue-6)"
                              : "1px solid var(--mantine-color-default-border)",
                            outlineOffset: on ? 0 : -1,
                          }}
                        >
                          <img
                            src={thumbUrl(base.id, p)}
                            alt=""
                            loading="lazy"
                            style={{
                              width: "100%",
                              aspectRatio: "3 / 4",
                              objectFit: "cover",
                              display: "block",
                              borderRadius: 4,
                            }}
                          />
                          <Text size="xs" ta="center" c="dimmed">
                            {p}
                          </Text>
                        </UnstyledButton>
                      );
                    })}
                  </SimpleGrid>
                  {pages > shown && (
                    <Button
                      variant="subtle"
                      size="xs"
                      fullWidth
                      mt="xs"
                      onClick={() => setShown((s) => s + PAGE_STEP * 2)}
                      data-testid="cover-more"
                    >
                      {t.coverMorePages}
                    </Button>
                  )}
                </ScrollArea.Autosize>
              </>
            )}
          </Stack>
        )}
        {mode === "file" && (
          <Stack gap="xs" align="center" py="sm">
            {preview && (
              <Image
                src={preview}
                alt=""
                h={220}
                w="auto"
                fit="contain"
                radius="sm"
                data-testid="cover-preview"
              />
            )}
            <Button variant="light" onClick={() => input.current?.click()}>
              {t.coverPick}
            </Button>
            <Text size="sm" c="dimmed">
              {t.coverFileHint}
            </Text>
            <input
              ref={input}
              type="file"
              accept="image/jpeg,image/png,image/webp"
              hidden
              data-testid="cover-file"
              onChange={(e) => {
                pick(e.currentTarget.files?.[0]);
                e.currentTarget.value = "";
              }}
            />
          </Stack>
        )}
        {error && (
          <Alert color="red" data-testid="cover-error">
            {error}
          </Alert>
        )}
        <Group justify="space-between">
          <Button
            variant="subtle"
            color="gray"
            loading={reset.isPending}
            onClick={() => reset.mutate()}
            data-testid="cover-reset"
          >
            {t.coverReset}
          </Button>
          <Group>
            <Button variant="default" onClick={onClose}>
              {t.cancel}
            </Button>
            <Button
              disabled={!choice}
              loading={save.isPending}
              onClick={() => choice && save.mutate(choice)}
              data-testid="cover-save"
            >
              {t.save}
            </Button>
          </Group>
        </Group>
      </Stack>
    </Modal>
  );
}
