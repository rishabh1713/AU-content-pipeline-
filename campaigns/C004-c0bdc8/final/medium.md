# Where Is the Off Switch When Three AI Agents Work on One Loan?

*A practical way to decide which AI controls a bank or insurer should share, and which decisions should stay with its teams*

In December 2026, the Reserve Bank of India (RBI), the country's central bank and banking regulator, published [voluntary guidance on responsible AI](https://rbi.org.in/scripts/NotificationUser.aspx?Id=13782&Mode=0). It says there should be effective means to [override, suspend or terminate a system independently of the AI agent](https://rbi.org.in/scripts/NotificationUser.aspx?Id=13782&Mode=0).

That is manageable with one agent. Now suppose three agents from three suppliers work on the same loan, each with its own settings, logs and perhaps its own pause button. Someone in operations needs all three to stop. Where is the switch?

Our argument is that a bank or insurer should share the controls without centralising the building, and only once more than one agent acts on the same work.

This article also draws on RBI's [model risk guidance](https://www.rbi.org.in/scripts/bs_viewcontent.aspx?Id=5240). Both documents are written for RBI-regulated activities and entities, not for insurers; that insurers can use them as a reference is our suggestion.

## Four terms to settle first

**AI agent.** AI that can take steps towards a task, such as updating a record or sending a request, as well as answering questions.

**Standalone AI tool.** A product that does one job in one place, with its own settings and logs.

**Agentic operating system.** A label several vendors use, with no agreed definition in the sources we reviewed. Here it means software that sits across existing systems and gives people one place to set limits on agents, see their past actions and halt them. The core banking or policy system stays where it is. We will call it the **shared layer**.

**Outcome check.** Confirming that work was completed correctly in the system of record, the one the institution treats as the truth, without relying on the agent's own report.

## Separate tools can leave nobody holding the whole case

RBI's voluntary AI guidance also says material agent actions should be [identifiable and, where necessary, reconstructable](https://rbi.org.in/scripts/NotificationUser.aspx?Id=13782&Mode=0). Neither RBI document asks for a shared layer. Our inference is that both this and the independent stop become harder when a case passes through several tools.

