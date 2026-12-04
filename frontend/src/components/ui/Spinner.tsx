import { LuLoaderCircle } from 'react-icons/lu'

export function Spinner({ className = 'size-4' }: { className?: string }) {
  return <LuLoaderCircle className={`animate-spin ${className}`} />
}
