import { DecimalPipe } from '@angular/common';
import { ChangeDetectionStrategy, Component, Signal, computed, inject } from '@angular/core';
import { ButtonComponent, IconComponent } from 'nexprime';
import { RestaurantOrder } from '../../../../core/models/order-management.models';
import { etaMinutes } from '../../../../core/services/routing.service';
import { DistancePipe } from '../../../../shared/pipes/money.pipes';
import { deliveryTracking } from '../../../../shared/components/tracking-map/delivery-tracking';
import { TrackingMap } from '../../../../shared/components/tracking-map/tracking-map';
import {
  BB_DIALOG_DATA,
  BbDialog,
  BbDialogRef,
  BbDialogTitle,
} from '../../../../shared/dialog/bb-dialog';

/** What the rider is doing, in the restaurant's words. */
const STAGE: Partial<Record<RestaurantOrder['status'], string>> = {
  assigned: 'is coming to collect the order',
  arrived_at_restaurant: 'is at your restaurant',
  picked_up: 'has the order and is heading to the customer',
  on_the_way: 'is on the way to the customer',
};

/**
 * The restaurant follows the rider carrying one of its orders: live position, trail and route on
 * a map (to the restaurant, then to the customer's pin), and whose order it is. The customer
 * appears by name and area; never their phone or written address.
 */
@Component({
  selector: 'bb-track-rider-dialog',
  imports: [DecimalPipe, DistancePipe, BbDialogTitle, ButtonComponent, IconComponent, TrackingMap],
  templateUrl: './track-rider-dialog.html',
  styleUrl: './track-rider-dialog.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class TrackRiderDialog {
  /** The order as the board keeps it, so the stage updates while the dialog is open. */
  protected readonly order = inject<Signal<RestaurantOrder | null>>(BB_DIALOG_DATA);
  protected readonly ref = inject(BbDialogRef);
  protected readonly t = deliveryTracking(this.order);

  protected readonly stage = computed(() => STAGE[this.order()?.status ?? 'assigned'] ?? null);
  /** At the counter there is no trip; otherwise the rider rides to the restaurant or customer. */
  private readonly riding = computed(() => this.order()?.status !== 'arrived_at_restaurant');
  /** The rider's road route to their next stop (estimate; null until there is a rider). */
  protected readonly route = computed(() => (this.riding() ? this.t.remaining() : null));
  /** Straight-line distance to the next stop, for when no road route is available. */
  protected readonly away = computed(() => (this.riding() ? this.t.straightLineToTarget() : null));
  protected readonly minutes = etaMinutes;
}

export const openTrackRider = (dialog: BbDialog, order: Signal<RestaurantOrder | null>) =>
  dialog.open<TrackRiderDialog, Signal<RestaurantOrder | null>>(TrackRiderDialog, {
    data: order,
    width: '640px',
  });
