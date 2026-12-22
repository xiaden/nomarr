import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { lazy, StrictMode, type ReactNode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, Route, Routes } from "react-router";

import { ErrorBoundary } from "@/app/ErrorBoundary";
import { Login } from "@/app/Login";
import { Shell } from "@/app/Shell";
import { PlayerProvider } from "@/lib/player";
import { PreferencesProvider } from "@/lib/preferences";
import { getSessionToken } from "@/lib/session";
import { applyStoredTheme } from "@/lib/theme";

import "./styles.css";

// Areas load on first visit, so Home doesn't pay for charts and tables.
const Home = lazy(() => import("@/areas/home/Home").then((m) => ({ default: m.Home })));
const Pipeline = lazy(() => import("@/areas/pipeline/Pipeline").then((m) => ({ default: m.Pipeline })));
const Explore = lazy(() => import("@/areas/explore/Explore").then((m) => ({ default: m.Explore })));
const Playlists = lazy(() => import("@/areas/playlists/Playlists").then((m) => ({ default: m.Playlists })));
const Curate = lazy(() => import("@/areas/curate/Curate").then((m) => ({ default: m.Curate })));
const Research = lazy(() => import("@/areas/research/Research").then((m) => ({ default: m.Research })));
const SettingsArea = lazy(() => import("@/areas/Settings").then((m) => ({ default: m.SettingsArea })));

applyStoredTheme();

const queryClient = new QueryClient({ defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } } });

function RequireSession({ children }: { children: ReactNode }) {
  return getSessionToken() ? children : <Navigate to="/login" replace />;
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <ErrorBoundary>
      <QueryClientProvider client={queryClient}>
        <BrowserRouter>
          <Routes>
            <Route path="/login" element={<Login />} />
            <Route
              element={
                <RequireSession>
                  <PreferencesProvider>
                    <PlayerProvider>
                      <Shell />
                    </PlayerProvider>
                  </PreferencesProvider>
                </RequireSession>
              }
            >
              <Route index element={<Home />} />
              <Route path="pipeline" element={<Pipeline />} />
              <Route path="explore" element={<Explore />} />
              <Route path="playlists" element={<Playlists />} />
              <Route path="curate" element={<Curate />} />
              <Route path="research" element={<Research />} />
              <Route path="settings" element={<SettingsArea />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Route>
          </Routes>
        </BrowserRouter>
      </QueryClientProvider>
    </ErrorBoundary>
  </StrictMode>,
);
