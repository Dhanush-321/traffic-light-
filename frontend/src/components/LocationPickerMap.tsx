import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import markerIcon2x from "leaflet/dist/images/marker-icon-2x.png";
import markerIcon from "leaflet/dist/images/marker-icon.png";
import markerShadow from "leaflet/dist/images/marker-shadow.png";
import {
  MapContainer,
  Marker,
  TileLayer,
  useMap,
  useMapEvents,
} from "react-leaflet";
import { DEFAULT_LOCATION, DEFAULT_MAP_ZOOM, type Coordinates } from "../config";

type GpsStatus = "detecting" | "captured" | "fallback";

interface LocationPickerMapProps {
  location: Coordinates;
  disabled?: boolean;
  onChange: (coords: Coordinates) => void;
}

const pinIcon = L.icon({
  iconRetinaUrl: markerIcon2x,
  iconUrl: markerIcon,
  shadowUrl: markerShadow,
  iconSize: [25, 41],
  iconAnchor: [12, 41],
  popupAnchor: [1, -34],
  shadowSize: [41, 41],
});

function MapCenterUpdater({ center }: { center: Coordinates }) {
  const map = useMap();
  const prevCenterRef = useRef<Coordinates>(center);

  useEffect(() => {
    const prev = prevCenterRef.current;
    if (
      prev.latitude !== center.latitude ||
      prev.longitude !== center.longitude
    ) {
      map.setView([center.latitude, center.longitude], map.getZoom(), {
        animate: true,
      });
      prevCenterRef.current = center;
    }
  }, [center, map]);

  return null;
}

function MapClickHandler({
  disabled,
  onSelect,
}: {
  disabled: boolean;
  onSelect: (coords: Coordinates) => void;
}) {
  useMapEvents({
    click(event) {
      if (disabled) return;
      onSelect({
        latitude: event.latlng.lat,
        longitude: event.latlng.lng,
      });
    },
  });
  return null;
}

export function LocationPickerMap({
  location,
  disabled = false,
  onChange,
}: LocationPickerMapProps) {
  const [gpsStatus, setGpsStatus] = useState<GpsStatus>("detecting");
  const [gpsMessage, setGpsMessage] = useState<string>(
    "Detecting your GPS location…",
  );
  const [mapCenter, setMapCenter] = useState<Coordinates>(location);
  const isMountedRef = useRef(true);

  const requestGps = useCallback(() => {
    if (typeof navigator === "undefined" || !navigator.geolocation) {
      setGpsStatus("fallback");
      setGpsMessage(
        "GPS is not available on this device. Tap the map to set the pin (default: Kannur).",
      );
      return;
    }

    setGpsStatus("detecting");
    setGpsMessage("Detecting your GPS location…");

    navigator.geolocation.getCurrentPosition(
      (position) => {
        if (!isMountedRef.current) return;
        const coords: Coordinates = {
          latitude: position.coords.latitude,
          longitude: position.coords.longitude,
        };
        setGpsStatus("captured");
        setGpsMessage("GPS location captured. You can tap or drag the pin to adjust.");
        setMapCenter(coords);
        onChange(coords);
      },
      () => {
        if (!isMountedRef.current) return;
        setGpsStatus("fallback");
        setGpsMessage(
          "Could not get GPS location. Tap the map or drag the pin to set the fault location (default: Kannur).",
        );
        setMapCenter(DEFAULT_LOCATION);
      },
      {
        enableHighAccuracy: true,
        timeout: 10000,
        maximumAge: 30000,
      },
    );
  }, [onChange]);

  useEffect(() => {
    isMountedRef.current = true;
    requestGps();
    return () => {
      isMountedRef.current = false;
    };
  }, [requestGps]);

  const handlePinSelect = useCallback(
    (coords: Coordinates) => {
      onChange(coords);
      setGpsMessage("Location updated from map pin.");
      setGpsStatus("captured");
    },
    [onChange],
  );

  const markerEventHandlers = useMemo(
    () => ({
      dragend(event: L.DragEndEvent) {
        if (disabled) return;
        const marker = event.target as L.Marker;
        const latLng = marker.getLatLng();
        handlePinSelect({
          latitude: latLng.lat,
          longitude: latLng.lng,
        });
      },
    }),
    [disabled, handlePinSelect],
  );

  return (
    <div className="field">
      <div className="location-header">
        <span className="field__label">
          Fault location <span className="field__required">*</span>
        </span>
        <button
          type="button"
          className="btn btn--secondary btn--small"
          disabled={disabled || gpsStatus === "detecting"}
          onClick={requestGps}
        >
          Use my GPS
        </button>
      </div>

      <p
        className={`gps-status gps-status--${gpsStatus}`}
        aria-live="polite"
      >
        {gpsMessage}
      </p>

      <div className="map-wrapper" aria-label="Fault location map">
        <MapContainer
          center={[mapCenter.latitude, mapCenter.longitude]}
          zoom={DEFAULT_MAP_ZOOM}
          scrollWheelZoom={false}
          className="location-map"
        >
          <TileLayer
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />
          <MapCenterUpdater center={mapCenter} />
          <MapClickHandler disabled={disabled} onSelect={handlePinSelect} />
          <Marker
            position={[location.latitude, location.longitude]}
            draggable={!disabled}
            icon={pinIcon}
            eventHandlers={markerEventHandlers}
          />
        </MapContainer>
      </div>

      <p className="field__hint">
        Selected coordinates:{" "}
        <strong className="coords-readout">
          {location.latitude.toFixed(6)}, {location.longitude.toFixed(6)}
        </strong>
      </p>
    </div>
  );
}
