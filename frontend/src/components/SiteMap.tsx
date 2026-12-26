import { latLngBounds } from 'leaflet';
import { Circle, CircleMarker, MapContainer, TileLayer, Tooltip } from 'react-leaflet';
import type { Result } from '../types';

export default function SiteMap({ location }: { location: Result['facts']['location'] }) {
  const point = location.point!;
  const parks = location.parks.slice(0, 5);
  const bounds = latLngBounds([point, ...parks.map((p) => [p.lat, p.lon] as [number, number])]).pad(0.35);
  return (
    <MapContainer className="map" {...(parks.length ? { bounds } : { center: point, zoom: 10 })} scrollWheelZoom={false}>
      <TileLayer url="https://tile.openstreetmap.org/{z}/{x}/{y}.png" attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' />
      {parks.map((p) => (
        <Circle key={p.name} center={[p.lat, p.lon]} radius={p.radius_km * 1000} pathOptions={{ color: '#1f5b45', weight: 2, dashArray: '5 5', fillOpacity: 0.15 }}>
          <Tooltip>{p.name}, about {p.edge_km} km away (approximate extent)</Tooltip>
        </Circle>
      ))}
      {(location.coordinates.length ? location.coordinates : [{ lat: point[0], lon: point[1] }]).map((c) => (
        <CircleMarker key={`${c.lat},${c.lon}`} center={[c.lat, c.lon]} radius={9} pathOptions={{ color: '#17251e', weight: 3, fillColor: '#ffde40', fillOpacity: 1 }}>
          <Tooltip>{location.precision === 'coordinates' ? `${c.lat}, ${c.lon}` : `${location.place} (town centre, not the site)`}</Tooltip>
        </CircleMarker>
      ))}
    </MapContainer>
  );
}
