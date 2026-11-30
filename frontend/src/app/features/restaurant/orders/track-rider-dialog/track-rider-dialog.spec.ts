import { signal } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { EMPTY, of } from 'rxjs';
import { RestaurantOrder } from '../../../../core/models/order-management.models';
import { OrderTrackingService } from '../../../../core/services/order-tracking.service';
import { RealtimeService } from '../../../../core/services/realtime.service';
import { RoutingService } from '../../../../core/services/routing.service';
import { TrackingMap } from '../../../../shared/components/tracking-map/tracking-map';
import { TrackingMapStub } from '../../../../shared/components/tracking-map/tracking-map.stub';
import { BB_DIALOG_DATA, BbDialogRef } from '../../../../shared/dialog/bb-dialog';
import { TrackRiderDialog } from './track-rider-dialog';

const order = (status: RestaurantOrder['status']) =>
  ({
    id: 'o1',
    orderNumber: 'BB-1',
    status,
    riderAssigned: true,
    riderName: 'Kiran',
    restaurantSnapshot: {
      name: 'Lotus Bowl',
      location: { type: 'Point', coordinates: [73.85, 18.52] },
    },
    deliveryAddress: { recipientName: 'Asha Rao', area: 'Shivaji Nagar', city: 'Pune' },
  }) as unknown as RestaurantOrder;

describe('TrackRiderDialog', () => {
  async function open(
    current: ReturnType<typeof signal<RestaurantOrder | null>>,
    { riderAt = null as object | null, route = null as object | null } = {},
  ) {
    await TestBed.configureTestingModule({
      imports: [TrackRiderDialog],
      providers: [
        { provide: BB_DIALOG_DATA, useValue: current },
        { provide: BbDialogRef, useValue: { close: vi.fn() } },
        {
          provide: RealtimeService,
          useValue: { connected: signal(true), track: () => (riderAt ? of(riderAt) : EMPTY) },
        },
        { provide: OrderTrackingService, useValue: { get: () => of(null) } },
        { provide: RoutingService, useValue: { route: () => (route ? of(route) : EMPTY) } },
      ],
    })
      .overrideComponent(TrackRiderDialog, {
        remove: { imports: [TrackingMap] },
        add: { imports: [TrackingMapStub] },
      })
      .compileComponents();
    const fixture = TestBed.createComponent(TrackRiderDialog);
    await fixture.whenStable();
    return { fixture, el: fixture.nativeElement as HTMLElement };
  }

  it('shows who carries whose order, with the customer by area only, and follows the stage', async () => {
    const current = signal<RestaurantOrder | null>(order('assigned'));
    const { fixture, el } = await open(current);
    expect(el.querySelector('.summary')!.textContent).toContain(
      'Kiran is coming to collect the order',
    );
    expect(el.querySelector('.customer')!.textContent!.replace(/\s+/g, ' ')).toContain(
      'Order for Asha Rao · Shivaji Nagar',
    );
    current.set(order('on_the_way'));
    await fixture.whenStable();
    expect(el.querySelector('.summary')!.textContent).toContain(
      'Kiran is on the way to the customer',
    );
    current.set(null); // delivered: gone from the board
    await fixture.whenStable();
    expect(el.textContent).toContain('This order is no longer out with a rider.');
  });
  it("shows the rider's road route to each stop: the restaurant, then the customer's pin", async () => {
    const path = [
      { latitude: 18.53, longitude: 73.86 },
      { latitude: 18.52, longitude: 73.85 },
    ];
    const current = signal<RestaurantOrder | null>(order('assigned'));
    const { fixture, el } = await open(current, {
      riderAt: { orderId: 'o1', latitude: 18.53, longitude: 73.86, at: new Date().toISOString() },
      route: { distanceMeters: 2600, durationSeconds: 470, straightLineMeters: 2100, path },
    });
    const map = () => fixture.debugElement.query((d) => d.name === 'bb-tracking-map');
    const summary = () => el.querySelector('.summary')!.textContent!.replace(/\s+/g, ' ');
    expect(summary()).toContain('2.6 km by road, about 8 min away');
    expect(map().componentInstance.route()).toEqual(path);
    expect(map().componentInstance.destination()).toBeNull(); // no customer pin before pickup

    current.set(order('arrived_at_restaurant')); // waiting at the counter: no route
    await fixture.whenStable();
    expect(summary()).not.toContain('by road');
    expect(map().componentInstance.route()).toBeNull();

    // Collected: the API now includes the customer's pin, and the route leads there.
    const pin = { type: 'Point', coordinates: [73.9, 18.5] };
    const collected = order('on_the_way');
    current.set({
      ...collected,
      deliveryAddress: { ...collected.deliveryAddress, location: pin },
    } as RestaurantOrder);
    await fixture.whenStable();
    expect(map().componentInstance.destination()).toEqual({ latitude: 18.5, longitude: 73.9 });
    expect(summary()).toContain('Kiran is on the way to the customer · 2.6 km by road');
    expect(map().componentInstance.route()).toEqual(path);
  });
});
