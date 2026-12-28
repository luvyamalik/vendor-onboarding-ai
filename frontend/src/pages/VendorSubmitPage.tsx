import { useMemo, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { ApiError } from '../api/client'
import {
  SUBMISSION_FILE_FIELDS,
  SUBMISSION_FORM_FIELDS,
  type SubmissionFileField,
  type SubmissionFiles,
  type SubmissionFormField,
  type SubmissionFormValues,
} from '../api/types'
import { PageHeader } from '../components/layout/VendorLayout'
import { DocumentSlot } from '../components/submission/DocumentSlot'
import { Button } from '../components/ui/Button'
import { Card } from '../components/ui/Card'
import { Field } from '../components/ui/Field'
import { allocateFileProgress, validateUploadFile, type FileUploadProgress } from '../lib/upload'
import { createSubmission } from '../services/submissions'

const emptyForm = Object.fromEntries(SUBMISSION_FORM_FIELDS.map((field) => [field, ''])) as SubmissionFormValues

const FORM_LABELS: Record<SubmissionFormField, string> = {
  legal_name: 'Legal name',
  cin: 'CIN',
  pan: 'PAN',
  gstin: 'GSTIN',
  registered_address: 'Registered address',
  contact_name: 'Contact name',
  email: 'Email',
  phone: 'Phone',
  account_holder_name: 'Account holder name',
  account_number: 'Account number',
  ifsc: 'IFSC',
}

const DOCUMENT_COPY: Record<SubmissionFileField, { title: string; description: string }> = {
  pan_card: { title: 'PAN card', description: 'Company permanent account number' },
  gst_certificate: { title: 'GST certificate', description: 'Goods and services tax registration' },
  incorporation_certificate: { title: 'Certificate of incorporation', description: 'Ministry of corporate affairs filing' },
  bank_proof: { title: 'Bank proof', description: 'Cancelled cheque or bank statement' },
}

export function VendorSubmitPage() {
  const navigate = useNavigate()
  const [form, setForm] = useState<SubmissionFormValues>(emptyForm)
  const [files, setFiles] = useState<Partial<SubmissionFiles>>({})
  const [error, setError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [uploadProgress, setUploadProgress] = useState<Partial<Record<SubmissionFileField, FileUploadProgress>>>({})
  const [overallPercent, setOverallPercent] = useState(0)

  const selectedCount = useMemo(
    () => SUBMISSION_FILE_FIELDS.filter((field) => files[field]).length,
    [files],
  )
  const ready = selectedCount === 4 && SUBMISSION_FORM_FIELDS.every((field) => form[field].trim())

  function updateField(field: SubmissionFormField, value: string) {
    setForm((current) => ({ ...current, [field]: value }))
  }

  function updateFile(field: SubmissionFileField, file: File | undefined) {
    if (submitting) {
      return
    }
    if (file) {
      const problem = validateUploadFile(file)
      if (problem) {
        setError(problem)
        return
      }
    }
    setError(null)
    setFiles((current) => ({ ...current, [field]: file }))
    setUploadProgress((current) => ({ ...current, [field]: { percent: 0, state: file ? 'selected' : 'idle' } }))
  }

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (submitting) {
      return
    }
    if (!ready) {
      setError('Complete the company details and attach all four documents.')
      return
    }
    setSubmitting(true)
    setError(null)
    setOverallPercent(0)
    setUploadProgress(
      Object.fromEntries(SUBMISSION_FILE_FIELDS.map((field) => [field, { percent: 0, state: 'uploading' }])) as Record<
        SubmissionFileField,
        FileUploadProgress
      >,
    )
    try {
      await createSubmission(form, files as SubmissionFiles, crypto.randomUUID(), (event) => {
        setOverallPercent(event.percent)
        setUploadProgress(allocateFileProgress(files, event.loaded, event.total))
      })
      setOverallPercent(100)
      setUploadProgress(allocateFileProgress(files, 1, 1))
      navigate('/vendor/status')
    } catch (err) {
      setUploadProgress((current) => {
        const failed = { ...current }
        for (const field of SUBMISSION_FILE_FIELDS) {
          failed[field] = { percent: current[field]?.percent ?? 0, state: 'failed' }
        }
        return failed
      })
      setError(
        err instanceof ApiError
          ? err.code === 'VENDOR_ALREADY_APPROVED'
            ? err.message
            : `${err.message} You can retry the same package.`
          : 'Submission failed. You can retry the same package.',
      )
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <form onSubmit={onSubmit}>
      <PageHeader
        title="Document submission"
        description="Enter the company details and upload the four required documents to start verification."
      />

      <Card className="mb-6">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-[16px]">Submission progress</h2>
          <p className="font-mono text-[13px] text-secondary">
            {submitting || overallPercent > 0 ? `${overallPercent}% uploaded` : `${selectedCount} / 4 documents selected`}
          </p>
        </div>
        <div className="h-2 overflow-hidden rounded-full bg-surface-low">
          <div
            className="h-full bg-primary"
            style={{ width: `${submitting || overallPercent > 0 ? overallPercent : (selectedCount / 4) * 100}%` }}
          />
        </div>
      </Card>

      <Card className="mb-6">
        <h2 className="mb-4 text-[16px]">Company details</h2>
        <div className="grid gap-4 md:grid-cols-2">
          {SUBMISSION_FORM_FIELDS.map((field) => (
            <Field
              key={field}
              label={FORM_LABELS[field]}
              name={field}
              value={form[field]}
              onChange={(event) => updateField(field, event.target.value)}
              disabled={submitting}
              required
            />
          ))}
        </div>
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        {SUBMISSION_FILE_FIELDS.map((field) => (
          <DocumentSlot
            key={field}
            name={field}
            title={DOCUMENT_COPY[field].title}
            description={DOCUMENT_COPY[field].description}
            file={files[field]}
            progress={uploadProgress[field]}
            disabled={submitting}
            onChange={(file) => updateFile(field, file)}
          />
        ))}
      </div>

      {error ? (
        <p className="mt-4 rounded-[6px] bg-error-container px-3 py-2 text-[13px] text-on-error-container" role="alert">
          {error}
        </p>
      ) : null}

      <Card className="mt-6 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-[16px]">Ready to submit for verification?</h2>
          <p className="mt-1 text-[13px] text-on-surface-variant">
            {submitting
              ? 'Upload in progress. Do not submit the package again until this attempt finishes.'
              : 'All four documents are uploaded together when you submit the package.'}
          </p>
        </div>
        <Button type="submit" disabled={!ready || submitting}>
          {submitting ? `Uploading ${overallPercent}%` : error ? 'Retry submission' : 'Submit documents for verification'}
        </Button>
      </Card>
    </form>
  )
}
