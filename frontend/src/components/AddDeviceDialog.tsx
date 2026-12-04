import { useEffect, useRef, useState, type ChangeEvent, type FormEvent, type ReactNode } from 'react'
import { ApiError, createDevice } from '../api'
import { isAbortError } from '../errors'
import { capitalize } from '../format'
import { DEVICE_TYPES, type Device } from '../types'
import { isDeviceType, parseDevice, type FieldErrors, type FormValues } from '../validation'
import { LuChevronDown, LuCircleAlert, LuPlus, LuServer, LuX } from 'react-icons/lu'
import { Spinner } from './ui/Spinner'
import { FIELD_CLASSES, LABEL_CLASSES, buttonClasses } from './ui/styles'

const FIELD_ORDER: (keyof FormValues)[] = ['device_id', 'name', 'device_type', 'ip_address']
const EMPTY_VALUES: FormValues = { device_id: '', name: '', device_type: '', ip_address: '' }

function isFormField(name: string): name is keyof FormValues {
  return FIELD_ORDER.some((field) => field === name)
}

interface Failure {
  fieldErrors: FieldErrors
  message: string | null
}

// Maps a failed POST /devices to messages next to the fields (409, 422) or to one
// message for the whole form (network, server and unexpected errors).
function describeFailure(error: unknown): Failure {
  if (error instanceof ApiError && error.status === 403) {
    return {
      fieldErrors: {},
      message: 'You do not have permission to add devices. Your role may have changed.',
    }
  }
  if (error instanceof ApiError && error.status === 409) {
    return { fieldErrors: { device_id: error.message }, message: null }
  }
  if (error instanceof ApiError && error.status === 422) {
    const fieldErrors: FieldErrors = {}
    const unplaced: string[] = []
    for (const { field, message } of error.problems) {
      if (!isFormField(field)) unplaced.push(message)
      else fieldErrors[field] ??= message
    }
    const found = Object.keys(fieldErrors).length > 0 || unplaced.length > 0
    return { fieldErrors, message: found ? unplaced.join(' ') || null : error.message }
  }
  if (error instanceof TypeError) {
    return {
      fieldErrors: {},
      message: 'Could not reach the NetPulse API. Make sure the FastAPI server is running, then try again.',
    }
  }
  if (error instanceof ApiError && error.status >= 500) {
    return {
      fieldErrors: {},
      message: `The NetPulse API is unavailable or failed (HTTP ${error.status}). Make sure the FastAPI server is running, then try again.`,
    }
  }
  return { fieldErrors: {}, message: 'The device could not be added. Please try again.' }
}

interface FieldProps {
  id: string
  label: string
  hint: string
  error: string | undefined
  children: (messageId: string) => ReactNode
}

function Field({ id, label, hint, error, children }: FieldProps) {
  const messageId = `${id}-message`
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className={LABEL_CLASSES}>
        {label}
      </label>
      {children(messageId)}
      <p id={messageId} className={`flex items-start gap-1.5 text-xs ${error ? 'text-rose-300' : 'text-slate-300'}`}>
        {error && <LuCircleAlert className="mt-0.5 size-3.5 shrink-0" />}
        {error ?? hint}
      </p>
    </div>
  )
}

interface AddDeviceDialogProps {
  onClose: () => void
  onAdded: (device: Device) => void
  // Called when the API says this user may not add devices (HTTP 403).
  onForbidden?: () => void
}

