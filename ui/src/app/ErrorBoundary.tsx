import { Component, type ErrorInfo, type ReactNode } from "react";

/**
 * Root error boundary: one render error shows a reload message instead of a
 * blank app. Uses plain elements and the theme tokens only, so it renders even
 * when the rest of the UI is what broke.
 */
export class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("Nomarr UI error", error, info.componentStack);
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div role="alert" className="mx-auto flex max-w-md flex-col gap-3 p-8 text-text">
        <h1 className="text-xl font-semibold">Something went wrong</h1>
        <p className="text-muted">
          This page hit an error and stopped. Your music and tags are not affected. Reload to try again; if it keeps
          happening, check the Nomarr logs.
        </p>
        <button
          type="button"
          onClick={() => window.location.reload()}
          className="h-10 self-start rounded-lg bg-accent px-4 text-sm font-medium text-accent-ink"
        >
          Reload
        </button>
      </div>
    );
  }
}
