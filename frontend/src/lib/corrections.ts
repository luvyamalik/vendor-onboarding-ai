import type { SubmissionFileField, SubmissionFormField } from '../api/types'

export type CorrectionField = {
  field: string
  reason: string
  action: string
}

export type CorrectionGroup = {
  id: string
  title: string
  items: CorrectionField[]
  formFields: SubmissionFormField[]
  fileFields: SubmissionFileField[]
}

const GROUP_DEFS: Array<{
  id: string
  title: string
  aliases: string[]
  formFields: SubmissionFormField[]
  fileFields: SubmissionFileField[]
}> = [
  {
    id: 'gst',
    title: 'GSTIN & GST certificate',
    aliases: ['gstin', 'gst', 'gst_certificate'],
    formFields: ['gstin'],
    fileFields: ['gst_certificate'],
  },
  {
    id: 'bank',
    title: 'Bank proof & IFSC verification',
    aliases: ['ifsc', 'bank_proof', 'account_number', 'account_holder', 'account_holder_name'],
    formFields: ['account_holder_name', 'account_number', 'ifsc'],
    fileFields: ['bank_proof'],
  },
  {
    id: 'pan',
    title: 'PAN & PAN card',
    aliases: ['pan', 'pan_card'],
    formFields: ['pan'],
    fileFields: ['pan_card'],
  },
  {
    id: 'cin',
    title: 'CIN & certificate of incorporation',
    aliases: ['cin', 'incorporation_certificate'],
    formFields: ['cin'],
    fileFields: ['incorporation_certificate'],
  },
  {
    id: 'identity',
    title: 'Legal name',
    aliases: ['legal_name'],
    formFields: ['legal_name'],
    fileFields: [],
  },
  {
    id: 'address',
    title: 'Registered address',
    aliases: ['registered_address'],
    formFields: ['registered_address'],
    fileFields: [],
  },
  {
    id: 'contact',
    title: 'Contact details',
    aliases: ['contact_name', 'email', 'phone'],
    formFields: ['contact_name', 'email', 'phone'],
    fileFields: [],
  },
]

export function parseCorrectionFields(value: unknown[]): CorrectionField[] {
  return value.flatMap((item) => {
    if (!item || typeof item !== 'object') {
      return []
    }
    const record = item as Record<string, unknown>
    const field = typeof record.field === 'string' ? record.field : ''
    const reason = typeof record.reason === 'string' ? record.reason : ''
    const action = typeof record.action === 'string' ? record.action : ''
    if (!field && !reason && !action) {
      return []
    }
    return [{ field: field || 'submission', reason: reason || 'Correction required', action: action || 'Review and resubmit' }]
  })
}

export function groupCorrectionFields(items: CorrectionField[]): CorrectionGroup[] {
  const groups: CorrectionGroup[] = []
  const used = new Set<number>()

  for (const def of GROUP_DEFS) {
    const matched = items.filter((item, index) => {
      const hit = def.aliases.includes(item.field)
      if (hit) {
        used.add(index)
      }
      return hit
    })
    if (matched.length > 0) {
      groups.push({
        id: def.id,
        title: def.title,
        items: matched,
        formFields: def.formFields,
        fileFields: def.fileFields,
      })
    }
  }

  items.forEach((item, index) => {
    if (used.has(index)) {
      return
    }
    groups.push({
      id: `${item.field}-${index}`,
      title: item.field.replaceAll('_', ' '),
      items: [item],
      formFields: [],
      fileFields: [],
    })
  })

  return groups
}
