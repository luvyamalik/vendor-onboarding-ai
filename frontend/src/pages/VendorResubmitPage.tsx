import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { ApiError } from '../api/client'
import {
  SUBMISSION_FILE_FIELDS,
  SUBMISSION_FORM_FIELDS,
  type DocumentMeta,
  type SubmissionDetail,
  type SubmissionFileField,
  type SubmissionFiles,
  type SubmissionFormField,
  type SubmissionFormValues,
} from '../api/types'
import { PageHeader } from '../components/layout/VendorLayout'
import { DocumentReplace } from '../components/submission/DocumentReplace'
import { CheckIcon, InfoIcon, LockIcon, WarningIcon } from '../components/icons'
import { Button } from '../components/ui/Button'
import { Card } from '../components/ui/Card'
import { Field } from '../components/ui/Field'
import { groupCorrectionFields, parseCorrectionFields } from '../lib/corrections'
import { docTypeLabel, maskAccountDisplay } from '../lib/format'
import { allocateFileProgress, validateUploadFile, type FileUploadProgress } from '../lib/upload'
import { getCurrentSubmission, resubmitSubmission } from '../services/submissions'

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

const DOCUMENT_TITLES: Record<SubmissionFileField, string> = {
  pan_card: 'PAN card document',
  gst_certificate: 'GST certificate document',
  incorporation_certificate: 'Certificate of incorporation',
  bank_proof: 'Bank proof document',
}

