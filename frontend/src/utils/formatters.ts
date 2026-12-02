interface LocalityBox {
  name: string;
  minLat: number;
  maxLat: number;
  minLng: number;
  maxLng: number;
}

// Documented approximate Chennai locality bounding regions for human-readable labels.
// These are approximate operational regions, not official administrative boundaries.
const CHENNAI_LOCALITIES: LocalityBox[] = [
  { name: "Velachery", minLat: 12.96, maxLat: 13.005, minLng: 80.20, maxLng: 80.245 },
  { name: "Adyar", minLat: 12.99, maxLat: 13.025, minLng: 80.245, maxLng: 80.275 },
  { name: "Guindy", minLat: 13.00, maxLat: 13.03, minLng: 80.195, maxLng: 80.245 },
  { name: "T. Nagar", minLat: 13.025, maxLat: 13.055, minLng: 80.215, maxLng: 80.255 },
  { name: "Mylapore", minLat: 13.025, maxLat: 13.055, minLng: 80.255, maxLng: 80.285 },
  { name: "Anna Nagar", minLat: 13.07, maxLat: 13.105, minLng: 80.19, maxLng: 80.24 },
  { name: "Chennai Central", minLat: 13.06, maxLat: 13.105, minLng: 80.24, maxLng: 80.295 },
  { name: "Tambaram", minLat: 12.90, maxLat: 12.96, minLng: 80.09, maxLng: 80.16 },
  { name: "OMR Corridor", minLat: 12.88, maxLat: 12.99, minLng: 80.22, maxLng: 80.27 },
  { name: "North Chennai", minLat: 13.105, maxLat: 13.18, minLng: 80.22, maxLng: 80.32 },
  { name: "West Chennai", minLat: 13.01, maxLat: 13.105, minLng: 80.14, maxLng: 80.195 },
];

export function formatZoneLabel(
  zoneId?: string | null,
  lat?: number | null,
  lng?: number | null
): string {
  if (typeof lat !== "number" || typeof lng !== "number" || !Number.isFinite(lat) || !Number.isFinite(lng)) {
    return "Chennai Response Zone";
  }
  if (lat < 12.75 || lat > 13.30 || lng < 79.95 || lng > 80.40) {
    return "Regional Response Zone";
  }

  for (const box of CHENNAI_LOCALITIES) {
    if (lat >= box.minLat && lat <= box.maxLat && lng >= box.minLng && lng <= box.maxLng) {
      return box.name;
    }
  }

  if (zoneId && zoneId.length >= 6) {
    return "Chennai Sector";
  }
  return "Chennai Response Zone";
}

export function formatShortZoneRef(zoneId?: string | null): string {
  if (!zoneId) return "Unavailable";
  return zoneId.length > 10 ? `${zoneId.slice(0, 10)}…` : zoneId;
}

export function formatUrgencyLevel(score: number): { label: "CRITICAL" | "HIGH" | "MODERATE" | "LOW"; color: string } {
  if (score >= 80) return { label: "CRITICAL", color: "#EF4444" };
  if (score >= 60) return { label: "HIGH", color: "#F97316" };
  if (score >= 35) return { label: "MODERATE", color: "#EAB308" };
  return { label: "LOW", color: "#10B981" };
}
