import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { useResource } from "../../src/hooks/useResource";

function Probe({ load, id }: { load: (signal: AbortSignal) => Promise<string>; id: string }) {
  const resource = useResource(load, id);
  if (resource.state === "loading") return <p>loading</p>;
  if (resource.state === "error") return <p>error: {(resource.error as Error).message}</p>;
  return <p>data: {resource.data}</p>;
}

describe("useResource", () => {
  it("goes from loading to data", async () => {
    render(<Probe id="a" load={async () => "ready"} />);
    expect(screen.getByText("loading")).toBeInTheDocument();
    expect(await screen.findByText("data: ready")).toBeInTheDocument();
  });

  it("goes from loading to error", async () => {
    render(<Probe id="a" load={async () => { throw new Error("As sent by the API."); }} />);
    expect(await screen.findByText("error: As sent by the API.")).toBeInTheDocument();
  });

  it("aborts the request on unmount", () => {
    let seen: AbortSignal | undefined;
    const { unmount } = render(<Probe id="a" load={(signal) => { seen = signal; return new Promise<string>(() => {}); }} />);
    expect(seen?.aborted).toBe(false);
    unmount();
    expect(seen?.aborted).toBe(true);
  });

  it("reloads when the key changes and ignores the old answer", async () => {
    let resolveOld: (value: string) => void = () => {};
    const load = vi.fn()
      .mockImplementationOnce(() => new Promise<string>((resolve) => { resolveOld = resolve; }))
      .mockImplementationOnce(async () => "new");
    const { rerender } = render(<Probe id="old" load={load} />);
    rerender(<Probe id="new" load={load} />);
    expect(await screen.findByText("data: new")).toBeInTheDocument();
    resolveOld("old");
    await waitFor(() => expect(screen.getByText("data: new")).toBeInTheDocument());
    expect(load).toHaveBeenCalledTimes(2);
  });
});
