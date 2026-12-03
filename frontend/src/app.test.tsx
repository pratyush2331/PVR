import { afterEach, describe, expect, it, vi } from "vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Login, Navigation } from "./main";
import { Upload } from "./workbench";
import { Dashboard } from "./dashboard";
const manager = {
  username: "manager",
  role: "Cinema Manager",
  permissions: ["cases", "submit", "registry"],
};
function wrapper(children: React.ReactNode) {
  return render(
    <QueryClientProvider
      client={
        new QueryClient({ defaultOptions: { queries: { retry: false } } })
      }
    >
      <MemoryRouter>{children}</MemoryRouter>
    </QueryClientProvider>,
  );
}
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});
describe("Role-scoped workspace", () => {
  it("shows the manager operational routes", () => {
    wrapper(<Navigation user={manager} close={() => {}} />);
    expect(screen.getByText("Upload Certificate")).toBeTruthy();
    expect(screen.queryByText("Users and Roles")).toBeNull();
  });
  it("shows the backend login error", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue(
          new Response(
            JSON.stringify({ detail: "Incorrect username or password." }),
            { status: 401 },
          ),
        ),
    );
    wrapper(<Login onLogin={() => {}} />);
    fireEvent.change(screen.getByLabelText("Username"), {
      target: { value: "manager" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "wrong" },
    });
    fireEvent.click(
      screen.getByRole("button", { name: "Sign in to workspace" }),
    );
    expect(await screen.findByRole("alert")).toHaveProperty(
      "textContent",
      "Incorrect username or password. ",
    );
  });
  it("requires a declared property, category and PDF", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("[]")));
    wrapper(<Upload />);
    fireEvent.click(
      screen.getByRole("button", { name: "Submit for verification" }),
    );
    await waitFor(() => expect(screen.getAllByRole("alert").length).toBe(3));
  });
  it("displays a recoverable dashboard error", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockImplementation(async (url: string) =>
          url.includes("/properties")
            ? new Response("[]")
            : new Response(JSON.stringify({ detail: "Repository offline" }), {
                status: 503,
              }),
        ),
    );
    wrapper(<Dashboard user={manager} />);
    expect(await screen.findByRole("alert")).toHaveProperty(
      "textContent",
      "Repository offline Retry",
    );
  });
});
