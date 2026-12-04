import { Resource, inject, signal } from '@angular/core';
import { Observable } from 'rxjs';
import { errorMessage } from '../utils/api-error';
import { NotificationService } from '../../core/services/notification.service';
import { optionsSection } from '../list/filtered-list';
import { COUPON_STATUS_LABEL } from '../../core/models/checkout.models';

export const COUPON_STATUS_SECTION = optionsSection('status', 'Status', COUPON_STATUS_LABEL);
export const DISCOUNT_TYPE_SECTION = optionsSection('discountType', 'Discount', {
  percent: 'Percentage off',
  flat: 'Flat amount off',
  free_delivery: 'Free delivery',
});

export const loaded = <T>(resource: Resource<T>): T | undefined =>
  resource.hasValue() ? resource.value() : undefined;

export function rowActions(refresh: () => void) {
  const notify = inject(NotificationService);
  const busy = signal<string | null>(null);
  const run = (id: string, request: Observable<unknown>, done: string): void => {
    busy.set(id);
    request.subscribe({
      next: () => {
        busy.set(null);
        notify.success(done);
        refresh();
      },
      error: (err: unknown) => {
        busy.set(null);
        notify.error(errorMessage(err));
      },
    });
  };
  return { busy: busy.asReadonly(), run };
}
