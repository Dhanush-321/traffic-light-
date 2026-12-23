import "leaflet/dist/leaflet.css";
import { CircleMarker, MapContainer, Popup, TileLayer } from "react-leaflet";
import {
  formatHazardType,
  formatStatus,
  type TicketItem,
} from "../api/tickets";
import { DEFAULT_LOCATION } from "../config";
import { getPriorityDisplay, PriorityBadge } from "./PriorityBadge";

interface StaffTicketMapProps {
  tickets: TicketItem[];
  selectedTicketId: string | null;
  onSelectTicket: (ticketId: string) => void;
}

const LEGEND_ITEMS = [
  { key: "p1", color: "#dc2626", border: "#991b1b", label: "P1 — Critical (Red)" },
  { key: "p2", color: "#ea580c", border: "#9a3412", label: "P2 — High (Orange)" },
  { key: "p3", color: "#eab308", border: "#854d0e", label: "P3 — Standard (Yellow)" },
  { key: "none", color: "#64748b", border: "#334155", label: "Unassigned / Needs Review (Grey)" },
] as const;

export function StaffTicketMap({
  tickets,
  selectedTicketId,
  onSelectTicket,
}: StaffTicketMapProps) {
  return (
    <section className="card map-card" aria-label="Ticket map">
      <div className="map-legend" aria-label="Priority map legend">
        {LEGEND_ITEMS.map((item) => (
          <span key={item.key} className="map-legend__item">
            <span
              className="map-legend__dot"
              aria-hidden="true"
              style={{
                backgroundColor: item.color,
                borderColor: item.border,
              }}
            />
            <span>{item.label}</span>
          </span>
        ))}
      </div>

      <div className="map-wrapper">
        <MapContainer
          center={[DEFAULT_LOCATION.latitude, DEFAULT_LOCATION.longitude]}
          zoom={15}
          scrollWheelZoom={true}
          className="staff-map"
        >
          <TileLayer
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />

          {tickets.map((ticket) => {
            const display = getPriorityDisplay(ticket.priority);
            const isSelected = ticket.id === selectedTicketId;
            return (
              <CircleMarker
                key={ticket.id}
                center={[ticket.latitude, ticket.longitude]}
                radius={isSelected ? 12 : 9}
                pathOptions={{
                  color: display.borderColor,
                  fillColor: display.color,
                  fillOpacity: 0.85,
                  weight: isSelected ? 4 : 2,
                }}
                eventHandlers={{
                  click: () => onSelectTicket(ticket.id),
                }}
              >
                <Popup>
                  <div className="map-popup">
                    <PriorityBadge priority={ticket.priority} />
                    <p className="map-popup__title">
                      {formatHazardType(ticket.hazard_type)}
                    </p>
                    <p className="map-popup__line">
                      <strong>Status:</strong> {formatStatus(ticket.status)}
                    </p>
                    <p className="map-popup__line">
                      <strong>Reports:</strong> {ticket.report_count}
                    </p>
                    <p className="map-popup__line">
                      <strong>Coords:</strong> {ticket.latitude.toFixed(5)},{" "}
                      {ticket.longitude.toFixed(5)}
                    </p>
                    <p className="map-popup__id mono">{ticket.id}</p>
                  </div>
                </Popup>
              </CircleMarker>
            );
          })}
        </MapContainer>
      </div>
    </section>
  );
}
