import { ChangeDetectionStrategy, Component, Signal, input } from '@angular/core';
import { PaginationComponent } from 'nexprime';

/** What the pager needs from a list (`pagedList(...)` and `filteredList(...).list` fit). */
export interface PagedSource {
  data: Signal<{ pagination: { page: number; limit: number; total: number } } | null>;
  goTo: (page: number, rows?: number) => void;
}

/**
 * The compact pagination under a paged list ("Items per page · 1 – 20 of 240 · ‹ ›"), wired to
 * the list: a page change loads that page, a new page size goes back to page 1.
 */
@Component({
  selector: 'bb-pager',
  imports: [PaginationComponent],
  templateUrl: './pager.html',
  styleUrl: './pager.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class Pager {
  readonly list = input.required<PagedSource>();
  /** Page sizes to choose from; none hides the choice. */
  readonly rowsOptions = input<number[]>([]);
}
