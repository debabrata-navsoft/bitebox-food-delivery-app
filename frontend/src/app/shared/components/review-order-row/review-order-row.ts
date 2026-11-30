import {
  ChangeDetectionStrategy,
  Component,
  booleanAttribute,
  computed,
  inject,
  input,
} from '@angular/core';
import { MatDialog } from '@angular/material/dialog';
import { DatePipe } from '@angular/common';
import { ReviewTarget, subjectLabel } from '../../../core/models/review.models';
import { Stars } from '../stars/stars';
import { openPhotoViewer } from '../photo-viewer/photo-viewer';

export interface RowReview {
  id: string;
  target: ReviewTarget;
  rating: number;
  comment: string;
  foodName?: string | null;
  images?: string[];
  status?: string;
}

/**
 * One order in a review list: who and when, a chip per rated thing (restaurant, each dish, delivery),
 * the main comment and photo thumbnails. List pages wrap it in a button that opens the order; where
 * it stands alone, `viewPhotos` makes each thumbnail open the full-screen photo viewer.
 */
@Component({
  selector: 'bb-review-order-row',
  imports: [DatePipe, Stars],
  templateUrl: './review-order-row.html',
  styleUrl: './review-order-row.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ReviewOrderRow {
  readonly orderNumber = input.required<string>();
  readonly author = input.required<string>();
  readonly date = input<string | null | undefined>(null);
  readonly subtitle = input<string | null>(null);
  readonly reviews = input.required<RowReview[]>();
  /** Thumbnails open the photo viewer (only outside a clickable row: no button in a button). */
  readonly viewPhotos = input(false, { transform: booleanAttribute });
  private readonly dialog = inject(MatDialog);

  protected readonly chips = computed(() =>
    this.reviews().map((r) => ({
      id: r.id,
      label: subjectLabel(r),
      rating: r.rating,
      muted: !!r.status && r.status !== 'published',
    })),
  );
  /** The written words come with the restaurant review; fall back to any comment. */
  protected readonly comment = computed(
    () =>
      this.reviews().find((r) => r.target === 'restaurant' && r.comment)?.comment ??
      this.reviews().find((r) => r.comment)?.comment ??
      '',
  );
  protected readonly photos = computed(() => this.reviews().flatMap((r) => r.images ?? []));

  protected view(index: number): void {
    openPhotoViewer(this.dialog, { images: this.photos(), index, caption: this.author() });
  }
}
