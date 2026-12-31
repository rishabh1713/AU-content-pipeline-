# What Should an "Agentic Operating System" Actually Do? A Buyer's Test for Banks and Insurers

*A working definition, one KYC update followed through every layer, and a checklist to run before you buy*

In [EY India's cross-industry report](https://www.ey.com/en_in/insights/ai/agentic-ai-india), published in November 2025, integrating systems was a reported struggle for 78% of respondents, and 64.5% called data governance and security "very severe" challenges. Those figures span industries instead of isolating banking or insurance, yet the problem will be familiar to anyone who has tried to connect an AI tool to a core system. Choosing the model is only one part of the design.

"Agentic operating system" is one label for the rest of it. We found no agreed definition in the sources we reviewed, and no evidence comparing results with those of standalone tools. So we offer our working definition, then turn it into things a buyer can check.

## Four terms to settle before the vendor meeting

**Standalone AI tool.** Software that uses AI for one task, such as reading a document, and leaves the rest of the process to people or other systems.

**AI agent.** AI that can use tools or take steps towards a goal.

**Journey.** One piece of work from the customer's request to its completion. An address update under Know Your Customer (KYC) checks, which verify who a customer is, is one journey.

**Agentic operating system.** Our working definition is a shared layer that lets AI agents and people complete a journey under common business rules, approvals, records and stop controls. It is not an operating system in the technical sense. It can be built in stages, and it need not come from one vendor.

## What belongs in each layer

**Models and tools sit at the bottom.** This is where a document is read, a message drafted or a record looked up.

**The shared layer sits in the middle.** It holds the state of the case, the business rules, the approval points, the record of actions and the means to stop them. Axis Bank has published one example: [its architecture slide](https://www.axis.bank.in/docs/default-source/investor-presentations/axiom-our-approach-to-ai.pdf?sfvrsn=846a86e3_3) shows a common layer for context, AI governance and trust, covering policies, ownership, traceability and accountability. The slide does not say how much is built, and the bank does not use the term "agentic operating system".

**The journey and its human owners sit on top.** Someone must own the outcome, decide the exceptions and have the authority to halt the work.

## What RBI's guidance implies for the design

[Model risk guidance](https://www.rbi.org.in/scripts/bs_viewcontent.aspx?Id=5240) from the Reserve Bank of India (RBI), dated 3 December 2026, says AI that can use tools or execute actions should have a defined scope of use and controls, such as limits on actions (including prior authorisation where needed) and least-privilege access, meaning only the access the task requires. It also says end-to-end traceability and periodic access review should be established. [The same guidance](https://www.rbi.org.in/scripts/bs_viewcontent.aspx?Id=5240) says oversight should include ways to override, suspend or deactivate a model.

The wording is "should", and the guidance does not prescribe a platform. It covers banks, non-banking financial companies and other RBI-regulated entities it names, so insurers should read it here as a design reference.

Our inference is that end-to-end traceability becomes harder when every tool keeps its own record. In [RBI's 2025 survey](https://rbi.org.in/Scripts/PublicationReportDetails.aspx?ID=1306), 18% of the 127 entities that had deployed or were developing AI maintained audit logs, and 28% relied on human-in-the-loop mechanisms. The survey covered AI generally, not agents specifically.

## Decide how much the agent may do

Autonomy is best decided action by action. Gartner proposes four levels, which are voluntary analyst guidance. The last column is our own illustration, using a KYC address update.

| Gartner level | What the agent may do | What people do | Our KYC illustration |
|---|---|---|---|
| [Level 1: observe](https://insurance-canada.ca/2026/06/19/gartner-governance-ai-agent-failure/) | Read defined data sources; show output only to the requesting user | Use the output and do the work | Shows an officer the address on file |
| [Level 2: advise](https://insurance-canada.ca/2026/06/19/gartner-governance-ai-agent-failure/) | Recommend or draft, with no write access | Review all outputs and act manually | Flags a mismatch and drafts a query to the customer |
| [Level 3: act with approval](https://insurance-canada.ca/2026/06/19/gartner-governance-ai-agent-failure/) | Write data or send messages after approval of every action | Approve each action explicitly | Updates the address once an officer approves |
| [Level 4: act within guardrails](https://insurance-canada.ca/2026/06/19/gartner-governance-ai-agent-failure/) | Act independently within defined limits | Review exceptions, logs and aggregated outcomes | Completes matching, low-risk updates and passes on the rest |

A useful meeting question is, "Which level is each action at, and who agreed to it?" If the tool never goes beyond the first two levels, the case for a new shared layer is much weaker.

## One KYC update, including the part where it breaks

Imagine a hypothetical bank. A customer asks through the app to change their address and uploads a document as proof. The bank has decided that its agent may read and draft freely, but needs approval for every message or system change.

**The case opens.** The shared layer creates one case with one reference. Whether the customer later calls or visits a branch, staff see the same case and status.

**The document does not match.** The document reader, a tool in the bottom layer, extracts an address that differs from the form. The bank's rule, held in the shared layer, says a mismatch cannot be resolved by guesswork. The agent drafts a query, an operations officer approves it, and the message goes out. The record now shows the mismatch, the rule applied, the message and the approver.

**The customer corrects the form.** The agent checks it again and proposes the update. The officer sees the old address, the new one and the evidence together, then approves that specific change. The agent's access lets it amend this field and nothing else.

**The core system times out.** The agent does not know whether the update went through. A careless design tries again and may create a duplicate. A safer one marks the outcome as "unknown" and reads the core system to find out:

- If the change is there, the agent records it and closes the case without a second write.
- If it is not, the agent asks for approval to retry under the original request reference, so a system built to recognise that reference can reject a duplicate.
- If the answer is unclear, the agent stops and hands the case to a named operations owner.

**A person takes over.** The owner receives the documents, approvals, attempted update and unresolved question. They finish the work or suspend the agent's write access while the fault is investigated. The customer is told the request is still open.

## Where this design can fail

**Errors can travel.** In [laboratory tests by Kim and colleagues](https://arxiv.org/abs/2512.08296), agent architectures without centralised verification tended to propagate errors more than those with centralised coordination. These were benchmark tests rather than enterprise deployments, and they leave open whether any commercial platform performs better. We would therefore ask where one agent's output is checked before another acts on it.

**Approval can become a reflex.** Gartner [warns](https://insurance-canada.ca/2026/06/19/gartner-governance-ai-agent-failure/) that approvals can degrade under time pressure or fatigue without strong security testing, clear approval workflows with audit trails, and agent-specific incident response procedures. Our advice: reserve approval for actions that merit it, and show the evidence beside the button.

**A shared layer can spread a bad rule.** This is our own caution: every connected tool may follow the same mistake. Shared rules need an owner, testing and a way back to the previous version.

**It may be more than you need.** Fortune's account of [MIT NANDA's research](https://fortune.com/2025/08/21/an-mit-report-that-95-of-ai-pilots-fail-spooked-investors-but-the-reason-why-those-pilots-failed-is-what-should-make-the-c-suite-anxious/) says generative AI pilot failures were attributed mainly to a gap in using tools and designing workflows, not to weak models. Fortune cautions that NANDA builds AI agent protocols and may have an incentive here. We would start with one journey, and extend the layer when a second needs the same controls.

**Lock-in is a control problem too.** RBI guidance says a regulated entity is [accountable for the outcomes of all models it uses](https://www.rbi.org.in/scripts/bs_viewcontent.aspx?Id=5240), including those from third parties. Our recommendation, not an RBI requirement, is a portability test: can you export your rules, approval paths and action records in a form another system could use?

## The checklist to take into the meeting

Choose one real journey and ask the vendor, or your team, to run it with a failure included.
1. **State:** Does it remember where the case stands when the customer changes channel?
2. **Rules:** Does it apply your rules, and can you see which version was used?
3. **Approval:** Does it ask before the actions you specify, with the evidence in view?
4. **Write-back:** After a timeout, does it check before trying again?
5. **Exceptions:** Does an unresolved case reach a named person with its history intact?
6. **Record:** Can someone reconstruct the whole journey from one record?
7. **Stop:** Can an authorised person halt the agent, and what happens to work in progress?
8. **Exit:** Can you take the rules and records with you?

If several answers are no, the label has not been earned, though the product may still be useful for a narrower job. And if the task is contained and the tool cannot act on other systems, a single tool may be enough.

---

*Sample prepared for a candidate assignment. It does not represent Agentic Universe's published position.*
