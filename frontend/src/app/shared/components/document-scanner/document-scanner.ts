import {
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  ElementRef,
  afterNextRender,
  computed,
  inject,
  signal,
  viewChild,
} from '@angular/core';
import { ButtonComponent, IconComponent } from 'nexprime';
import { Observable } from 'rxjs';
import { BB_DIALOG_DATA, BbDialog, BbDialogRef, BbDialogTitle } from '../../dialog/bb-dialog';
import { ScanShape, ScanSpec } from '../../../core/models/kyc.models';

export interface ScanRequest extends ScanSpec {
  title: string;
}

const RATIO: Record<ScanShape, number> = { card: 85.6 / 54, page: 210 / 297, cheque: 203 / 92 };
/** Longest edge of a saved scan, and its JPEG quality: readable, and about 200-400 kB. */
const MAX_EDGE = 1600;
const QUALITY = 0.85;

/**
 * Scans a document with the device camera: the document lines up inside an outline, the shutter
 * keeps just that part, and each side can be retaken before going on. Closes with one JPEG per
 * side (nothing when cancelled). Needs HTTPS (or localhost), like every camera on the web.
 */
@Component({
  selector: 'bb-document-scanner',
  imports: [BbDialogTitle, ButtonComponent, IconComponent],
  templateUrl: './document-scanner.html',
  styleUrl: './document-scanner.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DocumentScanner {
  protected readonly data = inject<ScanRequest>(BB_DIALOG_DATA);
  protected readonly ref = inject<BbDialogRef<Blob[], DocumentScanner>>(BbDialogRef);
  private readonly video = viewChild.required<ElementRef<HTMLVideoElement>>('video');
  private readonly frame = viewChild<ElementRef<HTMLElement>>('frame');

  protected readonly ratio = RATIO[this.data.shape];
  protected readonly step = signal(0);
  protected readonly side = computed(() => this.data.sides[this.step()]);
  protected readonly last = computed(() => this.step() === this.data.sides.length - 1);
  protected readonly ready = signal(false);
  protected readonly error = signal<string | null>(null);
  /** The capture waiting for "Use photo" or "Retake", and its preview URL. */
  protected readonly preview = signal<string | null>(null);
  private shot: Blob | null = null;
  private readonly shots: Blob[] = [];
  private stream: MediaStream | null = null;

  constructor() {
    afterNextRender(() => void this.start());
    inject(DestroyRef).onDestroy(() => {
      this.stream?.getTracks().forEach((track) => track.stop());
      this.clear();
    });
  }

  private async start(): Promise<void> {
    try {
      if (!navigator.mediaDevices?.getUserMedia) throw new Error('unsupported');
      this.stream = await navigator.mediaDevices.getUserMedia({
        audio: false,
        video: {
          facingMode: { ideal: 'environment' },
          width: { ideal: 1920 },
          height: { ideal: 1080 },
        },
      });
      const video = this.video().nativeElement;
      video.srcObject = this.stream;
      await video.play();
      this.ready.set(true);
    } catch (err) {
      this.error.set(
        err instanceof DOMException && err.name === 'NotAllowedError'
          ? 'Camera access is off. Allow it in your browser settings, or choose a file instead.'
          : 'This device’s camera could not be opened. Choose a file instead.',
      );
    }
  }

  /** Keeps the part of the picture inside the outline (the video fills the view, cropped). */
  protected capture(): void {
    const video = this.video().nativeElement;
    const frame = this.frame()?.nativeElement;
    if (!frame || !video.videoWidth) return;
    const view = video.getBoundingClientRect();
    const box = frame.getBoundingClientRect();
    const scale = Math.max(view.width / video.videoWidth, view.height / video.videoHeight);
    const left = (view.width - video.videoWidth * scale) / 2;
    const top = (view.height - video.videoHeight * scale) / 2;
    const sx = Math.max(0, (box.left - view.left - left) / scale);
    const sy = Math.max(0, (box.top - view.top - top) / scale);
    const sw = Math.min(video.videoWidth - sx, box.width / scale);
    const sh = Math.min(video.videoHeight - sy, box.height / scale);
    const k = Math.min(1, MAX_EDGE / Math.max(sw, sh));
    const canvas = document.createElement('canvas');
    canvas.width = Math.round(sw * k);
    canvas.height = Math.round(sh * k);
    canvas.getContext('2d')!.drawImage(video, sx, sy, sw, sh, 0, 0, canvas.width, canvas.height);
    canvas.toBlob(
      (blob) => {
        if (!blob) return;
        this.shot = blob;
        this.preview.set(URL.createObjectURL(blob));
      },
      'image/jpeg',
      QUALITY,
    );
  }

  /** Keeps this side; the last one closes with every side. */
  protected use(): void {
    if (!this.shot) return;
    this.shots.push(this.shot);
    this.clear();
    if (this.shots.length === this.data.sides.length) this.ref.close(this.shots);
    else this.step.update((s) => s + 1);
  }

  /** Drops the capture on screen ("Retake"). */
  protected clear(): void {
    const url = this.preview();
    if (url) URL.revokeObjectURL(url);
    this.preview.set(null);
    this.shot = null;
  }
}

/** Opens the scanner; emits one JPEG per side, or nothing when cancelled. */
export function scanDocument(dialog: BbDialog, request: ScanRequest): Observable<Blob[]> {
  return dialog.result<DocumentScanner, ScanRequest, Blob[]>(DocumentScanner, {
    data: request,
    width: '560px',
    panelClass: 'bb-scanner-panel',
  });
}
