import { ChangeDetectionStrategy, Component } from '@angular/core';
import { IconComponent } from 'nexprime';
import { NpIconPipe } from '../../../../shared/pipes/np-icon-name';

/** The home hero's illustration, drawn with CSS: a smiling box, food chips and two badges. */
@Component({
  selector: 'bb-hero-art',
  imports: [IconComponent, NpIconPipe],
  templateUrl: './hero-art.html',
  styleUrl: './hero-art.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
  host: { 'aria-hidden': 'true' }, // decoration only
})
export class HeroArt {
  protected readonly icons = ['local_pizza', 'ramen_dining', 'lunch_dining', 'icecream'];
}
