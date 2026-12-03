import React, { Suspense, lazy } from "react";
import ReactDOM from "react-dom/client";
import { MantineProvider } from "@mantine/core";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import "@mantine/core/styles.css";
import { theme } from "./theme";
import { StatusPage } from "./pages/StatusPage";
import { AppShell } from "./components/AppShell";
import { HomePage } from "./pages/HomePage";
import { LangProvider } from "./i18n";
import { AuthProvider } from "./state/auth";
import { ProfilePage } from "./pages/ProfilePage";

const GamePage = lazy(() =>
  import("./pages/GamePage").then((m) => ({ default: m.GamePage })),
);

const queryClient = new QueryClient();

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <MantineProvider theme={theme}>
      <QueryClientProvider client={queryClient}>
        <LangProvider>
          <AuthProvider>
          <BrowserRouter>
            <Routes>
              <Route element={<AppShell />}>
                <Route path="/" element={<HomePage />} />
                <Route path="/status" element={<StatusPage />} />
                <Route path="/profile" element={<ProfilePage />} />
                <Route
                  path="/games/:id"
                  element={
                    <Suspense fallback={null}>
                      <GamePage />
                    </Suspense>
                  }
                />
                <Route path="*" element={<HomePage />} />
              </Route>
            </Routes>
          </BrowserRouter>
          </AuthProvider>
        </LangProvider>
      </QueryClientProvider>
    </MantineProvider>
  </React.StrictMode>,
);
