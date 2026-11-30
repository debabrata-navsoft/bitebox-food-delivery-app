import { TestBed } from '@angular/core/testing';
import { Subject } from 'rxjs';
import { UploadService } from '../../../core/services/upload.service';
import { PhotoUpload } from './photo-upload';

describe('PhotoUpload', () => {
  it('reports uploading until the photo URL is in urls, so a form cannot save without it', async () => {
    const response = new Subject<string>();
    TestBed.configureTestingModule({
      imports: [PhotoUpload],
      providers: [{ provide: UploadService, useValue: { uploadImage: () => response } }],
    });
    const fixture = TestBed.createComponent(PhotoUpload);
    const photos = fixture.componentInstance as unknown as {
      upload: (files: File[], progress: (pct: number) => void) => Promise<void>;
    };

    const done = photos.upload([new File(['x'], 'dish.jpg', { type: 'image/jpeg' })], () => {});
    expect(fixture.componentInstance.uploading()).toBe(true);
    expect(fixture.componentInstance.urls()).toEqual([]);

    response.next('https://res.cloudinary.com/demo/image/upload/dish.jpg');
    response.complete();
    await done;
    expect(fixture.componentInstance.uploading()).toBe(false);
    expect(fixture.componentInstance.urls()).toEqual([
      'https://res.cloudinary.com/demo/image/upload/dish.jpg',
    ]);
  });
});
