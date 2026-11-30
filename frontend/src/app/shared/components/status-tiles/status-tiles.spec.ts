import { TestBed } from '@angular/core/testing';
import { StatusTiles } from './status-tiles';

describe('StatusTiles', () => {
  it('shows a tile per status with its count, and picks one on click', async () => {
    const fixture = TestBed.createComponent(StatusTiles);
    fixture.componentRef.setInput('label', 'Restaurant status');
    fixture.componentRef.setInput('value', 'pending');
    fixture.componentRef.setInput('tiles', [
      { id: 'pending', label: 'Pending', icon: 'hourglass', count: 0 },
      { id: 'approved', label: 'Approved', icon: 'circle-check', count: 7 },
    ]);
    await fixture.whenStable();
    const el = fixture.nativeElement as HTMLElement;
    const tiles = () => Array.from(el.querySelectorAll<HTMLButtonElement>('button.tile'));

    expect(el.getAttribute('aria-label')).toBe('Restaurant status');
    expect(tiles().map((t) => t.getAttribute('aria-pressed'))).toEqual(['true', 'false']);
    expect(tiles().map((t) => t.querySelector('.count')?.textContent?.trim() ?? null)).toEqual([
      null, // no badge for 0
      '7',
    ]);

    tiles()[1].click();
    await fixture.whenStable();
    expect(fixture.componentInstance.value()).toBe('approved');
    expect(tiles()[1].classList).toContain('active');
  });
});
