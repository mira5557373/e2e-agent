import { lazy, Suspense } from "react";
import { BrowserRouter, Route, Routes } from "react-router";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthProvider } from "./auth/AuthContext";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { Layout } from "./components/Layout";
import { ProtectedRoute } from "./components/ProtectedRoute";
import { LoginPage } from "./pages/LoginPage";
import { RegisterPage } from "./pages/RegisterPage";
import { ProjectListPage } from "./pages/ProjectListPage";
import { ProjectDetailPage } from "./pages/ProjectDetailPage";
import { JobSubmitPage } from "./pages/JobSubmitPage";
import { JobDetailPage } from "./pages/JobDetailPage";
import { SettingsPage } from "./pages/SettingsPage";

const LiveEditorPage = lazy(() => import("./pages/LiveEditorPage"));

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: false } },
});

export default function App() {
  return (
    <ErrorBoundary>
      <QueryClientProvider client={queryClient}>
        <AuthProvider>
          <BrowserRouter>
            <Routes>
              <Route path="/login" element={<LoginPage />} />
              <Route path="/register" element={<RegisterPage />} />
              <Route
                element={
                  <ProtectedRoute>
                    <Layout />
                  </ProtectedRoute>
                }
              >
                <Route index element={<ProjectListPage />} />
                <Route path="projects/:projectId" element={<ProjectDetailPage />} />
                <Route
                  path="projects/:projectId/submit"
                  element={<JobSubmitPage />}
                />
                <Route path="jobs/:jobId" element={<JobDetailPage />} />
                <Route
                  path="jobs/:jobId/live"
                  element={
                    <Suspense
                      fallback={
                        <div className="p-4 text-gray-500 dark:text-gray-400">
                          Loading editor...
                        </div>
                      }
                    >
                      <LiveEditorPage />
                    </Suspense>
                  }
                />
                <Route path="settings" element={<SettingsPage />} />
              </Route>
            </Routes>
          </BrowserRouter>
        </AuthProvider>
      </QueryClientProvider>
    </ErrorBoundary>
  );
}
