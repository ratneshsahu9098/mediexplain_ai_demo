import {
  AlertCircle,
  Award,
  Building2,
  Clock3,
  GraduationCap,
  IndianRupee,
  Languages,
  MapPin,
  Navigation,
  Phone,
  Search,
  SlidersHorizontal,
  Stethoscope,
} from 'lucide-react'
import { useEffect, useState } from 'react'

import LocationBar from '../components/LocationBar.jsx'
import Spinner from '../components/Spinner.jsx'
import { useLocation } from '../hooks/useLocation.js'
import { api } from '../services/api.js'

function money(value) {
  return `₹${Number(value || 0).toFixed(0)}`
}

function initials(name) {
  return name
    .replace(/^Dr\.?\s*/i, '')
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase())
    .join('')
}

function DoctorCard({ doctor }) {
  return (
    <article className="card flex h-full flex-col p-5">
      <div className="flex items-start gap-3">
        <span className="grid h-12 w-12 shrink-0 place-items-center rounded-2xl bg-medical-50 text-base font-bold text-medical-800">
          {initials(doctor.name) || <Stethoscope size={20} aria-hidden="true" />}
        </span>
        <div className="min-w-0 flex-1">
          <h2 className="truncate text-base font-semibold text-slate-900">{doctor.name}</h2>
          <p className="mt-0.5 truncate text-xs font-medium text-medical-700">
            {doctor.specialty}
            {doctor.sub_specialty ? ` · ${doctor.sub_specialty}` : ''}
          </p>
          <p className="mt-1 flex items-center gap-1 text-[11px] text-slate-500">
            <GraduationCap size={12} aria-hidden="true" />
            {doctor.qualifications}
          </p>
        </div>
      </div>

      <div className="mt-4 space-y-1.5 text-sm text-slate-600">
        <p className="flex items-start gap-1.5">
          <Building2 size={14} className="mt-0.5 shrink-0 text-slate-400" aria-hidden="true" />
          <span className="min-w-0">
            <span className="font-medium text-slate-800">{doctor.clinic_name}</span>
            <br />
            {doctor.address}
            {doctor.landmark ? `, ${doctor.landmark}` : ''}
            <br />
            {doctor.city} {doctor.pincode}
          </span>
        </p>
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-1.5">
        {doctor.distance_km != null ? (
          <>
            <span className="inline-flex items-center gap-1 rounded-full bg-medical-50 px-2 py-0.5 text-[11px] font-semibold text-medical-800 ring-1 ring-inset ring-medical-200">
              <Navigation size={11} aria-hidden="true" />
              {doctor.distance_km} km away
            </span>
            <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-700">
              <Clock3 size={11} aria-hidden="true" />~{doctor.estimated_travel_minutes} min
            </span>
          </>
        ) : (
          <span className="text-[11px] text-slate-400">Distance unavailable</span>
        )}
      </div>

      <dl className="mt-4 grid grid-cols-2 gap-2 border-t border-slate-100 pt-3 text-xs">
        <div>
          <dt className="flex items-center gap-1 text-slate-500">
            <IndianRupee size={12} aria-hidden="true" />
            Consultation
          </dt>
          <dd className="mt-0.5 font-semibold text-slate-800">
            {money(doctor.consultation_fee)}
            <span className="ml-1 font-normal text-slate-400">demo fee</span>
          </dd>
        </div>
        <div>
          <dt className="flex items-center gap-1 text-slate-500">
            <Award size={12} aria-hidden="true" />
            Experience
          </dt>
          <dd className="mt-0.5 font-semibold text-slate-800">
            {doctor.experience_years} years
          </dd>
        </div>
        <div className="col-span-2">
          <dt className="flex items-center gap-1 text-slate-500">
            <Clock3 size={12} aria-hidden="true" />
            Availability
          </dt>
          <dd className="mt-0.5 text-slate-700">{doctor.availability}</dd>
        </div>
      </dl>

      <div className="mt-3 flex flex-wrap gap-1.5">
        {(doctor.languages || []).map((language) => (
          <span
            key={language}
            className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600"
          >
            <Languages size={10} aria-hidden="true" />
            {language}
          </span>
        ))}
      </div>

      <div className="mt-auto pt-4">
        <p className="flex items-center gap-1.5 rounded-xl bg-amber-50 px-3 py-2 text-[11px] text-amber-900 ring-1 ring-inset ring-amber-200">
          <Phone size={12} aria-hidden="true" />
          {doctor.phone}
          <span className="ml-auto font-semibold uppercase tracking-wide">Simulated</span>
        </p>
      </div>
    </article>
  )
}