export function VendorResubmitPage() {
  const navigate = useNavigate()
  const [current, setCurrent] = useState<SubmissionDetail | null>(null)
  const [form, setForm] = useState<SubmissionFormValues>(emptyForm)
  const [files, setFiles] = useState<Partial<SubmissionFiles>>({})
  const [error, setError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [uploadProgress, setUploadProgress] = useState<Partial<Record<SubmissionFileField, FileUploadProgress>>>({})

  useEffect(() => {
    getCurrentSubmission()
      .then((payload) => {
        setCurrent(payload)
        const prefill = payload.form_prefill
        setForm({
          legal_name: prefill?.legal_name ?? payload.submitted_legal_name,
          cin: prefill?.cin ?? '',
          pan: prefill?.pan ?? '',
          gstin: prefill?.gstin ?? '',
          registered_address: prefill?.registered_address ?? '',
          contact_name: prefill?.contact_name ?? '',
          email: prefill?.email ?? '',
          phone: prefill?.phone ?? '',
          account_holder_name: prefill?.account_holder_name ?? '',
          account_number: '',
          ifsc: prefill?.ifsc ?? '',
        })
      })
      .catch((err: unknown) => {
        setError(err instanceof ApiError ? err.message : 'Unable to load current submission.')
      })
  }, [])

  const corrections = parseCorrectionFields(current?.correction_fields ?? [])
  const groups = groupCorrectionFields(corrections)
  const canResubmit = current?.status === 'pending' || current?.status === 'upload_failed'
  const flaggedFormFields = useMemo(() => new Set(groups.flatMap((group) => group.formFields)), [groups])
  const flaggedFileFields = useMemo(() => new Set(groups.flatMap((group) => group.fileFields)), [groups])
  const remainingFormFields = SUBMISSION_FORM_FIELDS.filter((field) => !flaggedFormFields.has(field))
  const remainingFileFields = SUBMISSION_FILE_FIELDS.filter((field) => !flaggedFileFields.has(field))
  const selectedCount = useMemo(() => SUBMISSION_FILE_FIELDS.filter((field) => files[field]).length, [files])
  const nextVersion = current ? current.version + 1 : null

  function documentFor(docType: SubmissionFileField): DocumentMeta | undefined {
    return current?.documents.find((document) => document.doc_type === docType)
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
    setFiles((currentFiles) => ({ ...currentFiles, [field]: file }))
  }

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (submitting) {
      return
    }
    if (!current || !canResubmit) {
      setError('Resubmission is allowed only when the latest submission is pending or upload failed.')
      return
    }
    if (SUBMISSION_FORM_FIELDS.some((field) => !form[field].trim())) {
      setError('Enter the full company and banking details for this resubmission.')
      return
    }
    if (SUBMISSION_FILE_FIELDS.some((field) => !files[field])) {
      setError('All four documents are required.')
      return
    }
    setSubmitting(true)
    setError(null)
    setUploadProgress(
      Object.fromEntries(SUBMISSION_FILE_FIELDS.map((field) => [field, { percent: 0, state: 'uploading' }])) as Record<
        SubmissionFileField,
        FileUploadProgress
      >,
    )
    try {
      await resubmitSubmission(current.id, form, files as SubmissionFiles, crypto.randomUUID(), (event) => {
        setUploadProgress(allocateFileProgress(files, event.loaded, event.total))
      })
      setUploadProgress(allocateFileProgress(files, 1, 1))
      navigate('/vendor/status')
    } catch (err) {
      setUploadProgress((currentProgress) => {
        const failed = { ...currentProgress }
        for (const field of SUBMISSION_FILE_FIELDS) {
          failed[field] = { percent: currentProgress[field]?.percent ?? 0, state: 'failed' }
        }
        return failed
      })
      setError(
        err instanceof ApiError
          ? err.code === 'VENDOR_ALREADY_APPROVED'
            ? err.message
            : `${err.message} You can retry the same package.`
          : 'Resubmission failed. You can retry the same package.',
      )
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <form onSubmit={onSubmit}>
      <PageHeader
        title="Correction & resubmission"
        description={
          current
            ? `Review the flagged items from submission ${current.id} (v${current.version}) and submit updated details.`
            : 'Review the flagged items and submit updated details.'
        }
        aside={
          corrections.length > 0 ? (
            <span className="inline-flex items-center gap-1.5 rounded-full bg-warning-container px-2.5 py-1 text-[12px] font-medium text-on-warning-container">
              <span className="h-1.5 w-1.5 rounded-full bg-current" />
              {corrections.length} {corrections.length === 1 ? 'field requires' : 'fields require'} action
            </span>
          ) : null
        }
      />

      {error && !current ? (
        <Card className="mb-6">
          <p className="text-[14px] text-on-error-container">{error}</p>
        </Card>
      ) : null}

      {current && !canResubmit ? (
        <Card className="mb-6">
          <p className="text-[14px]">
            Current submission <span className="font-mono">{current.id}</span> is {current.status}.
          </p>
          <p className="mt-2 text-[13px] text-on-surface-variant">
            Correction items appear after a pending decision or an upload failure. No vendor action is required while this package is being processed.
          </p>
        </Card>
      ) : null}

      {canResubmit && groups.length === 0 ? (
        <Card className="mb-6 border-warning">
          <div className="flex items-start gap-2 text-warning">
            <WarningIcon />
            <div>
              <h2 className="text-[16px] text-on-surface">Package resubmission required</h2>
              <p className="mt-1 text-[13px] text-on-surface-variant">
                {current?.vendor_message ?? 'Review the submitted packet and resubmit the required details and documents.'}
              </p>
            </div>
          </div>
        </Card>
      ) : null}

      {canResubmit
        ? groups.map((group, index) => (
            <section key={group.id} className="mb-4 rounded-[10px] border border-warning bg-surface-lowest p-5">
              <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-2 text-warning">
                  <WarningIcon />
                  <h2 className="text-[16px] text-on-surface">
                    {index + 1}. {group.title}
                  </h2>
                </div>
                <span className="inline-flex items-center gap-1.5 rounded-full bg-warning-container px-2.5 py-1 text-[12px] font-medium text-on-warning-container">
                  <span className="h-1.5 w-1.5 rounded-full bg-current" />
                  {group.fileFields.length > 0 && group.formFields.length === 0 ? 'Document replacement required' : 'Action required'}
                </span>
              </div>

              <div className="mb-4 rounded-[10px] bg-warning-container px-4 py-3">
                <div className="flex items-start gap-2 text-on-warning-container">
                  <span className="mt-0.5">
                    <InfoIcon />
                  </span>
                  <div>
                    <p className="text-[13px] font-medium">Why this needs attention</p>
                    {group.items.map((item) => (
                      <p key={`${item.field}-${item.reason}`} className="mt-1 text-[13px]">
                        {item.reason} {item.action}
                      </p>
                    ))}
                  </div>
                </div>
              </div>

              <div className="grid gap-4 lg:grid-cols-2">
                <div className="space-y-4">
                  {group.id === 'bank' ? (
                    <ReadOnlyValue label="Registered bank account (masked)" value={maskAccountDisplay(current?.submitted_account_number)} />
                  ) : null}
                  {group.formFields.map((field) => (
                    <Field
                      key={field}
                      label={`${FORM_LABELS[field]} (editable)`}
                      name={field}
                      value={form[field]}
                      onChange={(event) => setForm((values) => ({ ...values, [field]: event.target.value }))}
                      aside={<span className="text-[12px] font-medium text-warning">Required fix</span>}
                      hint={
                        field === 'account_number'
                          ? 'Re-enter the complete account number. Masked account values are not reconstructed.'
                          : 'Prefilled from your previous submission. Confirm or correct this value.'
                      }
                      invalid
                      required
                    />
                  ))}
                </div>
                <div className="space-y-4">
                  {group.fileFields.map((field) => (
                    <DocumentReplace
                      key={field}
                      name={field}
                      title={DOCUMENT_TITLES[field]}
                      current={documentFor(field)}
                      file={files[field]}
                      required
                      disabled={submitting}
                      progress={uploadProgress[field]}
                      onChange={(file) => updateFile(field, file)}
                    />
                  ))}
                </div>
              </div>
            </section>
          ))
        : null}

      {current ? (
        <Card className="mb-6 bg-surface-low">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2 text-success">
              <CheckIcon />
              <h2 className="text-[16px] text-on-surface">Submitted company details</h2>
            </div>
            <p className="inline-flex items-center gap-1.5 text-[12px] text-secondary">
              <LockIcon />
              Read only — masked by the API
            </p>
          </div>
          <div className="grid gap-3 md:grid-cols-3">
            <ReadOnlyValue label="Legal entity name" value={current.submitted_legal_name} />
            <ReadOnlyValue label="Company PAN" value={current.submitted_pan} mono />
            <ReadOnlyValue label="CIN (incorporation)" value={current.submitted_cin} mono />
            <ReadOnlyValue label="GSTIN" value={current.submitted_gstin} mono />
            <ReadOnlyValue label="Bank account" value={maskAccountDisplay(current.submitted_account_number)} mono />
          </div>
        </Card>
      ) : null}

      {canResubmit ? (
        <Card className="mb-6">
          <h2 className="mb-2 text-[16px]">Required package details</h2>
          <p className="mb-4 text-[13px] text-on-surface-variant">
            Resubmission creates a new immutable package, so the full form and all four documents are required. Company details are prefilled from your previous submission. Re-enter the complete account number; masked account values are not reconstructed.
          </p>
          <div className="grid gap-4 md:grid-cols-2">
            {(groups.length > 0 ? remainingFormFields : SUBMISSION_FORM_FIELDS).map((field) => (
              <Field
                key={field}
                label={FORM_LABELS[field]}
                name={field}
                value={form[field]}
                onChange={(event) => setForm((values) => ({ ...values, [field]: event.target.value }))}
                disabled={submitting}
                hint={
                  field === 'account_number'
                    ? 'Re-enter the complete account number. Masked account values are not reconstructed.'
                    : 'Prefilled from your previous submission. Confirm or correct this value.'
                }
                required
              />
            ))}
          </div>
          <div className="mt-4 grid gap-4 lg:grid-cols-2">
            {(groups.length > 0 ? remainingFileFields : SUBMISSION_FILE_FIELDS).map((field) => (
              <DocumentReplace
                key={field}
                name={field}
                title={docTypeLabel(field)}
                current={documentFor(field)}
                file={files[field]}
                disabled={submitting}
                progress={uploadProgress[field]}
                onChange={(file) => updateFile(field, file)}
              />
            ))}
          </div>
        </Card>
      ) : null}

      {error && current ? (
        <p className="mb-4 rounded-[6px] bg-error-container px-3 py-2 text-[13px] text-on-error-container" role="alert">
          {error}
        </p>
      ) : null}

      <Card className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <p className="text-[13px] text-on-surface-variant">
          {canResubmit && nextVersion
            ? `Resubmitting creates package v${nextVersion} and sends the full corrected packet for verification. ${selectedCount} / 4 documents selected.`
            : 'Resubmission is available only after a pending decision or an upload failure.'}
        </p>
        <Button type="submit" disabled={!canResubmit || submitting}>
          {submitting ? 'Uploading corrected package…' : error ? 'Retry resubmission' : 'Resubmit corrected details'}
        </Button>
      </Card>
    </form>
  )
}

function ReadOnlyValue({ label, value, mono = false }: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="rounded-[6px] border border-outline-variant bg-surface-lowest px-3 py-2.5">
      <p className="text-[12px] text-secondary">{label}</p>
      <p className={`mt-1 text-[13px] text-on-surface ${mono ? 'font-mono' : ''}`}>{value}</p>
    </div>
  )
}
