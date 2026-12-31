# What an AI Agent Needs Around It Before It Can Finish a Regulated Job

*A buyer's guide to the "agentic operating system", tested on one KYC exception*

Some AI agents in UK financial services already do more than advise. In a 2026 survey by the Bank of England and the Financial Conduct Authority, [80% of respondents had agents in production for decision support](https://www.bankofengland.co.uk/report/2026/artificial-intelligence-in-uk-financial-services-2026), where the agent recommends and a human decides and acts. But [46% had agents executing actions within predefined limits, and 22% had agents acting independently with human approval for certain actions](https://www.bankofengland.co.uk/report/2026/artificial-intelligence-in-uk-financial-services-2026). Only [2% had deployed agents with broad autonomy](https://www.bankofengland.co.uk/report/2026/artificial-intelligence-in-uk-financial-services-2026). The levels overlap, so a firm can appear in more than one.

The two middle levels pose a design problem: what must be in place for an agent to act within limits, or with approval?

We argue that the answer is a shared operating layer, built for one workflow at a time.

## Six terms to agree on before the vendor meeting

- **Standalone AI tool:** a product that helps with one task, such as drafting or summarising, and leaves a person to carry the work to the next step.
- **AI agent:** software that uses an AI model to choose and take steps towards a goal, within the permissions it has been given.
- **Workflow:** all the steps that take a piece of work from request to finished outcome, across teams and systems.
- **Orchestration:** deciding what happens next in a job, who or what does it, and when to pass it to a person.
- **Finished job:** the outcome the customer or institution needed has happened and is recorded. A draft does not count by itself.
- **Agentic operating system:** our working term for the shared layer that lets agents, ordinary software and people finish a job across systems. It holds the business rules, permissions, approvals and record of actions.

The last term is a loose comparison with a computer's operating system. We do not claim it is an established product category. If a supplier uses the label, ask which of the parts below it can show you working.

## The model is only one part of the work

In the same UK survey, the most cited non-regulatory constraints were [integrating AI into business processes and decisions, and legacy systems or infrastructure](https://www.bankofengland.co.uk/report/2026/artificial-intelligence-in-uk-financial-services-2026). Only 23% and 22% of respondents called these large, so they are not a universal barrier.

Deloitte argues that success in banking depends [less on the number of agents than on whether the architecture supports autonomy that is traceable, governable and resilient](https://www.deloitte.com/uk/en/Industries/financial-services/blogs/ai-architecture-in-banking.html). For a buyer, that means examining access, records and escalation before comparing how many agents a product includes.

## The five parts of the layer, and how to check each one

**Orchestration moves the case.** Deloitte argues that agentic systems need a layer that can [sequence tasks, enforce policy, manage hand-offs and escalate exceptions](https://www.deloitte.com/uk/en/Industries/financial-services/blogs/ai-architecture-in-banking.html). Ask the supplier to show a case that goes wrong halfway. See where it waits, who is told, and whether anyone must re-enter the details.

**Rules and permissions set the boundary.** The Reserve Bank of India (RBI), which regulates the country's banks, published voluntary AI guidance on 10 December 2026. It says an agent's [scope of autonomy should be clearly defined, including the actions, systems, data and tools it can reach](https://rbi.org.in/scripts/NotificationUser.aspx?Id=13782&Mode=0), with permissions limited to what the authorised purpose needs.

In our judgement, those limits should be enforced outside the prompt. An instruction not to edit a customer record can be misread. An account with no right to edit the record cannot do it. Ask to see the access settings as well as the prompt.

**Human approval controls the actions that matter.** A named person, with authority to say no, decides before a defined action takes effect. Check what the approver sees on screen, and what happens to the case if they decline.

**The action record explains what happened.** It logs what was done, by which agent or person, using what information, under which rule and with whose approval. RBI's separate model risk guidance, dated 3 December 2026, says models that act on their own should have [limits on their actions, least-privilege access, end-to-end traceability and periodic access review](https://www.rbi.org.in/scripts/bs_viewcontent.aspx?Id=5240). Least privilege means giving only the access a task requires. The document does not state whether it is binding, so ask your compliance team how to treat it.

**The independent stop works when the agent does not.** RBI's voluntary guidance says there should be effective means to [intervene, override, suspend or terminate the system independently of the agent](https://rbi.org.in/scripts/NotificationUser.aspx?Id=13782&Mode=0). In our reading, a stop button that depends on the agent obeying it would not qualify. Ask who can use the control, then watch them test it.

## One KYC exception, from mismatch to closed case

Imagine a customer of a hypothetical bank who has moved house and asks for a new address on their account. The document they upload shows a different one.

This is an exception in the bank's Know Your Customer (KYC) process, the checks it uses to confirm who its customers are. A standalone tool could spot the mismatch and draft an email. Someone would still have to send it, watch for the reply and update the record.

Here is how the case might run through a shared layer.

| Step | Who acts | Limit or rule | What is recorded |
|---|---|---|---|
| Open the case | Ordinary software | A mismatch always opens a case | Both addresses, rule applied |
| Gather existing records | Agent | Read-only, this customer only | Records viewed |
| Request a valid document | Agent | Approved template, registered contact details | Message sent, reply received |
| Compare the new document | Agent | May recommend, may not decide | Recommendation, evidence used |
| Approve or decline the change | Named KYC officer | Must view the document first | Decision, reason, officer's name |
| Update the customer record | Ordinary software | Runs only with a recorded approval | Old and new values, approval reference |
| Reverse a wrong update | Named KYC officer | Restores the old value, reopens the case | Who reversed it, and why |

Orchestration carries the case from row to row. If the customer never replies, it passes the case to a person after a set waiting period.

The independent stop has no row because it applies to all of them. If the agent began contacting the wrong customers, an operations manager could suspend its access from outside, and open cases would move to a staff queue with their history intact.

On its own, the agent only reads, asks and recommends. You can use the same columns for any process you are reviewing: a cell you cannot fill in is your next design question.

## Where this goes wrong

Among the 127 RBI-supervised entities that were using or developing AI in a 2025 survey, [28% relied on human-in-the-loop mechanisms and 14% had regular audits](https://rbi.org.in/Scripts/PublicationReportDetails.aspx?ID=1306). Human-in-the-loop means a person takes part in or checks the work. The survey covered AI in general, not only agents.

Even when the parts exist, look for these weaknesses.

- **Unclear authority.** Nobody can name who granted the agent's permissions or who may change them. This one is our own judgement.
- **Approval by habit.** An officer facing a long queue clicks "approve" without opening the document. RBI's 3 December model risk guidance says oversight should consider [over-reliance on model outputs and decision fatigue](https://www.rbi.org.in/scripts/bs_viewcontent.aspx?Id=5240).
- **A partial record.** The log omits the information the agent relied on. RBI's voluntary 10 December guidance says monitoring should allow material actions to be [identified and, where necessary, reconstructed](https://rbi.org.in/scripts/NotificationUser.aspx?Id=13782&Mode=0).
- **An untested stop.** No one has tried the control with cases in progress. The 3 December guidance says testing should cover [whether override, suspension or deactivation mechanisms work](https://www.rbi.org.in/scripts/bs_viewcontent.aspx?Id=5240).

A more basic objection is that many jobs need none of this. RBI's voluntary guidance asks entities to consider [whether a simpler AI or non-AI approach could achieve the objective](https://rbi.org.in/scripts/NotificationUser.aspx?Id=13782&Mode=0). If a job is one step, stays in one system and needs no separate approval, use a simple tool or ordinary software.

Consider a shared layer when a case crosses systems, needs a named person's approval and must leave one record. Build it for one workflow, and extend it only when a second can reuse the same rules, approvals and record.

## A checklist for one system

Choose one system you already run or are being asked to buy, and ask for a demonstration where you can.

1. Would something simpler do the job?
2. Does it finish the job across every system involved, or stop at a draft?
3. Are our rules enforced through system access as well as instructions?
4. Which actions wait for approval, and who is the named approver?
5. Can we pull up a past case and see each action, the information used and the rule applied?
6. Can a wrong action be traced and reversed?
7. Who can halt the agent without its cooperation, and when was that last tested?

If the first answer is yes, use the simpler option. Otherwise, if any later answer is unclear, let the agent recommend and have a person carry out the action.

---

*Sample prepared for a candidate assignment. It does not represent Agentic Universe's published position.*
