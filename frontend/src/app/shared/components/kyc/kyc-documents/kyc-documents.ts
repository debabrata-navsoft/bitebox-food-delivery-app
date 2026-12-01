import { DatePipe } from '@angular/common';
import {
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  computed,
  inject,
  input,
  output,
  signal,
} from '@angular/core';
import { FormRoot, TreeValidationResult, form } from '@angular/forms/signals';
import { ButtonComponent, IconComponent } from 'nexprime';
import { firstValueFrom } from 'rxjs';
import { errorMessage, fieldErrors } from '../../../utils/api-error';
import { KycService } from '../../../../core/services/kyc.service';
import { NotificationService } from '../../../../core/services/notification.service';
import { serverErrors, shownError } from '../../../forms/form-errors';
import { NP_FORM_FIELDS } from '../../../forms/np-form-fields';
import {
  DOCUMENT_LABEL,
  DOCUMENT_TONE,
  KycDocument,
  KycSummary,
  NUMBER_HINTS,
  SCAN,
} from '../../../../core/models/kyc.models';
import { BbDialog } from '../../../dialog/bb-dialog';
import { scanDocument } from '../../document-scanner/document-scanner';

const ACCEPT = 'application/pdf,image/jpeg,image/png,image/webp';
/** A camera scan waiting to be uploaded, with its preview URL. */
type Scan = { side: string; blob: Blob; url: string };
const MAX_BYTES = 5 * 1024 * 1024;

/**
 * A partner's verification documents: what is needed, each one's review status, and an upload
 * form (number + a camera scan, front then back for cards, or a file). Files are private: "View"
 * fetches them with the access token.
 */
@Component({
  selector: 'bb-kyc-documents',
  imports: [DatePipe, FormRoot, NP_FORM_FIELDS, ButtonComponent, IconComponent],
  templateUrl: './kyc-documents.html',
  styleUrl: './kyc-documents.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class KycDocuments {
  private readonly api = inject(KycService);
  private readonly notify = inject(NotificationService);
  private readonly dialog = inject(BbDialog);

  readonly summary = input.required<KycSummary>();
  /** A document was uploaded or removed: the parent reloads the summary. */
  readonly changed = output<void>();

  protected readonly accept = ACCEPT;
  protected readonly tone = DOCUMENT_TONE;
  protected readonly statusLabel = DOCUMENT_LABEL;
  protected readonly hints = NUMBER_HINTS;
  protected readonly scan = SCAN;
  protected readonly shownError = shownError;

  /** The checklist, with each row's uploaded document (if any). */
  protected readonly rows = computed(() => {
    const docs = new Map(this.summary().documents.map((d) => [d.kind, d]));
    return this.summary().checklist.map((item) => ({ ...item, doc: docs.get(item.kind) ?? null }));
  });

  protected readonly editing = signal<string | null>(null);
  protected readonly file = signal<File | null>(null);
  protected readonly fileError = signal<string | null>(null);
  /** The camera scans waiting to be uploaded, one per side. */
  protected readonly scans = signal<Scan[]>([]);
  protected readonly model = signal({ number: '' });
  protected readonly form = form(this.model, () => undefined, {
    submission: { action: () => this.upload() },
  });

  constructor() {
    inject(DestroyRef).onDestroy(() => this.setScans([]));
  }

  protected edit(kind: string | null): void {
    this.editing.set(kind);
    this.file.set(null);
    this.fileError.set(null);
    this.setScans([]);
    this.form().reset({ number: '' });
  }

  /** Opens the camera for this document's sides; a scan replaces a chosen file. */
  protected startScan(kind: string, label: string): void {
    const how = SCAN[kind];
    scanDocument(this.dialog, { title: `Scan your ${label.split(' (')[0]}`, ...how }).subscribe(
      (blobs) => {
        this.file.set(null);
        this.fileError.set(null);
        this.setScans(
          blobs.map((blob, i) => ({ side: how.sides[i], blob, url: URL.createObjectURL(blob) })),
        );
      },
    );
  }

  private setScans(scans: Scan[]): void {
    this.scans().forEach((s) => URL.revokeObjectURL(s.url));
    this.scans.set(scans);
  }

  protected pick(event: Event): void {
    const chosen = (event.target as HTMLInputElement).files?.[0] ?? null;
    this.fileError.set(chosen && chosen.size > MAX_BYTES ? 'Choose a file of 5 MB or less' : null);
    this.file.set(chosen);
    if (chosen) this.setScans([]);
  }

  private async upload(): Promise<TreeValidationResult> {
    const kind = this.editing();
    const [front, back] = this.scans().map((s) => s.blob);
    const file = front ?? this.file();
    if (!kind) return undefined;
    if (!file) {
      this.fileError.set('Scan the document, or choose a PDF or a photo of it');
      return undefined;
    }
    if (this.fileError()) return undefined;
    try {
      await firstValueFrom(this.api.upload(kind, file, this.model().number.trim(), back));
      this.notify.success('Document uploaded. We will review it soon.');
      this.edit(null);
      this.changed.emit();
      return undefined;
    } catch (err) {
      const fields = fieldErrors(err);
      if (!fields.length) this.notify.error(errorMessage(err));
      return serverErrors(this.form, fields);
    }
  }

  protected view(doc: KycDocument, side: 'front' | 'back' = 'front'): void {
    this.api.open(doc, false, side).catch((err: Error) => this.notify.error(err.message));
  }
}
