"""LangGraph orchestration behind a tiny interface. The only module that imports langgraph (R2).

A sequential runner with identical semantics is the fallback, so the pipeline never depends on the graph library (R9)."""
from __future__ import annotations

from typing import Any, Callable, Mapping

State = dict[str, Any]
Node = Callable[[State], State]


class SequentialRunner:
    name = "sequential"

    def __init__(self, supervisor: Node, workers: Mapping[str, Node], max_steps: int = 30) -> None:
        self.supervisor, self.workers, self.max_steps = supervisor, workers, max_steps

    def invoke(self, state: State) -> State:
        state = {**state}
        for _ in range(self.max_steps):
            state.update(self.supervisor(state))
            nxt = state.get("next", "end")
            if nxt == "end":
                return state
            state.update(self.workers[nxt](state))
        state["error"] = "step limit reached"
        return state


class LangGraphRunner:
    name = "langgraph"

    def __init__(self, schema: type, supervisor: Node, workers: Mapping[str, Node], max_steps: int = 30) -> None:
        from langgraph.graph import END, START, StateGraph

        g = StateGraph(schema)
        g.add_node("supervisor", supervisor)
        for name, fn in workers.items():
            g.add_node(name, fn)
            g.add_edge(name, "supervisor")
        g.add_edge(START, "supervisor")
        g.add_conditional_edges("supervisor", lambda s: s.get("next", "end"),
                                {**{n: n for n in workers}, "end": END})
        self._app = g.compile()
        self._max_steps = max_steps

    def invoke(self, state: State) -> State:
        return dict(self._app.invoke(state, config={"recursion_limit": self._max_steps}))


def make_runner(schema: type, supervisor: Node, workers: Mapping[str, Node], prefer: str = "langgraph"):
    if prefer == "langgraph":
        try:
            return LangGraphRunner(schema, supervisor, workers)
        except Exception:  # noqa: BLE001 - any import or compile problem degrades to the sequential runner
            pass
    return SequentialRunner(supervisor, workers)
