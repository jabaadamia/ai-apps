# Pattern Journal · jabaadamia · Weeks 5 to 7

*Copied from `docs/journal/jaba_adamia.md`. One entry per week: the pattern, one place I saw or
used it, one thing I would do differently.*

## Week 5 · Tool Contract

Our first tool was `start_session`: a contract, a registry entry, an MCP registration and a golden
file, all built exactly as asked, and it was still the wrong tool. A session is created by the
client and the model only runs inside one, so the registry was claiming a capability nobody should
use, and the tests had grown around it — removing it cost a whole PR. I caught it while planning
HW2, not while reviewing Lab 5. Next time I would ask "should the model be able to ask for this at
all?" before asking how to wrap it.

## Week 6 · Session State

The session store stayed what it was in the first slice: an in-memory dict keyed by session id, no
streaming and no long-term memory. What I noticed while planning the HW2 tools is that the missing
state shapes them more than the lecture did: with nothing to read from, each tool takes its
subject in the arguments — a topic, a question id — and the golden runner calls it cold, with no
setup. I would keep that constraint once a store exists, because a tool whose contract can be
checked in one call is a tool a reviewer can check.

## Week 7 · Supervised Autonomy Loop

I ran HW2 as a supervised loop: contract first, then the tool, then a deliberately broken branch
to prove the gate. The agent wrote the body, the five cases and the decision record from the
contract, and I checked the parts a test cannot check — that a topic maps to a file we own, that
the citation is a value the server produced rather than a string the model writes, and that each
failure tells the model what to do next. The red run changed one line, the six-value enum became a
plain string, and 11 tests went red, including both golden cases; the interesting failure was
`b1`, which stopped being a refusal and became an internal error, which told me the case is
asserting the reason and not just the outcome. What I would do differently: run that red check on
the first tool of the project rather than the last, because that is when changing a contract is
still cheap.
