import { WritableSignal } from '@angular/core';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { of } from 'rxjs';
import { KycService } from '../../../../core/services/kyc.service';
import { NotificationService } from '../../../../core/services/notification.service';
import { KycSummary } from '../../../../core/models/kyc.models';
import { BbDialog } from '../../../dialog/bb-dialog';
import { KycDocuments } from './kyc-documents';

const summary: KycSummary = {
  documents: [
    {
      id: 'd1',
      kind: 'pan_card',
      label: 'PAN card',
      numberLast4: '234F',
      contentType: 'application/pdf',
      size: 100,
      status: 'rejected',
      reviewNote: 'The PAN is blurred',
      uploadedAt: '2026-11-13T10:00:00Z',
      reviewedAt: '2026-11-13T11:00:00Z',
    },
  ],
  allowedKinds: [],
  checklist: [
    { kind: 'fssai_licence', label: 'FSSAI licence', status: null },
    { kind: 'pan_card', label: 'PAN card', status: 'rejected' },
  ],
  payoutAccount: null,
  complete: false,
};

describe('KycDocuments', () => {
  let fixture: ComponentFixture<KycDocuments>;
  let upload: ReturnType<typeof vi.fn>;
  const front = new Blob(['front'], { type: 'image/jpeg' });
  const back = new Blob(['back'], { type: 'image/jpeg' });
  const scanner = { result: vi.fn(() => of([front, back])) };

  beforeEach(async () => {
    upload = vi.fn(() => of(summary.documents[0]));
    await TestBed.configureTestingModule({
      imports: [KycDocuments],
      providers: [
        { provide: KycService, useValue: { upload, open: vi.fn(() => Promise.resolve()) } },
        { provide: NotificationService, useValue: { success: vi.fn(), error: vi.fn() } },
        { provide: BbDialog, useValue: scanner },
      ],
    }).compileComponents();
    fixture = TestBed.createComponent(KycDocuments);
    fixture.componentRef.setInput('summary', summary);
    await fixture.whenStable();
  });

  const el = () => fixture.nativeElement as HTMLElement;
  const component = () =>
    fixture.componentInstance as unknown as {
      edit(kind: string): void;
      pick(event: Event): void;
      startScan(kind: string, label: string): void;
      model: WritableSignal<{ number: string }>;
    };

  it('lists what is needed, with the reviewer note on rejected documents', () => {
    const text = el().textContent ?? '';
    expect(text).toContain('FSSAI licence');
    expect(text).toContain('Not uploaded yet');
    expect(text).toContain('ending 234F');
    expect(text).toContain('The PAN is blurred');
    expect(text).toContain('Needs a new upload');
  });

  it('uploads the chosen file with its number, then asks the parent to reload', async () => {
    const changed = vi.fn();
    fixture.componentInstance.changed.subscribe(changed);
    component().edit('fssai_licence');
    await fixture.whenStable();
    el().querySelector('form')!.dispatchEvent(new Event('submit'));
    await fixture.whenStable();
    expect(upload).not.toHaveBeenCalled(); // no file yet
    expect(el().textContent).toContain('choose a PDF or a photo');

    const file = new File(['%PDF-1.4'], 'fssai.pdf', { type: 'application/pdf' });
    component().pick({ target: { files: [file] } } as unknown as Event); // as the file input does
    component().model.set({ number: '12345678901234' });
    el().querySelector('form')!.dispatchEvent(new Event('submit'));
    await fixture.whenStable();
    expect(upload).toHaveBeenCalledWith('fssai_licence', file, '12345678901234', undefined);
    expect(changed).toHaveBeenCalled();
  });

  it('scans a card front then back and uploads both sides', async () => {
    URL.createObjectURL = () => 'blob:scan'; // the test DOM has no blob URLs
    URL.revokeObjectURL = () => undefined;
    fixture.componentRef.setInput('summary', {
      ...summary,
      documents: [],
      checklist: [
        { kind: 'id_proof', label: 'Identity proof (Aadhaar, voter ID or passport)', status: null },
      ],
    });
    component().edit('id_proof');
    await fixture.whenStable();
    expect(el().textContent).toContain('Scan front and back');

    component().startScan('id_proof', 'Identity proof (Aadhaar, voter ID or passport)');
    await fixture.whenStable();
    const request = (scanner.result.mock.calls[0] as unknown[])[1] as {
      data: { sides: string[]; title: string };
    };
    expect(request.data.sides).toEqual(['Front', 'Back']);
    expect(request.data.title).toBe('Scan your Identity proof');
    expect(el().querySelectorAll('.scans img').length).toBe(2);

    component().model.set({ number: 'ABC1234567' });
    el().querySelector('form')!.dispatchEvent(new Event('submit'));
    await fixture.whenStable();
    expect(upload).toHaveBeenCalledWith('id_proof', front, 'ABC1234567', back);
  });
});
