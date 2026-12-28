import { useRef } from 'react'
import type { DocumentMeta } from '../../api/types'
import { formatBytes } from '../../lib/format'
import type { FileUploadProgress } from '../../lib/upload'
import { DocIcon, UploadIcon } from '../icons'
import { Button } from '../ui/Button'

type DocumentReplaceProps = {
  name: string
  title: string
  current?: DocumentMeta
  file: File | undefined
  required?: boolean
  disabled?: boolean
  progress?: FileUploadProgress
  onChange: (file: File | undefined) => void
}

export function DocumentReplace({
  name,
  title,
  current,
  file,
  required = false,
  disabled = false,
  progress,
  onChange,
}: DocumentReplaceProps) {
  const inputRef = useRef<HTMLInputElement>(null)
  const label = file?.name ?? current?.original_filename ?? `Upload ${title}`

  return (
    <div>
      <div className="mb-1.5 flex items-center justify-between gap-3">
        <p className="text-[14px] font-medium text-on-surface">{title}</p>
        {required ? <span className="text-[12px] font-medium text-warning">Required fix</span> : null}
      </div>
      {file || current ? (
        <div className="flex items-center justify-between gap-3 rounded-[6px] border border-outline-variant bg-surface-low px-3 py-2.5">
          <div className="flex min-w-0 items-center gap-2">
            <span className="text-secondary">
              <DocIcon />
            </span>
            <div className="min-w-0">
              <p className="truncate text-[13px] font-medium">{label}</p>
              <p className="font-mono text-[12px] text-secondary">
                {file ? formatBytes(file.size) : current ? formatBytes(current.file_size_bytes) : ''}
              </p>
              {progress && progress.state !== 'idle' && progress.state !== 'selected' ? (
                <p className="mt-1 font-mono text-[12px] text-secondary">
                  {progress.state === 'failed' ? 'Failed' : progress.state === 'completed' ? 'Uploaded' : 'Uploading'} {progress.percent}%
                </p>
              ) : null}
            </div>
          </div>
          <Button type="button" variant="secondary" className="h-8 px-3" disabled={disabled} onClick={() => inputRef.current?.click()}>
            Replace
          </Button>
        </div>
      ) : (
        <button
          type="button"
          disabled={disabled}
          className="flex w-full flex-col items-center justify-center rounded-[10px] border border-dashed border-warning bg-surface px-4 py-6 text-center"
          onClick={() => inputRef.current?.click()}
        >
          <UploadIcon />
          <p className="mt-2 text-[14px] font-medium">Replace {title}</p>
          <p className="mt-1 text-[12px] text-secondary">PDF, PNG, JPG · Max 5 MB</p>
        </button>
      )}
      <input
        ref={inputRef}
        className="hidden"
        type="file"
        name={name}
        disabled={disabled}
        accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png"
        onChange={(event) => onChange(event.target.files?.[0])}
      />
    </div>
  )
}
