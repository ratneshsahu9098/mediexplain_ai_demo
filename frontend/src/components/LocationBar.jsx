import { Crosshair, Loader2, MapPin } from 'lucide-react'

/**
 * Shared demo location picker. Browser geolocation is optional; a simulated
 * Bhopal area is the fallback so distance features always work offline.
 */
export default function LocationBar({
  location,
  areas,
  chooseArea,
  useBrowserLocation,
  locating,
  error,
}) {
  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-3 shadow-card">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
        <span className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-500">
          <MapPin size={14} aria-hidden="true" />
          Distance from
        </span>
        <select
          className="input flex-1 py-2"
          value={location.source === 'browser' ? 'browser' : location.areaCode}
          onChange={(event) => {
            if (event.target.value === 'browser') {
              useBrowserLocation()
            } else {
              chooseArea(event.target.value)
            }
          }}
          aria-label="Choose a demo area"
        >
          {location.source === 'browser' ? (
            <option value="browser">My current location</option>
          ) : null}
          {areas.map((area) => (
            <option key={area.code} value={area.code}>
              {area.label}, Bhopal ({area.pincode})
            </option>
          ))}
        </select>
        <button
          type="button"
          onClick={useBrowserLocation}
          className="btn-secondary shrink-0 py-2"
          disabled={locating}
        >
          {locating ? (
            <Loader2 size={15} className="animate-spin" aria-hidden="true" />
          ) : (
            <Crosshair size={15} aria-hidden="true" />
          )}
          {locating ? 'Locating…' : 'Use my location'}
        </button>
      </div>
      <p className="mt-2 text-[11px] text-slate-500">
        {location.source === 'browser'
          ? 'Using browser coordinates. Distances are straight-line estimates.'
          : `Using the simulated ${location.label} demo point. Distances are straight-line estimates.`}
      </p>
      {error ? <p className="mt-1 text-xs text-amber-700">{error}</p> : null}
    </div>
  )
}
