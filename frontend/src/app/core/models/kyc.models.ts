/** Partner verification (GET /kyc, /admin/kyc/partners/{id}). */
export type DocumentStatus = 'pending' | 'approved' | 'rejected';

export interface KycDocument {
  id: string;
  kind: string;
  label: string;
  /** Last 4 characters of the number on the document; the rest is never sent. */
  numberLast4: string | null;
  contentType: string;
  size: number;
  /** Scanned front and back: the back is a second file (`?side=back`). */
  hasBack?: boolean;
  status: DocumentStatus;
  reviewNote: string | null;
  uploadedAt: string;
  reviewedAt: string | null;
}

export interface PayoutAccount {
  holderName: string;
  accountLast4: string;
  ifsc: string;
  bankName: string | null;
  updatedAt: string;
}

export interface KycSummary {
  documents: KycDocument[];
  allowedKinds: { kind: string; label: string }[];
  /** What this partner must have approved (null: not uploaded yet). */
  checklist: { kind: string; label: string; status: DocumentStatus | null }[];
  payoutAccount: PayoutAccount | null;
  /** Every required document approved and a bank account added. */
  complete: boolean;
}

export interface PayoutAccountInput {
  holderName: string;
  accountNumber: string;
  ifsc: string;
  bankName?: string;
}

/** Kinds with a number printed on them (the API checks the format). */
export const NUMBER_HINTS: Record<string, string> = {
  fssai_licence: '14-digit FSSAI number',
  gst_certificate: '15-character GSTIN',
  pan_card: 'PAN, e.g. ABCDE1234F',
  driving_licence: 'Licence number',
  vehicle_rc: 'Registration number',
  id_proof: 'ID number',
};

/** The outline drawn on the camera: an ID card, an A4 page or a cheque. */
export type ScanShape = 'card' | 'page' | 'cheque';

/** How a document is scanned: its outline, one capture per side in order, and a tip. */
export interface ScanSpec {
  shape: ScanShape;
  sides: string[];
  hint?: string;
}

export const SCAN: Record<string, ScanSpec> = {
  driving_licence: { shape: 'card', sides: ['Front', 'Back'] },
  vehicle_rc: { shape: 'card', sides: ['Front', 'Back'] },
  id_proof: {
    shape: 'card',
    sides: ['Front', 'Back'],
    hint: 'For Aadhaar, use the masked Aadhaar (only the last 4 digits showing). A voter ID or passport also works.',
  },
  pan_card: { shape: 'card', sides: ['Front'] },
  fssai_licence: { shape: 'page', sides: ['Page'] },
  gst_certificate: { shape: 'page', sides: ['Page'] },
  cancelled_cheque: { shape: 'cheque', sides: ['Front'] },
};

export const DOCUMENT_TONE: Record<DocumentStatus, string> = {
  pending: 'tone-warn',
  approved: 'tone-good',
  rejected: 'tone-bad',
};
export const DOCUMENT_LABEL: Record<DocumentStatus, string> = {
  pending: 'In review',
  approved: 'Approved',
  rejected: 'Needs a new upload',
};

/** A document kind as people read it (e.g. the profile's "Missing: FSSAI licence"). */
const KIND_LABEL: Record<string, string> = {
  fssai_licence: 'FSSAI licence',
  gst_certificate: 'GST certificate',
  pan_card: 'PAN card',
  cancelled_cheque: 'Cancelled cheque',
};
export const kindLabel = (kind: string): string =>
  KIND_LABEL[kind] ?? kind.replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase());
