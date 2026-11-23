import { useCallback, useEffect, useState } from 'react'

const STORAGE_KEY = 'mediexplain_demo_location'

// Simulated Bhopal areas used when browser geolocation is unavailable or denied.
// These coordinates are demonstration data, not a geocoding service.
export const BHOPAL_AREAS = [
  {
    code: 'mp-nagar',
    label: 'MP Nagar',
    pincode: '462033',
    latitude: 23.2335,
    longitude: 77.4345,
  },
  {
    code: 'arera-colony',
    label: 'Arera Colony',
    pincode: '462016',
    latitude: 23.2156,
    longitude: 77.4264,
  },
  {
    code: 'new-market',
    label: 'New Market',
    pincode: '462003',
    latitude: 23.2339,
    longitude: 77.4008,
  },
  {
    code: 'kolar-road',
    label: 'Kolar Road',
    pincode: '462042',
    latitude: 23.1815,
    longitude: 77.439,
  },
  {
    code: 'bhel',
    label: 'BHEL',
    pincode: '462022',
    latitude: 23.287,
    longitude: 77.351,
  },
  {
    code: 'bairagarh',
    label: 'Bairagarh',
    pincode: '462030',
    latitude: 23.263,
    longitude: 77.331,
  },
  {
    code: 'habibganj',
    label: 'Habibganj',
    pincode: '462024',
    latitude: 23.226,
    longitude: 77.434,
  },
  {
    code: 'ayodhya-bypass',
    label: 'Ayodhya Bypass',
    pincode: '462041',
    latitude: 23.27,
    longitude: 77.47,
  },
]

const DEFAULT_AREA = BHOPAL_AREAS[0]

function areaLocation(area) {
  return {
    areaCode: area.code,
    label: `${area.label}, Bhopal`,
    city: 'Bhopal',
    pincode: area.pincode,
    latitude: area.latitude,
    longitude: area.longitude,
    source: 'demo',
  }
}

function loadLocation() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (!raw) return areaLocation(DEFAULT_AREA)
    const parsed = JSON.parse(raw)
    if (
      typeof parsed?.latitude !== 'number' ||
      typeof parsed?.longitude !== 'number'
    ) {
      return areaLocation(DEFAULT_AREA)
    }
    return parsed
  } catch {
    return areaLocation(DEFAULT_AREA)
  }
}

export function useLocation() {
  const [location, setLocation] = useState(loadLocation)
  const [locating, setLocating] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(location))
    } catch {
      // Private-mode storage failures must not break the page.
    }
  }, [location])

  const chooseArea = useCallback((code) => {
    const area = BHOPAL_AREAS.find((item) => item.code === code)
    if (!area) return
    setError('')
    setLocation(areaLocation(area))
  }, [])

  const useBrowserLocation = useCallback(() => {
    if (!navigator.geolocation) {
      setError('This browser does not support location access. Pick an area instead.')
      return
    }
    setLocating(true)
    setError('')
    navigator.geolocation.getCurrentPosition(
      (position) => {
        setLocation({
          areaCode: 'browser',
          label: 'My current location',
          city: 'Bhopal',
          pincode: '',
          latitude: Number(position.coords.latitude.toFixed(5)),
          longitude: Number(position.coords.longitude.toFixed(5)),
          source: 'browser',
        })
        setLocating(false)
      },
      (geoError) => {
        const message =
          geoError.code === geoError.PERMISSION_DENIED
            ? 'Location permission was denied. Pick a demo area instead.'
            : 'Could not read your location. Pick a demo area instead.'
        setError(message)
        setLocating(false)
      },
      { enableHighAccuracy: false, timeout: 8000, maximumAge: 300000 },
    )
  }, [])

  return {
    location,
    areas: BHOPAL_AREAS,
    chooseArea,
    useBrowserLocation,
    locating,
    error,
  }
}