export default function Doctors() {
  const locationState = useLocation()
  const { location } = locationState

  const [doctors, setDoctors] = useState([])
  const [specialties, setSpecialties] = useState([])
  const [specialty, setSpecialty] = useState('')
  const [sort, setSort] = useState('distance')
  const [query, setQuery] = useState('')
  const [searchTerm, setSearchTerm] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    setLoading(true)
    api
      .listDoctors({
        search: searchTerm || undefined,
        specialty: specialty || undefined,
        postalCode: location.pincode || undefined,
        latitude: location.latitude,
        longitude: location.longitude,
        sort,
        limit: 50,
      })
      .then((data) => {
        if (!active) return
        setDoctors(data.doctors || [])
        setSpecialties(data.specialties || [])
        setError('')
      })
      .catch((err) => {
        if (active) setError(err.message || 'Could not load the doctor directory.')
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [
    searchTerm,
    specialty,
    sort,
    location.pincode,
    location.latitude,
    location.longitude,
  ])

  function runSearch(event) {
    event.preventDefault()
    setSearchTerm(query.trim())
  }

  function resetFilters() {
    setQuery('')
    setSearchTerm('')
    setSpecialty('')
    setSort('distance')
  }

  const hasFilters = Boolean(searchTerm || specialty || sort !== 'distance')

  return (
    <div className="space-y-6">
      <div>
        <p className="text-xs font-semibold uppercase tracking-wider text-medical-700">
          Specialist directory
        </p>
        <h1 className="mt-1 text-2xl font-bold tracking-tight text-slate-900">
          Nearest specialist doctors
        </h1>
        <p className="mt-1 max-w-2xl text-sm text-slate-500">
          Filter simulated Bhopal specialists by specialty and see who is closest to
          your selected area. This directory is for the college prototype only — it
          cannot be used to book a real appointment.
        </p>
      </div>

      <LocationBar {...locationState} />

      <div className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs leading-relaxed text-amber-900">
        <AlertCircle size={16} className="mt-0.5 shrink-0" aria-hidden="true" />
        <span>
          Every doctor, clinic, phone number, fee and availability window here is
          invented demonstration data. Do not call or visit any listing. For real
          care, contact a verified hospital or clinic.
        </span>
      </div>

      <form onSubmit={runSearch} className="card p-4">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-end">
          <div className="flex-1">
            <label className="label" htmlFor="doctor-search">
              Search
            </label>
            <div className="relative">
              <Search
                size={16}
                className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400"
                aria-hidden="true"
              />
              <input
                id="doctor-search"
                className="input pl-9"
                placeholder="Doctor, specialty, clinic or area"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
              />
            </div>
          </div>
          <div className="lg:w-56">
            <label className="label" htmlFor="doctor-specialty">
              Specialty
            </label>
            <select
              id="doctor-specialty"
              className="input"
              value={specialty}
              onChange={(event) => setSpecialty(event.target.value)}
            >
              <option value="">All specialties</option>
              {specialties.map((item) => (
                <option key={item} value={item}>
                  {item}
                </option>
              ))}
            </select>
          </div>
          <div className="lg:w-48">
            <label className="label" htmlFor="doctor-sort">
              Sort by
            </label>
            <select
              id="doctor-sort"
              className="input"
              value={sort}
              onChange={(event) => setSort(event.target.value)}
            >
              <option value="distance">Nearest first</option>
              <option value="fee">Lowest fee</option>
              <option value="experience">Most experience</option>
              <option value="name">Name</option>
            </select>
          </div>
          <div className="flex gap-2">
            <button type="submit" className="btn-primary">
              <SlidersHorizontal size={16} aria-hidden="true" />
              Apply
            </button>
            {hasFilters ? (
              <button type="button" onClick={resetFilters} className="btn-secondary">
                Reset
              </button>
            ) : null}
          </div>
        </div>
      </form>

      {error ? (
        <p className="flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">
          <AlertCircle size={16} className="mt-0.5 shrink-0" aria-hidden="true" />
          {error}
        </p>
      ) : null}

      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-slate-600">
          {loading
            ? 'Finding simulated specialists…'
            : `${doctors.length} simulated specialist${doctors.length === 1 ? '' : 's'} near ${location.label}`}
        </p>
        {specialty ? (
          <button
            type="button"
            onClick={() => setSpecialty('')}
            className="rounded-full bg-medical-50 px-2.5 py-1 text-xs font-semibold text-medical-800 ring-1 ring-inset ring-medical-200"
          >
            {specialty} ✕
          </button>
        ) : null}
      </div>

      {loading ? (
        <div className="card py-12">
          <Spinner label="Loading the simulated doctor directory…" />
        </div>
      ) : doctors.length === 0 ? (
        <div className="card px-6 py-14 text-center">
          <Stethoscope size={30} className="mx-auto text-slate-300" aria-hidden="true" />
          <h2 className="mt-3 text-lg font-semibold text-slate-900">
            No specialists match those filters
          </h2>
          <p className="mx-auto mt-1 max-w-md text-sm text-slate-500">
            Try another specialty, clear the search, or pick a different demo area.
          </p>
          <button type="button" onClick={resetFilters} className="btn-secondary mt-4">
            Reset filters
          </button>
        </div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {doctors.map((doctor) => (
            <DoctorCard key={doctor.id} doctor={doctor} />
          ))}
        </div>
      )}

      <p className="flex items-center gap-1.5 text-xs text-slate-500">
        <MapPin size={14} aria-hidden="true" />
        Distances are straight-line estimates from {location.label}. Travel time is
        a simple prototype approximation, not live traffic.
      </p>
    </div>
  )
}