// A modal registration form. Mount it to open it; every close goes through the native
// dialog (Esc, backdrop, Cancel, success), which also returns focus to the opener.
export function AddDeviceDialog({ onClose, onAdded, onForbidden }: AddDeviceDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const formRef = useRef<HTMLFormElement>(null)
  const submitRef = useRef<HTMLButtonElement>(null)
  const pendingFocus = useRef<keyof FormValues | 'submit' | null>(null)
  const [values, setValues] = useState<FormValues>(EMPTY_VALUES)
  const [errors, setErrors] = useState<FieldErrors>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  useEffect(() => {
    const dialog = dialogRef.current
    if (dialog && !dialog.open) {
      dialog.showModal()
      formRef.current?.querySelector<HTMLElement>('input')?.focus()
    }
  }, [])

  function closeDialog() {
    dialogRef.current?.close()
  }

  function focusField(name: keyof FormValues) {
    formRef.current?.querySelector<HTMLElement>(`[name="${name}"]`)?.focus()
  }

  // While a request is running the controls are disabled and cannot take focus, so a
  // failed submit asks for focus here and gets it once the form is enabled again.
  useEffect(() => {
    if (submitting || !pendingFocus.current) return
    const target = pendingFocus.current
    pendingFocus.current = null
    if (target === 'submit') submitRef.current?.focus()
    else focusField(target)
  })

  function focusFirstError(found: FieldErrors) {
    const first = FIELD_ORDER.find((field) => found[field])
    if (first) focusField(first)
  }

  function update(name: keyof FormValues, value: string) {
    setValues((current) => ({
      ...current,
      [name]: name === 'device_type' ? (isDeviceType(value) ? value : '') : value,
    }))
    // Editing a field withdraws its error, and a stale form-wide message.
    setErrors((current) => ({ ...current, [name]: undefined }))
    setFormError(null)
  }

  function handleChange(event: ChangeEvent<HTMLInputElement | HTMLSelectElement>) {
    const { name, value } = event.target
    if (isFormField(name)) update(name, value)
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (submitting) return

    const parsed = parseDevice(values)
    if ('errors' in parsed) {
      setErrors(parsed.errors)
      setFormError(null)
      focusFirstError(parsed.errors)
      return
    }

    setSubmitting(true)
    setErrors({})
    setFormError(null)
    try {
      const created = await createDevice(parsed.device)
      closeDialog()
      onAdded(created)
    } catch (error: unknown) {
      if (isAbortError(error)) return // signed out while the request ran: the dialog is going away
      if (error instanceof ApiError && error.status === 403) onForbidden?.()
      const failure = describeFailure(error)
      setErrors(failure.fieldErrors)
      setFormError(failure.message)
      pendingFocus.current = FIELD_ORDER.find((field) => failure.fieldErrors[field]) ?? 'submit'
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <dialog
      ref={dialogRef}
      className="m-auto w-[min(32rem,calc(100vw-2rem))] overflow-visible bg-transparent p-0 text-slate-100 backdrop:bg-ink-950/70 backdrop:backdrop-blur-sm open:animate-scale-in"
      aria-labelledby="add-device-title"
      aria-describedby="add-device-intro"
      onClose={onClose}
      onCancel={(event) => {
        if (submitting) event.preventDefault()
      }}
      onClick={(event) => {
        // Only the backdrop reports the dialog itself as the click target.
        if (event.target === event.currentTarget && !submitting) closeDialog()
      }}
    >
      <div className="max-h-[calc(100dvh-2rem)] overflow-y-auto rounded-2xl border border-white/10 bg-linear-to-b from-ink-800 to-ink-900 p-6 shadow-2xl shadow-black/60 sm:p-7">
        <div className="flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <span
              aria-hidden="true"
              className="grid size-10 shrink-0 place-items-center rounded-xl bg-linear-to-br from-cyan-400/25 to-indigo-400/25 text-cyan-200 ring-1 ring-white/10"
            >
              <LuServer className="size-5" />
            </span>
            <h2 id="add-device-title" className="text-xl font-semibold text-white">
              Add Device
            </h2>
          </div>
          <button
            type="button"
            className="grid size-9 shrink-0 place-items-center rounded-lg text-slate-300 transition duration-200 hover:bg-white/10 hover:text-white disabled:opacity-50"
            aria-label="Close"
            disabled={submitting}
            onClick={closeDialog}
          >
            <LuX className="size-5" />
          </button>
        </div>
        <p id="add-device-intro" className="mt-3 text-sm text-slate-300">
          Register a network device. All fields are required.
        </p>

        <form ref={formRef} className="mt-6 space-y-5" noValidate aria-busy={submitting} onSubmit={handleSubmit}>
          {formError && (
            <div
              className="flex animate-slide-down items-start gap-2.5 rounded-xl border border-rose-400/30 bg-rose-500/10 px-3.5 py-3 text-sm text-rose-100"
              role="alert"
            >
              <LuCircleAlert className="mt-0.5 size-4 shrink-0 text-rose-300" />
              {formError}
            </div>
          )}

          <Field id="device-id" label="Device ID" hint="A unique ID, for example RTR-106." error={errors.device_id}>
            {(messageId) => (
              <input
                id="device-id"
                name="device_id"
                className={FIELD_CLASSES}
                type="text"
                autoComplete="off"
                spellCheck={false}
                placeholder="RTR-106"
                value={values.device_id}
                disabled={submitting}
                aria-required="true"
                aria-invalid={Boolean(errors.device_id)}
                aria-describedby={messageId}
                onChange={handleChange}
              />
            )}
          </Field>

          <Field id="device-name" label="Device name" hint="A readable name, for example Chennai-Edge-Router." error={errors.name}>
            {(messageId) => (
              <input
                id="device-name"
                name="name"
                className={FIELD_CLASSES}
                type="text"
                autoComplete="off"
                placeholder="Chennai-Edge-Router"
                value={values.name}
                disabled={submitting}
                aria-required="true"
                aria-invalid={Boolean(errors.name)}
                aria-describedby={messageId}
                onChange={handleChange}
              />
            )}
          </Field>

          <Field id="device-type" label="Device type" hint="Router, switch or server." error={errors.device_type}>
            {(messageId) => (
              <div className="relative">
                <select
                  id="device-type"
                  name="device_type"
                  className={`${FIELD_CLASSES} appearance-none pr-10`}
                  value={values.device_type}
                  disabled={submitting}
                  aria-required="true"
                  aria-invalid={Boolean(errors.device_type)}
                  aria-describedby={messageId}
                  onChange={handleChange}
                >
                  <option value="">Select a type</option>
                  {DEVICE_TYPES.map((type) => (
                    <option key={type} value={type}>
                      {capitalize(type)}
                    </option>
                  ))}
                </select>
                <LuChevronDown className="pointer-events-none absolute right-3.5 top-1/2 size-4 -translate-y-1/2 text-slate-400" />
              </div>
            )}
          </Field>

          <Field id="device-ip" label="IP address" hint="IPv4, for example 192.168.80.10." error={errors.ip_address}>
            {(messageId) => (
              <input
                id="device-ip"
                name="ip_address"
                className={FIELD_CLASSES}
                type="text"
                inputMode="decimal"
                autoComplete="off"
                spellCheck={false}
                placeholder="192.168.80.10"
                value={values.ip_address}
                disabled={submitting}
                aria-required="true"
                aria-invalid={Boolean(errors.ip_address)}
                aria-describedby={messageId}
                onChange={handleChange}
              />
            )}
          </Field>

          <div className="flex flex-col-reverse gap-3 pt-2 sm:flex-row sm:justify-end">
            <button type="button" className={buttonClasses('secondary')} disabled={submitting} onClick={closeDialog}>
              Cancel
            </button>
            <button type="submit" ref={submitRef} className={buttonClasses('primary')} disabled={submitting}>
              {submitting ? <Spinner /> : <LuPlus className="size-4" />}
              {submitting ? 'Adding…' : 'Add Device'}
            </button>
          </div>
        </form>
      </div>
    </dialog>
  )
}
