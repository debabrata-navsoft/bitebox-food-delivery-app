import { ChangeDetectionStrategy, Component, input, model } from '@angular/core';
import { IconComponent } from 'nexprime';

export interface StatusTile {
  id: string;
  label: string;
  icon: string;
  /** Shown as a badge when above 0. */
  count?: number | null;
}

/**
 * Pick one of a few statuses (order stages, restaurant applications...): a tile per status with
 * its icon and live count. Phones: tiles wrap into full rows, icon above the name; tablets and
 * desktops: one row, icon beside the name.
 */
@Component({
  selector: 'bb-status-tiles',
  imports: [IconComponent],
  templateUrl: './status-tiles.html',
  styleUrl: './status-tiles.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
  host: { role: 'group', '[attr.aria-label]': 'label()' },
})
export class StatusTiles {
  readonly tiles = input.required<StatusTile[]>();
  readonly value = model.required<string>();
  readonly label = input.required<string>();
}
