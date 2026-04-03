const memoryFiles = [
  "account.md",
  "goals.md",
  "intent-map.md",
  "findings.md",
  "change-log.md",
  "learnings.md",
  "queries.md",
  "winners.md",
  "negatives.md",
  "tests.md",
];

export const MemoryPage = () => (
  <div className="page-stack">
    <section className="section-heading">
      <div>
        <div className="eyebrow">Bridge to Phase 2</div>
        <h2>Workspace memory guardrails</h2>
        <p className="muted-copy">
          These files are the contract between the strategy engine and the future autonomous execution engine.
        </p>
      </div>
    </section>

    <section className="tile-grid compact">
      {memoryFiles.map((name) => (
        <article className="panel muted" key={name}>
          <div className="bullet-row">
            <span className="material-symbols-outlined">note_stack</span>
            <div>
              <strong>{name}</strong>
              <span>Tenant-isolated markdown artifact stored in Supabase Storage.</span>
            </div>
          </div>
        </article>
      ))}
    </section>
  </div>
);
