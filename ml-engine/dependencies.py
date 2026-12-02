from dataclasses import dataclass, field
import networkx as nx

from config import settings
from models.nlp_models import NLPModelManager, get_nlp_manager
from models.urgency_scorer import UrgencyScorer
from road_graph import load_or_create_road_graph
from schemas import DispatchDecision


@dataclass
class EngineState:
    road_graph: nx.DiGraph
    nlp_manager: NLPModelManager
    urgency_scorer: UrgencyScorer
    active_decisions: list[DispatchDecision] = field(default_factory=list)
    decision_edges: dict[str, list[str]] = field(default_factory=dict)


_state: EngineState | None = None


def init_engine_state() -> EngineState:
    global _state
    graph = load_or_create_road_graph(settings.resolved_road_graph_path)
    nlp = get_nlp_manager()
    nlp.load_models()
    scorer = UrgencyScorer()
    if scorer.model_path.exists():
        scorer.load()
    _state = EngineState(road_graph=graph, nlp_manager=nlp, urgency_scorer=scorer)
    return _state


def get_engine_state() -> EngineState:
    global _state
    if _state is None:
        return init_engine_state()
    return _state


def get_road_graph() -> nx.DiGraph:
    return get_engine_state().road_graph
