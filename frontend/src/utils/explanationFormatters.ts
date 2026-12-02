const REASON_TRANSLATIONS: Record<string, string> = {
  TRIAGE_HIGH_URGENCY: "High-Priority Emergency",
  TRIAGE_SOS_CLUSTER: "Multiple Nearby Reports",
  TRIAGE_CORROBORATED_REPORTS: "Multiple Reports Received",
  TRIAGE_VULNERABILITY_EVIDENCE: "Vulnerable People May Be at Risk",
  TRIAGE_LONG_UNFULFILLED_WAIT: "Extended Wait Time",
  TRIAGE_DUPLICATE_SUPPRESSED: "Duplicate Reports Consolidated",
  TRIAGE_SEVERITY_ESCALATION: "Severity Escalated",
  ROUTE_FLOOD_RISK_AVOIDANCE: "Safer Flood-Avoidance Route",
  ROUTE_BLOCKED_EDGE_AVOIDANCE: "Blocked Road Avoided",
  ROUTE_ELEVATION_ADVANTAGE: "Higher-Elevation Corridor",
  ROUTE_DETOUR_REQUIRED: "Detour Around Hazard",
  ROUTE_UNREACHABLE_DESTINATION: "Direct Road Unreachable",
  ROUTE_HANDOFF_NODE_REQUIRED: "Nearest Safe Handoff Point",
  ROUTE_LOW_RISK_ALTERNATIVE: "Clear Route Available",
  ALLOC_URGENCY_PRIORITY: "Prioritized by Emergency Severity",
  ALLOC_REMOTE_ZONE_FAIRNESS: "Remote-Area Fairness Protection",
  ALLOC_STARVATION_PREVENTION: "Preventing Prolonged Wait",
  ALLOC_CAPACITY_CONSTRAINT: "Vehicle Capacity Reached",
  ALLOC_INVENTORY_CONSTRAINT: "Limited Depot Supplies",
  ALLOC_SPLIT_DELIVERY: "Multiple Vehicles Required",
  ALLOC_LOCKED_ASSIGNMENT: "Confirmed Coordinator Assignment",
  ALLOC_UNREACHABLE_ROUTE: "Route Temporarily Blocked",
  ALLOC_GREEDY_BASELINE_REJECTED: "Optimized Global Dispatch",
  FORECAST_DEMAND_SURGE: "Rising Demand Expected",
  FORECAST_RAINFALL_INCREASE: "Increasing Rainfall Risk",
  FORECAST_RIVER_RISK: "Elevated Flood Risk",
  FORECAST_NEIGHBOR_SPILLOVER: "Nearby Area Demand Spillover",
  FORECAST_P85_UPPER_ESTIMATE: "Upper-Range Demand Estimate",
  PREPOSITION_EARLY_STAGING: "Recommended Early Supply Placement",
  PREPOSITION_SAFE_ELEVATION: "Elevated Staging Location",
  PREPOSITION_APPROVAL_REQUIRED: "Awaiting Coordinator Approval",
  HITL_COORDINATOR_OVERRIDE: "Updated by Coordinator",
  HITL_MANUAL_VEHICLE_ASSIGNMENT: "Manually Assigned Vehicle",
  HITL_ZONE_REPRIORITIZATION: "Priority Updated by Coordinator",
  HITL_ROADBLOCK_VERIFICATION: "Road Status Updated by Coordinator",
  HITL_PREPOSITION_REJECTION: "Staging Recommendation Declined",
  HITL_MANUAL_DISPATCH: "Direct Coordinator Dispatch",
};

export function translateReasonCode(code: string, corroborationCount?: number): string {
  if (code === "TRIAGE_CORROBORATED_REPORTS" && typeof corroborationCount === "number" && corroborationCount > 1) {
    return `${corroborationCount} Reports Received`;
  }
  if (REASON_TRANSLATIONS[code]) {
    return REASON_TRANSLATIONS[code];
  }
  return "Operational Priority Factor";
}

export function formatSurgeOutlook(score?: number | null): string | null {
  if (typeof score !== "number" || !Number.isFinite(score)) return null;
  if (score >= 0.7) return "High Demand Surge Expected";
  if (score >= 0.4) return "Demand May Increase";
  return null;
}
