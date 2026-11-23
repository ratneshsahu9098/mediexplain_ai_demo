import {
  CheckCircle2,
  Clock3,
  Package,
  PackageCheck,
  RotateCcw,
  ShieldCheck,
  Truck,
  XCircle,
} from 'lucide-react'

const CONFIG = {
  PENDING: {
    label: 'Placed',
    icon: Clock3,
    classes: 'bg-amber-50 text-amber-800 ring-amber-200',
  },
  PRESCRIPTION_REVIEW: {
    label: 'Prescription review',
    icon: ShieldCheck,
    classes: 'bg-sky-50 text-sky-700 ring-sky-200',
  },
  PHARMACY_ACCEPTED: {
    label: 'Pharmacy accepted',
    icon: CheckCircle2,
    classes: 'bg-emerald-50 text-emerald-700 ring-emerald-200',
  },
  PREPARING: {
    label: 'Preparing',
    icon: Package,
    classes: 'bg-indigo-50 text-indigo-700 ring-indigo-200',
  },
  READY_FOR_PICKUP: {
    label: 'Ready for pickup',
    icon: PackageCheck,
    classes: 'bg-indigo-50 text-indigo-700 ring-indigo-200',
  },
  PICKED_UP: {
    label: 'Picked up',
    icon: Truck,
    classes: 'bg-medical-50 text-medical-700 ring-medical-200',
  },
  OUT_FOR_DELIVERY: {
    label: 'Out for delivery',
    icon: Truck,
    classes: 'bg-medical-50 text-medical-700 ring-medical-200',
  },
  DELIVERED: {
    label: 'Delivered',
    icon: CheckCircle2,
    classes: 'bg-emerald-50 text-emerald-700 ring-emerald-200',
  },
  REJECTED: {
    label: 'Rejected',
    icon: XCircle,
    classes: 'bg-rose-50 text-rose-700 ring-rose-200',
  },
  CANCELLED: {
    label: 'Cancelled',
    icon: XCircle,
    classes: 'bg-slate-100 text-slate-600 ring-slate-200',
  },
  REFUND_PENDING: {
    label: 'Refund pending',
    icon: RotateCcw,
    classes: 'bg-amber-50 text-amber-800 ring-amber-200',
  },
}

export default function OrderStatusBadge({ status, size = 'md' }) {
  const config = CONFIG[status] || CONFIG.PENDING
  const Icon = config.icon
  const padding = size === 'sm' ? 'px-2 py-0.5 text-[11px]' : 'px-2.5 py-1 text-xs'

  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full font-semibold ring-1 ring-inset ${padding} ${config.classes}`}
    >
      <Icon size={size === 'sm' ? 12 : 14} aria-hidden="true" />
      {config.label}
    </span>
  )
}
