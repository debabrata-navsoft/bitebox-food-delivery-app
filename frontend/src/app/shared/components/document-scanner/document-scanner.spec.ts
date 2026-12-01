import { ComponentFixture, TestBed } from '@angular/core/testing';
import { BB_DIALOG_DATA, BbDialogRef } from '../../dialog/bb-dialog';
import { DocumentScanner, ScanRequest } from './document-scanner';

describe('DocumentScanner', () => {
  let fixture: ComponentFixture<DocumentScanner>;
  const close = vi.fn();
  const stop = vi.fn();

  async function open(camera: () => Promise<unknown>): Promise<void> {
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: { getUserMedia: camera },
    });
    HTMLMediaElement.prototype.play = () => Promise.resolve(); // the test DOM has no video
    URL.createObjectURL = () => 'blob:scan';
    URL.revokeObjectURL = () => undefined;
    const request: ScanRequest = { title: 'Scan your ID', shape: 'card', sides: ['Front', 'Back'] };
    await TestBed.configureTestingModule({
      imports: [DocumentScanner],
      providers: [
        { provide: BB_DIALOG_DATA, useValue: request },
        { provide: BbDialogRef, useValue: { close } },
      ],
    }).compileComponents();
    fixture = TestBed.createComponent(DocumentScanner);
    await fixture.whenStable();
  }

  const text = () => (fixture.nativeElement as HTMLElement).textContent ?? '';
  /** What the shutter does once the picture is cropped (the crop needs a real camera). */
  const snap = (blob: Blob) => {
    const scanner = fixture.componentInstance as unknown as {
      shot: Blob | null;
      preview: { set(url: string): void };
      use(): void;
    };
    scanner.shot = blob;
    scanner.preview.set('blob:scan');
    return scanner;
  };

  beforeEach(() => {
    close.mockReset();
    stop.mockReset();
  });

  it('explains a blocked camera and offers a file instead', async () => {
    await open(() => Promise.reject(new DOMException('denied', 'NotAllowedError')));
    expect(text()).toContain('Camera access is off');
    expect(text()).toContain('Choose a file instead');
  });

  it('asks for the front, then the back, and closes with both', async () => {
    await open(() => Promise.resolve({ getTracks: () => [{ stop }] }));
    expect(text()).toContain('Front · step 1 of 2');

    const front = new Blob(['front']);
    snap(front);
    await fixture.whenStable();
    expect(text()).toContain('Next: back');
    snap(front).use();
    await fixture.whenStable();
    expect(text()).toContain('Back · step 2 of 2');
    expect(close).not.toHaveBeenCalled();

    const back = new Blob(['back']);
    snap(back).use();
    expect(close).toHaveBeenCalledWith([front, back]);
    fixture.destroy();
    expect(stop).toHaveBeenCalled(); // the camera turns off
  });
});
