import { useEffect, useState, type FormEvent } from "react";
import { createRoot } from "react-dom/client";
import {
  QueryClient,
  QueryClientProvider,
  useQueryClient,
} from "@tanstack/react-query";
import {
  BrowserRouter,
  NavLink,
  Routes,
  Route,
  Navigate,
  useLocation,
} from "react-router-dom";
import {
  Activity,
  ArrowRight,
  Building2,
  CalendarClock,
  ChartNoAxesCombined,
  ChevronRight,
  ClipboardCheck,
  FileStack,
  FileUp,
  FlaskConical,
  History,
  LayoutDashboard,
  LogOut,
  Menu,
  PanelTop,
  ScanLine,
  ShieldCheck,
  SlidersHorizontal,
  UsersRound,
  X,
} from "lucide-react";
import { api, post, useData, type Identity } from "./api";
import { Brand, ErrorBox, Field, Loading } from "./ui";
import { Dashboard, Cases } from "./dashboard";
import { Upload, Workbench } from "./workbench";
import {
  Registry,
  Configuration,
  Evaluations,
  Audit,
  Operations,
  Users,
} from "./admin";
import "@fontsource/barlow/400.css";
import "@fontsource/barlow/600.css";
import "@fontsource/dm-serif-text/400.css";
import "./styles.css";
export const menu = [
  {
    group: "Operations",
    items: [
      ["/", "Control Tower", "cases", LayoutDashboard],
      ["/upload", "Upload Certificate", "submit", FileUp],
      ["/workbench", "Validation Workbench", "cases", ScanLine],
      ["/cases", "Compliance Cases", "cases", FileStack],
      ["/rejections", "Rejection Queue", "cases", ClipboardCheck],
      ["/expiry", "Expiry Pipeline", "cases", CalendarClock],
    ],
  },
  {
    group: "Configuration",
    items: [
      ["/registry", "Property Registry", "registry", Building2],
      [
        "/configuration",
        "Categories and Schemas",
        "configure",
        SlidersHorizontal,
      ],
    ],
  },
  {
    group: "Assurance",
    items: [
      [
        "/benchmarks",
        "Accuracy and Benchmarks",
        "evaluate",
        ChartNoAxesCombined,
      ],
      ["/evaluations", "Evaluation Runs", "evaluate", FlaskConical],
      ["/audit", "Audit Trail", "audit", History],
      ["/operations", "System Observability", "operations", Activity],
      ["/users", "Users and Roles", "users", UsersRound],
    ],
  },
] as const;
export function Login({ onLogin }: { onLogin: (u: Identity) => void }) {
  const [username, setUser] = useState(""),
    [password, setPass] = useState(""),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      onLogin(await post("/auth/login", { username, password }));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <main className="login">
      <section className="login-art">
        <Brand />
        <div className="login-head">
          <div className="rule" />
          <h1>
            Compliance
            <br />
            Control Tower
          </h1>
          <p>Statutory certificate verification for cinema properties.</p>
        </div>
        <div className="theatre" aria-hidden="true">
          <div className="screen" />
          {[0, 1, 2, 3].map((n) => (
            <div key={n} className={"seats row" + n}>
              {Array.from({ length: 16 }, (_, i) => (
                <i key={i} />
              ))}
            </div>
          ))}
        </div>
        <footer>
          PVR INOX <span>Compliance operations</span>
        </footer>
      </section>
      <section className="login-form">
        <div>
          <ShieldCheck strokeWidth={1.5} size={32} />
          <h2>Sign in</h2>
          <p>Access your compliance workspace.</p>
          <form onSubmit={submit}>
            <Field name="Username">
              <input
                autoComplete="username"
                required
                value={username}
                onChange={(e) => setUser(e.target.value)}
              />
            </Field>
            <Field name="Password">
              <input
                type="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => setPass(e.target.value)}
              />
            </Field>
            {error && <ErrorBox error={error} />}
            <button className="primary" disabled={busy}>
              {busy ? "Signing in…" : "Sign in to workspace"}
              <ArrowRight size={17} />
            </button>
          </form>
          <small>Local proof of value · Application-managed access</small>
        </div>
      </section>
    </main>
  );
}
export function Navigation({
  user,
  close,
}: {
  user: Identity;
  close: () => void;
}) {
  return (
    <nav>
      {menu.map(({ group, items }) => {
        const allowed = items.filter((i) => user.permissions.includes(i[2]));
        return (
          !!allowed.length && (
            <section key={group}>
              <h3>{group}</h3>
              {allowed.map(([path, label, , Icon]) => (
                <NavLink key={path} end to={path} onClick={close}>
                  <Icon size={17} />
                  {label}
                </NavLink>
              ))}
            </section>
          )
        );
      })}
    </nav>
  );
}
function Workspace({ user, logout }: { user: Identity; logout: () => void }) {
  const [open, toggle] = useState(false),
    loc = useLocation();
  const can = (p: string) => user.permissions.includes(p);
  const allowed = menu.flatMap((g) => [...g.items]).filter((i) => can(i[2])),
    page =
      allowed.find((i) => i[0] === loc.pathname)?.[1] || "Validation Workbench";
  return (
    <div className="shell">
      {open && (
        <button
          className="scrim"
          aria-label="Close navigation"
          onClick={() => toggle(false)}
        />
      )}
      <aside className={open ? "shown" : ""}>
        <Brand />
        <button
          className="close-nav"
          aria-label="Close sidebar"
          onClick={() => toggle(false)}
        >
          <X />
        </button>
        <Navigation user={user} close={() => toggle(false)} />
        <div className="account">
          <i>{user.username.slice(0, 2).toUpperCase()}</i>
          <div>
            <strong>{user.username}</strong>
            <small>{user.role}</small>
          </div>
          <button title="Sign out" aria-label="Sign out" onClick={logout}>
            <LogOut size={17} />
          </button>
        </div>
      </aside>
      <div className="content">
        <header className="topbar">
          <button
            className="mobile-toggle"
            aria-label="Open navigation"
            onClick={() => toggle(true)}
          >
            <Menu />
          </button>
          <PanelTop size={15} />
          <span>Workspace</span>
          <ChevronRight size={13} />
          <strong>{page}</strong>
          <em>
            <i />
            Local workspace
          </em>
        </header>
        <main className="canvas">
          <Routes>
            {can("cases") && (
              <>
                <Route path="/" element={<Dashboard user={user} />} />
                {["cases", "rejections", "expiry", "workbench"].map((m) => (
                  <Route
                    key={m}
                    path={m}
                    element={<Cases key={m} mode={m} />}
                  />
                ))}
                <Route
                  path="case/:id"
                  element={<Workbench key={loc.pathname} user={user} />}
                />
              </>
            )}
            {can("submit") && <Route path="upload" element={<Upload />} />}
            {can("registry") && (
              <Route
                path="registry"
                element={<Registry editable={can("configure")} />}
              />
            )}
            {can("configure") && (
              <Route path="configuration" element={<Configuration />} />
            )}
            {can("evaluate") && (
              <>
                <Route
                  path="benchmarks"
                  element={<Evaluations history={false} />}
                />
                <Route path="evaluations" element={<Evaluations history />} />
              </>
            )}
            {can("audit") && <Route path="audit" element={<Audit />} />}
            {can("operations") && (
              <Route path="operations" element={<Operations />} />
            )}
            {can("users") && <Route path="users" element={<Users />} />}
            <Route
              path="*"
              element={<Navigate to={allowed[0]?.[0] || "/"} replace />}
            />
          </Routes>
        </main>
      </div>
    </div>
  );
}
function updateSession(qc: QueryClient, user: Identity | null) {
  qc.removeQueries({ predicate: (query) => query.queryKey[0] !== "/auth/me" });
  qc.setQueryData(["/auth/me"], user);
}
export function App() {
  const qc = useQueryClient(),
    me = useData<Identity>("/auth/me");
  useEffect(() => {
    const end = () => {
      updateSession(qc, null);
    };
    window.addEventListener("session-ended", end);
    return () => window.removeEventListener("session-ended", end);
  }, [qc]);
  if (me.isLoading) return <Loading />;
  if (!me.data)
    return (
      <Login
        onLogin={(u) => {
          updateSession(qc, u);
        }}
      />
    );
  return (
    <Workspace
      user={me.data}
      logout={async () => {
        await api("/auth/logout", { method: "POST" });
        updateSession(qc, null);
      }}
    />
  );
}
const root = document.getElementById("root");
if (root)
  createRoot(root).render(
    <QueryClientProvider
      client={
        new QueryClient({
          defaultOptions: {
            queries: { staleTime: 15000, refetchOnWindowFocus: false },
          },
        })
      }
    >
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </QueryClientProvider>,
  );
