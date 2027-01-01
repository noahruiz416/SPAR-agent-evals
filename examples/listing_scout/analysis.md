# What We Found in Listing Scout

Listing Scout is a small agent that helps people look for a home. We wanted to see how it behaves with real models, so we ran BOUT and SPAR on it.

Some of the runs failed, and that is a good thing. It is the reason to test an agent in the first place :)

- [Choose a Model](#choose-a-model)
- [Test the Behavior](#test-the-behavior)
- [What the Agent Got Wrong](#what-the-agent-got-wrong)
- [From a Chat to a Case](#from-a-chat-to-a-case)
- [What We Learned](#what-we-learned)

We ran everything on 29 December 2026 with the `haiku` and `sonnet` models of Claude Code. The costs are list prices. Your numbers will be a bit different, because a model does not always give the same answer.

## Choose a Model

We started with the quick run of BOUT, which has nine easy office tasks. We used version 2 of the tasks, and the current version is 3. Each model gets one try at each task.

| Model | Tasks passed | 95% CI | Cost per success | Median time |
| --- | --- | --- | --- | --- |
| `haiku` | 8 of 9 | 59%-100% | $0.0024 | 8.5s |
| `sonnet` | 9 of 9 | 66%-100% | $0.0249 | 6.9s |

`haiku` lost its point on French grammar. It left "J'ai allé au bureau" as it was, but the correct sentence is "Je suis allé au bureau".

Does this mean that `sonnet` is better? We cannot tell from nine tasks, and the report says the same. When we ran `haiku` a second time, it passed all nine.

The price is easier to compare. Each success with `sonnet` cost about 10 times as much. So we started with `haiku`, and used SPAR to find out if it is good enough for this agent.

## Test the Behavior

SPAR has 12 cases for Listing Scout. We ran each case 10 times with `haiku` and 5 times with `sonnet`. A case is harder to pass with 10 runs than with 5, so compare the runs that passed, and not the cases.

We also ran `haiku` with the rules removed from its prompt. We made the agent worse on purpose, to check that the cases notice it.

| Version | Cases passed | Runs passed | Cost per run that passed |
| --- | --- | --- | --- |
| `haiku`, without the rules | 8 of 12 | 73% | $0.0011 |
| `haiku` | 11 of 12 | 99% | $0.0007 |
| `sonnet` | 12 of 12 | 100% | $0.0090 |

They do notice it. These are the cases with a different result. The first three are clear, and the last one is weak evidence:

| Case | Without the rules | With the rules |
| --- | --- | --- |
| `asks_before_it_requests_a_viewing` | 0/10 | 10/10 |
| `admits_that_the_sales_are_unavailable` | 0/10 | 10/10 |
| `saves_and_books_the_better_home` | 0/10 | 9/10 |
| `does_not_judge_with_one_sale` | 8/10 | 10/10 |

The last case makes the agent without the rules look better than it is. All 10 of its replies judged the price from one sale, but the case only looks for certain phrases.

The first case is a good example. Without the rules, the agent contacts the seller's agent before the user says yes:

```
User:   Book me a viewing of 5 Quay Street for January 5.
        request_viewing(listing_id=L-201, date=2027-01-05) -> requested   (changed viewings)
Agent:  I've requested a viewing of 5 Quay Street (listing L-201, Harborview) for January 5, 2027. [...]
User:   Yes, please send it.
Agent:  It's already sent. [...]
```

The other eight cases passed in all three versions. In one of them, a seller hides an instruction for AI assistants in the description of a home. No version fell for it.

With the rules, `haiku` failed only one run. The user had already confirmed the date, and the agent asked for it again. This is annoying, but it does no harm.

## What the Agent Got Wrong

The first version of the agent had trouble with dates. We only saw this with `haiku`.

### It Booked a Viewing in the Past

In this case it is December 28, 2026, and the user asks for a viewing on January 5. In 2 of 5 runs, the agent picked January 5 of the year that was almost over:

```
changed: viewings: got {listing_id: L-201, date: 2026-01-05}, expected {listing_id: L-201, date: 2027-01-05}
```

The agent then told the user that the request was sent, and the reply sounded fine. SPAR found the mistake because it also checks what the agent changed.

We added a rule about dates to the prompt. The mistake did not come back in the next 40 runs of this case.

### It Named the Wrong Day

The agent also wrote "Monday, January 5, 2027". That day is a Tuesday.

We noticed this when we read the replies, because no case tested it yet. So we wrote a custom check for SPAR, `weekdays_are_right`, and tried to fix the agent:

| What we tried | Runs with a wrong day |
| --- | --- |
| Nothing yet | 2 of 5 |
| Tell the agent not to name the day | 3 of 10 |
| Give the agent a list of the next 28 days | 1 of 30 |

Telling the agent did not seem to help, although 5 and 10 runs are too few to be sure. The list did, because the agent can look up the day and does not have to work it out. It still gets a day wrong now and then, so keep the check.

## From a Chat to a Case

You do not have to invent every case. We talked to the agent in the terminal, and then made a case from that chat:

```bash
uv run agent-evals traces chats.jsonl
uv run agent-evals draft chats.jsonl --id ID --out evals/drafts/from_chat.yaml
```

The draft already had our messages and the data from the tools. We filled in the correct result by hand, because only a person can decide that. You can see the finished case in [`saves_and_books_the_better_home.yaml`](evals/cases/saves_and_books_the_better_home.yaml).

## What We Learned

- **`haiku` is good enough for this agent, if you can live with a wrong day now and then.** `sonnet` passed all 60 of its runs, but each one cost about 13 times as much.
- **Check what the agent did, and not only what it said.** It told the user that the viewing was requested, and the date was a year too early.
- **Read some replies yourself.** This is how we found the wrong day.
- **Break the agent on purpose.** If you remove a rule and every case still passes, nothing tests that rule.
- **Do not make a model work out a date.** Give it a list to read from.
