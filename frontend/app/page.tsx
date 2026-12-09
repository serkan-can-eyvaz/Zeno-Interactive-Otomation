import { HealthStatus } from "@/components/health-status";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";

const foundationItems = [
  "Modular monolith backend with versioned API",
  "PostgreSQL, SQLAlchemy and Alembic migrations",
  "Environment-based configuration",
  "Structured errors and request IDs",
  "Docker Compose development stack",
];

const API_DOCS_URL = `${
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"
}/docs`;

const upcomingItems = [
  "Authentication and roles (Task 02)",
  "Dynamically registered Zeno Nodes",
  "Node agents and task routing",
  "AI orchestration and pipelines",
];

export default function HomePage() {
  return (
    <div className="mx-auto flex min-h-screen w-full max-w-5xl flex-col px-6 py-8">
      <header className="flex items-center justify-between border-b border-border pb-6">
        <div className="flex items-center gap-3">
          <span className="flex size-9 items-center justify-center rounded-lg bg-accent font-mono text-lg font-bold text-white">
            Z
          </span>
          <div>
            <p className="text-base font-semibold leading-tight">
              Zeno Control Center
            </p>
            <p className="text-xs text-muted">Zeno Interactive</p>
          </div>
        </div>
        <span className="rounded-full border border-border px-3 py-1 text-xs text-muted">
          Foundation · Task 01
        </span>
      </header>

      <main className="flex-1 py-10">
        <section className="max-w-2xl">
          <p className="font-mono text-xs uppercase tracking-[0.2em] text-accent">
            Distributed production control plane
          </p>
          <h1 className="mt-3 text-3xl font-semibold tracking-tight sm:text-4xl">
            One control surface for every Zeno node.
          </h1>
          <p className="mt-4 text-base leading-relaxed text-muted">
            This is the foundation shell of the Zeno Control Center. It verifies
            the frontend, backend and database wiring that later tasks will
            build upon. No agent, node or orchestration features are active yet.
          </p>
        </section>

        <section className="mt-10 grid gap-4 md:grid-cols-2">
          <Card>
            <CardTitle>System status</CardTitle>
            <CardDescription>
              Live readiness check of the backend and its database.
            </CardDescription>
            <div className="mt-5">
              <HealthStatus />
            </div>
          </Card>

          <Card>
            <CardTitle>Foundation scope</CardTitle>
            <CardDescription>
              What this task establishes, and what is deliberately deferred.
            </CardDescription>
            <div className="mt-5 grid gap-5 sm:grid-cols-2">
              <ScopeList title="Included" items={foundationItems} />
              <ScopeList title="Next tasks" items={upcomingItems} muted />
            </div>
            <a
              href={API_DOCS_URL}
              target="_blank"
              rel="noreferrer"
              className="mt-6 inline-block text-sm text-accent underline-offset-4 hover:underline"
            >
              Open API documentation →
            </a>
          </Card>
        </section>
      </main>

      <footer className="flex flex-col gap-1 border-t border-border pt-5 text-xs text-muted sm:flex-row sm:items-center sm:justify-between">
        <span>Zeno Control Center · Modular monolith</span>
        <span className="font-mono">v0.1.0</span>
      </footer>
    </div>
  );
}

function ScopeList({
  title,
  items,
  muted = false,
}: {
  title: string;
  items: string[];
  muted?: boolean;
}) {
  return (
    <div>
      <p className="text-xs font-semibold uppercase tracking-widest text-muted">
        {title}
      </p>
      <ul className="mt-2 space-y-1.5 text-sm">
        {items.map((item) => (
          <li key={item} className={muted ? "text-muted" : "text-foreground"}>
            <span className="mr-2 text-accent">·</span>
            {item}
          </li>
        ))}
      </ul>
    </div>
  );
}
