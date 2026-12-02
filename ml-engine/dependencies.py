from dataclasses import dataclass, field
import networkx as nx

from config import settings
from connectors.live_feeds import LiveFeedManager
from feedback.override_store import OverrideStore
from forecasting.prepositioner import RecommendationStore
from forecasting.zone_history import ZoneHistoryStore
from geospatial.edge_features import enrich_graph_edges
from geospatial.road_graph import load_best_road_graph
from models.demand_forecaster import DemandForecaster
from models.nlp_models import NLPModelManager, get_nlp_manager
from models.urgency_scorer import UrgencyScorer
from optimization.reoptimizer import PlanStore
from road_graph import load_or_create_road_graph
from schemas import DispatchDecision
from services.routing_service import DynamicRoutingEngine


@dataclass
class EngineState:
    road_graph: nx.DiGraph
    routing_engine: DynamicRoutingEngine
    nlp_manager: NLPModelManager
    urgency_scorer: UrgencyScorer
    plan_store: PlanStore
    zone_history: ZoneHistoryStore
    demand_forecaster: DemandForecaster
    recommendation_store: RecommendationStore
    live_feed_manager: LiveFeedManager
    override_store: OverrideStore
    forecast_counter: int = 0
    active_decisions: list[DispatchDecision] = field(default_factory=list)
    decision_edges: dict[str, list[str]] = field(default_factory=dict)


_state: EngineState | None = None


def init_engine_state() -> EngineState:
    global _state
    legacy_graph = load_or_create_road_graph(settings.resolved_road_graph_path)
    best = load_best_road_graph()
    if not best.terrain_enriched and isinstance(best.graph, nx.MultiDiGraph):
        enrich_graph_edges(best.graph)
        best.terrain_enriched = True
    routing_engine = DynamicRoutingEngine(
        graph=best.graph,  # type: ignore[arg-type]
        graph_source=best.graph_source,
        is_synthetic=best.is_synthetic,
        terrain_enriched=best.terrain_enriched,
    )

    nlp = get_nlp_manager()
    nlp.load_models()
    scorer = UrgencyScorer()
    if scorer.model_path.exists():
        scorer.load()

    forecaster = DemandForecaster()
    forecaster.load()

    _state = EngineState(
        road_graph=legacy_graph,
        routing_engine=routing_engine,
        nlp_manager=nlp,
        urgency_scorer=scorer,
        plan_store=PlanStore(),
        zone_history=ZoneHistoryStore(),
        demand_forecaster=forecaster,
        recommendation_store=RecommendationStore(),
        live_feed_manager=LiveFeedManager(),
        override_store=OverrideStore(),
    )
    return _state


def get_engine_state() -> EngineState:
    global _state
    if _state is None:
        return init_engine_state()
    return _state


def get_road_graph() -> nx.DiGraph:
    return get_engine_state().road_graph
