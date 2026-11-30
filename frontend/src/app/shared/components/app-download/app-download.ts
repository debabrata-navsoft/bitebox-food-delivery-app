import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { IconComponent } from 'nexprime';
import { InstallPromptService } from '../../../core/services/install-prompt.service';
import { AppQr } from '../app-qr/app-qr';

/**
 * "Get the BiteBox app": what the installed app offers, Install / How to install, and (on wider
 * screens) a QR code for a phone. The home page's `#app-download` section, which the header's
 * "Get the App" links scroll to.
 */
@Component({
  selector: 'bb-app-download',
  imports: [MatButtonModule, IconComponent, AppQr],
  templateUrl: './app-download.html',
  styleUrl: './app-download.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class AppDownload {
  protected readonly installer = inject(InstallPromptService);
}
