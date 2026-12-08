import {
  QueryClient,
  QueryClientProvider,
  focusManager,
} from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  INTERVIEW_TYPES_QUERY_KEY,
  useInterviewTypes,
} from "./use-interview-types";
import {
  getInterviewTypeCatalog,
  interviewTypeName,
} from "@/lib/interview-type-label";
import { queryClient } from "@/lib/query-client";
import { services } from "@/services/services";
import {
  SEED_INTERVIEW_TYPE_ROWS,
  interviewTypeRow,
} from "@/test/interview-types";

/**
 * PRD 0024 permissions: "A change to the interview types reaches every
 * user's picker at once." `useInterviewTypes` keeps no long cache: it asks
 * `GET /interview-types` again on every mount and whenever the window
 * regains focus, and each answer replaces the catalog the labels read. A
 * failed call keeps the last good catalog. The tests run on the app's own
 * client defaults (five minutes fresh), so only the hook's options make it
 * ask again.
 */

vi.mock("@/services/services", () => ({
  services: { timeline: { listInterviewTypes: vi.fn() } },
}));

const list = vi.mocked(services.timeline.listInterviewTypes);

const PAIR = interviewTypeRow({
  key: "pair_programming",
  name_en: "Pair programming",
  sort_order: 8,
});

/** A client with the app's defaults (`@/lib/query-client`): fresh for five minutes. */
function client(queries: { refetchOnWindowFocus?: boolean } = {}) {
  const defaults = queryClient.getDefaultOptions();
  return new QueryClient({
    defaultOptions: {
      ...defaults,
      queries: { ...defaults.queries, ...queries },
    },
  });
}

function wrapperFor(qc: QueryClient) {
  return function Wrapper({ children }: { children: ReactNode }) {
    return <QueryClientProvider client={qc}>{children}</QueryClientProvider>;
  };
}

beforeEach(() => {
  list.mockReset();
  list.mockResolvedValue([...SEED_INTERVIEW_TYPE_ROWS]);
});

afterEach(() => {
  // Back to the browser's own answer (`document.visibilityState`).
  focusManager.setFocused(undefined);
});

describe("useInterviewTypes", () => {
  it("fills the catalog the labels read", async () => {
    list.mockResolvedValue([...SEED_INTERVIEW_TYPE_ROWS, PAIR]);
    const { result } = renderHook(() => useInterviewTypes(), {
      wrapper: wrapperFor(client()),
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(getInterviewTypeCatalog().map((row) => row.key)).toContain(
      "pair_programming",
    );
    expect(interviewTypeName("pair_programming")).toBe("Pair programming");
  });

  it("asks again on every mount, cache or not", async () => {
    const qc = client();
    const first = renderHook(() => useInterviewTypes(), {
      wrapper: wrapperFor(qc),
    });
    await waitFor(() => expect(first.result.current.isSuccess).toBe(true));
    first.unmount();
    list.mockResolvedValue([...SEED_INTERVIEW_TYPE_ROWS, PAIR]);

    const second = renderHook(() => useInterviewTypes(), {
      wrapper: wrapperFor(qc),
    });

    await waitFor(() => expect(list).toHaveBeenCalledTimes(2));
    await waitFor(() =>
      expect(second.result.current.data?.map((row) => row.key)).toContain(
        "pair_programming",
      ),
    );
    expect(interviewTypeName("pair_programming")).toBe("Pair programming");
  });

  it("asks again when the window regains focus", async () => {
    const qc = client();
    const { result } = renderHook(() => useInterviewTypes(), {
      wrapper: wrapperFor(qc),
    });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(list).toHaveBeenCalledTimes(1);
    list.mockResolvedValue(
      SEED_INTERVIEW_TYPE_ROWS.map((row) =>
        row.key === "final" ? { ...row, name_en: "Final round" } : row,
      ),
    );

    // The tab comes back to the front: the browser fires visibilitychange.
    act(() => {
      window.dispatchEvent(new Event("visibilitychange"));
    });

    await waitFor(() => expect(list).toHaveBeenCalledTimes(2));
    await waitFor(() => expect(interviewTypeName("final")).toBe("Final round"));
    expect(qc.getQueryState(INTERVIEW_TYPES_QUERY_KEY)?.dataUpdateCount).toBe(
      2,
    );
  });

  it("asks again on focus even where the client turns focus refetch off", async () => {
    const { result } = renderHook(() => useInterviewTypes(), {
      wrapper: wrapperFor(client({ refetchOnWindowFocus: false })),
    });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(list).toHaveBeenCalledTimes(1);

    act(() => {
      window.dispatchEvent(new Event("visibilitychange"));
    });

    await waitFor(() => expect(list).toHaveBeenCalledTimes(2));
  });

  it("keeps the last good catalog when a call fails", async () => {
    const qc = client();
    list.mockResolvedValue([...SEED_INTERVIEW_TYPE_ROWS, PAIR]);
    const first = renderHook(() => useInterviewTypes(), {
      wrapper: wrapperFor(qc),
    });
    await waitFor(() => expect(first.result.current.isSuccess).toBe(true));
    first.unmount();
    list.mockRejectedValue(new Error("offline"));

    renderHook(() => useInterviewTypes(), { wrapper: wrapperFor(qc) });

    await waitFor(() => expect(list).toHaveBeenCalledTimes(2));
    expect(interviewTypeName("pair_programming")).toBe("Pair programming");
  });

  it("waits while it is not enabled", async () => {
    renderHook(() => useInterviewTypes(false), {
      wrapper: wrapperFor(client()),
    });

    await act(async () => {});
    expect(list).not.toHaveBeenCalled();
  });
});
