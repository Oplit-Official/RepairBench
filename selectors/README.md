# Selectors

The two selectors that the LLM wrote for the paper. Each file is the code that the LLM returned, not edited. Only
the first line (a comment that gives the model, the date and the prompt) was added.

| file | prompt | use in the paper |
|---|---|---|
| `selector_v1.py` | `prompts/selector_v1.prompt.txt` | first version |
| `selector_v2.py` | `prompts/selector_v2_revision.prompt.txt` | Scoped (LLM), the version in the paper |

Each file defines `select_scope(env, S, viol, k, rng)`. The repair loop calls it at each round:

- `env`: an object that gives the task data (operations, machines, translated rules) and helpers, for example
  `env.free` (the operations that may move) and `env.scope(rule, S)` (the operations that a rule involves);
- `S`: the current schedule, `{operation id: [machine, start, end]}`;
- `viol`: the rules that `S` breaks, `{rule id: number of violations}`;
- `k`: the number of operations to free;
- `rng`: a `random.Random` object.

It returns the set of operations to free. CP-SAT then schedules these operations again and keeps all other
operations fixed. The paper describes the repair loop. This release does not hold the code of the loop or of `env`.