In a Harris Poll of CIOs commissioned by Dataiku, which sells AI governance software, [60% said they lack a central AI governance layer](https://finance.yahoo.com/technology/ai/articles/81-global-cios-lost-oversight-130000570.html) across their apps, tools and IT environments. The poll covered eight countries, not including India.

A separate Deloitte survey of leaders involved in AI programmes in 24 countries found that [only 21% report a mature governance model for agentic AI](https://www.deloitte.com/us/en/insights/topics/emerging-technologies/ai-agents-scaling-faster.html). Neither survey shows that a shared layer fixes the problem.

## Five controls are worth sharing

Holding these five in one place is our design judgement.

1. **The agent list.** RBI's voluntary AI guidance says an entity should maintain [an inventory of its AI systems and material AI-enabled use cases](https://rbi.org.in/scripts/NotificationUser.aspx?Id=13782&Mode=0), including [purpose and scope, accountable owner, risk or materiality classification and underlying model or technology](https://rbi.org.in/scripts/NotificationUser.aspx?Id=13782&Mode=0). RBI's model risk guidance adds that no model should be used or deployed [unless it is part of the inventory](https://www.rbi.org.in/scripts/bs_viewcontent.aspx?Id=5240). Several agents can run on one model, so we would give each agent its own entry.
2. **Access limits.** For AI that can invoke tools or execute actions, the model risk guidance says the scope of use should be defined and controls applied, such as [limits on actions and least-privilege access](https://www.rbi.org.in/scripts/bs_viewcontent.aspx?Id=5240). Least privilege means an agent gets only the access its task needs.
3. **The action record.** One history per case, showing which agent did what, using which information, and who approved it.
4. **The stop.** A way to pause one agent, or every agent on a case, that works even if the agent does not cooperate.
5. **The outcome check.** The agent's report, compared with the system of record.

## Most design decisions should stay with the teams

We would resist a central team that approves every prompt. In the same Dataiku-commissioned poll, [91% of CIOs agreed](https://finance.yahoo.com/technology/ai/articles/81-global-cios-lost-oversight-130000570.html) that the most effective strategy is to let business teams build within a governed environment, and not to centralise every application and agent.

The dividing line in this table is our own design.

| Control or decision | Shared or local | Why | Evidence to ask for |
|---|---|---|---|
| Agent list | Shared | An unlisted agent cannot be reviewed or stopped | A live list with owner, purpose and model |
| Access limits | Shared rules, local input | Teams know the task; the institution carries the risk | The current limits and who approved them |
| Action record | Shared | A case crosses tools, so its history must too | The history an approver sees before deciding |
| Stop | Shared | The person who spots a problem may not own the tool | A timed drill across every agent |
| Outcome check | Shared method, local definition of "done" | An agent should not mark its own work | A match against the system of record |
| Model and prompts | Local | Teams see quality problems first | Test results on their own cases |
| Workflow steps and user screens | Local | Process knowledge sits with the business | A named process owner |

## One loan, followed through every control

Take a hypothetical small-business loan. One agent collects documents, a second prepares the credit summary and a third prepares the payout. After the summary is finished, the borrower asks to change the payout account.

In both versions below, the payout agent may prepare a payment but only a person can approve it, and completion is confirmed in the loan system.

### With separate tools

The document agent files the new account details. The payout agent collected its data earlier and still holds the old account. The approver sees only the old account and may approve it in good faith. The loan system would then confirm a payment to the approved account, which is out of date.

Suppose an operations officer spots the change and worries, because a late account change can be a warning sign of fraud. She can pause her own team's tool, but must ask two other teams to pause theirs. Well-connected separate tools could narrow this gap.

### With a shared layer

The access limits, human approval and final check are the same. Sharing adds two things:

- **One pause.** The shared agent list shows the three agents on this loan, and the officer can stop them all herself.
- **One history.** Before deciding, the approver sees both accounts, when the change arrived and which agent holds which version. The new account can then be verified with the borrower, and the loan system checked against the account that was approved.

This is the design's intention, not a proven result. An approver who ignores the history could still let the error through.

An insurer could run the same exercise on a claim where the payee changes late.

## Where a shared layer can fail

**It can become a single point of failure.** Its outage could stop every agent. Keep a manual fallback that staff have practised.

**It can tie you to one supplier.** Ask for rules and records to be exportable, and test an export before signing.

**It can record a false "done".** An agent may report success when the core system has not changed, so the outcome check must read that system directly.

**It can control access and miss spending.** In McKinsey's 2026 global survey, [about 20% of respondents](https://www.mckinsey.com/~/media/mckinsey/business%20functions/quantumblack/our%20insights/the%20state%20of%20ai/the-state-of-ai-in-2026-on-the-road-to-roi.pdf) said AI operating costs constrained their use. We would give each agent a spending limit too.

We found no source proving that a shared layer improves financial results, and a business case should say so.

## When one tool is enough

RBI's guidance says entities should consider whether an objective can be met through [a simpler AI or non-AI approach](https://rbi.org.in/scripts/NotificationUser.aspx?Id=13782&Mode=0). We would apply that to the layer too. Our rule of thumb is a judgement, not a finding:

- **A tool that only advises** can stay standalone.
- **One agent that acts** needs limits, a record, a stop and an outcome check. These can sit inside or beside that one tool.
- **A second agent acting on the same case, customer or system** is the point at which sharing those controls becomes worth its cost.

Deloitte reports that companies succeeding with agentic AI are [starting with lower-risk use cases, building governance capabilities and scaling deliberately](https://www.deloitte.com/us/en/insights/topics/emerging-technologies/ai-agents-scaling-faster.html).
## A checklist for your next design meeting

Choose one real case touched by two or more agents, and ask:

- [ ] Can we name every agent on it, its owner and the model it runs on?
- [ ] Can we show what each agent is not allowed to do, and a time that limit held?
- [ ] Does one record show every action and approval, in order?
- [ ] Do we confirm completion in the system of record?
- [ ] Does each agent have a spending limit?
- [ ] Could staff finish the case by hand if the layer were down?
- [ ] Could we take our rules and records to another supplier?

Then, in a live test, ask someone outside the build team to pause every agent on that case and show what each had already done. Write down which agents could not be paused, who had to be contacted and which actions could not be explained. Those notes become the specification for what to share.

---

*Sample prepared for a candidate assignment. It does not represent Agentic Universe's published position.*
