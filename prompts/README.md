# Prompts

The LLM prompts of the paper. The code that the LLM returned for the two selector prompts is in
[../selectors/](../selectors/).

All calls used `claude-opus-5-5` through the Claude Code command line in print mode (`claude -p`), with reasoning
effort high, no tools, a fixed one-line system prompt and default decoding.

| file | what the LLM must return | used by |
|---|---|---|
| `selector_v1.prompt.txt` | `select_scope(env, S, viol, k, rng)`: the first version of the selector | Scoped (LLM), first version |
| `selector_v2_revision.prompt.txt` | a revised `select_scope` | Scoped (LLM), the version in the paper |
| `repair_heuristic.prompt.txt` | a repair heuristic, used as the warm start of CP-SAT | CP-SAT (heur.) |
| `rule_translation_dfjsp03_050.prompt.txt` | the template and the parameters of each rule | every method (rule translation) |

Notes:

1. **No task data.** The selector prompts and the heuristic prompt describe the problem class, the 27 rule types, the
   repair loop and the data the code can read. They hold no task.
2. **The revision prompt.** It held the code of the first selector and a trace of its runs on development tasks.
   These two parts are replaced by a note. The instructions are unchanged. The code of the first selector is
   `selectors/selector_v1.py`.
3. **Rule translation.** There is one call per instance and level (30 calls). The instructions and the list of
   templates are the same in each call. Only the attribute values, the machine list and the hard rule sentences of
   the level change. The file shows the call for dfjsp03 at level 50.
