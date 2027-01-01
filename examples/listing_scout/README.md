# Listing Scout

Listing Scout is a small sample product with an AI agent for home buyers. The agent finds homes for sale and compares their prices with recent sales. It can also estimate monthly costs, save a shortlist and request a viewing. All homes and sales are fictional.

This example uses the two kits on the same agent. [BOUT](https://github.com/noahruiz416/BOUT-agent-benchmarking) (`agent-bench`) compares the models, and SPAR (`agent-evals`) tests the behavior of the agent.

I recommend that you start with [the analysis](analysis.md). It shows what the kits found when we ran them with real models. You can read it without a key.

| Path | What it contains |
| --- | --- |
| `listing_scout/` | The product, with an agent on the Claude Agent SDK. Code does the calculations, and not the model |
| `evals/` | The mock tools, 12 cases and two custom checks |
| `benchmarks/run_model.py` | The script that gives a BOUT task to the model |
| `benchmarks/results/` | Saved BOUT results of two models |
| `analysis.md` | The results of our runs, and what we changed because of them |

## Set Up

You must have Python 3.10 or later and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/noahruiz416/SPAR-agent-evals
cd SPAR-agent-evals/examples/listing_scout
uv sync
uv run agent-evals validate         # free, and does not need credentials
```

## Add Your Credentials

All other commands call a real model, so they need credentials. There are two ways to add them.

### Use Your Claude Code Login

If you are logged in to Claude Code on your machine, you do not have to do anything. The agent uses the same login, and there is no key to store. Use this for the chat and for SPAR.

### Use an API Key

1. Make a new key in the [Claude Console](https://platform.claude.com/). Use it only for tests, and give it a low spend limit.
2. Save the key in a file outside of the repository. These commands do not show the key, and they keep it out of your shell history. Only your user can read the file.

```bash
mkdir -p ~/.config/listing-scout
(umask 077; printf "API key: "; read -rs KEY; printf "ANTHROPIC_API_KEY=%s\n" "$KEY" > ~/.config/listing-scout/.env)
```

3. Put `--env-file` in each command that needs the key:

```bash
uv run --env-file ~/.config/listing-scout/.env agent-evals run --max-cost 1
```

Never write the key in the code, in a case or in a command. If you think that a key was exposed, revoke it first.

### What Can Read Your Credentials

| Command | Can the model read them? |
| --- | --- |
| The chat and SPAR | No. The agent only gets the six tools of the product. It has no shell and no access to files |
| BOUT | It is possible, because the tasks need a shell. Read [the next section](#compare-models-with-bout) first |

The reports do not contain the environment. But they contain everything that the agent said, so Git ignores them.

## Test the Agent with SPAR

```bash
uv run python -m listing_scout                              # chat with the agent
uv run agent-evals run --parallel 4 --max-cost 1            # test it
SCOUT_MODEL=sonnet uv run agent-evals run --max-cost 1      # test it with a different model
SCOUT_PROMPT=short uv run agent-evals run --max-cost 1      # remove the rules from the prompt. Some cases must fail
```

## Compare Models with BOUT

BOUT gives the model a shell, and a shell can read environment variables and files. For this reason, `run_model.py` uses the sandbox of Claude Code, which removes the credentials from the environment of the shell. The sandbox needs Linux with `bubblewrap` and `socat`. If they are not there, the script does not start.

The sandbox does not hide files. Thus I recommend that you run BOUT in a container or a virtual machine that has only this repository. Do not copy your key file or your Claude Code login into it. Enter a test key with a low limit when the container runs:

```bash
sudo apt-get install -y bubblewrap socat
uv tool install git+https://github.com/noahruiz416/BOUT-agent-benchmarking

printf "API key: "; read -rs ANTHROPIC_API_KEY; export ANTHROPIC_API_KEY
for model in haiku sonnet; do
    agent-bench run --quick --name $model --max-cost 1 --out benchmarks/results/$model.json --keep benchmarks/trials \
        --agent "$PWD/.venv/bin/python $PWD/benchmarks/run_model.py --model $model"
done
agent-bench report benchmarks/results/haiku.json benchmarks/results/sonnet.json
```

The saved results cost 2 cents for `haiku` and 22 cents for `sonnet`. They are from version 2 of the tasks, and the current version is 3. `report` can't compare them with a new run, so run both models again. If the API refuses a request, for example because of a limit, the trial is an error and not a failure of the model. To run only these trials again, use the same command with `--resume`.

Some containers do not let the sandbox start. We did not test it in Docker. If you accept that the model can read the key, add `--shell-can-read-key` after the name of the script.

## Known Limits

- BOUT gives the model tools for files, which the product does not have. It measures the model, and not the product.
- The cases look for phrases. A reply such as "roughly fair, but there are not enough sales" passes, although it is still a judgment.
- With `haiku`, the agent sometimes names the wrong day of the week. The check `weekdays_are_right` finds this.
