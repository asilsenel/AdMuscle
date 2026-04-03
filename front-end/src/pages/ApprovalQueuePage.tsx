const approvals = [
  { title: "Budget reallocation on Google Search", risk: "Low", impact: "+14% conversion coverage", owner: "Audit engine" },
  { title: "Pause low-ROAS prospecting set", risk: "Medium", impact: "Reduce wasted spend", owner: "Operator review" },
  { title: "Refresh negative keyword blocklist", risk: "Low", impact: "Protect branded CPA", owner: "System proposal" },
];

export const ApprovalQueuePage = () => (
  <div className="page-stack">
    <section className="section-heading">
      <div>
        <div className="eyebrow">Human-in-the-loop</div>
        <h2>Approval queue</h2>
        <p className="muted-copy">
          This screen is prepared as the future control point for autonomous changes that require human authorization.
        </p>
      </div>
    </section>

    <div className="stack-list">
      {approvals.map((item) => (
        <article className="panel" key={item.title}>
          <div className="list-row">
            <div>
              <strong>{item.title}</strong>
              <span>{item.impact}</span>
            </div>
            <span className={`badge ${item.risk === "Low" ? "success" : "warning"}`}>{item.risk} risk</span>
          </div>
          <p className="muted-copy">Source: {item.owner}</p>
        </article>
      ))}
    </div>
  </div>
);
