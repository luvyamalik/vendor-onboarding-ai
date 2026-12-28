import { useRef, useState } from 'react'
import { formatBytes } from '../../lib/format'
import type { FileUploadProgress } from '../../lib/upload'
import { DocIcon, UploadIcon } from '../icons'
import { Button } from '../ui/Button'

type DocumentSlotProps = {
  name: string
  title: string
  description: string
  file: File | undefined
  progress?: FileUploadProgress
  disabled?: boolean
  onChange: (file: File | undefined) => void
}

const STATE_LABEL: Record<FileUploadProgress['state'], string> = {
  idle: 'Required',
  selected: 'Selected',
  uploading: 'Uploading',
  completed: 'Uploaded',
  failed: 'Failed',
}

export function DocumentSlot({
  name,
  title,
  description,
  file,
  progress,
  disabled = false,
  onChange,
}: DocumentSlotProps) {
  const inputRef = useRef<HTMLInputElement>(null)
  const [dragging, setDragging] = useState(false)
  const state = progress?.state ?? (file ? 'selected' : 'idle')
  const percent = progress?.percent ?? 0

  function takeFile(next: File | undefined) {
    if (!next || disabled) {
      return
    }
    onChange(next)
  }

  return (
    <section className="rounded-[10px] border border-outline-variant bg-surface-lowest p-5">
      <div className="mb-4 flex items-start justify-between gap-3">
        <div className="flex items-start gap-3">
          <span className="mt-0.5 inline-flex h-9 w-9 items-center justify-center rounded-[6px] bg-surface-low text-primary">
            <DocIcon />
          </span>
          <div>
            <h2 className="text-[16px] leading-6">{title}</h2>
            <p className="text-[13px] text-on-surface-variant">{description}</p>
          </div>
        </div>
        <span
          className={`rounded-full px-2.5 py-1 text-[12px] font-medium ${
            state === 'completed'
              ? 'bg-success-container text-on-success-container'
              : state === 'failed'
                ? 'bg-error-container text-on-error-container'
                : state === 'uploading'
                  ? 'bg-info-container text-on-info-container'
                  : file
                    ? 'bg-success-container text-on-success-container'
                    : 'bg-warning-container text-on-warning-container'
          }`}
        >
          {STATE_LABEL[state]}
        </span>
      </div>

      {file ? (
        <div className="rounded-[10px] border border-outline-variant bg-surface-low p-3">
          <p className="truncate text-[13px] font-medium">{file.name}</p>
          <p className="mt-1 font-mono text-[12px] text-secondary">{formatBytes(file.size)}</p>
          {state === 'uploading' || state === 'completed' || state === 'failed' ? (
            <div className="mt-3">
              <div className="mb-1 flex items-center justify-between text-[12px] text-secondary">
                <span>{state === 'failed' ? 'Upload failed' : state === 'completed' ? 'Upload complete' : 'Uploading'}</span>
                <span className="font-mono">{percent}%</span>
              </div>
              <div className="h-2 overflow-hidden rounded-full bg-surface-lowest">
                <div
                  className={`h-full ${state === 'failed' ? 'bg-error' : 'bg-primary'}`}
                  style={{ width: `${percent}%` }}
                />
              </div>
            </div>
          ) : null}
        </div>
      ) : (
        <button
          type="button"
          disabled={disabled}
          className={`flex w-full flex-col items-center justify-center rounded-[10px] border border-dashed px-4 py-8 text-center transition-colors duration-120 ease-out ${
            dragging ? 'border-primary bg-info-container' : 'border-outline-variant bg-surface'
          }`}
          onClick={() => inputRef.current?.click()}
          onDragOver={(event) => {
            event.preventDefault()
            if (!disabled) {
              setDragging(true)
            }
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(event) => {
            event.preventDefault()
            setDragging(false)
            takeFile(event.dataTransfer.files[0])
          }}
        >
          <UploadIcon />
          <p className="mt-2 text-[14px] font-medium">Drag and drop file here, or browse</p>
          <p className="mt-1 text-[12px] text-secondary">PDF, PNG, JPG · Max 5 MB</p>
        </button>
      )}

      <div className="mt-4 flex items-center justify-between gap-3">
        <p className="text-[12px] text-secondary">PDF, PNG, JPG · Max 5 MB</p>
        <Button type="button" variant="secondary" disabled={disabled} onClick={() => inputRef.current?.click()}>
          {file ? 'Replace file' : 'Choose file'}
        </Button>
      </div>
      <input
        ref={inputRef}
        className="hidden"
        type="file"
        name={name}
        disabled={disabled}
        accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png"
        onChange={(event) => {
          const next = event.target.files?.[0]
          event.target.value = ''
          if (!next) {
            return
          }
          takeFile(next)
        }}
      />
    </section>
  )
}
