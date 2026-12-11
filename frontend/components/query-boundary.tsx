"use client";

import { QueryErrorResetBoundary } from "@tanstack/react-query";
import {
  Component,
  Suspense,
  useSyncExternalStore,
  type ErrorInfo,
  type ReactNode,
} from "react";

type QueryBoundaryProps = {
  children: ReactNode;
  loading: ReactNode;
  error: ReactNode;
};

const noopSubscribe = () => () => {};

/** False during SSR and hydration, true once mounted in the browser. */
function useIsClient(): boolean {
  return useSyncExternalStore(
    noopSubscribe,
    () => true,
    () => false,
  );
}

/**
 * Suspense + error boundary for components using useSuspenseQuery.
 * Children only mount in the browser, so queries never run during SSR.
 */
export function QueryBoundary({ children, loading, error }: QueryBoundaryProps) {
  const isClient = useIsClient();
  if (!isClient) return loading;

  return (
    <QueryErrorResetBoundary>
      {({ reset }) => (
        <ErrorBoundary onReset={reset} fallback={error}>
          <Suspense fallback={loading}>{children}</Suspense>
        </ErrorBoundary>
      )}
    </QueryErrorResetBoundary>
  );
}

type ErrorBoundaryProps = {
  children: ReactNode;
  onReset: () => void;
  fallback: ReactNode;
};

class ErrorBoundary extends Component<ErrorBoundaryProps, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error(error, info.componentStack);
  }

  componentWillUnmount() {
    this.props.onReset();
  }

  render() {
    return this.state.failed ? this.props.fallback : this.props.children;
  }
}
