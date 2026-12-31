# What should an agentic operating system actually do?

*Five duties to check before a bank or insurer builds or buys a shared layer for AI agents*

In late 2025, half of the AI agents in large enterprises worked in isolated silos, according to [a Salesforce (MuleSoft) survey](https://www.salesforce.com/news/stories/connectivity-report-announcement-2026/) of IT leaders in nine countries. India was not one of them, and Salesforce sells integration products, so it has an interest in the finding. Still, when a bank or insurer adds a second agent, then a third and a tenth, what should they all share?

Some vendors now answer with a label, the "agentic operating system". We think a list of what such a thing must do is more useful. This article sets out five duties, follows them through one case and ends with a checklist for bought and built systems alike.

## The terms, before the argument

**Agentic AI** means systems that can plan or carry out steps towards a task. Using it does not mean the system acts without a person.

A **standalone AI tool** does one job in one place, such as summarising a call, with its own settings and logs.

A **system of record** is the application whose data the institution treats as final, such as the core banking or policy administration system.

**Agentic operating system** has no agreed definition. We use it to mean a shared layer over existing systems that controls what agents may do, routes approvals and keeps a record of their actions. It does not replace core systems or a computer's operating system. From here on, we call it the shared layer.

## Many companies plan agents, but few report mature governance

In our view, one team can manage a single agent. Trouble starts when a servicing agent and a collections agent contact the same borrower, each with its own access settings and log. If the borrower disputes the outcome, someone has to piece the story together from separate tools.

In the same [vendor survey](https://www.salesforce.com/news/stories/connectivity-report-announcement-2026/), 86% of IT leaders were concerned that agents would bring more complexity than value without proper integration. Only 54% of organisations had [a centralised governance framework with formal oversight](https://www.salesforce.com/news/stories/connectivity-report-announcement-2026/) for their agentic capabilities.

In Deloitte's 2025 global survey, close to three-quarters of companies planned to deploy agentic AI within two years, yet [only 21% of those companies](https://www.deloitte.com/us/en/about/press-room/state-of-ai-report-2026.html) reported a mature model for governing agents. The figure is not specific to banks or to India.

None of this proves that a shared layer improves results. Our case is narrower: when AI acts across several systems, separate tools with their own rules and records make the work hard to control or explain afterwards.

## Five duties, and where each one comes from

The Reserve Bank of India (RBI), the country's central bank and banking regulator, issued guidance on responsible AI adoption in December 2026. It is [voluntary and non-prescriptive](https://rbi.org.in/scripts/NotificationUser.aspx?Id=13782&Mode=0), and written for entities involved in AI for RBI-regulated financial activities. It does not mention insurers, though we suggest they use it as a reference. Four of our five duties draw on it. Putting all five in one shared layer is our inference, not an RBI recommendation.

**Permissions.** The guidance says an agent's autonomy should be clearly defined, including [the actions, systems, data and tools](https://rbi.org.in/scripts/NotificationUser.aspx?Id=13782&Mode=0) it can access, and limited to what the authorised purpose needs.

**Approvals.** Entities should also set [clear boundaries](https://rbi.org.in/scripts/NotificationUser.aspx?Id=13782&Mode=0) between what agents do on their own and what needs human approval, with greater human control where the potential consequences are higher. In practice, we would send each case to a named person with the authority to decide and the evidence they need.

**Action record.** The guidance also says material agent actions should be identifiable and, where necessary, [reconstructable](https://rbi.org.in/scripts/NotificationUser.aspx?Id=13782&Mode=0). We would keep one record per case, showing what the agent did, on what data, under which rule and with whose approval.

**Stop and override.** The same passage calls for effective means to [override, suspend or terminate the system](https://rbi.org.in/scripts/NotificationUser.aspx?Id=13782&Mode=0) independently of the agent.

**Business rules.** This duty is our own design judgement. Rules should sit outside any single agent, so that a policy change is made once.

| Duty | What it controls | What to ask for as proof |
|---|---|---|
| Permissions | Which systems, data and actions each agent can use | A blocked attempt at something outside the agent's purpose |
| Business rules | Which policy applies, and in which version | One rule changed centrally, then applied by every agent that uses it |
| Approvals | Who must decide before an action goes ahead | A case held until the right person approved it |
| Action record | What can be reconstructed later | One closed case, read from start to finish in a single place |
| Stop and override | How people halt or reverse the work | A live suspension carried out without the agent's cooperation |

In a supplier meeting, use the third column: each item is something you can watch happen.

## One KYC exception, followed from start to finish

Take a hypothetical bank running a know-your-customer (KYC) check. A customer's address on one document does not match the address on another.

**The request.** An agent spots the mismatch and prepares a message asking for a current proof of address. *Permissions* let it read this customer's KYC file and send an approved template. They do not let it open the customer's loan account or change any core record. The *action record* opens with the mismatch, the documents compared and the message sent.

**The reply.** The customer uploads a new document. The agent, within its *permissions*, links it to the case and extracts the address. The file is evidence, so any text inside it that reads like an instruction is ignored. The record notes what arrived and what was read from it.

**The rule check.** The agent calls the bank's current address policy, which is held in the shared *business rules*. Suppose the policy accepts this type of document but sends any address change after a mismatch to a person. The record stores the rule and its version.

**The approval.** A KYC officer with authority over the case sees both original documents, the new one, the rule and the proposed change. Under the *approvals* duty, the officer can approve, reject or ask for more, and the decision is recorded against their name.

**The update.** Approval opens a narrow permission to change one field for one customer. The agent submits the change and reports the task as done.

Now suppose it isn't. The core system timed out and the old address is still there. If the workflow trusts the agent's message, the case closes with a wrong record and a clean-looking log. A better design reads the address back from the system of record, finds it unchanged and reopens the case.

If the same failure appears elsewhere, *stop and override* lets an operations manager suspend the agent's updates at once, while staff finish the open cases by hand.

## Where a shared layer can fail

**More agents can mean more ways to go wrong.** A UC Berkeley-led preprint from 2025 identified [14 failure modes in multi-agent systems](https://arxiv.org/abs/2503.13657), grouped into system design, misalignment between agents and task verification. The authors also say performance gains on popular benchmarks are [often minimal](https://arxiv.org/abs/2503.13657). They studied coding, maths and general tasks using older models, not banking or production systems, so this is only a reason for caution. Use the fewest agents that can do the job, and check the outcome in the system of record.

**Central rules can spread a mistake.** One wrong rule can affect every agent that relies on it, so changes need testing, an owner and a way back.

**Approvals can become a formality.** If officers receive too many cases with too little evidence, they may approve by habit. The log will then show a human decision that nobody really made.

**You may not need the layer at all.** The RBI guidance says entities should consider whether [a simpler approach, with or without AI](https://rbi.org.in/scripts/NotificationUser.aspx?Id=13782&Mode=0), could meet the objective. Where a tool only advises staff inside one application, its own controls may be enough. The case for sharing them begins when AI acts, the work crosses systems and someone will have to explain it later. Even then, we would start with one workflow.

## A checklist for one agent

Choose one live or proposed agent and ask the team or supplier responsible:

1. Can you list every system, data source and action it can reach, and say why it needs each one?
2. Where are its business rules held, and who can change them?
3. Which actions wait for a person, and what does that person see before deciding?
4. After it reports success, what checks the system of record?
5. Who can suspend it, and when was that last tested?
6. Could you export its rules and action records if you changed supplier?
7. Would a simpler tool do the job?

Then pick a completed case and ask someone outside the team that built the agent to reconstruct what it did, under which rule and with whose approval. If they can't do it without calling the builders, you have found the first thing to fix.

---

*Sample prepared for a candidate assignment. It does not represent Agentic Universe's published position.*
