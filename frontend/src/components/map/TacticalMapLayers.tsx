import { useEffect, type FC } from "react";
import { cellToBoundary } from "h3-js";
import { CircleMarker, Polygon, Polyline, Popup, Tooltip, useMap } from "react-leaflet";
import type { DepotState, MapLayerVisibility } from "../../store/useDisasterStore";
import { formatSurgeOutlook } from "../../utils/explanationFormatters";
import { formatZoneLabel } from "../../utils/formatters";
import type {
  DispatchDecision,
  PrepositionRecommendation,
  RoadEventNotice,
  ZoneForecast,
  ZoneState,
} from "../../types/contracts";

interface TacticalMapLayersProps {
  zones: ZoneState[];
  decisions: DispatchDecision[];
  depots: DepotState[];
  prepositions: PrepositionRecommendation[];
  roadEvents: RoadEventNotice[];
  forecasts: ZoneForecast[];
  layers: MapLayerVisibility;
  selectedZoneId: string | null;
  onSelectZone: (zone: ZoneState) => void;
}

function getUrgencyColor(score: number): string {
  if (score >= 80) return "#EF4444";
  if (score >= 60) return "#F97316";
  if (score >= 35) return "#EAB308";
  return "#10B981";
}

export const MapViewController: FC<{ targetZone: ZoneState | null }> = ({ targetZone }) => {
  const map = useMap();
  useEffect(() => {
    if (targetZone) {
      map.flyTo([targetZone.center_lat, targetZone.center_lng], 14, { duration: 0.75 });
    }
  }, [targetZone, map]);
  return null;
};

export const TacticalMapLayers: FC<TacticalMapLayersProps> = ({
  zones,
  decisions,
  depots,
  prepositions,
  roadEvents,
  forecasts,
  layers,
  selectedZoneId,
  onSelectZone,
}) => {
  const fcByZone = Object.fromEntries(forecasts.map((f) => [f.zone_id, f]));

  return (
    <>
      {layers.zones &&
        zones.map((z) => {
          let boundary: [number, number][] = [];
          try {
            boundary = cellToBoundary(z.zone_id) as [number, number][];
          } catch {
            boundary = [];
          }
          const color = getUrgencyColor(z.urgency_score);
          const isSelected = z.zone_id === selectedZoneId;
          const fc = fcByZone[z.zone_id];

          if (boundary.length >= 3) {
            return (
              <Polygon
                key={z.zone_id}
                positions={boundary}
                eventHandlers={{ click: () => onSelectZone(z) }}
                pathOptions={{
                  color: isSelected ? "#FFFFFF" : color,
                  weight: isSelected ? 2.5 : 1.5,
                  fillColor: color,
                  fillOpacity: isSelected ? 0.45 : 0.28,
                }}
              >
                <Tooltip sticky>
                  <div style={{ fontSize: 11 }}>
                    <strong>{formatZoneLabel(z.zone_id, z.center_lat, z.center_lng)}</strong>
                    <div>Reports: {z.corroboration_count ?? Math.max(1, z.incident_count)}</div>
                    <div>
                      Needed: {z.demand_vector.medical} Med / {z.demand_vector.food_water} Food /{" "}
                      {z.demand_vector.rescue} Rescue
                    </div>
                    {formatSurgeOutlook(fc?.surge_risk_score) && (
                      <div>{formatSurgeOutlook(fc?.surge_risk_score)}</div>
                    )}
                  </div>
                </Tooltip>
              </Polygon>
            );
          }

          return (
            <CircleMarker
              key={z.zone_id}
              center={[z.center_lat, z.center_lng]}
              radius={10}
              eventHandlers={{ click: () => onSelectZone(z) }}
              pathOptions={{ color, fillOpacity: 0.4 }}
            />
          );
        })}

      {layers.routes &&
        decisions.map((d) => (
          <Polyline
            key={d.allocation_id}
            positions={d.route_coords.map((c) => [c.lat, c.lng])}
            pathOptions={{
              color: d.is_locked ? "#EAB308" : "#06B6D4",
              weight: d.is_locked ? 4 : 3,
              dashArray: d.is_locked ? undefined : "6 4",
            }}
          >
            <Tooltip sticky>
              <div style={{ fontSize: 11 }}>
                <strong>
                  {d.vehicle_id} → {d.to_zone.slice(0, 8)}… {d.is_locked ? "[LOCKED]" : ""}
                </strong>
                <div>
                  Depot: {d.from_depot} | ETA: {Math.round(d.eta_sec / 60)}m | Graph v{d.graph_version ?? 1}
                </div>
              </div>
            </Tooltip>
          </Polyline>
        ))}

      {layers.depots &&
        depots.map((dep) => (
          <CircleMarker
            key={dep.depot_id}
            center={[dep.lat, dep.lng]}
            radius={7}
            pathOptions={{ color: "#14B8A6", fillColor: "#0B0F17", fillOpacity: 0.9, weight: 2.5 }}
          >
            <Popup>
              <div style={{ fontSize: 11 }}>
                <strong>Depot {dep.depot_id}</strong>
                <div>Med: {dep.inventory.medical} | Food: {dep.inventory.food_water} | Rescue: {dep.inventory.rescue}</div>
              </div>
            </Popup>
          </CircleMarker>
        ))}

      {layers.prepositions &&
        prepositions.map((p) => (
          <CircleMarker
            key={p.recommendation_id}
            center={[p.target_latitude, p.target_longitude]}
            radius={7}
            pathOptions={{ color: "#A855F7", dashArray: "4 4", fillOpacity: 0.7 }}
          >
            <Popup>
              <div style={{ fontSize: 11 }}>
                <strong>Advisory Pre-Position ({p.status})</strong>
                <div>
                  {p.vehicle_id} → {p.target_staging_node_id} (Elev {p.staging_elevation_m}m)
                </div>
              </div>
            </Popup>
          </CircleMarker>
        ))}

      {layers.roadblocks &&
        roadEvents.slice(0, 10).map((ev, idx) => {
          const z = zones[idx % Math.max(1, zones.length)];
          if (!z) return null;
          return (
            <CircleMarker
              key={ev.event_id}
              center={[z.center_lat + 0.002, z.center_lng + 0.002]}
              radius={5}
              pathOptions={{ color: ev.status === "blocked" ? "#EF4444" : "#F97316", fillOpacity: 0.85 }}
            >
              <Tooltip>
                <div style={{ fontSize: 11 }}>
                  <strong>Road {ev.edge_id || ev.event_id}</strong> ({ev.status})
                </div>
              </Tooltip>
            </CircleMarker>
          );
        })}
    </>
  );
};
