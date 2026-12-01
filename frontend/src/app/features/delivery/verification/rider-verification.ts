import {
  ChangeDetectionStrategy,
  Component,
  computed,
  effect,
  inject,
  signal,
  untracked,
} from '@angular/core';
import {
  FormRoot,
  TreeValidationResult,
  form,
  maxLength,
  pattern,
  required,
} from '@angular/forms/signals';
import { IconComponent } from 'nexprime';
import { firstValueFrom } from 'rxjs';
import { errorMessage, fieldErrors } from '../../../shared/utils/api-error';
import { NotificationService } from '../../../core/services/notification.service';
import { RiderService } from '../../../core/services/order-management.service';
import { KycVerification } from '../../../shared/components/kyc/kyc-verification/kyc-verification';
import { PageHeader } from '../../../shared/components/page-header/page-header';
import { serverErrors, shownError } from '../../../shared/forms/form-errors';
import {
  POSTAL_CODE_PATTERN,
  contactPayload,
  contactRules,
  requiredText,
} from '../../../shared/validators/form-rules';
import { PhoneInput } from '../../../shared/components/phone-input/phone-input';
import { NP_FORM_FIELDS } from '../../../shared/forms/np-form-fields';
import {
  RIDER_VERIFICATION_COPY,
  RIDER_VERIFICATION_LABEL,
  RIDER_VERIFICATION_TONE,
  RiderAddress,
  RiderProfile,
  riderReviewState,
} from '../../../core/models/order-management.models';

/** The empty form: the home address and the emergency contact. */
const BLANK = {
  line1: '',
  line2: '',
  area: '',
  city: '',
  state: '',
  postalCode: '',
  contact: { name: '', phone: '', relation: '' },
};

/**
 * What BiteBox needs before a rider goes online: home address, driving licence, vehicle
 * registration, identity proof and the bank account for payouts.
 */
@Component({
  selector: 'bb-rider-verification',
  imports: [FormRoot, NP_FORM_FIELDS, IconComponent, PageHeader, KycVerification, PhoneInput],
  templateUrl: './rider-verification.html',
  styleUrl: './rider-verification.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class RiderVerification {
  private readonly riders = inject(RiderService);
  private readonly notify = inject(NotificationService);

  protected readonly profile = signal<RiderProfile | null>(null);
  protected readonly status = computed(() => this.profile()?.verification?.status ?? 'pending');
  /** What the rider sees: "Not submitted" until everything is sent, then "In review". */
  protected readonly state = computed(() =>
    riderReviewState({ status: this.status(), submitted: this.profile()?.verification?.submitted }),
  );
  protected readonly canResubmit = computed(() =>
    ['rejected', 'resubmission_requested'].includes(this.status()),
  );
  protected readonly label = RIDER_VERIFICATION_LABEL;
  protected readonly tone = RIDER_VERIFICATION_TONE;
  protected readonly copy = RIDER_VERIFICATION_COPY;
  protected readonly resubmit = () => this.riders.resubmit();
  protected readonly shownError = shownError;

  protected readonly model = signal(BLANK);
  protected readonly form = form(
    this.model,
    (p) => {
      requiredText(p.line1, 'Street address', { min: 3, max: 120 });
      maxLength(p.line2, 120, { message: 'At most 120 characters' });
      requiredText(p.city, 'City', { min: 2, max: 60 });
      requiredText(p.state, 'State', { min: 2, max: 60 });
      required(p.postalCode, { message: 'PIN code is required' });
      pattern(p.postalCode, POSTAL_CODE_PATTERN, { message: 'Enter a valid PIN code' });
      contactRules(p.contact);
    },
    { submission: { action: () => this.saveDetails() } },
  );

  constructor() {
    this.riders.dashboard().subscribe({
      next: ({ profile }) => this.profile.set(profile),
      error: (err: unknown) => this.notify.error(errorMessage(err)),
    });
    effect(() => {
      const p = this.profile();
      if (!p || untracked(() => this.form().dirty())) return;
      const c = p.emergencyContact;
      untracked(() =>
        this.form().reset({
          ...BLANK,
          ...p.address,
          contact: { ...BLANK.contact, ...c, relation: c?.relation ?? '' },
        }),
      );
    });
  }

  private async saveDetails(): Promise<TreeValidationResult> {
    const { contact, ...fields } = this.model();
    const address = Object.fromEntries(
      Object.entries(fields)
        .map(([key, value]) => [key, value.trim()])
        .filter(([, value]) => value),
    ) as unknown as RiderAddress;
    try {
      const profile = await firstValueFrom(
        this.riders.saveDetails(address, contactPayload(contact)),
      );
      this.profile.set(profile);
      this.form().reset(this.model());
      this.notify.success('Details saved');
      return undefined;
    } catch (err) {
      const fields = fieldErrors(err);
      if (!fields.length) this.notify.error(errorMessage(err));
      return serverErrors(this.form, fields);
    }
  }
}
