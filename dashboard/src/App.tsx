import type { Results } from "./shared/data";
import { useJson } from "./shared/data";
import { eur, f1, pct } from "./shared/format";
import { EmptyState, ErrorState, Section, Skeleton } from "./shared/ui";
import { Units } from "./features/designs/Units";
import { Designs } from "./features/designs/Designs";
import { Economics } from "./features/economics/Economics";
import { Months } from "./features/months/Months";
import { Claims } from "./features/claims/Claims";
import "./app.css";

function Body({ data }: { data: Results }) {
  const r = data.results;
  const L = r.designs[data.lead];
  const A = r.designs["ship_on_average"];
  const split = data.split === "heldout" ? "held-out" : "dev";
  return (
    <>
      <p className="summary">
        Over {r.years} {split} years of {Math.round(r.projects)} projects a year, shipping surrogates on their average error undersizes{" "}
        <b className="num">{A ? f1(A.undersized_per_year) : "–"}</b> plants a year. The platform undersizes <b className="num">{L ? f1(L.undersized_per_year) : "–"}</b>,
        gives engineers <b className="num">{pct(r.derived.hours_saved_share)}</b> of their calculation hours back, and costs{" "}
        {r.derived.cost_vs_physics_eur > 0 ? <><b className="num">{eur(r.derived.cost_vs_physics_eur)}</b> a year more</> : <><b className="num">{eur(-r.derived.cost_vs_physics_eur)}</b> a year less</>} than calculating every room.
      </p>
      <Units data={data} />
      <p className="caption">One square per undersized plant a year (heating or cooling): a redesign, a delay, a change order.</p>
      <Section title="Six ways to run the same years" lede="Every design meets the same projects, markets and model defects. Select a design to see what it does and what its releases went through.">
        <Designs data={data} />
      </Section>
      <Section title="When does it pay?" lede="The surrogate's value depends on what an engineer's calculation costs. Move the hours per room; everything else is as measured.">
        <Economics data={data} />
      </Section>
      <Section title="Knowing when not to answer" lede="Share of rooms the platform sends to the engineering calculation each month, averaged over the years. It jumps when a market opens; rooms from markets and building types the model has barely seen keep going to the calculation.">
        <Months data={data} />
      </Section>
      <Section title={data.claims ? `Pre-registered claims: ${data.claims.held} of ${data.claims.total} held` : "Claims"} lede="Locked by hash in results/heldout.lock before the held-out years ran once.">
        <Claims data={data} />
      </Section>
    </>
  );
}

export function App() {
  const load = useJson<Results>("./data/results.json", (d) => !d.results || Object.keys(d.results.designs ?? {}).length === 0);
  return (
    <div className="app">
      <header className="masthead">
        <h1>Surrogates that size plant rooms, and the runway that keeps them honest</h1>
        <p>Release gates per climate and building type, shadow, fallback to the engineering calculation, and rollback.</p>
      </header>
      <main>
        {load.state === "loading" && <Skeleton label="Loading the study results" />}
        {load.state === "error" && <ErrorState message={load.message} onRetry={load.retry} />}
        {load.state === "empty" && <EmptyState title="No results yet">Run <code>dsr dev</code> and <code>dsr export</code> to write <code>public/data/results.json</code>.</EmptyState>}
        {load.state === "ready" && <Body data={load.data} />}
      </main>
      <footer className="foot">Simulated projects and costs; the surrogates are trained for real and judged against the engineering calculation. Source: github.com/manojrevenkar12-web/design-surrogate-runway</footer>
    </div>
  );
}
