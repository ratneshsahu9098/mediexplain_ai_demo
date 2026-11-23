import {
  AlertCircle,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock3,
  Loader2,
  MapPin,
  Minus,
  Navigation,
  Package,
  Pill,
  Plus,
  Search,
  ShoppingBag,
  Store,
  Trash2,
  Truck,
} from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'

import LocationBar from '../components/LocationBar.jsx'
import OrderStatusBadge from '../components/OrderStatusBadge.jsx'
import Spinner from '../components/Spinner.jsx'
import { useAuth } from '../context/AuthContext.jsx'
import { useLocation } from '../hooks/useLocation.js'
import { api } from '../services/api.js'
import { formatDate } from '../utils/format.js'

const CANCELLABLE = new Set(['PENDING', 'PRESCRIPTION_REVIEW', 'PHARMACY_ACCEPTED'])
const EMPTY_CATALOG = []

function money(value) {
  return `₹${Number(value || 0).toFixed(2)}`
}

function Chip({ children, tone = 'slate' }) {
  const tones = {
    slate: 'bg-slate-100 text-slate-700',
    sky: 'bg-sky-50 text-sky-700 ring-1 ring-inset ring-sky-200',
    emerald: 'bg-emerald-50 text-emerald-700 ring-1 ring-inset ring-emerald-200',
  }
  return (
    <span className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${tones[tone]}`}>
      {children}
    </span>
  )
}

function TabButton({ active, onClick, icon: Icon, label, count }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`inline-flex items-center gap-2 rounded-xl px-3.5 py-2 text-sm font-semibold transition ${
        active
          ? 'bg-medical-700 text-white shadow-sm'
          : 'bg-white text-slate-600 ring-1 ring-inset ring-slate-200 hover:bg-slate-50'
      }`}
    >
      <Icon size={16} aria-hidden="true" />
      {label}
      {count ? (
        <span
          className={`rounded-full px-1.5 text-[11px] ${
            active ? 'bg-white/20 text-white' : 'bg-slate-100 text-slate-600'
          }`}
        >
          {count}
        </span>
      ) : null}
    </button>
  )
}

function CatalogCard({ medicine, onAdd, inCart }) {
  const inStock = medicine.in_stock_pharmacies > 0
  return (
    <article className="rounded-2xl border border-slate-200 p-4 transition hover:border-medical-200 hover:shadow-sm">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="truncate text-sm font-semibold text-slate-900">
            {medicine.generic_name}
          </h3>
          <p className="mt-0.5 truncate text-xs text-slate-500">
            {medicine.brand_names.slice(0, 3).join(', ') || 'Generic medicine'}
          </p>
        </div>
        <button
          type="button"
          onClick={() => onAdd(medicine)}
          disabled={!inStock}
          className={`inline-flex shrink-0 items-center gap-1 rounded-lg px-2.5 py-1.5 text-xs font-semibold transition ${
            inCart
              ? 'bg-emerald-50 text-emerald-700 ring-1 ring-inset ring-emerald-200'
              : 'bg-medical-50 text-medical-800 hover:bg-medical-100'
          } disabled:cursor-not-allowed disabled:opacity-40`}
        >
          {inCart ? (
            <>
              <Check size={13} aria-hidden="true" />
              Added
            </>
          ) : (
            <>
              <Plus size={13} aria-hidden="true" />
              Add
            </>
          )}
        </button>
      </div>

      <div className="mt-3 flex flex-wrap gap-1.5">
        {medicine.strengths.slice(0, 3).map((strength) => (
          <Chip key={strength}>{strength}</Chip>
        ))}
        {medicine.forms.slice(0, 2).map((form) => (
          <Chip key={form}>{form}</Chip>
        ))}
        {medicine.prescription_required ? <Chip tone="sky">Rx review</Chip> : null}
      </div>

      <div className="mt-3 flex items-center justify-between text-xs">
        <span className={inStock ? 'font-medium text-emerald-700' : 'text-slate-400'}>
          {inStock
            ? `${medicine.in_stock_pharmacies} simulated pharmacies in stock`
            : 'No simulated stock'}
        </span>
        {medicine.lowest_price != null ? (
          <span className="font-semibold text-slate-700">
            from {money(medicine.lowest_price)}
          </span>
        ) : null}
      </div>
    </article>
  )
}

function MatchCard({ match, selected, onSelect, cartTotal, targetMinutes }) {
  return (
    <button
      type="button"
      onClick={onSelect}
      className={`w-full rounded-2xl border p-4 text-left transition ${
        selected
          ? 'border-medical-500 bg-medical-50/50 ring-1 ring-medical-400'
          : 'border-slate-200 bg-white hover:border-medical-200 hover:shadow-sm'
      }`}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="truncate text-sm font-semibold text-slate-900">
            {match.pharmacy_name}
          </p>
          <p className="mt-0.5 truncate text-xs text-slate-500">
            {match.address}
            {match.landmark ? ` · ${match.landmark}` : ''}
          </p>
        </div>
        <span
          className={`shrink-0 rounded-full px-2 py-0.5 text-[11px] font-semibold ring-1 ring-inset ${
            match.can_meet_delivery_target
              ? 'bg-emerald-50 text-emerald-700 ring-emerald-200'
              : 'bg-amber-50 text-amber-800 ring-amber-200'
          }`}
        >
          {match.can_meet_delivery_target
            ? `≤ ${targetMinutes} min`
            : `${match.estimated_minutes} min`}
        </span>
      </div>

      <div className="mt-3 flex items-center justify-between gap-3 text-xs text-slate-600">
        <span className="inline-flex items-center gap-1">
          <Navigation size={13} aria-hidden="true" />
          {match.distance_km != null ? `${match.distance_km} km` : 'Distance unavailable'}
          <span className="text-slate-300">·</span>
          <Clock3 size={13} aria-hidden="true" />~{match.estimated_minutes} min
        </span>
        <span className="text-sm font-bold text-slate-900">{money(cartTotal)}</span>
      </div>

      {match.within_service_radius === false ? (
        <p className="mt-2 text-[11px] text-amber-700">
          Outside this pharmacy&apos;s simulated service radius.
        </p>
      ) : null}
    </button>
  )
}

function OrderCard({ order, expanded, onToggle, onCancel, cancelling }) {
  return (
    <article className="card overflow-hidden">
      <button
        type="button"
        onClick={onToggle}
        className="flex w-full items-center gap-3 px-5 py-4 text-left transition hover:bg-slate-50"
      >
        <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-medical-50 text-medical-700">
          <ShoppingBag size={18} aria-hidden="true" />
        </span>
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-semibold text-slate-900">{order.reference}</p>
          <p className="mt-0.5 truncate text-xs text-slate-500">
            {formatDate(order.created_at)} · {order.pharmacy?.name || 'Simulated pharmacy'}
          </p>
        </div>
        <div className="shrink-0 text-right">
          <OrderStatusBadge status={order.status} size="sm" />
          <p className="mt-1 text-xs font-semibold text-slate-700">{money(order.total)}</p>
        </div>
        {expanded ? (
          <ChevronUp size={16} className="shrink-0 text-slate-400" aria-hidden="true" />
        ) : (
          <ChevronDown size={16} className="shrink-0 text-slate-400" aria-hidden="true" />
        )}
      </button>

      {expanded ? (
        <div className="space-y-4 border-t border-slate-100 px-5 py-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                Items
              </p>
              <ul className="mt-2 space-y-1.5">
                {order.items.map((item) => (
                  <li key={item.id} className="flex justify-between gap-3 text-sm">
                    <span className="min-w-0 text-slate-700">
                      <span className="font-medium">
                        {item.brand || item.medicine_name}
                      </span>{' '}
                      <span className="text-slate-500">
                        {item.strength} × {item.quantity}
                      </span>
                    </span>
                    <span className="shrink-0 text-slate-700">{money(item.line_total)}</span>
                  </li>
                ))}
              </ul>
              <div className="mt-2 space-y-1 border-t border-slate-100 pt-2 text-xs text-slate-600">
                <p className="flex justify-between">
                  <span>Subtotal</span>
                  <span>{money(order.subtotal)}</span>
                </p>
                <p className="flex justify-between">
                  <span>Delivery fee (demo)</span>
                  <span>{money(order.delivery_fee)}</span>
                </p>
                <p className="flex justify-between text-sm font-semibold text-slate-900">
                  <span>Total</span>
                  <span>{money(order.total)}</span>
                </p>
              </div>
            </div>

            <div>
              <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                Delivery
              </p>
              <p className="mt-2 flex items-start gap-1.5 text-sm text-slate-700">
                <MapPin size={14} className="mt-0.5 shrink-0 text-slate-400" aria-hidden="true" />
                <span>
                  {order.address?.recipient_name}
                  <br />
                  {order.address?.address_line}
                  {order.address?.landmark ? `, ${order.address.landmark}` : ''}
                  <br />
                  {order.address?.city} {order.address?.pincode}
                </span>
              </p>
              <p className="mt-2 inline-flex items-center gap-1 text-xs text-slate-600">
                <Clock3 size={13} aria-hidden="true" />
                Estimated ~{order.estimated_minutes} min
                {order.can_meet_delivery_target ? ' (within the 60-minute goal)' : ''}
              </p>
              <p className="mt-1 text-xs text-slate-500">
                Demo payment: {order.payment_status || '—'}
              </p>
            </div>
          </div>

          {order.status_history.length ? (
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                Status history
              </p>
              <ol className="mt-2 space-y-2">
                {order.status_history.map((event) => (
                  <li key={event.id} className="flex items-start gap-2 text-xs">
                    <OrderStatusBadge status={event.new_status} size="sm" />
                    <div className="min-w-0">
                      <p className="text-slate-600">{event.note || 'Status updated.'}</p>
                      <p className="text-[11px] text-slate-400">
                        {formatDate(event.created_at)}
                      </p>
                    </div>
                  </li>
                ))}
              </ol>
            </div>
          ) : null}

          {CANCELLABLE.has(order.status) ? (
            <button
              type="button"
              onClick={() => onCancel(order.id)}
              disabled={cancelling === order.id}
              className="btn-secondary py-2 text-rose-700 ring-rose-200 hover:bg-rose-50"
            >
              {cancelling === order.id ? (
                <Loader2 size={15} className="animate-spin" aria-hidden="true" />
              ) : (
                <Trash2 size={15} aria-hidden="true" />
              )}
              Cancel demo order
            </button>
          ) : null}
        </div>
      ) : null}
    </article>
  )
}

export default function Delivery() {
  const { user } = useAuth()
  const locationState = useLocation()
  const { location } = locationState

  const [tab, setTab] = useState('shop')

  const [catalog, setCatalog] = useState(EMPTY_CATALOG)
  const [loadingCatalog, setLoadingCatalog] = useState(true)
  const [catalogError, setCatalogError] = useState('')
  const [query, setQuery] = useState('')
  const [searching, setSearching] = useState(false)
  const [searchTerm, setSearchTerm] = useState('')

  const [cart, setCart] = useState([])
  const [matches, setMatches] = useState([])
  const [matchMeta, setMatchMeta] = useState({
    delivery_fee: 25,
    delivery_target_minutes: 60,
  })
  const [matching, setMatching] = useState(false)
  const [matchError, setMatchError] = useState('')
  const [onlyOneHour, setOnlyOneHour] = useState(true)
  const [selectedPharmacyId, setSelectedPharmacyId] = useState(null)

  const [address, setAddress] = useState({
    label: 'Home',
    recipient_name: '',
    phone: '',
    address_line: '',
    landmark: '',
    city: 'Bhopal',
    pincode: location.pincode || '',
  })
  const [notes, setNotes] = useState('')
  const [placing, setPlacing] = useState(false)
  const [placeError, setPlaceError] = useState('')
  const [placedOrder, setPlacedOrder] = useState(null)

  const [orders, setOrders] = useState([])
  const [ordersLoading, setOrdersLoading] = useState(true)
  const [ordersError, setOrdersError] = useState('')
  const [expandedOrderId, setExpandedOrderId] = useState(null)
  const [cancellingId, setCancellingId] = useState(null)

  useEffect(() => {
    let active = true
    api
      .listDeliveryCatalog('')
      .then((data) => {
        if (active) setCatalog(data.results || [])
      })
      .catch((error) => {
        if (active) setCatalogError(error.message || 'Could not load the medicine catalogue.')
      })
      .finally(() => {
        if (active) setLoadingCatalog(false)
      })
    return () => {
      active = false
    }
  }, [])

  function loadOrders() {
    setOrdersLoading(true)
    return api
      .listOrders()
      .then((data) => {
        setOrders(data.orders || [])
        setOrdersError('')
      })
      .catch((error) => {
        setOrdersError(error.message || 'Could not load your demo orders.')
      })
      .finally(() => setOrdersLoading(false))
  }

  useEffect(() => {
    loadOrders()
  }, [])

  useEffect(() => {
    setAddress((previous) => ({
      ...previous,
      recipient_name: previous.recipient_name || user?.name || '',
      phone: previous.phone || user?.phone || '',
    }))
  }, [user])

  useEffect(() => {
    if (!location.pincode) return
    setAddress((previous) => ({ ...previous, pincode: location.pincode }))
  }, [location.pincode])

  useEffect(() => {
    // A new location invalidates distance-based pharmacy matches.
    setMatches([])
    setSelectedPharmacyId(null)
  }, [location.latitude, location.longitude])

  async function runSearch(event) {
    event.preventDefault()
    const term = query.trim()
    setSearching(true)
    setCatalogError('')
    try {
      const data = await api.listDeliveryCatalog(term)
      setCatalog(data.results || [])
      setSearchTerm(term)
    } catch (error) {
      setCatalogError(error.message || 'Could not search the catalogue.')
    } finally {
      setSearching(false)
    }
  }

  function clearSearch() {
    setQuery('')
    setSearchTerm('')
    setCatalogError('')
    setLoadingCatalog(true)
    api
      .listDeliveryCatalog('')
      .then((data) => setCatalog(data.results || []))
      .catch((error) => setCatalogError(error.message || 'Could not load the catalogue.'))
      .finally(() => setLoadingCatalog(false))
  }

  function addToCart(medicine) {
    setPlacedOrder(null)
    setMatches([])
    setSelectedPharmacyId(null)
    setCart((previous) => {
      const existing = previous.find((line) => line.medicine.id === medicine.id)
      if (existing) {
        return previous.map((line) =>
          line.medicine.id === medicine.id
            ? { ...line, quantity: Math.min(line.quantity + 1, 20) }
            : line,
        )
      }
      return [...previous, { medicine, quantity: 1 }]
    })
  }

  function changeQuantity(medicineId, delta) {
    setMatches([])
    setSelectedPharmacyId(null)
    setPlacedOrder(null)
    setCart((previous) =>
      previous
        .map((line) =>
          line.medicine.id === medicineId
            ? { ...line, quantity: Math.min(Math.max(line.quantity + delta, 1), 20) }
            : line,
        )
        .filter((line) => line.quantity > 0),
    )
  }

  function removeLine(medicineId) {
    setMatches([])
    setSelectedPharmacyId(null)
    setPlacedOrder(null)
    setCart((previous) => previous.filter((line) => line.medicine.id !== medicineId))
  }

  async function findPharmacies() {
    if (!cart.length) return
    setMatching(true)
    setMatchError('')
    setPlacedOrder(null)
    try {
      const data = await api.matchPharmacies({
        medicineIds: cart.map((line) => line.medicine.id),
        postalCode: location.pincode || undefined,
        latitude: location.latitude,
        longitude: location.longitude,
      })
      setMatches(data.results || [])
      setMatchMeta({
        delivery_fee: data.delivery_fee ?? 25,
        delivery_target_minutes: data.delivery_target_minutes ?? 60,
      })
      const preferred =
        (data.results || []).find(
          (match) => !onlyOneHour || match.can_meet_delivery_target,
        ) || (data.results || [])[0]
      setSelectedPharmacyId(preferred?.pharmacy_id ?? null)
    } catch (error) {
      setMatchError(error.message || 'Could not find a pharmacy for this order.')
    } finally {
      setMatching(false)
    }
  }

  const visibleMatches = useMemo(
    () =>
      onlyOneHour
        ? matches.filter((match) => match.can_meet_delivery_target)
        : matches,
    [matches, onlyOneHour],
  )

  const selectedMatch = useMemo(
    () => matches.find((match) => match.pharmacy_id === selectedPharmacyId) || null,
    [matches, selectedPharmacyId],
  )

  function cartTotalFor(match) {
    return cart.reduce((total, line) => {
      const offer = match.items.find((item) => item.medicine_id === line.medicine.id)
      return total + (offer ? offer.price * line.quantity : 0)
    }, 0)
  }

  const selectedSubtotal = selectedMatch ? cartTotalFor(selectedMatch) : 0
  const selectedTotal = selectedMatch
    ? selectedSubtotal + matchMeta.delivery_fee
    : 0

  async function placeOrder(event) {
    event.preventDefault()
    if (!selectedMatch || !cart.length) return

    const items = cart
      .map((line) => {
        const offer = selectedMatch.items.find(
          (item) => item.medicine_id === line.medicine.id,
        )
        return offer ? { inventory_id: offer.inventory_id, quantity: line.quantity } : null
      })
      .filter(Boolean)

    if (!items.length) {
      setPlaceError('The selected pharmacy no longer has these items. Search again.')
      return
    }

    setPlacing(true)
    setPlaceError('')
    try {
      const order = await api.createOrder({
        pharmacy_id: selectedMatch.pharmacy_id,
        items,
        address: {
          ...address,
          latitude: location.latitude,
          longitude: location.longitude,
          is_default: true,
        },
        notes,
      })
      setPlacedOrder(order)
      setCart([])
      setMatches([])
      setSelectedPharmacyId(null)
      setNotes('')
      await loadOrders()
    } catch (error) {
      setPlaceError(error.message || 'Could not place the demo order.')
    } finally {
      setPlacing(false)
    }
  }

  async function cancelOrder(orderId) {
    if (!window.confirm('Cancel this demo order and release its reserved stock?')) return
    setCancellingId(orderId)
    setOrdersError('')
    try {
      const updated = await api.cancelOrder(orderId)
      setOrders((previous) =>
        previous.map((order) => (order.id === orderId ? updated : order)),
      )
      setPlacedOrder((previous) => (previous?.id === orderId ? updated : previous))
    } catch (error) {
      setOrdersError(error.message || 'Could not cancel this demo order.')
    } finally {
      setCancellingId(null)
    }
  }

  const cartMedicineIds = new Set(cart.map((line) => line.medicine.id))

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-medical-700">
            Quick medicine delivery
          </p>
          <h1 className="mt-1 text-2xl font-bold tracking-tight text-slate-900">
            Medicines in about an hour
          </h1>
          <p className="mt-1 max-w-2xl text-sm text-slate-500">
            Compare simulated Bhopal pharmacies, check stock and place a demo order
            with a 60-minute service target. No real payment, prescription or
            delivery is involved.
          </p>
        </div>
        <div className="flex shrink-0 gap-2">
          <TabButton
            active={tab === 'shop'}
            onClick={() => setTab('shop')}
            icon={Truck}
            label="Order medicines"
            count={cart.length}
          />
          <TabButton
            active={tab === 'orders'}
            onClick={() => setTab('orders')}
            icon={ShoppingBag}
            label="My orders"
            count={orders.length}
          />
        </div>
      </div>

      <LocationBar {...locationState} />

      <div className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs leading-relaxed text-amber-900">
        <AlertCircle size={16} className="mt-0.5 shrink-0" aria-hidden="true" />
        <span>
          Every pharmacy, price, stock level and ETA is simulated demonstration
          data. The 60-minute target is a service goal, not a delivery guarantee.
          Prescription-only items need a pharmacist review in a real pharmacy; this
          prototype records the review status but does not upload a prescription.
        </span>
      </div>

      {placedOrder ? (
        <div className="card border-emerald-200 p-5">
          <div className="flex items-start gap-3">
            <span className="grid h-11 w-11 shrink-0 place-items-center rounded-2xl bg-emerald-50 text-emerald-700">
              <CheckCircle2 size={22} aria-hidden="true" />
            </span>
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-lg font-semibold text-slate-900">
                  Demo order placed
                </h2>
                <OrderStatusBadge status={placedOrder.status} size="sm" />
              </div>
              <p className="mt-1 text-sm text-slate-600">
                Reference <span className="font-semibold">{placedOrder.reference}</span>{' '}
                · {placedOrder.pharmacy?.name} · ~{placedOrder.estimated_minutes} min
                · {money(placedOrder.total)}
              </p>
              <div className="mt-3 flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => setTab('orders')}
                  className="btn-primary py-2"
                >
                  <ShoppingBag size={15} aria-hidden="true" />
                  View my orders
                </button>
                <button
                  type="button"
                  onClick={() => setPlacedOrder(null)}
                  className="btn-secondary py-2"
                >
                  <Plus size={15} aria-hidden="true" />
                  Place another
                </button>
              </div>
            </div>
          </div>
        </div>
      ) : null}

      {tab === 'shop' ? (
        <>
          <div className="grid gap-6 lg:grid-cols-[1.5fr_1fr]">
            <section className="card p-5">
              <form onSubmit={runSearch} className="flex gap-2">
                <div className="relative flex-1">
                  <Search
                    size={16}
                    className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400"
                    aria-hidden="true"
                  />
                  <input
                    value={query}
                    onChange={(event) => setQuery(event.target.value)}
                    placeholder="Search a medicine, for example paracetamol"
                    className="input pl-9"
                    aria-label="Search medicines"
                  />
                </div>
                <button type="submit" className="btn-primary shrink-0" disabled={searching}>
                  {searching ? (
                    <Loader2 size={16} className="animate-spin" aria-hidden="true" />
                  ) : (
                    <Search size={16} aria-hidden="true" />
                  )}
                  Search
                </button>
              </form>

              {searchTerm ? (
                <p className="mt-2 flex items-center gap-2 text-xs text-slate-500">
                  Results for “{searchTerm}”
                  <button
                    type="button"
                    onClick={clearSearch}
                    className="font-semibold text-medical-700 hover:text-medical-900"
                  >
                    Clear
                  </button>
                </p>
              ) : null}

              {catalogError ? (
                <p className="mt-3 flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">
                  <AlertCircle size={16} className="mt-0.5 shrink-0" aria-hidden="true" />
                  {catalogError}
                </p>
              ) : null}

              {loadingCatalog ? (
                <div className="py-8">
                  <Spinner label="Loading the simulated catalogue…" />
                </div>
              ) : catalog.length === 0 ? (
                <div className="py-10 text-center">
                  <Pill size={28} className="mx-auto text-slate-300" aria-hidden="true" />
                  <p className="mt-2 text-sm font-medium text-slate-700">
                    No medicines match that search
                  </p>
                  <p className="mt-1 text-xs text-slate-500">
                    Try a generic name such as paracetamol, cetirizine or metformin.
                  </p>
                </div>
              ) : (
                <div className="mt-4 grid gap-3 sm:grid-cols-2">
                  {catalog.map((medicine) => (
                    <CatalogCard
                      key={medicine.id}
                      medicine={medicine}
                      onAdd={addToCart}
                      inCart={cartMedicineIds.has(medicine.id)}
                    />
                  ))}
                </div>
              )}
            </section>

            <aside className="space-y-4 lg:sticky lg:top-6 lg:self-start">
              <section className="card p-5">
                <div className="flex items-center justify-between">
                  <h2 className="flex items-center gap-2 text-lg font-semibold text-slate-900">
                    <ShoppingBag size={18} className="text-medical-700" aria-hidden="true" />
                    Your basket
                  </h2>
                  <span className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-semibold text-slate-600">
                    {cart.reduce((total, line) => total + line.quantity, 0)} units
                  </span>
                </div>

                {cart.length === 0 ? (
                  <div className="py-8 text-center">
                    <Store size={26} className="mx-auto text-slate-300" aria-hidden="true" />
                    <p className="mt-2 text-sm font-medium text-slate-700">
                      Your basket is empty
                    </p>
                    <p className="mx-auto mt-1 max-w-xs text-xs leading-relaxed text-slate-500">
                      Add a medicine from the catalogue, then compare nearby
                      simulated pharmacies and their 60-minute eligibility.
                    </p>
                    <Link
                      to="/app/medicines"
                      className="mt-3 inline-block text-xs font-semibold text-medical-700 hover:text-medical-900"
                    >
                      Need medicine information first?
                    </Link>
                  </div>
                ) : (
                  <>
                    <ul className="mt-3 divide-y divide-slate-100">
                      {cart.map((line) => (
                        <li key={line.medicine.id} className="flex items-center gap-3 py-3">
                          <span className="grid h-9 w-9 shrink-0 place-items-center rounded-lg bg-medical-50 text-medical-700">
                            <Pill size={16} aria-hidden="true" />
                          </span>
                          <div className="min-w-0 flex-1">
                            <p className="truncate text-sm font-medium text-slate-900">
                              {line.medicine.generic_name}
                            </p>
                            <p className="truncate text-xs text-slate-500">
                              {line.medicine.brand_names[0] || 'Generic'}
                            </p>
                          </div>
                          <div className="flex shrink-0 items-center gap-1">
                            <button
                              type="button"
                              onClick={() => changeQuantity(line.medicine.id, -1)}
                              className="grid h-7 w-7 place-items-center rounded-lg border border-slate-200 text-slate-600 hover:bg-slate-50"
                              aria-label={`Reduce ${line.medicine.generic_name}`}
                            >
                              <Minus size={13} aria-hidden="true" />
                            </button>
                            <span className="w-6 text-center text-sm font-semibold text-slate-800">
                              {line.quantity}
                            </span>
                            <button
                              type="button"
                              onClick={() => changeQuantity(line.medicine.id, 1)}
                              className="grid h-7 w-7 place-items-center rounded-lg border border-slate-200 text-slate-600 hover:bg-slate-50"
                              aria-label={`Add another ${line.medicine.generic_name}`}
                            >
                              <Plus size={13} aria-hidden="true" />
                            </button>
                            <button
                              type="button"
                              onClick={() => removeLine(line.medicine.id)}
                              className="ml-1 grid h-7 w-7 place-items-center rounded-lg text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                              aria-label={`Remove ${line.medicine.generic_name}`}
                            >
                              <Trash2 size={13} aria-hidden="true" />
                            </button>
                          </div>
                        </li>
                      ))}
                    </ul>

                    <button
                      type="button"
                      onClick={findPharmacies}
                      disabled={matching}
                      className="btn-primary mt-4 w-full"
                    >
                      {matching ? (
                        <Loader2 size={16} className="animate-spin" aria-hidden="true" />
                      ) : (
                        <Truck size={16} aria-hidden="true" />
                      )}
                      {matching ? 'Finding pharmacies…' : 'Find nearby pharmacies'}
                    </button>
                    <p className="mt-2 text-center text-[11px] text-slate-500">
                      Only pharmacies that stock every item are shown.
                    </p>
                  </>
                )}
              </section>

              <section className="rounded-2xl border border-medical-100 bg-medical-50/60 p-4">
                <p className="flex items-center gap-1.5 text-sm font-semibold text-medical-900">
                  <Clock3 size={15} aria-hidden="true" />
                  60-minute service target
                </p>
                <p className="mt-1 text-xs leading-relaxed text-medical-800/80">
                  The estimate combines simulated pharmacy preparation time with a
                  straight-line travel allowance. It is not a live delivery promise.
                </p>
              </section>
            </aside>
          </div>

          {matchError ? (
            <p className="flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">
              <AlertCircle size={16} className="mt-0.5 shrink-0" aria-hidden="true" />
              {matchError}
            </p>
          ) : null}

          {matches.length > 0 ? (
            <section className="card p-5">
              <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <h2 className="text-lg font-semibold text-slate-900">
                    Pharmacies near {location.label}
                  </h2>
                  <p className="mt-0.5 text-xs text-slate-500">
                    {matches.length} simulated pharmac{matches.length === 1 ? 'y' : 'ies'} can
                    supply the whole basket.
                  </p>
                </div>
                <label className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700">
                  <input
                    type="checkbox"
                    checked={onlyOneHour}
                    onChange={(event) => setOnlyOneHour(event.target.checked)}
                    className="h-4 w-4 rounded border-slate-300 text-medical-700 focus:ring-medical-500"
                  />
                  Only ≤ {matchMeta.delivery_target_minutes} min
                </label>
              </div>

              {visibleMatches.length === 0 ? (
                <p className="mt-4 rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800">
                  No pharmacy can meet the {matchMeta.delivery_target_minutes}-minute
                  target for this basket. Turn the filter off to see the full
                  simulated list.
                </p>
              ) : (
                <div className="mt-4 grid gap-3 md:grid-cols-2">
                  {visibleMatches.map((match) => (
                    <MatchCard
                      key={match.pharmacy_id}
                      match={match}
                      selected={match.pharmacy_id === selectedPharmacyId}
                      onSelect={() => {
                        setSelectedPharmacyId(match.pharmacy_id)
                        setPlaceError('')
                      }}
                      cartTotal={cartTotalFor(match)}
                      targetMinutes={matchMeta.delivery_target_minutes}
                    />
                  ))}
                </div>
              )}
            </section>
          ) : null}

          {selectedMatch ? (
            <form onSubmit={placeOrder} className="card p-5">
              <div className="flex flex-col gap-3 border-b border-slate-100 pb-4 sm:flex-row sm:items-start sm:justify-between">
                <div>
                  <h2 className="text-lg font-semibold text-slate-900">Demo checkout</h2>
                  <p className="mt-0.5 text-xs text-slate-500">
                    Ordering from {selectedMatch.pharmacy_name}
                  </p>
                </div>
                <div className="rounded-xl bg-slate-50 px-4 py-3 text-right">
                  <p className="text-xs text-slate-500">Basket + delivery</p>
                  <p className="text-xl font-bold text-slate-900">{money(selectedTotal)}</p>
                  <p className="text-[11px] text-slate-500">
                    {money(selectedSubtotal)} + {money(matchMeta.delivery_fee)} demo fee
                  </p>
                </div>
              </div>

              <div className="mt-4 grid gap-4 sm:grid-cols-2">
                <div>
                  <label className="label" htmlFor="recipient-name">
                    Recipient name
                  </label>
                  <input
                    id="recipient-name"
                    required
                    maxLength={120}
                    className="input"
                    value={address.recipient_name}
                    onChange={(event) =>
                      setAddress({ ...address, recipient_name: event.target.value })
                    }
                  />
                </div>
                <div>
                  <label className="label" htmlFor="recipient-phone">
                    Phone
                  </label>
                  <input
                    id="recipient-phone"
                    required
                    minLength={6}
                    maxLength={20}
                    className="input"
                    placeholder="+91 90000 00000"
                    value={address.phone}
                    onChange={(event) =>
                      setAddress({ ...address, phone: event.target.value })
                    }
                  />
                </div>
                <div className="sm:col-span-2">
                  <label className="label" htmlFor="address-line">
                    Address
                  </label>
                  <input
                    id="address-line"
                    required
                    minLength={3}
                    maxLength={300}
                    className="input"
                    placeholder="House, street, area"
                    value={address.address_line}
                    onChange={(event) =>
                      setAddress({ ...address, address_line: event.target.value })
                    }
                  />
                </div>
                <div>
                  <label className="label" htmlFor="address-landmark">
                    Landmark (optional)
                  </label>
                  <input
                    id="address-landmark"
                    maxLength={160}
                    className="input"
                    value={address.landmark}
                    onChange={(event) =>
                      setAddress({ ...address, landmark: event.target.value })
                    }
                  />
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="label" htmlFor="address-city">
                      City
                    </label>
                    <input
                      id="address-city"
                      required
                      maxLength={80}
                      className="input"
                      value={address.city}
                      onChange={(event) =>
                        setAddress({ ...address, city: event.target.value })
                      }
                    />
                  </div>
                  <div>
                    <label className="label" htmlFor="address-pincode">
                      Pincode
                    </label>
                    <input
                      id="address-pincode"
                      required
                      minLength={6}
                      maxLength={10}
                      pattern="\d{6,10}"
                      className="input"
                      value={address.pincode}
                      onChange={(event) =>
                        setAddress({ ...address, pincode: event.target.value })
                      }
                    />
                  </div>
                </div>
                <div className="sm:col-span-2">
                  <label className="label" htmlFor="order-notes">
                    Notes for the demo order (optional)
                  </label>
                  <textarea
                    id="order-notes"
                    rows={2}
                    maxLength={500}
                    className="input resize-none"
                    value={notes}
                    onChange={(event) => setNotes(event.target.value)}
                  />
                </div>
              </div>

              {placeError ? (
                <p className="mt-3 flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">
                  <AlertCircle size={16} className="mt-0.5 shrink-0" aria-hidden="true" />
                  {placeError}
                </p>
              ) : null}

              <div className="mt-4 flex flex-col gap-2 border-t border-slate-100 pt-4 sm:flex-row sm:items-center sm:justify-between">
                <p className="flex items-center gap-1.5 text-[11px] text-slate-500">
                  <Package size={14} aria-hidden="true" />
                  Demo payment only. No card details are collected or stored.
                </p>
                <button type="submit" className="btn-primary" disabled={placing}>
                  {placing ? (
                    <Loader2 size={16} className="animate-spin" aria-hidden="true" />
                  ) : (
                    <CheckCircle2 size={16} aria-hidden="true" />
                  )}
                  {placing ? 'Placing order…' : `Place demo order · ${money(selectedTotal)}`}
                </button>
              </div>
            </form>
          ) : null}
        </>
      ) : (
        <section className="space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-lg font-semibold text-slate-900">My demo orders</h2>
              <p className="mt-0.5 text-xs text-slate-500">
                Stock is reserved when an order is placed and released when it is
                cancelled.
              </p>
            </div>
            <button type="button" onClick={loadOrders} className="btn-secondary py-2">
              Refresh
            </button>
          </div>

          {ordersError ? (
            <p className="flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">
              <AlertCircle size={16} className="mt-0.5 shrink-0" aria-hidden="true" />
              {ordersError}
            </p>
          ) : null}

          {ordersLoading ? (
            <div className="card py-10">
              <Spinner label="Loading your demo orders…" />
            </div>
          ) : orders.length === 0 ? (
            <div className="card px-6 py-14 text-center">
              <ShoppingBag size={30} className="mx-auto text-slate-300" aria-hidden="true" />
              <h3 className="mt-3 text-lg font-semibold text-slate-900">No orders yet</h3>
              <p className="mx-auto mt-1 max-w-md text-sm text-slate-500">
                Add a medicine to your basket and place a demo order to see its status
                and tracking history here.
              </p>
              <button
                type="button"
                onClick={() => setTab('shop')}
                className="btn-primary mt-4"
              >
                <Truck size={16} aria-hidden="true" />
                Start an order
              </button>
            </div>
          ) : (
            <div className="space-y-3">
              {orders.map((order) => (
                <OrderCard
                  key={order.id}
                  order={order}
                  expanded={expandedOrderId === order.id}
                  onToggle={() =>
                    setExpandedOrderId((current) =>
                      current === order.id ? null : order.id,
                    )
                  }
                  onCancel={cancelOrder}
                  cancelling={cancellingId}
                />
              ))}
            </div>
          )}
        </section>
      )}
    </div>
  )
}
